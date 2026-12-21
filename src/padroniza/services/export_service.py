"""Serviço de aplicação de paginação, exportação e auditoria pós-exportação.

Fluxo de cada exportação:
1. lê o documento (Camada C) e as tabelas de trabalho (Camada B);
2. gera o arquivo (gravação atômica, sem sobrescrever);
3. **relê o arquivo gravado** com os importadores e compara célula a célula
   com a Camada B (``integrity.audit_exported_file``);
4. persiste o ``IntegrityReport`` e o ``ExportJob`` e registra a auditoria;
5. se houver divergência crítica, o arquivo é renomeado com o sufixo
   ``_REPROVADO`` para nunca ser confundido com um documento aprovado.

Nunca escreve nas Camadas A ou B.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Mapping
from dataclasses import replace
from pathlib import Path

from padroniza import __version__
from padroniza.bootstrap import ApplicationContext
from padroniza.core.contracts import (
    AuditSeverity,
    BlockType,
    DataLayer,
    DocumentDTO,
    ExportJobDTO,
    IntegrityIssue,
    IntegrityReportDTO,
    IntegrityStatus,
    TableBlockContentDTO,
)
from padroniza.core.exceptions import ExportFileError, PersistenceError, RenderingError
from padroniza.data import UnitOfWork
from padroniza.data.models import (
    DataTableModel,
    ExportJobModel,
    ImportSessionModel,
    IntegrityReportModel,
    SourceFileModel,
)
from padroniza.exporters import DocumentExporter, ExportFormat, ExportResult
from padroniza.integrity import ExportAuditResult, audit_exported_file
from padroniza.integrity.report_pdf import (
    AuthorizedEdit,
    ConferenceReport,
    PublishedTable,
    render_report_pdf,
)
from padroniza.rendering import (
    PageLayout,
    TableData,
    column_count,
    column_title,
    published_columns,
    published_rows,
)
from padroniza.security.path_guard import resolve_non_overwriting_path
from padroniza.services.integrity_service import IntegrityService

REJECTED_SUFFIX = "_REPROVADO"


class ExportService:
    """Orquestra paginação, preview, exportação e auditoria de documentos."""

    def __init__(self, context: ApplicationContext) -> None:
        self._ctx = context

    def _uow(self) -> UnitOfWork:
        return UnitOfWork(self._ctx.session_factory)

    @property
    def default_output_dir(self) -> Path:
        return self._ctx.paths.exports_dir

    def _exporter(self, output_dir: Path | None = None) -> DocumentExporter:
        return DocumentExporter(output_dir or self._ctx.paths.exports_dir)

    # ------------------------------------------------------------- loading

    def load_document(self, document_id: str) -> DocumentDTO:
        with self._uow() as uow:
            document = uow.documents.get_document_dto(document_id)
        if document is None:
            raise PersistenceError(f"Documento não encontrado: {document_id}")
        return document

    def load_tables(self, document: DocumentDTO) -> dict[str, TableData]:
        """Carrega, da Camada B, todas as tabelas referenciadas pelo documento."""
        table_ids = {
            str(b.content.get("table_id", ""))
            for b in document.blocks
            if b.block_type == BlockType.TABLE and b.is_visible
        }
        tables: dict[str, TableData] = {}
        with self._uow() as uow:
            for table_id in sorted(table_ids):
                if not table_id or table_id.startswith("{"):
                    raise RenderingError("Há um bloco de tabela sem tabela vinculada.")
                try:
                    layer, project_id = uow.datasets.get_table_ownership(table_id)
                except PersistenceError as exc:
                    raise RenderingError(
                        f"A tabela '{table_id}' referenciada no documento não existe."
                    ) from exc
                if project_id != document.project_id:
                    raise RenderingError(
                        f"A tabela '{table_id}' pertence a outro projeto e não pode ser usada."
                    )
                if layer != DataLayer.WORKING:
                    raise RenderingError(
                        "Documentos devem referenciar a Camada B (dados de trabalho); "
                        f"a tabela '{table_id}' é da camada {layer.value}."
                    )
                name, headers, rows = uow.datasets.load_full_table(table_id)
                tables[table_id] = TableData(
                    table_id=table_id, name=name, headers=headers, rows=rows
                )
        return tables

    # ----------------------------------------------------------- operations

    def paginate(self, document_id: str) -> list[PageLayout]:
        document = self.load_document(document_id)
        return self._exporter().layout(document, self.load_tables(document))

    def render_pdf_bytes(self, document_id: str) -> bytes:
        """PDF em memória, usado pelo preview (não grava arquivo nem auditoria)."""
        document = self.load_document(document_id)
        content, _ = self._exporter().render_bytes(
            document, self.load_tables(document), ExportFormat.PDF
        )
        return content

    def export_document(
        self,
        document_id: str,
        export_format: ExportFormat,
        *,
        filename: str | None = None,
        output_dir: Path | None = None,
        actor: str | None = None,
        pdfa: bool = False,
    ) -> ExportResult:
        started = time.perf_counter()
        actor = actor or self._ctx.settings.operator_name
        document = self.load_document(document_id)
        tables = self.load_tables(document)
        try:
            result = self._exporter(output_dir).export(
                document,
                tables,
                export_format,
                filename=filename,
                pdfa=pdfa and export_format == ExportFormat.PDF,
                author=actor or self._ctx.settings.operator_name,
            )
        except OSError as exc:
            raise ExportFileError(f"Falha ao gravar o arquivo exportado: {exc}") from exc

        exporter = self._exporter(output_dir)
        pages = exporter.layout(document, tables) if export_format == ExportFormat.PDF else None
        audit = audit_exported_file(result.path, document, tables, pages=pages)
        edits = self._check_layers(tables, audit)
        if audit.status == IntegrityStatus.REJECTED:
            result = replace(result, path=self._mark_rejected(result.path))

        duration_ms = int((time.perf_counter() - started) * 1000)
        report_id, job_id = self._persist(
            document, tables, result, audit, duration_ms, actor, edits
        )
        report_path = self.write_report_pdf(job_id)
        result = replace(
            result,
            integrity_status=audit.status.value,
            integrity_report_id=report_id,
            export_job_id=job_id,
            audit_issues=tuple(i.message for i in audit.issues[:50]),
            report_path=report_path,
            document_id=document.id,
        )
        log = self._ctx.logger.warning if not result.approved else self._ctx.logger.info
        log(
            "Documento exportado | id=%s | formato=%s | arquivo=%s | sha256=%s | auditoria=%s",
            document.id,
            export_format.value,
            result.path,
            result.sha256,
            audit.status.value,
        )
        return result

    def export_batch(
        self,
        document_ids: list[str],
        formats: list[ExportFormat],
        *,
        output_dir: Path | None = None,
        pdfa: bool = False,
        progress: Callable[[int, int, str], None] | None = None,
        cancelled: Callable[[], bool] | None = None,
    ) -> list[ExportResult]:
        """Exporta vários documentos/formatos; cada arquivo é auditado individualmente."""
        results: list[ExportResult] = []
        total = len(document_ids) * len(formats)
        done = 0
        for document_id in document_ids:
            for fmt in formats:
                if cancelled is not None and cancelled():
                    return results
                if progress is not None:
                    progress(done, total, f"{fmt.value.upper()} ({done + 1} de {total})")
                results.append(
                    self.export_document(document_id, fmt, output_dir=output_dir, pdfa=pdfa)
                )
                done += 1
        if progress is not None:
            progress(total, total, "Concluído")
        return results

    # ------------------------------------------------------------ helpers

    def _check_layers(
        self, tables: Mapping[str, TableData], audit: ExportAuditResult
    ) -> dict[str, list[dict[str, object]]]:
        """Compara Camada A x Camada B de cada tabela publicada.

        Correções autorizadas (com motivo registrado) viram ressalva; qualquer
        diferença sem autorização reprova a publicação.
        """
        integrity = IntegrityService(self._ctx)
        edits_by_table: dict[str, list[dict[str, object]]] = {}
        extra: list[IntegrityIssue] = []
        for table_id, data in tables.items():
            edits = integrity.authorized_edits(table_id)
            edits_by_table[table_id] = edits
            event_ids = [str(e["event_id"]) for e in edits]
            for div in integrity.compare_layers(table_id, authorized_event_ids=event_ids):
                column = (
                    data.headers[div.col_index]
                    if div.col_index < len(data.headers)
                    else f"coluna {div.col_index + 1}"
                )
                where = f"tabela '{data.name}', linha {div.row_index + 1}, coluna '{column}'"
                if div.is_authorized:
                    extra.append(
                        IntegrityIssue(
                            code="AUTHORIZED_EDIT",
                            message=(
                                f"Correção autorizada na {where}: {div.expected_raw_text!r} → "
                                f"{div.actual_raw_text!r}."
                            ),
                            severity=AuditSeverity.WARNING,
                            location=div.source_ref,
                            is_authorized=True,
                        )
                    )
                else:
                    extra.append(
                        IntegrityIssue(
                            code="UNAUTHORIZED_CHANGE",
                            message=(
                                f"Alteração SEM autorização na {where}: original "
                                f"{div.expected_raw_text!r}, dado de trabalho "
                                f"{div.actual_raw_text!r}."
                            ),
                            severity=AuditSeverity.CRITICAL,
                            location=div.source_ref,
                        )
                    )
        if extra:
            audit.issues = extra + audit.issues
            critical = sum(1 for i in extra if i.severity == AuditSeverity.CRITICAL)
            audit.divergence_count += len(extra)
            if critical:
                audit.status = IntegrityStatus.REJECTED
            elif audit.status == IntegrityStatus.APPROVED:
                audit.status = IntegrityStatus.APPROVED_WITH_WARNINGS
        return edits_by_table

    @staticmethod
    def _mark_rejected(path: Path) -> Path:
        target = resolve_non_overwriting_path(
            path.with_name(f"{path.stem}{REJECTED_SUFFIX}{path.suffix}")
        )
        os.replace(path, target)
        return target

    def _persist(
        self,
        document: DocumentDTO,
        tables: Mapping[str, TableData],
        result: ExportResult,
        audit: ExportAuditResult,
        duration_ms: int,
        actor: str,
        edits: Mapping[str, list[dict[str, object]]],
    ) -> tuple[str, str]:
        with self._uow() as uow:
            session = uow._session
            assert session is not None
            import_session_id: str | None = None
            source_name = ""
            source_sha = ""
            original_rows = 0
            for table_id in tables:
                table = session.get(DataTableModel, table_id)
                if table is None:
                    continue
                origin = session.get(DataTableModel, table.origin_table_id or "")
                original_rows += origin.row_count if origin else table.row_count
                if import_session_id is None:
                    import_session_id = table.import_session_id
                    imp = session.get(ImportSessionModel, table.import_session_id)
                    src = session.get(SourceFileModel, imp.source_file_id) if imp else None
                    if src is not None:
                        source_name, source_sha = src.original_name, src.sha256

            divergences = [i for i in audit.issues if not i.is_authorized]
            authorized = [i for i in audit.issues if i.is_authorized]
            project = uow.projects.get_dto(document.project_id)
            tables_info = []
            for block in sorted(document.blocks, key=lambda b: b.order):
                if block.block_type != BlockType.TABLE or not block.is_visible:
                    continue
                content = TableBlockContentDTO.model_validate(block.content)
                data = tables[content.table_id]
                cols = published_columns(content, data)
                tables_info.append(
                    {
                        "table_id": data.table_id,
                        "name": data.name,
                        "rows": len(published_rows(content, data)),
                        "filter": (
                            f"{column_title(content, data, content.row_filter.column)} = "
                            + ", ".join(content.row_filter.values)
                            if content.row_filter is not None
                            else ""
                        ),
                        "columns": [column_title(content, data, c) for c in cols],
                        "not_published": [
                            data.headers[c] if c < len(data.headers) else f"Coluna {c + 1}"
                            for c in range(column_count(data))
                            if c not in cols
                        ],
                        "renamed": [
                            [data.headers[c], column_title(content, data, c)]
                            for c in cols
                            if c < len(data.headers)
                            and column_title(content, data, c) != data.headers[c]
                        ],
                    }
                )
            edit_rows = []
            for table_id, table_edits in edits.items():
                data = tables[table_id]
                for e in table_edits:
                    col = e.get("col_index")
                    edit_rows.append(
                        {
                            **e,
                            "table": data.name,
                            "column": data.headers[col]
                            if isinstance(col, int) and col < len(data.headers)
                            else str(col),
                        }
                    )
            report = IntegrityReportModel(
                project_id=document.project_id,
                import_session_id=import_session_id,
                source_file_name=source_name,
                source_sha256=source_sha,
                original_row_count=original_rows,
                processed_row_count=audit.expected_rows,
                exported_row_count=audit.exported_rows,
                divergence_count=audit.divergence_count,
                status=audit.status.value,
                divergences_json=[i.model_dump(mode="json") for i in divergences],
                authorized_changes_json=[i.model_dump(mode="json") for i in authorized],
            )
            session.add(report)
            session.flush()
            job = ExportJobModel(
                project_id=document.project_id,
                document_id=document.id,
                integrity_report_id=report.id,
                export_format=result.export_format.value,
                output_path=str(result.path),
                status=audit.status.value,
                duration_ms=duration_ms,
                options_json={
                    "sha256": result.sha256,
                    "size_bytes": result.size_bytes,
                    "page_count": result.page_count,
                    "compared_cells": audit.compared_cells,
                    "issues_truncated": audit.truncated,
                    "actor": actor,
                    "project_name": project.name if project else "",
                    "document_title": document.title,
                    "tables": tables_info,
                    "authorized_edits": edit_rows,
                },
                error_message=None
                if audit.approved
                else "Exportação reprovada na auditoria pós-exportação.",
            )
            session.add(job)
            session.flush()
            uow.audit.record(
                action="DOCUMENT_EXPORTED",
                entity_type="document",
                entity_id=document.id,
                project_id=document.project_id,
                actor=actor,
                reason=(
                    f"Documento '{document.title}' exportado em "
                    f"{result.export_format.value}: auditoria {audit.status.value} "
                    f"({audit.compared_cells} célula(s) conferida(s), "
                    f"{audit.divergence_count} ocorrência(s))."
                ),
                new_value={
                    "file_name": result.path.name,
                    "format": result.export_format.value,
                    "sha256": result.sha256,
                    "size_bytes": result.size_bytes,
                    "page_count": result.page_count,
                    "tables": {tid: len(t.rows) for tid, t in tables.items()},
                    "integrity_status": audit.status.value,
                    "integrity_report_id": report.id,
                    "export_job_id": job.id,
                },
            )
            report_id, job_id = report.id, job.id
            uow.commit()
        return report_id, job_id

    def conference_report(self, job_id: str) -> ConferenceReport:
        """Monta o relatório de conferência a partir do que foi gravado no banco."""
        with self._uow() as uow:
            session = uow._session
            assert session is not None
            job = session.get(ExportJobModel, job_id)
            if job is None:
                raise PersistenceError(f"Exportação não encontrada: {job_id}")
            report = (
                session.get(IntegrityReportModel, job.integrity_report_id)
                if job.integrity_report_id
                else None
            )
            options = dict(job.options_json or {})
            issues_json = list(report.divergences_json or []) if report else []
            authorized_json = list(report.authorized_changes_json or []) if report else []
            return ConferenceReport(
                project_name=str(options.get("project_name", "")),
                document_title=str(options.get("document_title", "")),
                export_file=Path(job.output_path).name,
                export_format=job.export_format,
                export_sha256=str(options.get("sha256", "")),
                page_count=options.get("page_count"),
                generated_at=job.created_at,
                actor=str(options.get("actor", "usuario_local")),
                status=job.status,
                source_file=report.source_file_name if report else "",
                source_sha256=report.source_sha256 if report else "",
                original_rows=report.original_row_count if report else 0,
                expected_rows=report.processed_row_count if report else 0,
                exported_rows=report.exported_row_count if report else 0,
                compared_cells=int(options.get("compared_cells", 0)),
                app_version=__version__,
                tables=[
                    PublishedTable(
                        name=str(t.get("name", ""))
                        + (f" — somente {t['filter']}" if t.get("filter") else ""),
                        rows=int(t.get("rows", 0)),
                        columns=list(t.get("columns", [])),
                        not_published=list(t.get("not_published", [])),
                        renamed=[(str(a), str(b)) for a, b in t.get("renamed", [])],
                    )
                    for t in options.get("tables", [])
                ],
                authorized_edits=[
                    AuthorizedEdit(
                        row=(int(e["row_index"]) + 1) if e.get("row_index") is not None else None,
                        column=str(e.get("column", "")),
                        previous=e.get("previous"),
                        new=e.get("new"),
                        reason=str(e.get("reason", "")),
                        actor=str(e.get("actor", "")),
                        when=str(e.get("created_at", ""))[:19].replace("T", " "),
                    )
                    for e in options.get("authorized_edits", [])
                ],
                issues=[
                    (str(i.get("severity", "")), str(i.get("message", "")))
                    for i in authorized_json + issues_json
                ],
                issues_truncated=bool(options.get("issues_truncated", False)),
            )

    def write_report_pdf(self, job_id: str, destination: Path | None = None) -> Path:
        """Grava o relatório de conferência em PDF (ao lado do arquivo exportado)."""
        report = self.conference_report(job_id)
        with self._uow() as uow:
            session = uow._session
            assert session is not None
            job = session.get(ExportJobModel, job_id)
            assert job is not None
            output = Path(job.output_path)
        if destination is None:
            destination = output.with_name(f"{output.stem}_conferencia.pdf")
        target = resolve_non_overwriting_path(destination)
        content = render_report_pdf(report)
        tmp = target.with_suffix(".pdf.tmp")
        tmp.write_bytes(content)
        os.replace(tmp, target)
        with self._uow() as uow:
            session = uow._session
            assert session is not None
            job = session.get(ExportJobModel, job_id)
            assert job is not None
            options = dict(job.options_json or {})
            options["report_pdf"] = str(target)
            job.options_json = options
            uow.commit()
        return target

    def list_exports(self, project_id: str, *, limit: int = 300) -> list[ExportJobDTO]:
        """Histórico de exportações do projeto, mais recentes primeiro."""
        from sqlalchemy import select

        from padroniza.data.models import DocumentModel

        with self._uow() as uow:
            session = uow._session
            assert session is not None
            jobs = session.scalars(
                select(ExportJobModel)
                .where(ExportJobModel.project_id == project_id)
                .order_by(ExportJobModel.created_at.desc())
                .limit(limit)
            ).all()
            result: list[ExportJobDTO] = []
            for job in jobs:
                document = session.get(DocumentModel, job.document_id) if job.document_id else None
                report = (
                    session.get(IntegrityReportModel, job.integrity_report_id)
                    if job.integrity_report_id
                    else None
                )
                options = job.options_json or {}
                try:
                    status = IntegrityStatus(job.status)
                except ValueError:
                    status = IntegrityStatus.REJECTED
                result.append(
                    ExportJobDTO(
                        id=job.id,
                        project_id=job.project_id,
                        document_id=job.document_id,
                        document_title=document.title if document else "(documento excluído)",
                        export_format=job.export_format,
                        output_path=job.output_path,
                        status=status,
                        integrity_report_id=job.integrity_report_id,
                        divergence_count=report.divergence_count if report else 0,
                        sha256=str(options.get("sha256", "")),
                        page_count=options.get("page_count"),
                        duration_ms=job.duration_ms,
                        created_at=job.created_at,
                    )
                )
            return result

    def get_report(self, report_id: str) -> IntegrityReportDTO | None:
        with self._uow() as uow:
            session = uow._session
            assert session is not None
            model = session.get(IntegrityReportModel, report_id)
            if model is None:
                return None
            return IntegrityReportDTO(
                id=model.id,
                project_id=model.project_id,
                import_session_id=model.import_session_id,
                source_file_name=model.source_file_name,
                source_sha256=model.source_sha256,
                original_row_count=model.original_row_count,
                processed_row_count=model.processed_row_count,
                exported_row_count=model.exported_row_count,
                divergence_count=model.divergence_count,
                status=IntegrityStatus(model.status),
                divergences=[IntegrityIssue(**i) for i in (model.divergences_json or [])],
                authorized_changes=[],
                created_at=model.created_at,
            )


__all__ = ["REJECTED_SUFFIX", "ExportService"]
