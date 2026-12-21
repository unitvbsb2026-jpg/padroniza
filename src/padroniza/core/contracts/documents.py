"""Contratos puros do editor documental (Camada C — apresentação)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class BlockType(StrEnum):
    """Tipo de bloco compõe o documento na Camada C (apenas apresentação)."""

    TABLE = "tabela"
    TEXT = "texto"
    HEADER = "cabecalho"
    FOOTER = "rodape"
    IMAGE = "imagem"
    PAGE_BREAK = "quebra"  # força o próximo bloco a começar em nova página
    SIGNATURE = "assinatura"  # local e data + assinantes (nome, cargo)


class PageSize(StrEnum):
    """Tamanhos de papel suportados."""

    A4 = "A4"
    CARTA = "Carta"
    OFICIO = "Oficio"
    PERSONALIZADO = "Personalizado"


class PageOrientation(StrEnum):
    """Orientação da página."""

    PORTRAIT = "retrato"
    LANDSCAPE = "paisagem"


class PageConfigDTO(BaseModel):
    """Configuração de paginação da Camada C — não altera dados A/B."""

    model_config = ConfigDict(frozen=True)

    size: PageSize = PageSize.A4
    orientation: PageOrientation = PageOrientation.PORTRAIT
    margin_top_mm: float = Field(default=20.0, ge=0.0)
    margin_bottom_mm: float = Field(default=20.0, ge=0.0)
    margin_left_mm: float = Field(default=15.0, ge=0.0)
    margin_right_mm: float = Field(default=15.0, ge=0.0)
    repeat_header_rows: int = Field(default=1, ge=0)
    repeat_footer_rows: int = Field(default=0, ge=0)
    # Distâncias do cabeçalho/rodapé à borda do papel (como no Word). Quando
    # definidas, cabeçalho e rodapé ficam dentro das margens e o corpo começa
    # na margem (ou abaixo do cabeçalho, se ele for maior).
    header_distance_mm: float | None = Field(default=None, ge=0.0)
    footer_distance_mm: float | None = Field(default=None, ge=0.0)
    font_family: str = Field(default="Arial", min_length=1, max_length=60)
    # Formato da numeração automática de itens: "ponto" (1. / 1.1 / 1.1.1),
    # "ponto_final" (1. / 1.1. / 1.1.1.) ou "sem_ponto" (1 / 1.1 / 1.1.1).
    item_number_format: str = Field(default="ponto", pattern="^(ponto|ponto_final|sem_ponto)$")


_HEX = r"^#?[0-9A-Fa-f]{6}$"


class TableRowFilterDTO(BaseModel):
    """Publica somente as linhas cuja coluna tem um dos valores (ex.: um cargo).

    É uma seleção de apresentação: as linhas não publicadas continuam nos dados
    e a auditoria registra quantas ficaram de fora e por qual critério.
    """

    model_config = ConfigDict(frozen=True)

    column: int = Field(ge=0)
    values: list[str] = Field(min_length=1)


class TableBlockContentDTO(BaseModel):
    """Conteúdo de um bloco de tabela: referência à Camada B e opções de aparência.

    Todas as opções são apenas visuais (Camada C): nenhuma altera o valor exibido.
    """

    model_config = ConfigDict(frozen=True)

    table_id: str  # Referência à tabela na Camada B (WORKING)
    # Colunas publicadas, na ordem desejada (None = todas, na ordem original).
    visible_columns: list[int] | None = None
    # Título exibido de cada coluna (apenas apresentação; o dado não muda).
    column_labels: dict[int, str] = Field(default_factory=dict)
    column_widths_mm: dict[int, float] = Field(default_factory=dict)
    font_size_pt: float = Field(default=9.0, ge=4.0, le=72.0)
    header_font_size_pt: float | None = Field(default=None, ge=4.0, le=72.0)
    header_background: str | None = Field(default=None, pattern=_HEX)
    header_text_color: str = Field(default="#000000", pattern=_HEX)
    zebra_striping: bool = True
    zebra_color: str = Field(default="#F2F2F2", pattern=_HEX)
    border_color: str = Field(default="#808080", pattern=_HEX)
    cell_padding_pt: float = Field(default=2.5, ge=0.0, le=20.0)
    cell_padding_v_pt: float | None = Field(default=None, ge=0.0, le=20.0)  # None = igual
    # "auto": números centralizados e texto à esquerda.
    default_align: str = Field(default="auto", pattern="^(auto|left|center|right)$")
    # Colunas cujo cabeçalho contém uma destas palavras ficam à esquerda (ex.: "NOME").
    left_align_header_keywords: list[str] = Field(default_factory=list)
    column_align: dict[int, str] = Field(default_factory=dict)
    # Células cujo texto é exatamente igual a um destes valores ficam em negrito.
    emphasis_values: list[str] = Field(default_factory=list)
    row_filter: TableRowFilterDTO | None = None
    caption: str = ""  # legenda impressa logo abaixo da tabela
    caption_font_size_pt: float = Field(default=7.5, ge=5.0, le=20.0)


class TextNumbering(StrEnum):
    """Numeração automática de um bloco de texto (calculada na ordem do documento)."""

    NONE = "nenhuma"
    ITEM = "item"  # 1. / 1.1 / 1.1.1 / 1.1.1.1 conforme ``level``
    ALINEA = "alinea"  # a) b) c) — reinicia a cada sequência
    BULLET = "marcador"  # •
    ROMAN = "inciso"  # I. II. III. — reinicia a cada sequência
    ANNEX = "anexo"  # ANEXO I, ANEXO II…


class TextBlockContentDTO(BaseModel):
    """Conteúdo de um bloco de texto livre da Camada C.

    Marcação: ``**negrito**``, ``~~itálico~~`` e ``__sublinhado__``. Referências
    cruzadas: ``{ref:rotulo}`` é trocado pelo número do item com ``anchor`` igual.
    """

    model_config = ConfigDict(frozen=True)

    text: str = ""
    numbering: TextNumbering = TextNumbering.NONE
    level: int = Field(default=1, ge=1, le=4)
    anchor: str = Field(default="", max_length=60, pattern=r"^[A-Za-z0-9_\-]*$")
    indent_mm: float = Field(default=0.0, ge=0.0, le=120.0)
    first_line_indent_mm: float = Field(default=0.0, ge=0.0, le=60.0)
    # Recuo pendurado: o número fica à esquerda e o texto (todas as linhas) começa
    # depois dele, como em "1.1.  Texto…" dos editais. 0 = número junto ao texto.
    hanging_indent_mm: float = Field(default=0.0, ge=0.0, le=60.0)
    page_break_before: bool = False
    # False = texto literal: "**", "~~" e "__" são impressos como estão.
    markup: bool = True
    # Texto exatamente como estava no documento de origem (padronização). Serve
    # para mostrar, na auditoria, qualquer alteração feita depois da importação.
    original_text: str | None = None
    align: str = Field(default="left", pattern="^(left|center|right|justify)$")
    font_size_pt: float = Field(default=11.0, ge=6.0, le=72.0)
    bold: bool = False
    italic: bool = False
    underline: bool = False
    color: str = Field(default="#000000", pattern=_HEX)
    line_spacing: float = Field(default=1.2, ge=0.8, le=3.0)
    space_before_pt: float = Field(default=0.0, ge=0.0, le=200.0)
    space_after_pt: float = Field(default=6.0, ge=0.0, le=200.0)
    keep_with_next: bool = True


class HeaderLayout(StrEnum):
    """Disposição do cabeçalho."""

    SIDES = "laterais"  # logotipos nas pontas e texto centralizado entre eles
    CENTER_STACK = "brasao_centro"  # brasão centralizado em cima e linhas abaixo
    LEFT = "esquerda"  # logotipo à esquerda e texto ao lado
    TEXT_ONLY = "somente_texto"


class HeaderLineDTO(BaseModel):
    """Uma linha do cabeçalho com estilo próprio (quebra sozinha se não couber)."""

    model_config = ConfigDict(frozen=True)

    text: str = ""
    font_size_pt: float = Field(default=11.0, ge=5.0, le=40.0)
    bold: bool = False
    italic: bool = False
    color: str = Field(default="#000000", pattern=_HEX)


class HeaderBlockContentDTO(BaseModel):
    """Conteúdo do cabeçalho institucional da Camada C (repetido em todas as páginas).

    Com ``lines`` preenchido, cada linha usa o próprio estilo; caso contrário são
    usados ``institution_name``/``title_line``/``subtitle_line`` (formato antigo).
    """

    model_config = ConfigDict(frozen=True)

    layout: HeaderLayout = HeaderLayout.SIDES
    lines: list[HeaderLineDTO] = Field(default_factory=list)
    center_logo_path: str | None = None
    text_align: str = Field(default="center", pattern="^(left|center|right)$")
    logo_gap_mm: float = Field(default=2.5, ge=0.0, le=30.0)
    institution_name: str = ""  # Uma linha impressa por linha do texto
    institution_logo_path: str | None = None  # Legado: equivale a ``left_logo_path``
    left_logo_path: str | None = None
    right_logo_path: str | None = None
    logo_max_width_mm: float = Field(default=40.0, gt=0.0, le=150.0)
    logo_max_height_mm: float = Field(default=18.0, gt=0.0, le=80.0)
    title_line: str = ""
    subtitle_line: str = ""
    font_size_pt: float = Field(default=11.0, ge=6.0, le=40.0)
    show_rule_line: bool = True
    rule_color: str = Field(default="#000000", pattern=_HEX)
    rule_width_pt: float = Field(default=0.8, gt=0.0, le=10.0)

    @property
    def left_logo(self) -> str | None:
        return self.left_logo_path or self.institution_logo_path


class SignerDTO(BaseModel):
    """Assinante: nome, cargo e uma linha opcional (matrícula, portaria…)."""

    model_config = ConfigDict(frozen=True)

    name: str = ""
    role: str = ""
    detail: str = ""


class SignatureBlockContentDTO(BaseModel):
    """Local e data e um ou mais assinantes, lado a lado em até 3 colunas.

    O bloco nunca é dividido entre páginas.
    """

    model_config = ConfigDict(frozen=True)

    place_date: str = ""
    place_date_align: str = Field(default="right", pattern="^(left|center|right)$")
    signers: list[SignerDTO] = Field(default_factory=list)
    columns: int = Field(default=1, ge=1, le=3)
    show_line: bool = True
    font_size_pt: float = Field(default=11.0, ge=6.0, le=24.0)
    space_before_pt: float = Field(default=18.0, ge=0.0, le=200.0)
    signature_space_pt: float = Field(default=30.0, ge=0.0, le=200.0)


class FooterBlockContentDTO(BaseModel):
    """Conteúdo do rodapé com variáveis dinâmicas da Camada C.

    Layout: legenda (opcional, acima da linha), linha divisória e uma linha com
    texto à esquerda (``institution_name``), ao centro (``center_text``) e a
    numeração à direita.
    """

    model_config = ConfigDict(frozen=True)

    institution_name: str = ""
    center_text: str = ""
    legend: str = ""
    page_number_text: str = "Página {pagina} de {total_paginas}"
    show_page_numbers: bool = True
    confidentiality_notice: str | None = None
    font_size_pt: float = Field(default=8.0, ge=5.0, le=20.0)
    legend_font_size_pt: float = Field(default=7.5, ge=5.0, le=20.0)
    text_color: str = Field(default="#000000", pattern=_HEX)
    legend_color: str = Field(default="#404040", pattern=_HEX)
    rule_color: str = Field(default="#808080", pattern=_HEX)


class BlockDTO(BaseModel):
    """Bloco modular de um documento, com ordem de composição."""

    model_config = ConfigDict(frozen=True)

    id: str
    block_type: BlockType
    order: int
    content: dict[str, Any] = Field(default_factory=dict)
    is_visible: bool = True


class DocumentDTO(BaseModel):
    """Documento composto na Camada C — vinculado a um projeto e tabelas da Camada B."""

    model_config = ConfigDict(frozen=True)

    id: str
    project_id: str
    title: str
    template_id: str | None = None
    header_config_id: str | None = None
    footer_config_id: str | None = None
    page_config: PageConfigDTO
    blocks: list[BlockDTO] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class DocumentCreateInput(BaseModel):
    """Dados de entrada para criar um documento."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=250)
    template_id: str | None = None
    header_config_id: str | None = None
    footer_config_id: str | None = None
    page_config: PageConfigDTO = Field(default_factory=PageConfigDTO)


class DocumentUpdateInput(BaseModel):
    """Campos editáveis de um documento existente."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=250)
    template_id: str | None = None
    header_config_id: str | None = None
    footer_config_id: str | None = None
    page_config: PageConfigDTO | None = None


__all__ = [
    "BlockDTO",
    "BlockType",
    "DocumentCreateInput",
    "DocumentDTO",
    "DocumentUpdateInput",
    "FooterBlockContentDTO",
    "HeaderBlockContentDTO",
    "HeaderLayout",
    "HeaderLineDTO",
    "PageConfigDTO",
    "PageOrientation",
    "PageSize",
    "SignatureBlockContentDTO",
    "SignerDTO",
    "TableBlockContentDTO",
    "TableRowFilterDTO",
    "TextBlockContentDTO",
    "TextNumbering",
]
