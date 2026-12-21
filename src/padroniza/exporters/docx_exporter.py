"""Exportação DOCX: documento Word editável com as tabelas completas da Camada B.

O Word faz a própria paginação; por isso o exportador transmite as regras de
paginação como propriedades nativas: cabeçalho da tabela repetido em cada página
(``w:tblHeader``), linhas que não se dividem entre páginas (``w:cantSplit``),
parágrafos presos ao seguinte (``w:keepNext``) e numeração de página por campos
``PAGE``/``NUMPAGES``.
"""

from __future__ import annotations

from collections.abc import Mapping
from io import BytesIO
from typing import Any

import docx
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor
from docx.table import Table, _Cell
from docx.text.paragraph import Paragraph

from padroniza.core.contracts import (
    BlockDTO,
    BlockType,
    CellType,
    DocumentDTO,
    FooterBlockContentDTO,
    HeaderBlockContentDTO,
    HeaderLayout,
    PageOrientation,
    SignatureBlockContentDTO,
    TableBlockContentDTO,
    TextBlockContentDTO,
)
from padroniza.core.exceptions import ExportFileError
from padroniza.rendering import (
    PT_PER_MM,
    LayoutEngine,
    Style,
    TableData,
    column_title,
    compute_numbering,
    effective_text,
    fit_image,
    header_lines,
    page_dimensions,
    parse_markup,
    published_columns,
    published_rows,
    signature_rows,
    uses_hanging,
)

_ALIGN = {
    "left": WD_ALIGN_PARAGRAPH.LEFT,
    "center": WD_ALIGN_PARAGRAPH.CENTER,
    "right": WD_ALIGN_PARAGRAPH.RIGHT,
    "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
}
_CENTERED_TYPES = frozenset(
    {CellType.INTEGER, CellType.DECIMAL, CellType.NUMERIC_TEXT, CellType.DATE}
)
_DEFAULT_HEADER_BG = "D9D9D9"


def _rgb(hex_color: str) -> RGBColor:
    return RGBColor.from_string(hex_color.lstrip("#").upper())


def _shade(cell_element: Any, hex_color: str) -> None:
    tc_pr = cell_element.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color.lstrip("#").upper())
    tc_pr.append(shd)


def _row_flag(row: Any, tag: str) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    el = OxmlElement(tag)
    el.set(qn("w:val"), "true")
    tr_pr.append(el)


def _add_field(paragraph: Paragraph, instruction: str, size: float, color: str) -> None:
    run = paragraph.add_run()
    run.font.size = Pt(size)
    run.font.color.rgb = _rgb(color)
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = instruction
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    placeholder = OxmlElement("w:t")
    placeholder.text = "1"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    for el in (begin, instr, separate, placeholder, end):
        run._r.append(el)


def _border(paragraph: Paragraph, side: str, color: str, eighths: int, space: int = 1) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    borders = p_pr.find(qn("w:pBdr"))
    if borders is None:
        borders = OxmlElement("w:pBdr")
        p_pr.append(borders)
    edge = OxmlElement(f"w:{side}")
    edge.set(qn("w:val"), "single")
    edge.set(qn("w:sz"), str(eighths))
    edge.set(qn("w:space"), str(space))
    edge.set(qn("w:color"), color.lstrip("#").upper())
    borders.append(edge)


def _no_borders(table: Table) -> None:
    tbl_pr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), "none")
        el.set(qn("w:sz"), "0")
        el.set(qn("w:color"), "FFFFFF")
        borders.append(el)
    tbl_pr.append(borders)


def _grid_borders(table: Table, color: str) -> None:
    tbl_pr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:color"), color.lstrip("#").upper())
        borders.append(el)
    tbl_pr.append(borders)


def _cell_margins(table: Table, pad_pt: float, pad_v_pt: float) -> None:
    """Margens internas iguais às usadas pelo motor de layout (larguras coerentes)."""
    margins = OxmlElement("w:tblCellMar")
    for side in ("top", "left", "bottom", "right"):
        el = OxmlElement(f"w:{side}")
        value = pad_v_pt if side in ("top", "bottom") else pad_pt
        el.set(qn("w:w"), str(round(value * 20)))
        el.set(qn("w:type"), "dxa")
        margins.append(el)
    table._tbl.tblPr.append(margins)


def _set_default_font(out: Any, font_name: str) -> None:
    style = out.styles["Normal"]
    style.font.name = font_name
    style.paragraph_format.space_after = Pt(0)
    # O modelo padrão do python-docx usa entrelinha 1,15; o motor usa linha simples.
    style.paragraph_format.line_spacing = 1.0
    r_pr = style.element.get_or_add_rPr()
    r_fonts = r_pr.find(qn("w:rFonts"))
    if r_fonts is None:
        r_fonts = OxmlElement("w:rFonts")
        r_pr.append(r_fonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        r_fonts.set(qn(attr), font_name)


def _cell_text(cell_obj: _Cell, text: str, size: float, *, bold: bool, align: str,
               color: str | None = None) -> None:  # fmt: skip
    paragraph = cell_obj.paragraphs[0]
    paragraph.alignment = _ALIGN[align]
    if text:
        run = paragraph.add_run(text)  # "\n" vira quebra de linha (w:br)
        run.font.size = Pt(size)
        if bold:
            run.bold = True
        if color is not None:
            run.font.color.rgb = _rgb(color)


class DocxRenderer:
    """Gera um .docx a partir do documento e das tabelas resolvidas."""

    def __init__(self, engine: LayoutEngine) -> None:
        # O motor fornece larguras de coluna e alinhamentos, mantendo o DOCX
        # visualmente coerente com o PDF.
        self._engine = engine

    def render(self, document: DocumentDTO, tables: Mapping[str, TableData]) -> bytes:
        out = docx.Document()
        config = document.page_config
        width, height = page_dimensions(config)
        section = out.sections[0]
        section.orientation = (
            WD_ORIENT.LANDSCAPE
            if config.orientation == PageOrientation.LANDSCAPE
            else WD_ORIENT.PORTRAIT
        )
        section.page_width = Pt(width)
        section.page_height = Pt(height)
        section.top_margin = Mm(config.margin_top_mm)
        section.bottom_margin = Mm(config.margin_bottom_mm)
        section.left_margin = Mm(config.margin_left_mm)
        section.right_margin = Mm(config.margin_right_mm)
        if config.header_distance_mm is not None:
            section.header_distance = Mm(config.header_distance_mm)
        if config.footer_distance_mm is not None:
            section.footer_distance = Mm(config.footer_distance_mm)
        body_width_pt = width - (config.margin_left_mm + config.margin_right_mm) * PT_PER_MM

        _set_default_font(out, config.font_family)
        out.core_properties.title = document.title
        out.core_properties.author = "PADRONIZA"

        blocks = [b for b in sorted(document.blocks, key=lambda b: b.order) if b.is_visible]
        header_block = next((b for b in blocks if b.block_type == BlockType.HEADER), None)
        footer_block = next((b for b in blocks if b.block_type == BlockType.FOOTER), None)
        if header_block:
            self._write_header(
                section, HeaderBlockContentDTO.model_validate(header_block.content), body_width_pt
            )
        if footer_block:
            self._write_footer(
                section, FooterBlockContentDTO.model_validate(footer_block.content), body_width_pt
            )

        # Remove o parágrafo vazio inicial do modelo padrão do python-docx.
        body = out.element.body
        for p in list(body.iterchildren(qn("w:p"))):
            body.remove(p)

        numbering = compute_numbering(document.blocks, config.item_number_format)
        for block in blocks:
            if block.block_type == BlockType.TEXT:
                content_t = TextBlockContentDTO.model_validate(block.content)
                label = numbering.labels.get(block.id)
                if uses_hanging(content_t, label):
                    text = effective_text(content_t, None, numbering.refs)
                    self._write_text(out, content_t, text, hanging_label=label)
                else:
                    text = effective_text(content_t, label, numbering.refs)
                    self._write_text(out, content_t, text)
            elif block.block_type == BlockType.SIGNATURE:
                self._write_signature(
                    out, SignatureBlockContentDTO.model_validate(block.content), body_width_pt
                )
            elif block.block_type == BlockType.TABLE:
                content = TableBlockContentDTO.model_validate(block.content)
                data = tables.get(content.table_id)
                if data is None:
                    raise ExportFileError(
                        f"Tabela '{content.table_id}' referenciada no documento não foi carregada."
                    )
                self._write_table(out, block, content, data)
                spacer = out.add_paragraph()
                spacer.paragraph_format.space_after = Pt(6)
                if content.caption.strip():
                    run = spacer.add_run(content.caption)
                    run.font.size = Pt(content.caption_font_size_pt)
                    run.font.color.rgb = _rgb("#404040")
            elif block.block_type == BlockType.PAGE_BREAK:
                out.add_page_break()  # type: ignore[no-untyped-call]

        buffer = BytesIO()
        out.save(buffer)
        return buffer.getvalue()

    # ---------------------------------------------------------------- parts

    def _write_header(
        self, section: Any, content: HeaderBlockContentDTO, body_width_pt: float
    ) -> None:
        header = section.header
        lines = header_lines(content)
        align = content.text_align
        max_w = content.logo_max_width_mm * PT_PER_MM
        max_h = content.logo_max_height_mm * PT_PER_MM
        layout = content.layout

        def write_lines(container: Any, first: Paragraph) -> Paragraph:
            last = first
            for i, line in enumerate(lines):
                p = first if i == 0 else container.add_paragraph()
                p.alignment = _ALIGN[align]
                p.paragraph_format.space_after = Pt(0)
                run = p.add_run(line.text)
                run.font.size = Pt(line.font_size_pt)
                run.bold = line.bold
                run.italic = line.italic
                if line.color.lstrip("#").upper() != "000000":
                    run.font.color.rgb = _rgb(line.color)
                last = p
            return last

        def picture(paragraph: Paragraph, path: str) -> None:
            logo_w, logo_h = fit_image(path, max_w, max_h)
            paragraph.add_run().add_picture(path, width=Pt(logo_w), height=Pt(logo_h))

        def logo_table(zones: list[tuple[float, str | None, str]]) -> Table:
            table: Table = header.add_table(rows=1, cols=len(zones), width=Pt(body_width_pt))
            _no_borders(table)
            _cell_margins(table, 0.0, 0.0)
            table.autofit = False
            for idx, (w, _path, _al) in enumerate(zones):
                table.columns[idx].width = Pt(w)
                table.rows[0].cells[idx].width = Pt(w)
            for cell, (_w, path, al) in zip(table.rows[0].cells, zones, strict=True):
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.BOTTOM
                cell.paragraphs[0].alignment = _ALIGN[al]
                if path:
                    picture(cell.paragraphs[0], path)
            first_p = header.paragraphs[0]
            first_p._p.addprevious(table._tbl)
            return table

        rule_p: Paragraph
        if layout == HeaderLayout.CENTER_STACK:
            logo = content.center_logo_path or content.left_logo
            first = header.paragraphs[0]
            if logo:
                first.alignment = WD_ALIGN_PARAGRAPH.CENTER
                first.paragraph_format.space_after = Pt(content.logo_gap_mm * PT_PER_MM)
                picture(first, logo)
                text_start = header.add_paragraph() if lines else first
            else:
                text_start = first
            rule_p = write_lines(header, text_start) if lines else text_start
        elif layout == HeaderLayout.LEFT and content.left_logo:
            zone = max_w + 8
            table = logo_table(
                [(zone, content.left_logo, "left"), (body_width_pt - zone, None, align)]
            )
            text_cell = table.rows[0].cells[1]
            text_cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            write_lines(text_cell, text_cell.paragraphs[0])
            rule_p = header.paragraphs[-1]
        elif layout == HeaderLayout.SIDES and (content.left_logo or content.right_logo_path):
            zone = max_w + 14
            table = logo_table(
                [
                    (zone, content.left_logo, "left"),
                    (body_width_pt - 2 * zone, None, align),
                    (zone, content.right_logo_path, "right"),
                ]
            )
            middle = table.rows[0].cells[1]
            write_lines(middle, middle.paragraphs[0])
            rule_p = header.paragraphs[-1]
        else:
            rule_p = write_lines(header, header.paragraphs[0])

        if content.show_rule_line:
            rule_p.paragraph_format.space_after = Pt(0)
            _border(rule_p, "bottom", content.rule_color, max(int(content.rule_width_pt * 8), 2))

    @staticmethod
    def _write_footer(section: Any, content: FooterBlockContentDTO, body_width_pt: float) -> None:
        footer = section.footer
        first = footer.paragraphs[0]
        if content.legend:
            first.paragraph_format.space_after = Pt(4)
            run = first.add_run(content.legend)
            run.font.size = Pt(content.legend_font_size_pt)
            run.font.color.rgb = _rgb(content.legend_color)
            main = footer.add_paragraph()
        else:
            main = first
        _border(main, "top", content.rule_color, 4, space=4)
        stops = main.paragraph_format.tab_stops
        stops.add_tab_stop(Pt(body_width_pt / 2), WD_TAB_ALIGNMENT.CENTER)
        stops.add_tab_stop(Pt(body_width_pt), WD_TAB_ALIGNMENT.RIGHT)
        size = content.font_size_pt
        color = content.text_color

        def text_run(text: str) -> None:
            if text:
                run = main.add_run(text)
                run.font.size = Pt(size)
                run.font.color.rgb = _rgb(color)

        text_run(content.institution_name)
        text_run("\t")
        text_run(content.center_text)
        if content.show_page_numbers:
            text_run("\t")
            tokens = {"{pagina}": "PAGE", "{pagina_atual}": "PAGE", "{total_paginas}": "NUMPAGES"}
            rest = content.page_number_text
            while rest:
                positions = [(rest.find(t), t) for t in tokens if rest.find(t) >= 0]
                if not positions:
                    text_run(rest)
                    break
                pos, token = min(positions, key=lambda x: (x[0], -len(x[1])))
                text_run(rest[:pos])
                _add_field(main, tokens[token], size, color)
                rest = rest[pos + len(token) :]
        if content.confidentiality_notice:
            notice = footer.add_paragraph()
            run = notice.add_run(content.confidentiality_notice)
            run.font.size = Pt(7)
            run.italic = True

    @staticmethod
    def _write_text(
        out: Any, content: TextBlockContentDTO, text: str, *, hanging_label: str | None = None
    ) -> None:
        p = out.add_paragraph()
        p.alignment = _ALIGN[content.align]
        fmt = p.paragraph_format
        fmt.space_before = Pt(content.space_before_pt)
        fmt.space_after = Pt(content.space_after_pt)
        fmt.line_spacing = content.line_spacing / 1.2 if content.line_spacing else None
        fmt.keep_with_next = content.keep_with_next
        if content.indent_mm:
            fmt.left_indent = Mm(content.indent_mm)
        if content.first_line_indent_mm:
            fmt.first_line_indent = Mm(content.first_line_indent_mm)
        if content.page_break_before:
            fmt.page_break_before = True
        base = Style(bold=content.bold, italic=content.italic, underline=content.underline)
        if hanging_label:
            left = content.indent_mm + content.hanging_indent_mm
            fmt.left_indent = Mm(left)
            fmt.first_line_indent = Mm(-content.hanging_indent_mm)
            fmt.tab_stops.add_tab_stop(Mm(left))
            label_run = p.add_run(hanging_label + "\t")
            label_run.font.size = Pt(content.font_size_pt)
            label_run.bold = content.bold
            label_run.italic = content.italic
            if content.color.lstrip("#").upper() != "000000":
                label_run.font.color.rgb = _rgb(content.color)
        segments = parse_markup(text, base=base) if content.markup else [(text, base)]
        for segment, style in segments:
            run = p.add_run(segment)  # "\n" vira quebra de linha (w:br)
            run.font.size = Pt(content.font_size_pt)
            run.bold = style.bold
            run.italic = style.italic
            run.underline = style.underline
            if content.color.lstrip("#").upper() != "000000":
                run.font.color.rgb = _rgb(content.color)

    @staticmethod
    def _write_signature(out: Any, content: SignatureBlockContentDTO, body_width_pt: float) -> None:
        size = content.font_size_pt
        paragraphs: list[Paragraph] = []
        if content.place_date:
            p = out.add_paragraph()
            p.alignment = _ALIGN[content.place_date_align]
            p.paragraph_format.space_before = Pt(content.space_before_pt)
            run = p.add_run(content.place_date)
            run.font.size = Pt(size)
            paragraphs.append(p)
        col_w = body_width_pt / content.columns
        for n, kinds in enumerate(signature_rows(content)):
            count = len(kinds[0][1]) if kinds else 0
            start = (content.columns - count) * col_w / 2

            def row_paragraph(
                space_before: float, count: int = count, start: float = start
            ) -> Paragraph:
                p: Paragraph = out.add_paragraph()
                p.paragraph_format.space_before = Pt(space_before)
                stops = p.paragraph_format.tab_stops
                for c in range(count):
                    stops.add_tab_stop(Pt(start + (c + 0.5) * col_w), WD_TAB_ALIGNMENT.CENTER)
                paragraphs.append(p)
                return p

            gap = (12.0 if n else 6.0) + content.signature_space_pt
            if content.show_line:
                p = row_paragraph(gap)
                rule = "_" * max(int(col_w * 0.8 / (size * 0.5)), 8)
                run = p.add_run("\t" + "\t".join(rule for _ in range(count)))
                run.font.size = Pt(size)
                gap = 0.0
            for kind, values in kinds:
                p = row_paragraph(gap)
                gap = 0.0
                run = p.add_run("\t" + "\t".join(values))
                run.font.size = Pt(size - 1 if kind == "detail" else size)
                run.bold = kind == "name"
        for p in paragraphs[:-1]:
            p.paragraph_format.keep_with_next = True  # nunca divide as assinaturas

    def _write_table(
        self,
        out: Any,
        block: BlockDTO,
        content: TableBlockContentDTO,
        data: TableData,
    ) -> None:
        columns = published_columns(content, data)
        widths = [Mm(w / PT_PER_MM) for w in self._engine.table_column_widths(block)]
        fixed_align = self._engine.column_alignments(block)
        size = content.font_size_pt
        header_size = content.header_font_size_pt or size
        emphasis = set(content.emphasis_values)

        table: Table = out.add_table(rows=1, cols=len(columns))
        _grid_borders(table, content.border_color)
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = False
        pad_v = (
            content.cell_padding_v_pt
            if content.cell_padding_v_pt is not None
            else content.cell_padding_pt
        )
        _cell_margins(table, content.cell_padding_pt, pad_v)
        for idx, width in enumerate(widths):
            table.columns[idx].width = width

        header_row = table.rows[0]
        _row_flag(header_row, "w:tblHeader")
        _row_flag(header_row, "w:cantSplit")
        header_bg = content.header_background or _DEFAULT_HEADER_BG
        for cell_obj, col, width in zip(header_row.cells, columns, widths, strict=True):
            cell_obj.width = width
            cell_obj.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            text = column_title(content, data, col)
            _cell_text(
                cell_obj, text, header_size, bold=True, align="center",
                color=content.header_text_color,
            )  # fmt: skip
            _shade(cell_obj._tc, header_bg)

        for pos, row_index in enumerate(published_rows(content, data)):
            row = data.rows[row_index]
            new_row = table.add_row()  # type: ignore[no-untyped-call]
            _row_flag(new_row, "w:cantSplit")
            zebra = content.zebra_striping and pos % 2 == 1
            # ``_Row.cells`` percorre a tabela inteira a cada chamada (custo quadrático);
            # as células da linha nova são lidas diretamente do XML.
            row_cells = [_Cell(tc, table) for tc in new_row._tr.tc_lst]
            for cell_obj, col, width, fixed in zip(
                row_cells, columns, widths, fixed_align, strict=True
            ):
                cell_obj.width = width
                cell_obj.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                value = row[col] if col < len(row) else None
                text = value.display_text if value else ""
                if fixed is not None:
                    align = fixed
                else:
                    align = "center" if value and value.value_type in _CENTERED_TYPES else "left"
                _cell_text(cell_obj, text, size, bold=bool(text) and text in emphasis, align=align)
                if zebra:
                    _shade(cell_obj._tc, content.zebra_color)


__all__ = ["DocxRenderer"]
