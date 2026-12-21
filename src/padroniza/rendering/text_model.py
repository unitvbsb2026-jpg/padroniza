"""Texto efetivo dos blocos: numeração automática, referências e assinaturas.

Motor de layout, exportadores e auditoria usam estas mesmas funções, para que
o texto conferido seja exatamente o texto publicado.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from padroniza.core.contracts import (
    BlockDTO,
    BlockType,
    FooterBlockContentDTO,
    HeaderBlockContentDTO,
    HeaderLineDTO,
    SignatureBlockContentDTO,
    TextBlockContentDTO,
    TextNumbering,
)
from padroniza.core.exceptions import RenderingError
from padroniza.rendering.text_wrap import strip_markup

_REF_RE = re.compile(r"\{ref:([A-Za-z0-9_\-]+)\}")
_ITEM_FORMATS = frozenset({"ponto", "ponto_final", "sem_ponto"})


def roman(number: int) -> str:
    """Algarismos romanos (1 → I)."""
    values = (
        (1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
        (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"),
    )  # fmt: skip
    out = ""
    for value, symbol in values:
        while number >= value:
            out += symbol
            number -= value
    return out


def alpha(number: int) -> str:
    """Letras para alíneas (1 → a, 26 → z, 27 → aa)."""
    out = ""
    while number > 0:
        number, rest = divmod(number - 1, 26)
        out = chr(ord("a") + rest) + out
    return out


@dataclass(frozen=True, slots=True)
class Numbering:
    """Rótulos calculados (por bloco) e alvos de referência (por âncora)."""

    labels: dict[str, str]
    refs: dict[str, str]


def body_blocks(blocks: Iterable[BlockDTO]) -> list[BlockDTO]:
    """Blocos visíveis do corpo, na ordem do documento."""
    return [
        b
        for b in sorted(blocks, key=lambda b: b.order)
        if b.is_visible and b.block_type not in (BlockType.HEADER, BlockType.FOOTER)
    ]


def compute_numbering(blocks: Iterable[BlockDTO], item_format: str = "ponto") -> Numbering:
    """Numera itens (1., 1.1…), alíneas (a), b)…), marcadores e anexos na ordem do documento."""
    if item_format not in _ITEM_FORMATS:
        item_format = "ponto"
    labels: dict[str, str] = {}
    refs: dict[str, str] = {}
    counters = [0, 0, 0, 0]
    alinea = 0
    inciso = 0
    annex = 0
    for block in body_blocks(blocks):
        if block.block_type != BlockType.TEXT:
            alinea = inciso = 0
            continue
        content = TextBlockContentDTO.model_validate(block.content)
        kind = content.numbering
        if kind != TextNumbering.ALINEA:
            alinea = 0
        if kind != TextNumbering.ROMAN:
            inciso = 0
        ref: str | None = None
        if kind == TextNumbering.ITEM:
            level = content.level
            counters[level - 1] += 1
            for deeper in range(level, 4):
                counters[deeper] = 0
            # Níveis superiores ainda não abertos contam como 1 (ex.: 1.1 sem "1.").
            parts = [str(max(counters[i], 1)) for i in range(level)]
            ref = ".".join(parts)
            if item_format == "ponto_final" or (item_format == "ponto" and level == 1):
                labels[block.id] = ref + "."
            else:
                labels[block.id] = ref
        elif kind == TextNumbering.ALINEA:
            alinea += 1
            ref = alpha(alinea)
            labels[block.id] = f"{ref})"
        elif kind == TextNumbering.ROMAN:
            inciso += 1
            ref = roman(inciso)
            labels[block.id] = f"{ref}."
        elif kind == TextNumbering.BULLET:
            labels[block.id] = "•"
        elif kind == TextNumbering.ANNEX:
            annex += 1
            ref = roman(annex)
            labels[block.id] = f"ANEXO {ref}"
        if content.anchor:
            if content.anchor in refs:
                raise RenderingError(
                    f"A âncora '{content.anchor}' foi usada em mais de um bloco de texto."
                )
            refs[content.anchor] = ref if ref is not None else ""
    return Numbering(labels=labels, refs=refs)


def resolve_refs(text: str, refs: dict[str, str]) -> str:
    """Troca ``{ref:rotulo}`` pelo número do item; referência inexistente é erro."""

    def replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in refs or not refs[key]:
            raise RenderingError(
                f"Referência '{{ref:{key}}}' não corresponde a nenhum item numerado. "
                "Confira a âncora do item ou remova a referência."
            )
        return refs[key]

    return _REF_RE.sub(replace, text)


def effective_text(content: TextBlockContentDTO, label: str | None, refs: dict[str, str]) -> str:
    """Texto do bloco como será publicado (com marcação de estilo)."""
    text = resolve_refs(content.text, refs)
    if not label:
        return text
    if content.numbering == TextNumbering.ANNEX:
        return f"{label}\n{text}" if text else label
    return f"{label} {text}" if text else label


def uses_hanging(content: TextBlockContentDTO, label: str | None) -> bool:
    """Número em recuo pendurado (separado do texto) — não vale para anexos."""
    return (
        bool(label) and content.hanging_indent_mm > 0 and (content.numbering != TextNumbering.ANNEX)
    )


def header_lines(content: HeaderBlockContentDTO) -> list[HeaderLineDTO]:
    """Linhas do cabeçalho (formato novo) ou conversão do formato antigo."""
    if content.lines:
        return [line for line in content.lines if line.text != ""]
    size = content.font_size_pt
    lines: list[HeaderLineDTO] = []
    if content.institution_name:
        lines.extend(
            HeaderLineDTO(text=t, font_size_pt=size, bold=True)
            for t in content.institution_name.split("\n")
        )
    if content.title_line:
        lines.append(HeaderLineDTO(text=content.title_line, font_size_pt=size, bold=True))
    if content.subtitle_line:
        lines.append(HeaderLineDTO(text=content.subtitle_line, font_size_pt=max(size - 1, 5.0)))
    return lines


def signature_rows(content: SignatureBlockContentDTO) -> list[list[tuple[str, list[str]]]]:
    """Assinantes agrupados em linhas de até ``columns`` colunas.

    Cada linha traz, para cada tipo de texto presente (nome, cargo, detalhe), a
    lista de textos por coluna (``""`` quando o assinante não tem aquele campo),
    para que nome, cargo e detalhe fiquem alinhados entre as colunas.
    """
    cols = content.columns
    rows: list[list[tuple[str, list[str]]]] = []
    signers = list(content.signers)
    for start in range(0, len(signers), cols):
        group = signers[start : start + cols]
        kinds: list[tuple[str, list[str]]] = []
        for field in ("name", "role", "detail"):
            values = [getattr(s, field) for s in group]
            if any(v.strip() for v in values):
                kinds.append((field, values))
        rows.append(kinds)
    return rows


def plain_text(content: TextBlockContentDTO, text: str) -> str:
    """Texto como será impresso: sem os marcadores, quando a marcação está ativa."""
    return strip_markup(text) if content.markup else text


def text_words(text: str) -> list[str]:
    """Palavras de um texto já impresso (espaços múltiplos e linhas "____" não contam)."""
    return [w for w in text.split() if w.strip("_")]


def words(text: str) -> list[str]:
    """Palavras impressas de um texto com marcação."""
    return text_words(strip_markup(text))


def expected_body_text(
    blocks: Sequence[BlockDTO], item_format: str = "ponto"
) -> list[tuple[str, str]]:
    """Trechos de texto do corpo, já como impressos: ``(rótulo para relatório, texto)``.

    Inclui textos, legendas de tabela e assinaturas (na ordem de leitura do DOCX).
    """
    numbering = compute_numbering(blocks, item_format)
    out: list[tuple[str, str]] = []
    for n, block in enumerate(body_blocks(blocks), start=1):
        if block.block_type == BlockType.TEXT:
            content = TextBlockContentDTO.model_validate(block.content)
            text = effective_text(content, numbering.labels.get(block.id), numbering.refs)
            out.append((f"bloco {n}", plain_text(content, text)))
        elif block.block_type == BlockType.TABLE:
            caption = str(block.content.get("caption") or "")
            if caption.strip():
                out.append((f"legenda do bloco {n}", caption))
        elif block.block_type == BlockType.SIGNATURE:
            sig = SignatureBlockContentDTO.model_validate(block.content)
            if sig.place_date:
                out.append((f"assinatura (bloco {n})", sig.place_date))
            for row in signature_rows(sig):
                for _field, values in row:
                    out.append((f"assinatura (bloco {n})", " ".join(values)))
    return out


def footer_texts(content: FooterBlockContentDTO) -> list[str]:
    """Textos do rodapé em ordem de leitura (numeração ainda com variáveis)."""
    parts = [content.legend, content.institution_name, content.center_text]
    if content.show_page_numbers:
        parts.append(content.page_number_text)
    if content.confidentiality_notice:
        parts.append(content.confidentiality_notice)
    return [p for p in parts if p]


__all__ = [
    "Numbering",
    "alpha",
    "body_blocks",
    "compute_numbering",
    "effective_text",
    "expected_body_text",
    "footer_texts",
    "header_lines",
    "plain_text",
    "resolve_refs",
    "roman",
    "signature_rows",
    "text_words",
    "uses_hanging",
    "words",
]
