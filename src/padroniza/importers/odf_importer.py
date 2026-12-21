"""Importador ODS e ODT via odfpy respeitando repetições de linhas e colunas."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from odf import table as odf_table
from odf import teletype
from odf.opendocument import load as odf_load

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

_REPEATED_COLS_ATTR = "numbercolumnsrepeated"
_REPEATED_ROWS_ATTR = "numberrowsrepeated"
_TABLE_NAME_ATTR = "name"
_MAX_REPEAT_GUARD = 5000  # Evita expandir milhões de colunas vazias finais em ODS


def _extract_odf_table_matrix(tbl: Any, source_name: str) -> list[list[CellValue]]:
    matrix: list[list[CellValue]] = []
    row_elements = tbl.getElementsByType(odf_table.TableRow)

    for r_elem in row_elements:
        repeat_rows = int(r_elem.getAttribute(_REPEATED_ROWS_ATTR) or 1)
        row_cells: list[CellValue] = []
        cell_elements = r_elem.getElementsByType(odf_table.TableCell)

        for c_elem in cell_elements:
            repeat_cols = int(c_elem.getAttribute(_REPEATED_COLS_ATTR) or 1)
            raw_text = teletype.extractText(c_elem)
            has_text = bool(raw_text)
            if repeat_cols > _MAX_REPEAT_GUARD and not has_text:
                continue
            bounded = min(repeat_cols, _MAX_REPEAT_GUARD)
            for _ in range(bounded):
                ref = f"{source_name}:r{len(matrix) + 1}:c{len(row_cells) + 1}"
                if not has_text:
                    row_cells.append(CellValue.empty(ref))
                else:
                    row_cells.append(CellValue.from_raw_text(raw_text, source_ref=ref))

        # Remove trailing EMPTY padding gerado por planilhas ODS.
        while row_cells and row_cells[-1].is_empty:
            row_cells.pop()

        if repeat_rows > _MAX_REPEAT_GUARD and not row_cells:
            continue
        bounded_rows = min(repeat_rows, _MAX_REPEAT_GUARD)
        for _ in range(bounded_rows):
            matrix.append(list(row_cells))

    # Remove linhas completamente vazias apenas do final técnico do XML ODS.
    while matrix and not matrix[-1]:
        matrix.pop()
    return matrix


class OdfImporter(BaseImporter):
    """Lê tabelas de arquivos ODS (planilhas) e ODT (documentos de texto)."""

    supported_formats = (ImportFormat.ODS, ImportFormat.ODT)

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
            doc = odf_load(str(file_path))
        except Exception as exc:
            raise ImportFileError(f"Falha ao abrir arquivo {detected_format.value}: {exc}") from exc

        raw_tables = doc.getElementsByType(odf_table.Table)
        named_tables: list[tuple[str, Any]] = []
        for idx, tbl in enumerate(raw_tables, start=1):
            tname = str(tbl.getAttribute(_TABLE_NAME_ATTR) or f"Tabela {idx}")
            named_tables.append((tname, tbl))

        available = [name for name, _ in named_tables]
        if not named_tables:
            return ImportedDataset(
                detected_format=detected_format,
                tables=[],
                issues=[
                    ImportIssue(
                        severity=AuditSeverity.WARNING,
                        code="NO_TABLES_FOUND",
                        message=f"Nenhuma tabela encontrada em '{file_path.name}'.",
                    )
                ],
                available_sources=[],
            )

        selected = set(options.selected_sources) if options.selected_sources else None
        targets = [(n, t) for n, t in named_tables if n in selected] if selected else named_tables
        if not targets:
            targets = named_tables[:1]

        tables: list[ImportedTable] = []
        issues: list[ImportIssue] = []

        for idx, (tname, tbl) in enumerate(targets, start=1):
            if cancel_token:
                cancel_token.raise_if_cancelled()
            if progress:
                progress(
                    ProgressUpdate(
                        current=idx,
                        total=len(targets),
                        message=f"Extraindo '{tname}'...",
                    )
                )
            matrix = _extract_odf_table_matrix(tbl, tname)
            parsed = build_imported_table(tname, matrix, options)
            tables.append(parsed)
            issues.extend(parsed.issues)

        return ImportedDataset(
            detected_format=detected_format,
            tables=tables,
            issues=issues,
            available_sources=available,
            parameters_used={
                "selected_sources": [n for n, _ in targets],
                "has_header": options.has_header,
                "header_row_index": options.header_row_index,
            },
        )
