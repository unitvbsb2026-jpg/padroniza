"""Importador XLSX preservando fórmulas, valores em cache, formatos e vazios."""

from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from padroniza.core.contracts import (
    AuditSeverity,
    CancellationToken,
    CellType,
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


def _scalar_to_cell(
    value: Any,
    *,
    formula: str | None,
    number_format: str | None,
    data_type: str | None,
    source_ref: str,
) -> CellValue:
    """Converte valor lido pelo OpenPyXL em ``CellValue`` sem coerção destrutiva."""
    if formula is not None:
        raw_cached = None if value is None else str(value)
        return CellValue(
            raw_text=raw_cached,
            typed_value=raw_cached,
            value_type=CellType.FORMULA,
            formula=formula,
            number_format=number_format,
            source_ref=source_ref,
        )

    if value is None:
        return CellValue.empty(source_ref)

    if isinstance(value, bool):
        raw = "TRUE" if value else "FALSE"
        return CellValue(
            raw_text=raw,
            typed_value=raw,
            value_type=CellType.BOOLEAN,
            number_format=number_format,
            source_ref=source_ref,
        )

    if isinstance(value, str):
        # String vinda de célula texto no XLSX: preservar zeros à esquerda e espaços!
        vtype = CellType.TEXT
        if data_type == "e":
            vtype = CellType.ERROR
        else:
            stripped = value.strip()
            digits = stripped.lstrip("+-")
            if digits.isascii() and digits.isdigit() and len(digits) > 1 and digits.startswith("0"):
                vtype = CellType.NUMERIC_TEXT
        return CellValue(
            raw_text=value,
            typed_value=value,
            value_type=vtype,
            number_format=number_format,
            source_ref=source_ref,
        )

    if isinstance(value, int):
        raw = str(value)
        return CellValue(
            raw_text=raw,
            typed_value=raw,
            value_type=CellType.INTEGER,
            number_format=number_format,
            source_ref=source_ref,
        )

    if isinstance(value, float):
        # Preserva representação decimal limpa sem inventar arredondamento.
        raw = str(Decimal(str(value)))
        return CellValue(
            raw_text=raw,
            typed_value=raw,
            value_type=CellType.DECIMAL,
            number_format=number_format,
            source_ref=source_ref,
        )

    if isinstance(value, datetime):
        raw = value.isoformat()
        return CellValue(
            raw_text=raw,
            typed_value=raw,
            value_type=CellType.DATETIME,
            number_format=number_format,
            source_ref=source_ref,
        )

    if isinstance(value, date):
        raw = value.isoformat()
        return CellValue(
            raw_text=raw,
            typed_value=raw,
            value_type=CellType.DATE,
            number_format=number_format,
            source_ref=source_ref,
        )

    if isinstance(value, time):
        raw = value.isoformat()
        return CellValue(
            raw_text=raw,
            typed_value=raw,
            value_type=CellType.TIME,
            number_format=number_format,
            source_ref=source_ref,
        )

    raw = str(value)
    return CellValue.from_raw_text(raw, source_ref=source_ref, number_format=number_format)


class XlsxImporter(BaseImporter):
    """Lê arquivos XLSX preservando múltiplas abas, fórmulas e tipos originais."""

    supported_formats = (ImportFormat.XLSX,)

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
            wb_formulas = load_workbook(file_path, read_only=True, data_only=False)
            wb_values = load_workbook(file_path, read_only=True, data_only=True)
        except Exception as exc:
            raise ImportFileError(
                f"Falha ao abrir planilha XLSX '{file_path.name}': {exc}"
            ) from exc

        try:
            available = list(wb_formulas.sheetnames)
            selected = options.selected_sources if options.selected_sources else available
            target_sheets = [s for s in selected if s in available] or available[:1]

            tables: list[ImportedTable] = []
            all_issues: list[ImportIssue] = []

            for s_idx, sheet_name in enumerate(target_sheets, start=1):
                if cancel_token:
                    cancel_token.raise_if_cancelled()
                if progress:
                    progress(
                        ProgressUpdate(
                            current=s_idx,
                            total=len(target_sheets),
                            message=f"Lendo aba '{sheet_name}'...",
                        )
                    )

                ws_f = wb_formulas[sheet_name]
                ws_v = wb_values[sheet_name]

                matrix: list[list[CellValue]] = []
                formulas_without_cache = 0

                for r_idx, (row_f, row_v) in enumerate(
                    zip(ws_f.iter_rows(), ws_v.iter_rows(), strict=False),
                    start=1,
                ):
                    if cancel_token and r_idx % 2000 == 0:
                        cancel_token.raise_if_cancelled()
                    cells: list[CellValue] = []
                    for c_idx, (cell_f, cell_v) in enumerate(
                        zip(row_f, row_v, strict=False),
                        start=1,
                    ):
                        ref = f"{sheet_name}!{get_column_letter(c_idx)}{r_idx}"
                        raw_f = cell_f.value
                        formula: str | None = (
                            raw_f if isinstance(raw_f, str) and raw_f.startswith("=") else None
                        )
                        val = cell_v.value if formula is not None else raw_f
                        if formula is not None and val is None:
                            formulas_without_cache += 1
                        num_fmt = getattr(cell_f, "number_format", None)
                        data_type = getattr(cell_f, "data_type", None)
                        cells.append(
                            _scalar_to_cell(
                                val,
                                formula=formula,
                                number_format=num_fmt,
                                data_type=data_type,
                                source_ref=ref,
                            )
                        )
                    matrix.append(cells)

                sheet_issues: list[ImportIssue] = []
                if formulas_without_cache:
                    sheet_issues.append(
                        ImportIssue(
                            severity=AuditSeverity.WARNING,
                            code="FORMULAS_WITHOUT_CACHE",
                            message=(
                                f"{formulas_without_cache} fórmula(s) sem valor em cache. "
                                "O PADRONIZA não recalcula fórmulas silenciosamente."
                            ),
                            location=sheet_name,
                        )
                    )

                table = build_imported_table(sheet_name, matrix, options, issues=sheet_issues)
                tables.append(table)
                all_issues.extend(table.issues)

            return ImportedDataset(
                detected_format=detected_format,
                tables=tables,
                issues=all_issues,
                available_sources=available,
                parameters_used={
                    "selected_sources": target_sheets,
                    "has_header": options.has_header,
                    "header_row_index": options.header_row_index,
                },
            )
        finally:
            wb_formulas.close()
            wb_values.close()
