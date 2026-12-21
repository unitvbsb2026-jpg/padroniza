"""Exportação PDF: desenha fielmente o Layout IR calculado pelo motor de paginação."""

from __future__ import annotations

from io import BytesIO

from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from padroniza.core.exceptions import ExportFileError
from padroniza.rendering import FontSet, ItemKind, LineSpan, PageLayout, RenderItem

_GRID_WIDTH = 0.5
_ASCENT_FACTOR = 0.95


def _all_text(pages: list[PageLayout]) -> str:
    parts: list[str] = []
    for page in pages:
        for item in page.items:
            parts.extend(span.text for span in item.lines)
            for cell in item.cells:
                parts.extend(cell.lines)
            if item.footer_line:
                fl = item.footer_line
                parts.extend((fl.left, fl.center, fl.right))
    return "".join(parts)


def check_glyph_coverage(pages: list[PageLayout], fonts: FontSet) -> None:
    """Falha explicitamente se algum caractere não puder ser desenhado.

    Desenhar um caractere ausente resultaria em quadrado vazio ou omissão, ou
    seja, uma divergência silenciosa no documento publicado.
    """
    missing = fonts.missing_glyphs(_all_text(pages))
    if missing:
        listed = ", ".join(f"'{c}' (U+{ord(c):04X})" for c in sorted(missing))
        raise ExportFileError(
            f"A fonte '{fonts.family}' não possui os caracteres: {listed}. "
            "A exportação foi interrompida para não publicar texto incompleto."
        )


class PdfRenderer:
    """Converte páginas do Layout IR em um PDF."""

    def __init__(self, fonts: FontSet) -> None:
        self._fonts = fonts
        self._images: dict[str, ImageReader] = {}

    def render(self, pages: list[PageLayout], *, title: str = "") -> bytes:
        if not pages:
            raise ExportFileError("O documento não possui páginas para exportar.")
        check_glyph_coverage(pages, self._fonts)
        buffer = BytesIO()
        canvas = Canvas(buffer, pagesize=(pages[0].width, pages[0].height), pageCompression=1)
        canvas.setTitle(title)
        canvas.setCreator("PADRONIZA")
        canvas.setProducer("PADRONIZA")
        for page in pages:
            canvas.setPageSize((page.width, page.height))
            for item in page.items:
                self._draw_item(canvas, page, item)
            canvas.showPage()
        canvas.save()
        return buffer.getvalue()

    # ---------------------------------------------------------------- helpers

    def _image(self, path: str) -> ImageReader:
        reader = self._images.get(path)
        if reader is None:
            try:
                reader = ImageReader(path)
            except Exception as exc:
                raise ExportFileError(f"Não foi possível incorporar a imagem '{path}'.") from exc
            self._images[path] = reader
        return reader

    def _draw_string(
        self,
        canvas: Canvas,
        text: str,
        *,
        x: float,
        width: float,
        baseline: float,
        size: float,
        bold: bool = False,
        italic: bool = False,
        align: str = "left",
        color: str = "#000000",
        underline: bool = False,
    ) -> None:
        if text == "":
            return
        font = self._fonts.name(bold=bold, italic=italic)
        canvas.setFont(font, size)
        canvas.setFillColor(HexColor(color))
        text_w = self._fonts.width(text, size, bold=bold, italic=italic)
        if align == "center":
            start = x + (width - text_w) / 2
        elif align == "right":
            start = x + width - text_w
        else:
            start = x
        canvas.drawString(start, baseline, text)
        if underline:
            canvas.setStrokeColor(HexColor(color))
            canvas.setLineWidth(max(size / 18, 0.5))
            canvas.line(start, baseline - size * 0.12, start + text_w, baseline - size * 0.12)

    def _draw_span(
        self, canvas: Canvas, page: PageLayout, span: LineSpan, *, x: float, top: float,
        width: float, align: str,
    ) -> None:  # fmt: skip
        baseline = page.height - (top + span.size * _ASCENT_FACTOR)
        if span.fragments:
            for frag in span.fragments:
                self._draw_string(
                    canvas,
                    frag.text,
                    x=x + frag.x,
                    width=width,
                    baseline=baseline,
                    size=span.size,
                    bold=frag.bold,
                    italic=frag.italic or span.italic,
                    color=span.color,
                    underline=frag.underline or span.underline,
                )
            return
        self._draw_string(
            canvas,
            span.text,
            x=x,
            width=width,
            baseline=baseline,
            size=span.size,
            bold=span.bold,
            italic=span.italic,
            align="left" if align == "justify" else align,
            color=span.color,
            underline=span.underline,
        )

    def _draw_rules(self, canvas: Canvas, page: PageLayout, item: RenderItem) -> None:
        for rule in item.rules:
            y = page.height - rule.y
            canvas.setStrokeColor(HexColor(rule.color))
            canvas.setLineWidth(rule.thickness)
            canvas.line(rule.x, y, rule.x + rule.width, y)

    def _draw_item(self, canvas: Canvas, page: PageLayout, item: RenderItem) -> None:
        if item.kind == ItemKind.HEADER:
            for image in item.images:
                canvas.drawImage(
                    self._image(image.path),
                    image.x,
                    page.height - (image.y + image.height),
                    width=image.width,
                    height=image.height,
                    mask="auto",
                    preserveAspectRatio=True,
                )
            top = item.y + item.text_offset_y
            for span in item.lines:
                self._draw_span(
                    canvas, page, span, x=item.text_x, top=top, width=item.text_width,
                    align=item.align,
                )  # fmt: skip
                top += span.size * 1.22
            self._draw_rules(canvas, page, item)
        elif item.kind == ItemKind.FOOTER:
            top = item.y
            legend = [s for s in item.lines if not s.italic]
            notice = [s for s in item.lines if s.italic]
            for span in legend:
                self._draw_span(
                    canvas, page, span, x=item.x, top=top, width=item.width, align="left"
                )
                top += span.size * 1.22
            self._draw_rules(canvas, page, item)
            fl = item.footer_line
            if fl is not None:
                baseline = page.height - (fl.y + fl.size * _ASCENT_FACTOR)
                for text, align in ((fl.left, "left"), (fl.center, "center"), (fl.right, "right")):
                    self._draw_string(
                        canvas, text, x=item.x, width=item.width, baseline=baseline,
                        size=fl.size, align=align, color=fl.color,
                    )  # fmt: skip
                top = fl.y + fl.size * 1.22
            for span in notice:
                self._draw_span(
                    canvas, page, span, x=item.x, top=top, width=item.width, align="left"
                )
                top += span.size * 1.22
        elif item.kind == ItemKind.TEXT:
            top = item.y
            for span in item.lines:
                self._draw_span(
                    canvas, page, span, x=item.x, top=top, width=item.width, align=item.align
                )
                top += item.line_height
            self._draw_rules(canvas, page, item)
        elif item.kind == ItemKind.TABLE_ROW:
            self._draw_row(canvas, page, item)

    def _draw_row(self, canvas: Canvas, page: PageLayout, item: RenderItem) -> None:
        bottom = page.height - (item.y + item.height)
        if item.background:
            canvas.setFillColor(HexColor(item.background))
            canvas.rect(item.x, bottom, item.width, item.height, stroke=0, fill=1)
        canvas.setLineWidth(_GRID_WIDTH)
        canvas.setStrokeColor(HexColor(item.border_color))
        pad = item.padding
        pad_v = item.padding_v
        for cell in item.cells:
            canvas.rect(cell.x, bottom, cell.width, item.height, stroke=1, fill=0)
            # Centraliza verticalmente o bloco de linhas dentro da célula.
            text_h = len(cell.lines) * item.line_height
            offset = max((item.height - 2 * pad_v - text_h) / 2, 0.0)
            for i, line in enumerate(cell.lines):
                baseline = page.height - (
                    item.y + pad_v + offset + i * item.line_height + item.font_size * _ASCENT_FACTOR
                )
                self._draw_string(
                    canvas,
                    line,
                    x=cell.x + pad,
                    width=cell.width - 2 * pad,
                    baseline=baseline,
                    size=item.font_size,
                    bold=cell.bold,
                    align=cell.align,
                    color=item.text_color,
                )


__all__ = ["PdfRenderer", "check_glyph_coverage"]
