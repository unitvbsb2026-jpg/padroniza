"""Importador XLS (Excel legado) via xlrd preservando textos e abas."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import xlrd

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


class XlsImporter(BaseImporter):
    """Lê arquivos XLS legados mantendo preservação de zeros à esquerda e vazios."""

    supported_formats = (ImportFormat.XLS,)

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
            wb = xlrd.open_workbook(str(file_path))
        except Exception as exc:
            raise ImportFileError(f"Falha ao abrir planilha XLS '{file_path.name}': {exc}") from exc

        available = wb.sheet_names()
        selected = options.selected_sources if options.selected_sources else available
        target_sheets = [s for s in selected if s in available] or available[:1]

        tables: list[ImportedTable] = []
        issues: list[ImportIssue] = [
            ImportIssue(
                severity=AuditSeverity.INFO,
                code="LEGACY_XLS_FORMAT",
                message="Formato XLS legado: fórmulas originais não são expostas pelo leitor xlrd.",
            )
        ]

        for s_idx, sheet_name in enumerate(target_sheets, start=1):
            if cancel_token:
                cancel_token.raise_if_cancelled()
            if progress:
                progress(
                    ProgressUpdate(
                        current=s_idx,
                        total=len(target_sheets),
                        message=f"Lendo aba XLS '{sheet_name}'...",
                    )
                )

            sheet = wb.sheet_by_name(sheet_name)
            matrix: list[list[CellValue]] = []
            for r_idx in range(sheet.nrows):
                row_cells: list[CellValue] = []
                for c_idx in range(sheet.ncols):
                    cell = sheet.cell(r_idx, c_idx)
                    ref = f"{sheet_name}!R{r_idx + 1}C{c_idx + 1}"
                    if cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                        row_cells.append(CellValue.empty(ref))
                    elif cell.ctype == xlrd.XL_CELL_TEXT:
                        row_cells.append(CellValue.from_raw_text(str(cell.value), source_ref=ref))
                    elif cell.ctype == xlrd.XL_CELL_NUMBER:
                        num = Decimal(str(cell.value))
                        raw = str(int(num)) if num == int(num) else str(num)
                        vtype = CellType.INTEGER if num == int(num) else CellType.DECIMAL
                        row_cells.append(
                            CellValue(
                                raw_text=raw,
                                typed_value=raw,
                                value_type=vtype,
                                source_ref=ref,
                            )
                        )
                    elif cell.ctype == xlrd.XL_CELL_BOOLEAN:
                        raw = "TRUE" if cell.value else "FALSE"
                        row_cells.append(
                            CellValue(
                                raw_text=raw,
                                typed_value=raw,
                                value_type=CellType.BOOLEAN,
                                source_ref=ref,
                            )
                        )
                    elif cell.ctype == xlrd.XL_CELL_DATE:
                        dt = xlrd.xldate_as_datetime(cell.value, wb.datemode)
                        raw = dt.isoformat()
                        row_cells.append(
                            CellValue(
                                raw_text=raw,
                                typed_value=raw,
                                value_type=CellType.DATETIME,
                                source_ref=ref,
                            )
                        )
                    elif cell.ctype == xlrd.XL_CELL_ERROR:
                        raw = xlrd.error_text_from_code.get(cell.value, "#ERROR")
                        row_cells.append(
                            CellValue(
                                raw_text=raw,
                                typed_value=raw,
                                value_type=CellType.ERROR,
                                source_ref=ref,
                            )
                        )
                    else:
                        row_cells.append(CellValue.from_raw_text(str(cell.value), source_ref=ref))
                matrix.append(row_cells)

            table = build_imported_table(sheet_name, matrix, options)
            tables.append(table)
            issues.extend(table.issues)

        return ImportedDataset(
            detected_format=detected_format,
            tables=tables,
            issues=issues,
            available_sources=available,
            parameters_used={
                "selected_sources": target_sheets,
                "has_header": options.has_header,
                "header_row_index": options.header_row_index,
            },
        )
