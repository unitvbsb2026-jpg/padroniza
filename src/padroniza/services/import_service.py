"""Serviço de aplicação para importação universal segura e leitura paginada."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from padroniza.bootstrap import ApplicationContext
from padroniza.core.contracts import (
    AuditSeverity,
    CancellationToken,
    DataLayer,
    DataTableSummaryDTO,
    FileInspectionResult,
    ImportedDataset,
    ImportFormat,
    ImportIssue,
    ImportOptions,
    ImportSessionDTO,
    ProgressCallback,
    TablePageSliceDTO,
)
from padroniza.core.exceptions import ImportFileError
from padroniza.data import UnitOfWork
from padroniza.importers import create_default_registry
from padroniza.importers.ocr import apply_ocr_corrections
from padroniza.security import ensure_within_directory, inspect_file, sanitize_filename


class ImportService:
    """Orquestra inspeção, pré-visualização, cópia imutável e persistência A/B."""

    def __init__(self, context: ApplicationContext) -> None:
        self._ctx = context
        self._registry = create_default_registry()

    def _uow(self) -> UnitOfWork:
        return UnitOfWork(self._ctx.session_factory)

    def inspect_source(self, file_path: Path) -> FileInspectionResult:
        """Inspeciona formato real (magic bytes), macros e hash SHA-256."""
        return inspect_file(file_path)

    def preview_file(
        self,
        file_path: Path,
        options: ImportOptions,
        *,
        cancel_token: CancellationToken | None = None,
        progress: ProgressCallback | None = None,
    ) -> tuple[FileInspectionResult, ImportedDataset]:
        """Lê o arquivo sem gravar no banco para revisão no assistente."""
        inspection = inspect_file(file_path)
        if inspection.detected_format == ImportFormat.UNKNOWN:
            raise ImportFileError(f"Formato não reconhecido para '{file_path.name}'.")
        importer = self._registry.get(inspection.detected_format)
        dataset = importer.read(
            file_path,
            options,
            detected_format=inspection.detected_format,
            cancel_token=cancel_token,
            progress=progress,
        )
        combined_issues = [
            ImportIssue(
                severity=AuditSeverity.WARNING,
                code="INSPECTION_WARNING",
                message=msg,
            )
            for msg in inspection.warnings
        ] + list(dataset.issues)
        return inspection, dataset.model_copy(update={"issues": combined_issues})

    def archive_source(self, project_id: str, file_path: Path) -> str:
        """Guarda o arquivo original (Camada A) sem extrair tabelas; retorna o SHA-256.

        Usado na padronização de documentos de texto: o original fica arquivado e
        rastreável, como em qualquer importação.
        """
        inspection = inspect_file(file_path)
        safe_name = sanitize_filename(file_path.name)
        target_path = ensure_within_directory(
            self._ctx.paths.imports_dir,
            self._ctx.paths.imports_dir / f"{inspection.sha256[:16]}_{safe_name}",
        )
        if not target_path.exists():
            shutil.copy2(file_path, target_path)
        rel_path = target_path.relative_to(self._ctx.paths.storage_dir).as_posix()
        with self._uow() as uow:
            sf, _created = uow.datasets.get_or_register_source_file(
                original_name=inspection.original_name,
                relative_path=rel_path,
                size_bytes=inspection.size_bytes,
                detected_mime=inspection.detected_mime,
                detected_format=inspection.detected_format.value,
                sha256=inspection.sha256,
            )
            uow.audit.record(
                action="SOURCE_ARCHIVED",
                entity_type="source_file",
                entity_id=sf.id,
                project_id=project_id,
                reason=(
                    f"Original '{inspection.original_name}' arquivado "
                    f"(SHA-256 {inspection.sha256[:12]}...)."
                ),
                new_value={"file_name": inspection.original_name, "sha256": inspection.sha256},
            )
            uow.commit()
        return inspection.sha256

    def create_typed_table(
        self,
        project_id: str,
        name: str,
        headers: list[str],
        rows: list[list[str]],
    ) -> DataTableSummaryDTO:
        """Tabela digitada (ou colada) no próprio programa: cronograma, vagas, gabarito…

        Os valores são gravados num CSV que passa pela importação normal, ficando
        com original (Camada A), dados de trabalho (Camada B) e trilha de auditoria
        como qualquer outra tabela. Correções posteriores seguem as regras de sempre.
        """
        import csv
        import io
        import tempfile

        clean_name = sanitize_filename(name.strip() or "Tabela digitada")
        if not headers or not any(h.strip() for h in headers):
            raise ImportFileError("Informe os títulos das colunas.")
        width = len(headers)
        if any(len(r) > width for r in rows):
            raise ImportFileError("Há linhas com mais colunas que os títulos.")
        body = [r + [""] * (width - len(r)) for r in rows if any(c.strip() for c in r)]
        if not body:
            raise ImportFileError("A tabela não tem nenhuma linha preenchida.")
        buffer = io.StringIO()
        writer = csv.writer(buffer, delimiter=";", quoting=csv.QUOTE_ALL, lineterminator="\n")
        writer.writerow(headers)
        writer.writerows(body)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / f"{clean_name.removesuffix('.csv')}.csv"
            path.write_text(buffer.getvalue(), encoding="utf-8")
            session, tables = self.import_file(
                project_id, path, ImportOptions(has_header=True, delimiter=";")
            )
        mine = [t for t in tables if t.import_session_id == session.id]
        if len(mine) != 1:
            raise ImportFileError("A tabela digitada não pôde ser registrada.")
        with self._uow() as uow:
            uow.audit.record(
                action="TABLE_TYPED",
                entity_type="data_table",
                entity_id=mine[0].id,
                project_id=project_id,
                actor=self._ctx.settings.operator_name,
                reason=f"Tabela '{name}' digitada no programa ({len(body)} linha(s)).",
                new_value={"headers": headers, "rows": len(body)},
            )
            uow.commit()
        return mine[0]

    def import_file(
        self,
        project_id: str,
        file_path: Path,
        options: ImportOptions,
        *,
        cancel_token: CancellationToken | None = None,
        progress: ProgressCallback | None = None,
        reviewed: tuple[FileInspectionResult, ImportedDataset] | None = None,
        ocr_corrections: list[dict[str, Any]] | None = None,
    ) -> tuple[ImportSessionDTO, list[DataTableSummaryDTO]]:
        """Copia o original imutável para ``storage/imports/`` e persiste Camadas A e B.

        ``reviewed``: resultado de uma pré-visualização já revisada pelo usuário (OCR).
        O arquivo é inspecionado de novo e precisa ter o mesmo SHA-256 da revisão.
        """
        if reviewed is not None:
            inspection = inspect_file(file_path)
            if inspection.sha256 != reviewed[0].sha256:
                raise ImportFileError(
                    "O arquivo mudou depois da revisão. Faça a pré-visualização novamente."
                )
            dataset = reviewed[1]
            if ocr_corrections:
                dataset = apply_ocr_corrections(dataset, ocr_corrections)
        else:
            inspection, dataset = self.preview_file(
                file_path,
                options,
                cancel_token=cancel_token,
                progress=progress,
            )

        # Cópia física imutável nomeada por SHA-256 para desduplicação segura.
        safe_name = sanitize_filename(file_path.name)
        stored_filename = f"{inspection.sha256[:16]}_{safe_name}"
        target_path = ensure_within_directory(
            self._ctx.paths.imports_dir,
            self._ctx.paths.imports_dir / stored_filename,
        )
        if not target_path.exists():
            shutil.copy2(file_path, target_path)

        rel_path = target_path.relative_to(self._ctx.paths.storage_dir).as_posix()

        with self._uow() as uow:
            sf, _created = uow.datasets.get_or_register_source_file(
                original_name=inspection.original_name,
                relative_path=rel_path,
                size_bytes=inspection.size_bytes,
                detected_mime=inspection.detected_mime,
                detected_format=inspection.detected_format.value,
                sha256=inspection.sha256,
            )
            imp = uow.datasets.create_import_session(
                project_id=project_id,
                source_file_id=sf.id,
                detected_format=inspection.detected_format.value,
                parameters=dataset.parameters_used,
                issues=[i.model_dump(mode="json") for i in dataset.issues],
                status="COMPLETED",
            )
            for table in dataset.tables:
                uow.datasets.persist_table_pair(
                    import_session_id=imp.id,
                    table=table,
                    batch_size=self._ctx.settings.import_batch_size,
                )

            uow.audit.record(
                action="FILE_IMPORTED",
                entity_type="import_session",
                entity_id=imp.id,
                project_id=project_id,
                reason=(
                    f"Arquivo '{inspection.original_name}' importado "
                    f"({len(dataset.tables)} tabela(s), SHA-256 {inspection.sha256[:12]}...)."
                ),
                new_value={
                    "file_name": inspection.original_name,
                    "sha256": inspection.sha256,
                    "format": inspection.detected_format.value,
                    "tables": [t.source_name for t in dataset.tables],
                },
            )
            if dataset.parameters_used.get("ocr"):
                uow.audit.record(
                    action="OCR_REVIEWED",
                    entity_type="import_session",
                    entity_id=imp.id,
                    project_id=project_id,
                    actor=self._ctx.settings.operator_name,
                    reason=(
                        f"Transcrição por OCR de '{inspection.original_name}' revisada por "
                        f"{self._ctx.settings.operator_name} com "
                        f"{len(ocr_corrections or [])} correção(ões)."
                        if reviewed is not None
                        else f"Transcrição por OCR de '{inspection.original_name}' "
                        "importada SEM revisão na tela."
                    ),
                    new_value={
                        "reviewed": reviewed is not None,
                        "corrections": [
                            {
                                k: v
                                for k, v in c.items()
                                if k in ("table", "row", "col", "old", "new", "confidence")
                            }
                            for c in (ocr_corrections or [])
                        ],
                    },
                )
            uow.commit()

            sessions = uow.datasets.list_import_sessions(project_id)
            session_dto = next(s for s in sessions if s.id == imp.id)
            working_tables = uow.datasets.list_tables(project_id, layer=DataLayer.WORKING)

        self._ctx.logger.info(
            "Importação concluída | projeto=%s | arquivo=%s | sha256=%s | tabelas=%d",
            project_id,
            inspection.original_name,
            inspection.sha256[:12],
            len(dataset.tables),
        )
        return session_dto, working_tables

    def list_sessions(self, project_id: str) -> list[ImportSessionDTO]:
        with self._uow() as uow:
            return uow.datasets.list_import_sessions(project_id)

    def list_tables(
        self,
        project_id: str,
        *,
        layer: DataLayer = DataLayer.WORKING,
    ) -> list[DataTableSummaryDTO]:
        with self._uow() as uow:
            return uow.datasets.list_tables(project_id, layer=layer)

    def get_table_page(
        self,
        table_id: str,
        *,
        offset: int = 0,
        limit: int = 100,
        search: str = "",
    ) -> TablePageSliceDTO:
        with self._uow() as uow:
            return uow.datasets.get_table_page(
                table_id,
                offset=offset,
                limit=limit,
                search=search,
            )
