"""Importador DOCX extraindo múltiplas tabelas e sinalizando células mescladas."""

from __future__ import annotations

from pathlib import Path

from docx import Document

from padroniza.core.contracts import (
    AuditSeverity,
    CancellationToken,
    CellValue,
    ImportedDataset,
    ImportedTable,
    ImportFormat,
    ImportIssue,
    ImportOptions,
    ProgressCallback,
    ProgressUpdate,
)
from padroniza.core.exceptions import ImportFileError
from padroniza.importers.base import BaseImporter
from padroniza.importers.helpers import build_imported_table


class DocxImporter(BaseImporter):
    """Lê tabelas nativas de arquivos Word (.docx) preservando textos exatos."""

    supported_formats = (ImportFormat.DOCX,)

    def read(
        self,
        file_path: Path,
        options: ImportOptions,
        *,
        detected_format: ImportFormat,
        cancel_token: CancellationToken | None = None,
        progress: ProgressCallback | None = None,
    ) -> ImportedDataset:
        try:
            doc = Document(str(file_path))
        except Exception as exc:
            raise ImportFileError(
                f"Falha ao abrir documento DOCX '{file_path.name}': {exc}"
            ) from exc

        available = [f"Tabela {i}" for i in range(1, len(doc.tables) + 1)]
        if not doc.tables:
            return ImportedDataset(
                detected_format=detected_format,
                tables=[],
                issues=[
                    ImportIssue(
                        severity=AuditSeverity.WARNING,
                        code="NO_TABLES_FOUND",
                        message="Nenhuma tabela encontrada no documento DOCX.",
                    )
                ],
                available_sources=[],
            )

        selected = set(options.selected_sources) if options.selected_sources else None
        tables: list[ImportedTable] = []
        issues: list[ImportIssue] = []

        for t_idx, tbl in enumerate(doc.tables, start=1):
            source_name = f"Tabela {t_idx}"
            if selected is not None and source_name not in selected:
                continue
            if cancel_token:
                cancel_token.raise_if_cancelled()
            if progress:
                progress(
                    ProgressUpdate(
                        current=t_idx,
                        total=len(doc.tables),
                        message=f"Lendo {source_name}...",
                    )
                )

            matrix: list[list[CellValue]] = []
            merged_detected = False
            for r_idx, row in enumerate(tbl.rows, start=1):
                row_cells: list[CellValue] = []
                seen_tc: set[int] = set()
                for c_idx, cell in enumerate(row.cells, start=1):
                    tc_id = id(cell._tc)
                    if tc_id in seen_tc:
                        merged_detected = True
                    seen_tc.add(tc_id)
                    text = cell.text
                    ref = f"{source_name}:r{r_idx}:c{c_idx}"
                    if text == "":
                        row_cells.append(CellValue.empty(ref))
                    else:
                        row_cells.append(CellValue.from_raw_text(text, source_ref=ref))
                matrix.append(row_cells)

            table_issues: list[ImportIssue] = []
            if merged_detected:
                table_issues.append(
                    ImportIssue(
                        severity=AuditSeverity.WARNING,
                        code="MERGED_CELLS_DETECTED",
                        message=(
                            f"Células mescladas detectadas em '{source_name}'. "
                            "Revise a pré-visualização antes de confirmar."
                        ),
                        location=source_name,
                    )
                )

            parsed = build_imported_table(source_name, matrix, options, issues=table_issues)
            tables.append(parsed)
            issues.extend(parsed.issues)

        return ImportedDataset(
            detected_format=detected_format,
            tables=tables,
            issues=issues,
            available_sources=available,
            parameters_used={
                "selected_sources": [t.source_name for t in tables],
                "has_header": options.has_header,
                "header_row_index": options.header_row_index,
            },
        )
