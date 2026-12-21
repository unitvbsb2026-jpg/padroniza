"""Fachada de exportação de documentos (PDF, DOCX, XLSX).

Recebe o documento (Camada C) e as tabelas já carregadas da Camada B. Não acessa
o banco de dados: quem orquestra a leitura é ``ExportService``.

Proteções:
- nunca sobrescreve um arquivo existente (gera ``nome_v2.pdf``, ``nome_v3.pdf``…);
- grava primeiro num arquivo temporário e só então renomeia (sem arquivo pela metade);
- calcula o SHA-256 do arquivo final para a trilha de auditoria.
"""

from __future__ import annotations

import hashlib
import os
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from padroniza.core.contracts import BlockType, DocumentDTO, TableBlockContentDTO
from padroniza.core.exceptions import ExportFileError
from padroniza.exporters.docx_exporter import DocxRenderer
from padroniza.exporters.pdf_exporter import PdfRenderer
from padroniza.exporters.pdfa import convert_to_pdfa
from padroniza.exporters.xlsx_exporter import XlsxRenderer
from padroniza.rendering import (
    FontSet,
    LayoutEngine,
    PageLayout,
    TableData,
    published_rows,
    resolve_fonts,
)
from padroniza.security.path_guard import (
    ensure_within_directory,
    resolve_non_overwriting_path,
    sanitize_filename,
)


class ExportFormat(StrEnum):
    """Formatos de exportação suportados."""

    PDF = "pdf"
    DOCX = "docx"
    XLSX = "xlsx"


@dataclass(frozen=True, slots=True)
class ExportResult:
    """Resultado de uma exportação concluída."""

    path: Path
    export_format: ExportFormat
    sha256: str
    size_bytes: int
    page_count: int | None
    row_counts: dict[str, int]
    # Preenchidos pelo ExportService após a auditoria pós-exportação.
    integrity_status: str | None = None
    integrity_report_id: str | None = None
    export_job_id: str | None = None
    audit_issues: tuple[str, ...] = ()
    report_path: Path | None = None  # relatório de conferência em PDF
    document_id: str | None = None

    @property
    def approved(self) -> bool:
        return self.integrity_status in ("APROVADO", "APROVADO_COM_RESSALVAS")


class DocumentExporter:
    """Exportador de documentos da Camada C para arquivos reais."""

    def __init__(self, output_dir: Path, *, fonts: FontSet | None = None) -> None:
        self._output_dir = output_dir
        self._output_dir.mkdir(parents=True, exist_ok=True)
        self._fonts_override = fonts

    def _fonts(self, document: DocumentDTO) -> FontSet:
        return self._fonts_override or resolve_fonts(document.page_config.font_family)

    # ------------------------------------------------------------- rendering

    def layout(self, document: DocumentDTO, tables: Mapping[str, TableData]) -> list[PageLayout]:
        """Calcula as páginas do documento (usado pelo PDF e pelo preview)."""
        return LayoutEngine(
            document.page_config, tables=tables, fonts=self._fonts(document)
        ).paginate(document)

    def render_bytes(
        self,
        document: DocumentDTO,
        tables: Mapping[str, TableData],
        export_format: ExportFormat,
        *,
        pdfa: bool = False,
        author: str = "PADRONIZA",
    ) -> tuple[bytes, int | None]:
        """Gera o conteúdo do arquivo em memória; retorna (bytes, nº de páginas)."""
        if export_format == ExportFormat.PDF:
            pages = self.layout(document, tables)
            fonts = self._fonts(document)
            content = PdfRenderer(fonts).render(pages, title=document.title)
            if pdfa:
                if not fonts.is_embedded_ttf:
                    raise ExportFileError(
                        "PDF/A exige fontes incorporadas, mas nenhuma fonte TrueType foi "
                        "encontrada neste computador."
                    )
                content = convert_to_pdfa(
                    content,
                    title=document.title,
                    author=author,
                    subject="Publicação gerada e auditada pelo PADRONIZA",
                )
            return content, len(pages)
        if export_format == ExportFormat.DOCX:
            engine = LayoutEngine(document.page_config, tables=tables, fonts=self._fonts(document))
            return DocxRenderer(engine).render(document, tables), None
        if export_format == ExportFormat.XLSX:
            return XlsxRenderer().render(document, tables), None
        raise ExportFileError(f"Formato de exportação não suportado: {export_format}")

    # ----------------------------------------------------------------- files

    def export(
        self,
        document: DocumentDTO,
        tables: Mapping[str, TableData],
        export_format: ExportFormat,
        *,
        filename: str | None = None,
        pdfa: bool = False,
        author: str = "PADRONIZA",
    ) -> ExportResult:
        content, page_count = self.render_bytes(
            document, tables, export_format, pdfa=pdfa, author=author
        )
        stem = Path(sanitize_filename(filename or document.title)).stem or "documento"
        target = ensure_within_directory(
            self._output_dir, self._output_dir / f"{stem}.{export_format.value}"
        )
        final_path = self._write_atomic(target, content)
        # Linhas efetivamente publicadas (com filtro por cargo, cada anexo conta as suas).
        used_tables: dict[str, int] = {}
        for block in document.blocks:
            if block.block_type != BlockType.TABLE or not block.is_visible:
                continue
            content_dto = TableBlockContentDTO.model_validate(block.content)
            data = tables.get(content_dto.table_id)
            if data is not None:
                used_tables[data.table_id] = used_tables.get(data.table_id, 0) + len(
                    published_rows(content_dto, data)
                )
        return ExportResult(
            path=final_path,
            export_format=export_format,
            sha256=hashlib.sha256(content).hexdigest(),
            size_bytes=len(content),
            page_count=page_count,
            row_counts=used_tables,
        )

    def export_pdf(
        self, document: DocumentDTO, tables: Mapping[str, TableData], filename: str | None = None
    ) -> ExportResult:
        return self.export(document, tables, ExportFormat.PDF, filename=filename)

    def export_docx(
        self, document: DocumentDTO, tables: Mapping[str, TableData], filename: str | None = None
    ) -> ExportResult:
        return self.export(document, tables, ExportFormat.DOCX, filename=filename)

    def export_xlsx(
        self, document: DocumentDTO, tables: Mapping[str, TableData], filename: str | None = None
    ) -> ExportResult:
        return self.export(document, tables, ExportFormat.XLSX, filename=filename)

    @staticmethod
    def _write_atomic(target: Path, content: bytes) -> Path:
        fd, tmp_name = tempfile.mkstemp(prefix=".padroniza-", suffix=".tmp", dir=target.parent)
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            # Escolhe o nome final só agora e usa link físico/rename exclusivo,
            # para nunca sobrescrever um arquivo criado nesse intervalo.
            for _ in range(100):
                final_path = resolve_non_overwriting_path(target)
                try:
                    os.link(tmp_path, final_path)
                except FileExistsError:
                    continue
                except OSError:
                    if final_path.exists():
                        continue
                    os.replace(tmp_path, final_path)
                    return final_path
                tmp_path.unlink(missing_ok=True)
                return final_path
            raise ExportFileError("Não foi possível escolher um nome livre para a exportação.")
        finally:
            tmp_path.unlink(missing_ok=True)


__all__ = ["DocumentExporter", "ExportFormat", "ExportResult"]
