"""Exportação XLSX: uma planilha por bloco de tabela, com os valores exatos da Camada B.

Todo valor é gravado como texto, exatamente como ``raw_text``. Isso preserva
zeros à esquerda (``00012345``), vírgula decimal (``8,50``), precisão das notas
e impede que o Excel interprete um texto iniciado por ``=`` como fórmula.
Células vazias permanecem vazias (nunca zero).
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from io import BytesIO

from openpyxl import Workbook
from openpyxl.cell.cell import Cell
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import IllegalCharacterError
from openpyxl.worksheet.worksheet import Worksheet

from padroniza.core.contracts import (
    BlockType,
    CellType,
    DocumentDTO,
    FooterBlockContentDTO,
    HeaderBlockContentDTO,
    PageOrientation,
    PageSize,
    TableBlockContentDTO,
)
from padroniza.core.exceptions import ExportFileError
from padroniza.rendering import (
    TableData,
    column_count,
    column_title,
    expected_body_text,
    header_lines,
    published_columns,
    published_rows,
)

_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_PAPER = {PageSize.A4: 9, PageSize.CARTA: 1, PageSize.OFICIO: 5}
_DEFAULT_HEADER_BG = "D9D9D9"
_CENTERED_TYPES = frozenset(
    {CellType.INTEGER, CellType.DECIMAL, CellType.NUMERIC_TEXT, CellType.DATE}
)


def _border(color: str) -> Border:
    side = Side(style="thin", color=color.lstrip("#").upper())
    return Border(left=side, right=side, top=side, bottom=side)


def _sheet_title(name: str, used: set[str]) -> str:
    base = _INVALID_SHEET_CHARS.sub("_", name).strip("'") or "Tabela"
    base = base[:31]
    title = base
    n = 2
    while title.lower() in used:
        suffix = f" ({n})"
        title = base[: 31 - len(suffix)] + suffix
        n += 1
    used.add(title.lower())
    return title


def _write_text(cell: Cell, text: str | None) -> None:
    """Grava o texto literal; ``None`` mantém a célula vazia."""
    if text is None:
        return
    try:
        cell.value = text
    except IllegalCharacterError as exc:
        raise ExportFileError(
            f"A célula {cell.coordinate} contém caracteres de controle que o formato XLSX "
            "não aceita. A exportação foi interrompida para não alterar o valor."
        ) from exc
    # Impede reinterpretação: "=SOMA(...)" ou "8,50" continuam texto.
    cell.data_type = "s"


TEXT_SHEET = "Texto"


class XlsxRenderer:
    """Gera um .xlsx com as tabelas completas do documento."""

    def render(self, document: DocumentDTO, tables: Mapping[str, TableData]) -> bytes:
        wb = Workbook()
        default_sheet = wb.active
        blocks = [b for b in sorted(document.blocks, key=lambda b: b.order) if b.is_visible]
        header_block = next((b for b in blocks if b.block_type == BlockType.HEADER), None)
        footer_block = next((b for b in blocks if b.block_type == BlockType.FOOTER), None)
        header = (
            HeaderBlockContentDTO.model_validate(header_block.content) if header_block else None
        )
        footer = (
            FooterBlockContentDTO.model_validate(footer_block.content) if footer_block else None
        )

        used_titles: set[str] = set()
        table_blocks = [b for b in blocks if b.block_type == BlockType.TABLE]
        for block in table_blocks:
            content = TableBlockContentDTO.model_validate(block.content)
            data = tables.get(content.table_id)
            if data is None:
                raise ExportFileError(
                    f"Tabela '{content.table_id}' referenciada no documento não foi carregada."
                )
            row_filter = content.row_filter
            title = ", ".join(row_filter.values) if row_filter is not None else data.name
            ws = wb.create_sheet(_sheet_title(title, used_titles))
            self._write_table(ws, content, data, document.page_config.font_family)
            self._page_setup(ws, document, header, footer)

        if table_blocks and default_sheet is not None:
            wb.remove(default_sheet)
        elif default_sheet is not None:
            # Documento só de texto: um parágrafo por linha, na ordem do documento.
            default_sheet.title = TEXT_SHEET
            default_sheet.column_dimensions["A"].width = 110
            texts = expected_body_text(document.blocks, document.page_config.item_number_format)
            for row, (_label, text) in enumerate(texts, start=1):
                cell = default_sheet.cell(row=row, column=1)
                _write_text(cell, text)
                cell.alignment = Alignment(wrap_text=True, vertical="top")
            if not texts:
                _write_text(default_sheet.cell(row=1, column=1), document.title)
            self._page_setup(default_sheet, document, header, footer)

        wb.properties.title = document.title
        wb.properties.creator = "PADRONIZA"
        buffer = BytesIO()
        wb.save(buffer)
        return buffer.getvalue()

    @staticmethod
    def _write_table(
        ws: Worksheet, content: TableBlockContentDTO, data: TableData, font_name: str
    ) -> None:
        total_columns = column_count(data)
        columns = published_columns(content, data)
        invalid = [c for c in columns if c < 0 or c >= total_columns]
        if invalid:
            raise ExportFileError(
                f"Colunas inexistentes na tabela '{data.name}': {', '.join(map(str, invalid))}."
            )
        header_fill = PatternFill(
            "solid", fgColor=(content.header_background or _DEFAULT_HEADER_BG).lstrip("#")
        )
        zebra_fill = PatternFill("solid", fgColor=content.zebra_color.lstrip("#"))
        header_font = Font(
            name=font_name,
            bold=True,
            color=content.header_text_color.lstrip("#").upper(),
            size=content.header_font_size_pt or content.font_size_pt,
        )
        body_font = Font(name=font_name, size=content.font_size_pt)
        emphasis_font = Font(name=font_name, size=content.font_size_pt, bold=True)
        emphasis = set(content.emphasis_values)
        border = _border(content.border_color)
        keywords = [k.upper() for k in content.left_align_header_keywords if k]
        fixed_align: list[str | None] = []
        for col in columns:
            align: str | None = content.column_align.get(col)
            original = data.headers[col] if col < len(data.headers) else ""
            header_text = f"{original} {column_title(content, data, col)}".upper()
            if align is None and any(k in header_text for k in keywords):
                align = "left"
            if align is None and content.default_align != "auto":
                align = content.default_align
            fixed_align.append(align)
        widths = [0] * len(columns)

        for out_col, col in enumerate(columns, start=1):
            text = column_title(content, data, col)
            cell = ws.cell(row=1, column=out_col)
            _write_text(cell, text)
            cell.font = header_font
            cell.fill = header_fill
            cell.border = border
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            widths[out_col - 1] = len(text)

        for pos, row_index in enumerate(published_rows(content, data)):
            row = data.rows[row_index]
            excel_row = pos + 2
            zebra = content.zebra_striping and pos % 2 == 1
            for out_col, col in enumerate(columns, start=1):
                value = row[col] if col < len(row) else None
                cell = ws.cell(row=excel_row, column=out_col)
                _write_text(cell, value.raw_text if value else None)
                cell.number_format = "@"
                cell.border = border
                text = value.display_text if value else ""
                cell.font = emphasis_font if text and text in emphasis else body_font
                align = fixed_align[out_col - 1]
                if align is None:
                    centered = value is not None and value.value_type in _CENTERED_TYPES
                    align = "center" if centered else "left"
                cell.alignment = Alignment(horizontal=align, vertical="center", wrap_text=True)
                if zebra:
                    cell.fill = zebra_fill
                if value and value.raw_text and pos < 1000:
                    widths[out_col - 1] = max(widths[out_col - 1], len(value.raw_text))

        for out_col, width in enumerate(widths, start=1):
            ws.column_dimensions[get_column_letter(out_col)].width = min(max(width + 2, 6), 60)
        ws.freeze_panes = "A2"

    @staticmethod
    def _page_setup(
        ws: Worksheet,
        document: DocumentDTO,
        header: HeaderBlockContentDTO | None,
        footer: FooterBlockContentDTO | None,
    ) -> None:
        config = document.page_config
        ws.page_setup.orientation = (
            "landscape" if config.orientation == PageOrientation.LANDSCAPE else "portrait"
        )
        paper = _PAPER.get(config.size)
        if paper is not None:
            ws.page_setup.paperSize = paper
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        mm_to_in = 1 / 25.4
        ws.page_margins.top = config.margin_top_mm * mm_to_in
        ws.page_margins.bottom = config.margin_bottom_mm * mm_to_in
        ws.page_margins.left = config.margin_left_mm * mm_to_in
        ws.page_margins.right = config.margin_right_mm * mm_to_in
        if config.repeat_header_rows > 0:
            ws.print_title_rows = "1:1"
        if header:
            lines = [line.text for line in header_lines(header)]
            # "&" é caractere de controle nos cabeçalhos do Excel: "&&" imprime "&".
            ws.oddHeader.center.text = "\n".join(line.replace("&", "&&") for line in lines if line)
        if footer:
            left = footer.institution_name or footer.legend
            ws.oddFooter.left.text = left.replace("&", "&&")[:250]
            ws.oddFooter.center.text = footer.center_text.replace("&", "&&")
            if footer.show_page_numbers:
                ws.oddFooter.right.text = (
                    footer.page_number_text.replace("&", "&&")
                    .replace("{pagina_atual}", "&P")
                    .replace("{pagina}", "&P")
                    .replace("{total_paginas}", "&N")
                )


__all__ = ["TEXT_SHEET", "XlsxRenderer"]
