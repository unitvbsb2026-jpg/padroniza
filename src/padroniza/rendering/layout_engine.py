"""Motor de paginação e representação intermediária de layout (Layout IR) — Camada C.

O motor recebe um ``DocumentDTO`` e as tabelas reais da Camada B e produz uma
lista de páginas com a posição exata de cada elemento (em pontos tipográficos,
origem no canto superior esquerdo). O exportador PDF e o preview apenas desenham
o que o motor calculou.

Garantias:
- Cada linha de dados aparece exatamente uma vez, na ordem de ``display_order``.
- Uma linha de tabela nunca é cortada entre páginas.
- O cabeçalho da tabela é repetido em cada página quando ``repeat_header_rows > 0``.
- O corpo nunca invade a área do cabeçalho institucional nem do rodapé.
- Títulos e textos marcados com ``keep_with_next`` não ficam órfãos no pé da página.
- Valores vazios continuam vazios; nenhum texto é alterado (apenas quebrado em linhas).
- Se algo não couber de forma alguma, ``RenderingError`` é levantado em vez de cortar.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

from padroniza.core.contracts import (
    BlockDTO,
    BlockType,
    CellType,
    CellValue,
    DocumentDTO,
    FooterBlockContentDTO,
    HeaderBlockContentDTO,
    HeaderLayout,
    PageConfigDTO,
    PageOrientation,
    PageSize,
    SignatureBlockContentDTO,
    TableBlockContentDTO,
    TextBlockContentDTO,
)
from padroniza.core.exceptions import RenderingError
from padroniza.rendering.fonts import FontSet, resolve_fonts
from padroniza.rendering.text_model import (
    Numbering,
    compute_numbering,
    effective_text,
    header_lines,
    signature_rows,
    uses_hanging,
)
from padroniza.rendering.text_wrap import Fragment, Style, parse_markup, wrap_rich, wrap_text

PT_PER_MM = 72.0 / 25.4

_PAGE_SIZES_MM: dict[PageSize, tuple[float, float]] = {
    PageSize.A4: (210.0, 297.0),
    PageSize.CARTA: (215.9, 279.4),
    PageSize.OFICIO: (215.9, 355.6),
    PageSize.PERSONALIZADO: (210.0, 297.0),
}

_LINE_FACTOR = 1.22
_BLOCK_GAP = 6.0
_HEADER_GAP = 8.0
_FOOTER_GAP = 6.0
_RULE_GAP = 3.0
_WIDTH_SAMPLE_ROWS = 1000
_MIN_COLUMN_WIDTH = 18.0
_DEFAULT_HEADER_BG = "#D9D9D9"
_CENTERED_TYPES = frozenset(
    {CellType.INTEGER, CellType.DECIMAL, CellType.NUMERIC_TEXT, CellType.DATE}
)
_VALID_ALIGN = frozenset({"left", "center", "right"})


def _hex(color: str | None) -> str | None:
    if color is None:
        return None
    return color if color.startswith("#") else f"#{color}"


# --------------------------------------------------------------------------- IR


class ItemKind(StrEnum):
    """Tipos de elementos posicionados numa página."""

    HEADER = "header"
    FOOTER = "footer"
    TEXT = "text"
    TABLE_ROW = "table_row"


@dataclass(frozen=True, slots=True)
class LineSpan:
    """Uma linha de texto com seu estilo.

    Quando ``fragments`` está preenchido (texto rico/justificado), cada fragmento
    já traz sua posição horizontal relativa ao início da área de texto.
    """

    text: str
    size: float
    bold: bool = False
    italic: bool = False
    color: str = "#000000"
    underline: bool = False
    fragments: tuple[Fragment, ...] = ()


@dataclass(frozen=True, slots=True)
class CellBox:
    """Uma célula posicionada dentro de uma linha de tabela."""

    x: float
    width: float
    lines: tuple[str, ...]
    align: str
    source_ref: str | None = None
    bold: bool = False


@dataclass(frozen=True, slots=True)
class ImageBox:
    """Imagem posicionada (coordenadas absolutas na página)."""

    path: str
    x: float
    y: float
    width: float
    height: float


@dataclass(frozen=True, slots=True)
class RuleLine:
    """Linha horizontal (coordenada ``y`` absoluta)."""

    x: float
    y: float
    width: float
    color: str
    thickness: float


@dataclass(frozen=True, slots=True)
class FooterLine:
    """Linha principal do rodapé: esquerda, centro e direita."""

    y: float
    left: str
    center: str
    right: str
    size: float
    color: str


@dataclass(frozen=True, slots=True)
class RenderItem:
    """Elemento posicionado (coordenadas em pontos, origem no topo da página)."""

    kind: ItemKind
    x: float
    y: float
    width: float
    height: float
    lines: tuple[LineSpan, ...] = ()
    align: str = "left"
    cells: tuple[CellBox, ...] = ()
    font_size: float = 9.0
    line_height: float = 11.0
    background: str | None = None
    text_color: str = "#000000"
    border_color: str = "#808080"
    padding: float = 2.5
    padding_v: float = 2.5
    rule_line: bool = False
    rules: tuple[RuleLine, ...] = ()
    images: tuple[ImageBox, ...] = ()
    footer_line: FooterLine | None = None
    text_x: float = 0.0  # início da área de texto (cabeçalho com logotipos)
    text_width: float = 0.0
    text_offset_y: float = 0.0  # deslocamento do texto do cabeçalho (alinhado pela base)
    block_id: str | None = None
    table_id: str | None = None
    row_index: int | None = None  # posição da linha de dados na tabela (None = cabeçalho)
    is_table_header: bool = False

    @property
    def item_type(self) -> str:
        """Compatibilidade com o nome de campo usado na versão anterior do IR."""
        return self.kind.value


@dataclass(frozen=True, slots=True)
class PageLayout:
    """Página física calculada pelo motor."""

    page_number: int
    total_pages: int
    width: float
    height: float
    items: list[RenderItem] = field(default_factory=list)

    @property
    def width_mm(self) -> float:
        return self.width / PT_PER_MM

    @property
    def height_mm(self) -> float:
        return self.height / PT_PER_MM

    def table_rows(self, table_id: str | None = None) -> list[RenderItem]:
        """Linhas de dados (sem cabeçalhos repetidos) desta página."""
        return [
            i
            for i in self.items
            if i.kind == ItemKind.TABLE_ROW
            and not i.is_table_header
            and (table_id is None or i.table_id == table_id)
        ]


@dataclass(frozen=True, slots=True)
class TableData:
    """Tabela da Camada B entregue ao motor (somente leitura)."""

    table_id: str
    name: str
    headers: list[str]
    rows: list[list[CellValue]]


TableResolver = Callable[[str], TableData]


def column_count(data: TableData) -> int:
    return max(len(data.headers), max((len(r) for r in data.rows), default=0))


def published_columns(content: TableBlockContentDTO, data: TableData) -> list[int]:
    """Colunas publicadas, na ordem escolhida (todas, quando não houver escolha)."""
    if content.visible_columns is not None:
        return list(content.visible_columns)
    return list(range(column_count(data)))


def published_rows(content: TableBlockContentDTO, data: TableData) -> list[int]:
    """Posições das linhas publicadas, na ordem original (todas, sem filtro)."""
    row_filter = content.row_filter
    if row_filter is None:
        return list(range(len(data.rows)))
    if row_filter.column >= column_count(data):
        raise RenderingError(
            f"O filtro da tabela '{data.name}' usa uma coluna inexistente "
            f"({row_filter.column + 1})."
        )
    wanted = set(row_filter.values)
    result: list[int] = []
    for pos, row in enumerate(data.rows):
        cell = row[row_filter.column] if row_filter.column < len(row) else None
        if (cell.display_text if cell is not None else "") in wanted:
            result.append(pos)
    return result


def column_title(content: TableBlockContentDTO, data: TableData, col: int) -> str:
    """Título exibido da coluna: o renomeado na apresentação ou o original."""
    label = content.column_labels.get(col)
    if label is not None and label.strip():
        return label
    return data.headers[col] if col < len(data.headers) else ""


def page_dimensions(config: PageConfigDTO) -> tuple[float, float]:
    """Largura e altura da página em pontos, já considerando a orientação."""
    width_mm, height_mm = _PAGE_SIZES_MM.get(config.size, _PAGE_SIZES_MM[PageSize.A4])
    if config.orientation == PageOrientation.LANDSCAPE:
        width_mm, height_mm = height_mm, width_mm
    return width_mm * PT_PER_MM, height_mm * PT_PER_MM


def resolve_page_placeholders(template: str, page: int, total: int) -> str:
    """Substitui ``{pagina}`` e ``{total_paginas}`` sem interpretar outras chaves."""
    return (
        template.replace("{pagina_atual}", str(page))
        .replace("{pagina}", str(page))
        .replace("{total_paginas}", str(total))
    )


def image_size(path: str) -> tuple[int, int]:
    """Dimensões em pixels de uma imagem; erro explícito se não puder ser lida."""
    from PIL import Image  # import tardio: só necessário quando há logotipos

    file_path = Path(path)
    if not file_path.is_file():
        raise RenderingError(f"Logotipo não encontrado: {path}")
    try:
        with Image.open(file_path) as img:
            return int(img.width), int(img.height)
    except Exception as exc:
        raise RenderingError(f"Não foi possível ler o logotipo '{file_path.name}'.") from exc


def fit_image(path: str, max_width: float, max_height: float) -> tuple[float, float]:
    """Tamanho (pt) que cabe na caixa preservando a proporção da imagem."""
    px_w, px_h = image_size(path)
    if px_w <= 0 or px_h <= 0:
        raise RenderingError(f"Logotipo com dimensões inválidas: {path}")
    scale = min(max_width / px_w, max_height / px_h)
    return px_w * scale, px_h * scale


# ----------------------------------------------------------------------- engine


@dataclass(slots=True)
class _PageDraft:
    items: list[RenderItem] = field(default_factory=list)


class LayoutEngine:
    """Calcula o layout e as quebras de página de um documento."""

    def __init__(
        self,
        page_config: PageConfigDTO,
        *,
        tables: Mapping[str, TableData] | TableResolver | None = None,
        fonts: FontSet | None = None,
    ) -> None:
        self._config = page_config
        self._fonts = fonts or resolve_fonts(page_config.font_family)
        if tables is None:
            self._resolve: TableResolver = self._no_tables
        elif isinstance(tables, Mapping):
            mapping = tables

            def _from_mapping(table_id: str) -> TableData:
                try:
                    return mapping[table_id]
                except KeyError as exc:
                    raise RenderingError(
                        f"Tabela '{table_id}' referenciada no documento não foi encontrada."
                    ) from exc

            self._resolve = _from_mapping
        else:
            self._resolve = tables

        self._prepared_cache: dict[str, _PreparedTable] = {}
        self._text_cache: dict[str, list[LineSpan]] = {}
        self._numbering = Numbering(labels={}, refs={})
        self._width, self._height = page_dimensions(page_config)
        self._left = page_config.margin_left_mm * PT_PER_MM
        self._right = self._width - page_config.margin_right_mm * PT_PER_MM
        self._top = page_config.margin_top_mm * PT_PER_MM
        self._bottom = self._height - page_config.margin_bottom_mm * PT_PER_MM
        if self._right - self._left < 50 or self._bottom - self._top < 50:
            raise RenderingError("As margens configuradas não deixam área útil na página.")

    @staticmethod
    def _no_tables(table_id: str) -> TableData:
        raise RenderingError(
            f"O documento referencia a tabela '{table_id}', mas nenhuma tabela foi fornecida "
            "ao motor de layout."
        )

    @property
    def fonts(self) -> FontSet:
        return self._fonts

    @property
    def body_width(self) -> float:
        return self._right - self._left

    # ------------------------------------------------------------- public API

    def paginate(self, document: DocumentDTO) -> list[PageLayout]:
        """Divide os blocos do documento em páginas físicas."""
        self._prepared_cache = {}
        self._text_cache = {}
        self._numbering = compute_numbering(document.blocks, self._config.item_number_format)
        blocks = [b for b in sorted(document.blocks, key=lambda b: b.order) if b.is_visible]
        header_block = next((b for b in blocks if b.block_type == BlockType.HEADER), None)
        footer_block = next((b for b in blocks if b.block_type == BlockType.FOOTER), None)
        body_blocks = [
            b
            for b in blocks
            if b.block_type
            in (BlockType.TEXT, BlockType.TABLE, BlockType.PAGE_BREAK, BlockType.SIGNATURE)
        ]

        header_item = self._build_header(header_block) if header_block else None
        footer_content = (
            FooterBlockContentDTO.model_validate(footer_block.content) if footer_block else None
        )
        footer_height = self._footer_height(footer_content) if footer_content else 0.0

        body_top = self._top
        if header_item is not None:
            header_bottom = header_item.y + header_item.height
            if self._config.header_distance_mm is None:
                body_top = header_bottom + _HEADER_GAP
            else:
                body_top = max(self._top, header_bottom + _HEADER_GAP)
        footer_top = self._footer_top(footer_height) if footer_content else self._bottom
        body_bottom = self._bottom
        if footer_content is not None:
            if self._config.footer_distance_mm is None:
                body_bottom = footer_top - _FOOTER_GAP
            else:
                body_bottom = min(self._bottom, footer_top - _FOOTER_GAP)
        if body_bottom - body_top < 40:
            raise RenderingError(
                "Cabeçalho e rodapé ocupam quase toda a página; não sobra área para o conteúdo."
            )

        state = _Flow(body_top=body_top, body_bottom=body_bottom)

        for index, block in enumerate(body_blocks):
            if block.block_type == BlockType.TEXT:
                self._flow_text(block, body_blocks, index, state)
            elif block.block_type == BlockType.PAGE_BREAK:
                if not state.at_top:
                    state.new_page()
            elif block.block_type == BlockType.SIGNATURE:
                self._flow_signature(block, state)
            else:
                self._flow_table(block, state)

        drafts = state.finish()
        total = len(drafts)
        pages: list[PageLayout] = []
        for number, draft in enumerate(drafts, start=1):
            items: list[RenderItem] = []
            if header_item:
                items.append(header_item)
            items.extend(draft.items)
            if footer_content and footer_block:
                items.append(
                    self._build_footer(
                        footer_block, footer_content, footer_top, footer_height, number, total
                    )
                )
            pages.append(
                PageLayout(
                    page_number=number,
                    total_pages=total,
                    width=self._width,
                    height=self._height,
                    items=items,
                )
            )
        return pages

    def table_column_widths(self, block: BlockDTO) -> list[float]:
        """Larguras (pt) das colunas visíveis de um bloco de tabela."""
        return list(self._prepare_table(block).widths)

    def column_alignments(self, block: BlockDTO) -> list[str | None]:
        """Alinhamento fixo de cada coluna visível (``None`` = automático por célula)."""
        return list(self._prepare_table(block).fixed_align)

    # -------------------------------------------------------- header / footer

    def _build_header(self, block: BlockDTO) -> RenderItem:
        content = HeaderBlockContentDTO.model_validate(block.content)
        top = (
            self._config.header_distance_mm * PT_PER_MM
            if self._config.header_distance_mm is not None
            else self._top
        )
        max_w = content.logo_max_width_mm * PT_PER_MM
        max_h = content.logo_max_height_mm * PT_PER_MM
        layout = content.layout
        if layout == HeaderLayout.CENTER_STACK:
            wanted = [("center", content.center_logo_path or content.left_logo)]
        elif layout == HeaderLayout.LEFT:
            wanted = [("left", content.left_logo)]
        elif layout == HeaderLayout.TEXT_ONLY:
            wanted = []
        else:
            wanted = [("left", content.left_logo), ("right", content.right_logo_path)]
        logos: list[tuple[str, str, float, float]] = []
        for side, path in wanted:
            if path:
                w, h = fit_image(path, max_w, max_h)
                logos.append((side, path, w, h))

        if layout == HeaderLayout.CENTER_STACK:
            text_x, text_width = self._left, self.body_width
        elif layout == HeaderLayout.LEFT:
            zone = logos[0][2] + 8.0 if logos else 0.0
            text_x, text_width = self._left + zone, self.body_width - zone
        else:
            zone = max((w for _s, _p, w, _h in logos), default=0.0)
            pad = zone + 6.0 if logos else 0.0
            text_x, text_width = self._left + pad, self.body_width - 2 * pad

        spans: list[LineSpan] = []
        for line in header_lines(content):
            spans.extend(
                self._wrap_span(
                    line.text,
                    line.font_size_pt,
                    text_width,
                    bold=line.bold,
                    italic=line.italic,
                    color=_hex(line.color) or "#000000",
                )
            )
        text_height = sum(s.size * _LINE_FACTOR for s in spans)
        logo_height = max((h for _s, _p, _w, h in logos), default=0.0)

        images: list[ImageBox] = []
        if layout == HeaderLayout.CENTER_STACK:
            gap = content.logo_gap_mm * PT_PER_MM if logos and spans else 0.0
            for _side, path, w, h in logos:
                x = self._left + (self.body_width - w) / 2
                images.append(ImageBox(path=path, x=x, y=top, width=w, height=h))
            text_offset = logo_height + gap
            content_height = text_offset + text_height
        else:
            content_height = max(text_height, logo_height)
            if layout == HeaderLayout.LEFT:
                text_offset = (content_height - text_height) / 2
            else:
                # Texto alinhado pela base, como no cabeçalho de referência.
                text_offset = content_height - text_height
            for side, path, w, h in logos:
                x = self._left if side == "left" else self._right - w
                images.append(
                    ImageBox(path=path, x=x, y=top + content_height - h, width=w, height=h)
                )

        rules: list[RuleLine] = []
        height = content_height
        if content.show_rule_line:
            rule_y = top + content_height + _RULE_GAP + content.rule_width_pt / 2
            rules.append(
                RuleLine(
                    x=self._left,
                    y=rule_y,
                    width=self.body_width,
                    color=_hex(content.rule_color) or "#000000",
                    thickness=content.rule_width_pt,
                )
            )
            height = rule_y + content.rule_width_pt / 2 - top
        return RenderItem(
            kind=ItemKind.HEADER,
            x=self._left,
            y=top,
            width=self.body_width,
            height=height,
            lines=tuple(spans),
            align=content.text_align,
            rule_line=content.show_rule_line,
            rules=tuple(rules),
            images=tuple(images),
            text_x=text_x,
            text_width=text_width,
            text_offset_y=text_offset,
            block_id=block.id,
        )

    def _legend_lines(self, content: FooterBlockContentDTO) -> list[str]:
        if not content.legend:
            return []
        size = content.legend_font_size_pt
        return wrap_text(content.legend, self.body_width, lambda s: self._fonts.width(s, size))

    def _footer_height(self, content: FooterBlockContentDTO) -> float:
        legend = self._legend_lines(content)
        height = len(legend) * content.legend_font_size_pt * _LINE_FACTOR
        if legend:
            height += 3.0
        height += 4.0  # linha divisória + respiro
        height += content.font_size_pt * _LINE_FACTOR
        if content.confidentiality_notice:
            height += 7.0 * _LINE_FACTOR
        return height

    def _footer_top(self, height: float) -> float:
        if self._config.footer_distance_mm is not None:
            return self._height - self._config.footer_distance_mm * PT_PER_MM - height
        return self._bottom - height

    def _build_footer(
        self,
        block: BlockDTO,
        content: FooterBlockContentDTO,
        top: float,
        height: float,
        page: int,
        total: int,
    ) -> RenderItem:
        legend_color = _hex(content.legend_color) or "#404040"
        spans = [
            LineSpan(line, content.legend_font_size_pt, color=legend_color)
            for line in self._legend_lines(content)
        ]
        y = top + sum(s.size * _LINE_FACTOR for s in spans) + (3.0 if spans else 0.0)
        rule = RuleLine(
            x=self._left,
            y=y,
            width=self.body_width,
            color=_hex(content.rule_color) or "#808080",
            thickness=0.5,
        )
        page_text = (
            resolve_page_placeholders(content.page_number_text, page, total)
            if content.show_page_numbers
            else ""
        )
        footer_line = FooterLine(
            y=y + 4.0,
            left=resolve_page_placeholders(content.institution_name, page, total),
            center=resolve_page_placeholders(content.center_text, page, total),
            right=page_text,
            size=content.font_size_pt,
            color=_hex(content.text_color) or "#000000",
        )
        spans_after: tuple[LineSpan, ...] = ()
        if content.confidentiality_notice:
            spans_after = (LineSpan(content.confidentiality_notice, 7.0, italic=True),)
        return RenderItem(
            kind=ItemKind.FOOTER,
            x=self._left,
            y=top,
            width=self.body_width,
            height=height,
            lines=(*spans, *spans_after),
            rule_line=True,
            rules=(rule,),
            footer_line=footer_line,
            block_id=block.id,
        )

    def _wrap_span(
        self,
        text: str,
        size: float,
        width: float,
        *,
        bold: bool = False,
        italic: bool = False,
        color: str = "#000000",
    ) -> list[LineSpan]:
        lines = wrap_text(
            text, width, lambda s: self._fonts.width(s, size, bold=bold, italic=italic)
        )
        return [LineSpan(line, size, bold=bold, italic=italic, color=color) for line in lines]

    # ------------------------------------------------------------------ text

    def _text_box(self, content: TextBlockContentDTO) -> tuple[float, float]:
        """Posição x e largura do texto, considerando o recuo do bloco."""
        indent = min(content.indent_mm * PT_PER_MM, self.body_width - 40.0)
        return self._left + max(indent, 0.0), self.body_width - max(indent, 0.0)

    def text_of(self, block: BlockDTO) -> str:
        """Texto efetivo do bloco (numeração e referências aplicadas, com marcação)."""
        content = TextBlockContentDTO.model_validate(block.content)
        return effective_text(content, self._numbering.labels.get(block.id), self._numbering.refs)

    def _text_spans(self, block: BlockDTO) -> list[LineSpan]:
        cached = self._text_cache.get(block.id)
        if cached is not None:
            return cached
        content = TextBlockContentDTO.model_validate(block.content)
        size = content.font_size_pt
        base = Style(bold=content.bold, italic=content.italic, underline=content.underline)
        label = self._numbering.labels.get(block.id)
        hanging = 0.0
        if uses_hanging(content, label):
            # Número à esquerda, texto todo recuado depois dele.
            raw = effective_text(content, None, self._numbering.refs)
            hanging = content.hanging_indent_mm * PT_PER_MM
        else:
            raw = self.text_of(block)
        segments = parse_markup(raw, base=base) if content.markup else [(raw, base)]
        _x, box_width = self._text_box(content)
        hanging = min(hanging, box_width / 2)
        width = box_width - hanging
        if not segments:
            spans = [LineSpan("", size)]
        else:
            rich = wrap_rich(
                segments,
                width,
                lambda s, st: self._fonts.width(s, size, bold=st.bold, italic=st.italic),
                align=content.align,
                first_line_indent=min(content.first_line_indent_mm * PT_PER_MM, width / 2),
            )
            spans = []
            for n, line in enumerate(rich):
                fragments = line.fragments
                text = line.text
                if hanging:
                    fragments = tuple(
                        Fragment(f.text, f.x + hanging, f.bold, f.italic, f.underline)
                        for f in fragments
                    )
                    if n == 0 and label:
                        fragments = (
                            Fragment(label, 0.0, content.bold, content.italic, False),
                            *fragments,
                        )
                        text = f"{label} {text}" if text else label
                spans.append(
                    LineSpan(
                        text=text,
                        size=size,
                        bold=content.bold,
                        italic=content.italic,
                        color=_hex(content.color) or "#000000",
                        underline=content.underline,
                        fragments=fragments,
                    )
                )
        self._text_cache[block.id] = spans
        return spans

    def _text_height(self, block: BlockDTO) -> float:
        content = TextBlockContentDTO.model_validate(block.content)
        line_h = content.font_size_pt * content.line_spacing
        return len(self._text_spans(block)) * line_h

    def _lead_height(self, blocks: list[BlockDTO], index: int, depth: int = 0) -> float:
        """Altura mínima que precisa acompanhar o bloco anterior na mesma página."""
        block = blocks[index]
        if block.block_type == BlockType.PAGE_BREAK:
            return 0.0
        if block.block_type == BlockType.SIGNATURE:
            return self._signature_height(block)
        if block.block_type == BlockType.TABLE:
            prepared = self._prepare_table(block)
            lead = prepared.header_height
            if prepared.row_indices:
                lead += self._row_height(prepared, prepared.row_indices[0])
            return lead
        content = TextBlockContentDTO.model_validate(block.content)
        line_h = content.font_size_pt * content.line_spacing
        if content.keep_with_next and index + 1 < len(blocks) and depth < 8:
            return (
                content.space_before_pt
                + self._text_height(block)
                + content.space_after_pt
                + self._lead_height(blocks, index + 1, depth + 1)
            )
        return content.space_before_pt + line_h

    def _flow_text(self, block: BlockDTO, blocks: list[BlockDTO], index: int, state: _Flow) -> None:
        content = TextBlockContentDTO.model_validate(block.content)
        spans = self._text_spans(block)
        line_h = content.font_size_pt * content.line_spacing
        text_x, text_w = self._text_box(content)
        if content.page_break_before and not state.at_top:
            state.new_page()

        # Evita título órfão: o bloco segue junto com o início do próximo.
        if content.keep_with_next and index + 1 < len(blocks):
            needed = self._lead_height(blocks, index)
            if not state.fits(needed) and needed <= state.capacity and not state.at_top:
                state.new_page()

        if not state.at_top:
            state.advance(content.space_before_pt)

        remaining = spans
        while remaining:
            fit = max(int((state.space_left + 0.01) // line_h), 0)
            if fit == 0:
                if state.at_top:
                    raise RenderingError("Fonte grande demais para a área útil da página.")
                state.new_page()
                continue
            chunk, remaining = remaining[:fit], remaining[fit:]
            state.place(
                RenderItem(
                    kind=ItemKind.TEXT,
                    x=text_x,
                    y=state.y,
                    width=text_w,
                    height=len(chunk) * line_h,
                    lines=tuple(chunk),
                    align=content.align,
                    font_size=content.font_size_pt,
                    line_height=line_h,
                    block_id=block.id,
                ),
            )
            if remaining:
                state.new_page()
        state.advance(content.space_after_pt)

    # ------------------------------------------------------------- signatures

    def _signature_parts(
        self, block: BlockDTO
    ) -> tuple[SignatureBlockContentDTO, list[LineSpan], list[list[list[LineSpan]]], float]:
        """Linhas de local/data e, por linha de assinantes, as linhas de cada coluna."""
        content = SignatureBlockContentDTO.model_validate(block.content)
        size = content.font_size_pt
        place = (
            self._wrap_span(content.place_date, size, self.body_width) if content.place_date else []
        )
        col_w = self.body_width / content.columns
        inner = col_w - 8.0
        rows: list[list[list[LineSpan]]] = []
        for kinds in signature_rows(content):
            columns = len(kinds[0][1]) if kinds else 0
            col_lines: list[list[LineSpan]] = [[] for _ in range(columns)]
            for kind, values in kinds:
                kind_size = size - 1 if kind == "detail" else size
                wrapped = [
                    self._wrap_span(v, kind_size, inner, bold=kind == "name") if v else []
                    for v in values
                ]
                tallest = max((len(w) for w in wrapped), default=0)
                for c, lines in enumerate(wrapped):
                    padded = lines + [LineSpan("", kind_size)] * (tallest - len(lines))
                    col_lines[c].extend(padded)
            rows.append(col_lines)
        return content, place, rows, col_w

    def _signature_height(self, block: BlockDTO) -> float:
        content, place, rows, _col_w = self._signature_parts(block)
        line_h = content.font_size_pt * _LINE_FACTOR
        height = content.space_before_pt + len(place) * line_h
        for n, cols in enumerate(rows):
            tallest = max((len(c) for c in cols), default=0) * line_h
            height += (12.0 if n else 6.0) + content.signature_space_pt + 3.0 + tallest
        return height

    def _flow_signature(self, block: BlockDTO, state: _Flow) -> None:
        content, place, rows, col_w = self._signature_parts(block)
        needed = self._signature_height(block)
        if needed > state.capacity:
            raise RenderingError(
                "O bloco de assinaturas não cabe numa página. Use mais colunas ou divida "
                "os assinantes em dois blocos."
            )
        if not state.fits(needed) and not state.at_top:
            state.new_page()
        if not state.at_top:
            state.advance(content.space_before_pt)
        line_h = content.font_size_pt * _LINE_FACTOR
        if place:
            state.place(
                RenderItem(
                    kind=ItemKind.TEXT,
                    x=self._left,
                    y=state.y,
                    width=self.body_width,
                    height=len(place) * line_h,
                    lines=tuple(place),
                    align=content.place_date_align,
                    font_size=content.font_size_pt,
                    line_height=line_h,
                    block_id=block.id,
                )
            )
        for n, cols in enumerate(rows):
            state.advance(12.0 if n else 6.0)
            rule_y = state.y + content.signature_space_pt
            start = self._left + (content.columns - len(cols)) * col_w / 2
            items: list[RenderItem] = []
            for c, spans in enumerate(cols):
                x = start + c * col_w
                line_w = min(col_w * 0.8, 230.0)
                rules = (
                    (RuleLine(x=x + (col_w - line_w) / 2, y=rule_y, width=line_w,
                              color="#000000", thickness=0.6),)
                    if content.show_line
                    else ()
                )  # fmt: skip
                items.append(
                    RenderItem(
                        kind=ItemKind.TEXT,
                        x=x,
                        y=rule_y + 3.0,
                        width=col_w,
                        height=len(spans) * line_h,
                        lines=tuple(spans),
                        align="center",
                        font_size=content.font_size_pt,
                        line_height=line_h,
                        rules=rules,
                        block_id=block.id,
                    )
                )
            state.place_row(items)

    # ----------------------------------------------------------------- tables

    def _prepare_table(self, block: BlockDTO) -> _PreparedTable:
        cached = self._prepared_cache.get(block.id)
        if cached is not None:
            return cached
        prepared = self._build_prepared_table(block)
        self._prepared_cache[block.id] = prepared
        return prepared

    def _build_prepared_table(self, block: BlockDTO) -> _PreparedTable:
        content = TableBlockContentDTO.model_validate(block.content)
        data = self._resolve(content.table_id)
        total_columns = column_count(data)
        columns = published_columns(content, data)
        if not columns:
            raise RenderingError(f"A tabela '{data.name}' não tem colunas visíveis.")
        if len(set(columns)) != len(columns):
            raise RenderingError(f"A tabela '{data.name}' tem colunas repetidas na seleção.")
        invalid = [c for c in columns if c < 0 or c >= total_columns]
        if invalid:
            raise RenderingError(
                f"Colunas inexistentes na tabela '{data.name}': {', '.join(map(str, invalid))}."
            )
        bad_align = [a for a in content.column_align.values() if a not in _VALID_ALIGN]
        if bad_align:
            raise RenderingError(f"Alinhamento de coluna inválido: {', '.join(bad_align)}.")
        size = content.font_size_pt
        header_size = content.header_font_size_pt or size
        pad = content.cell_padding_pt
        pad_v = content.cell_padding_v_pt if content.cell_padding_v_pt is not None else pad
        row_indices = published_rows(content, data)
        widths = self._column_widths(
            data, columns, content, size, header_size, pad, row_indices[:_WIDTH_SAMPLE_ROWS]
        )
        header_lines = [
            tuple(self._wrap_cell(column_title(content, data, c), w, header_size, pad, bold=True))
            for c, w in zip(columns, widths, strict=True)
        ]
        header_line_h = header_size * _LINE_FACTOR
        header_height = max(len(lines) for lines in header_lines) * header_line_h + 2 * pad_v
        keywords = [k.upper() for k in content.left_align_header_keywords if k]
        fixed_align: list[str | None] = []
        for col in columns:
            align: str | None = content.column_align.get(col)
            header_text = (
                f"{self._header_text(data, col)} {column_title(content, data, col)}".upper()
            )
            if align is None and any(k in header_text for k in keywords):
                align = "left"
            if align is None and content.default_align != "auto":
                align = content.default_align
            fixed_align.append(align)
        return _PreparedTable(
            block=block,
            content=content,
            data=data,
            columns=columns,
            widths=widths,
            header_lines=header_lines,
            header_height=header_height,
            header_line_height=header_line_h,
            line_height=size * _LINE_FACTOR,
            repeat_header=self._config.repeat_header_rows > 0,
            fixed_align=fixed_align,
            emphasis=frozenset(content.emphasis_values),
            pad_v=pad_v,
            row_indices=row_indices,
            caption_lines=(
                wrap_text(
                    content.caption,
                    self.body_width,
                    lambda t: self._fonts.width(t, content.caption_font_size_pt),
                )
                if content.caption.strip()
                else []
            ),
        )

    @staticmethod
    def _header_text(data: TableData, col: int) -> str:
        return data.headers[col] if col < len(data.headers) else ""

    @staticmethod
    def _cell(row: list[CellValue], col: int) -> CellValue | None:
        return row[col] if col < len(row) else None

    def _wrap_cell(
        self, text: str, width: float, size: float, pad: float, *, bold: bool = False
    ) -> list[str]:
        inner = max(width - 2 * pad, 1.0)
        return wrap_text(text, inner, lambda s: self._fonts.width(s, size, bold=bold))

    def _column_widths(
        self,
        data: TableData,
        columns: list[int],
        content: TableBlockContentDTO,
        size: float,
        header_size: float,
        pad: float,
        sample_rows: list[int],
    ) -> list[float]:
        available = self.body_width
        fixed: dict[int, float] = {
            c: content.column_widths_mm[c] * PT_PER_MM
            for c in columns
            if c in content.column_widths_mm
        }
        natural: dict[int, float] = {}
        minimum: dict[int, float] = {}
        sample = [data.rows[i] for i in sample_rows]
        emphasis = set(content.emphasis_values)
        for col in columns:
            if col in fixed:
                continue
            nat = 0.0
            longest_word = 0.0
            header = column_title(content, data, col)
            for line in header.split("\n"):
                nat = max(nat, self._fonts.width(line, header_size, bold=True))
                for word in line.split(" "):
                    longest_word = max(
                        longest_word, self._fonts.width(word, header_size, bold=True)
                    )
            for r in sample:
                cell = self._cell(r, col)
                if cell is None or not cell.display_text:
                    continue
                text = cell.display_text
                bold = text in emphasis
                for line in text.split("\n"):
                    nat = max(nat, self._fonts.width(line, size, bold=bold))
                    for word in line.split(" "):
                        longest_word = max(longest_word, self._fonts.width(word, size, bold=bold))
            natural[col] = max(nat + 2 * pad, _MIN_COLUMN_WIDTH)
            minimum[col] = min(max(longest_word + 2 * pad, _MIN_COLUMN_WIDTH), natural[col])

        free = available - sum(fixed.values())
        if free < 0:
            raise RenderingError(
                "A soma das larguras fixas das colunas ultrapassa a largura útil da página."
            )
        flex = [c for c in columns if c not in fixed]
        result: dict[int, float] = dict(fixed)
        if flex:
            total_nat = sum(natural[c] for c in flex)
            total_min = sum(minimum[c] for c in flex)
            if total_nat <= free:
                for c in flex:
                    result[c] = natural[c] * free / total_nat
            elif total_min <= free:
                spare = free - total_min
                stretch = total_nat - total_min
                for c in flex:
                    share = (natural[c] - minimum[c]) / stretch if stretch else 0
                    result[c] = minimum[c] + spare * share
            else:
                for c in flex:
                    result[c] = minimum[c] * free / total_min
        return [result[c] for c in columns]

    def _row_lines(self, prepared: _PreparedTable, row_pos: int) -> list[tuple[str, ...]]:
        row = prepared.data.rows[row_pos]
        size = prepared.content.font_size_pt
        pad = prepared.content.cell_padding_pt
        out: list[tuple[str, ...]] = []
        for col, width in zip(prepared.columns, prepared.widths, strict=True):
            cell = self._cell(row, col)
            text = cell.display_text if cell else ""
            bold = text in prepared.emphasis
            out.append(tuple(self._wrap_cell(text, width, size, pad, bold=bold)))
        return out

    def _row_height(self, prepared: _PreparedTable, row_pos: int) -> float:
        lines = self._row_lines(prepared, row_pos)
        return max(len(c) for c in lines) * prepared.line_height + 2 * prepared.pad_v

    def _header_item(self, prepared: _PreparedTable, y: float) -> RenderItem:
        cells: list[CellBox] = []
        x = self._left
        for lines, width in zip(prepared.header_lines, prepared.widths, strict=True):
            cells.append(CellBox(x=x, width=width, lines=lines, align="center", bold=True))
            x += width
        content = prepared.content
        return RenderItem(
            kind=ItemKind.TABLE_ROW,
            x=self._left,
            y=y,
            width=sum(prepared.widths),
            height=prepared.header_height,
            cells=tuple(cells),
            font_size=content.header_font_size_pt or content.font_size_pt,
            line_height=prepared.header_line_height,
            background=_hex(content.header_background) or _DEFAULT_HEADER_BG,
            text_color=_hex(content.header_text_color) or "#000000",
            border_color=_hex(content.border_color) or "#808080",
            padding=content.cell_padding_pt,
            padding_v=prepared.pad_v,
            block_id=prepared.block.id,
            table_id=prepared.data.table_id,
            is_table_header=True,
        )

    def _flow_table(self, block: BlockDTO, state: _Flow) -> None:
        prepared = self._prepare_table(block)
        content = prepared.content
        rows = prepared.data.rows
        pad = content.cell_padding_pt
        indices = prepared.row_indices
        caption_size = content.caption_font_size_pt
        caption_height = (
            len(prepared.caption_lines) * caption_size * _LINE_FACTOR + 3.0
            if prepared.caption_lines
            else 0.0
        )

        def place_header() -> None:
            state.place(self._header_item(prepared, state.y))

        first_height = self._row_height(prepared, indices[0]) if indices else 0.0
        lead = prepared.header_height + first_height
        if len(indices) <= 1:
            lead += caption_height
        if not state.fits(lead) and not state.at_top:
            state.new_page()
        place_header()

        for n, pos in enumerate(indices):
            row_lines = self._row_lines(prepared, pos)
            height = max(len(c) for c in row_lines) * prepared.line_height + 2 * prepared.pad_v
            # A legenda acompanha a última linha (nunca fica sozinha na página seguinte).
            needed = height + (caption_height if n == len(indices) - 1 else 0.0)
            if not state.fits(needed):
                state.new_page()
                if prepared.repeat_header:
                    place_header()
                if not state.fits(needed):
                    raise RenderingError(
                        f"A linha {pos + 1} da tabela '{prepared.data.name}' é mais alta que a "
                        "área útil da página. Reduza a fonte ou ajuste as colunas."
                    )
            cells: list[CellBox] = []
            x = self._left
            row = rows[pos]
            for col, width, lines, fixed in zip(
                prepared.columns, prepared.widths, row_lines, prepared.fixed_align, strict=True
            ):
                cell = self._cell(row, col)
                if fixed is not None:
                    align = fixed
                else:
                    align = "center" if cell and cell.value_type in _CENTERED_TYPES else "left"
                text = cell.display_text if cell else ""
                cells.append(
                    CellBox(
                        x=x,
                        width=width,
                        lines=lines,
                        align=align,
                        source_ref=cell.source_ref if cell else None,
                        bold=bool(text) and text in prepared.emphasis,
                    )
                )
                x += width
            zebra = content.zebra_striping and n % 2 == 1
            state.place(
                RenderItem(
                    kind=ItemKind.TABLE_ROW,
                    x=self._left,
                    y=state.y,
                    width=sum(prepared.widths),
                    height=height,
                    cells=tuple(cells),
                    font_size=content.font_size_pt,
                    line_height=prepared.line_height,
                    background=_hex(content.zebra_color) if zebra else None,
                    border_color=_hex(content.border_color) or "#808080",
                    padding=pad,
                    padding_v=prepared.pad_v,
                    block_id=block.id,
                    table_id=prepared.data.table_id,
                    row_index=pos,
                )
            )
        if prepared.caption_lines:
            state.advance(3.0)
            line_h = caption_size * _LINE_FACTOR
            state.place(
                RenderItem(
                    kind=ItemKind.TEXT,
                    x=self._left,
                    y=state.y,
                    width=self.body_width,
                    height=len(prepared.caption_lines) * line_h,
                    lines=tuple(
                        LineSpan(line, caption_size, color="#404040")
                        for line in prepared.caption_lines
                    ),
                    font_size=caption_size,
                    line_height=line_h,
                    block_id=block.id,
                )
            )
        state.advance(_BLOCK_GAP + 2.0)


@dataclass(slots=True)
class _PreparedTable:
    block: BlockDTO
    content: TableBlockContentDTO
    data: TableData
    columns: list[int]
    widths: list[float]
    header_lines: list[tuple[str, ...]]
    header_height: float
    header_line_height: float
    line_height: float
    repeat_header: bool
    fixed_align: list[str | None]
    emphasis: frozenset[str]
    pad_v: float
    row_indices: list[int]
    caption_lines: list[str]


@dataclass(slots=True)
class _Flow:
    """Estado do fluxo vertical do corpo enquanto as páginas são montadas."""

    body_top: float
    body_bottom: float
    pages: list[_PageDraft] = field(default_factory=list)
    y: float = 0.0
    _content_on_page: bool = False

    def __post_init__(self) -> None:
        self.pages.append(_PageDraft())
        self.y = self.body_top

    @property
    def capacity(self) -> float:
        return self.body_bottom - self.body_top

    @property
    def space_left(self) -> float:
        return self.body_bottom - self.y

    @property
    def at_top(self) -> bool:
        return not self._content_on_page

    def fits(self, height: float) -> bool:
        return self.y + height <= self.body_bottom + 0.01

    def place(self, item: RenderItem) -> None:
        self.pages[-1].items.append(item)
        self.y = item.y + item.height
        self._content_on_page = True

    def place_row(self, items: list[RenderItem]) -> None:
        """Itens lado a lado (mesma altura de partida)."""
        if not items:
            return
        self.pages[-1].items.extend(items)
        self.y = max(i.y + i.height for i in items)
        self._content_on_page = True

    def advance(self, gap: float) -> None:
        self.y = min(self.y + gap, self.body_bottom)

    def new_page(self) -> None:
        self.pages.append(_PageDraft())
        self.y = self.body_top
        self._content_on_page = False

    def finish(self) -> list[_PageDraft]:
        # Uma página final criada sem conteúdo (ex.: espaço após o último bloco)
        # é descartada, exceto quando o documento inteiro está vazio.
        while len(self.pages) > 1 and not self.pages[-1].items:
            self.pages.pop()
        return self.pages


__all__ = [
    "PT_PER_MM",
    "CellBox",
    "FooterLine",
    "ImageBox",
    "ItemKind",
    "LayoutEngine",
    "LineSpan",
    "PageLayout",
    "RenderItem",
    "RuleLine",
    "TableData",
    "TableResolver",
    "column_count",
    "column_title",
    "fit_image",
    "page_dimensions",
    "published_columns",
    "published_rows",
    "resolve_page_placeholders",
]
