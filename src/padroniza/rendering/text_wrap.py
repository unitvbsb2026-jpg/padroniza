"""Quebra de linhas sem alterar o conteúdo do texto.

A quebra apenas decide onde cada linha visual termina. Nenhum caractere é
removido, trocado ou acrescentado além do único espaço consumido em cada
quebra suave entre palavras.

``wrap_rich`` faz o mesmo para texto com trechos em negrito (marcação ``**``),
devolvendo cada linha como uma sequência de fragmentos posicionados.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

Measure = Callable[[str], float]
StyledMeasure = Callable[[str, Any], float]


@dataclass(frozen=True, slots=True)
class Style:
    """Estilo de um trecho de texto."""

    bold: bool = False
    italic: bool = False
    underline: bool = False


# Marcadores de estilo: **negrito**, ~~itálico~~, __sublinhado__.
_MARKERS = {"**": "bold", "~~": "italic", "__": "underline"}
_MARKER_RE = re.compile(r"(\*\*|~~|__)")


def _flags(style: Any) -> tuple[bool, bool, bool]:
    if isinstance(style, Style):
        return style.bold, style.italic, style.underline
    return bool(style), False, False


def parse_markup(text: str, *, base: Style | None = None) -> list[tuple[str, Style]]:
    """Divide ``text`` em trechos com estilo segundo os marcadores.

    Um marcador sem par (número ímpar de ocorrências) é mantido literalmente na
    sua última ocorrência, para que nenhum caractere suma do texto.
    """
    base = base or Style()
    tokens = _MARKER_RE.split(text)
    counts: dict[str, int] = {}
    for tok in tokens:
        if tok in _MARKERS:
            counts[tok] = counts.get(tok, 0) + 1
    literal_at: set[int] = set()
    for marker, count in counts.items():
        if count % 2 == 1:
            last = max(i for i, tok in enumerate(tokens) if tok == marker)
            literal_at.add(last)
    state = {"bold": False, "italic": False, "underline": False}
    segments: list[tuple[str, Style]] = []
    for i, tok in enumerate(tokens):
        if tok in _MARKERS and i not in literal_at:
            key = _MARKERS[tok]
            state[key] = not state[key]
            continue
        if not tok:
            continue
        style = Style(
            bold=base.bold or state["bold"],
            italic=base.italic or state["italic"],
            underline=base.underline or state["underline"],
        )
        if segments and segments[-1][1] == style:
            segments[-1] = (segments[-1][0] + tok, style)
        else:
            segments.append((tok, style))
    return segments


def strip_markup(text: str) -> str:
    """Texto exatamente como será impresso (sem os marcadores de estilo)."""
    return "".join(t for t, _s in parse_markup(text))


def _split_long_word(word: str, width: float, measure: Measure) -> list[str]:
    """Divide uma palavra maior que a largura disponível, caractere a caractere."""
    chunks: list[str] = []
    current = ""
    for ch in word:
        if current and measure(current + ch) > width:
            chunks.append(current)
            current = ch
        else:
            current += ch
    if current or not chunks:
        chunks.append(current)
    return chunks


def wrap_text(text: str, width: float, measure: Measure) -> list[str]:
    """Quebra ``text`` em linhas que cabem em ``width`` segundo ``measure``.

    Quebras de linha explícitas (``\\n``) são respeitadas. Texto vazio produz
    uma única linha vazia, para que a célula continue ocupando espaço.
    """
    if width <= 0:
        return text.split("\n")

    lines: list[str] = []
    for paragraph in text.replace("\r\n", "\n").split("\n"):
        if measure(paragraph) <= width:
            lines.append(paragraph)
            continue
        current: str | None = None
        for word in paragraph.split(" "):
            candidate = word if current is None else f"{current} {word}"
            if measure(candidate) <= width:
                current = candidate
                continue
            if current is not None:
                lines.append(current)
                current = None
            if measure(word) <= width:
                current = word
            else:
                *full, last = _split_long_word(word, width, measure)
                lines.extend(full)
                current = last
        lines.append(current if current is not None else "")
    return lines


# --------------------------------------------------------------- rich text


@dataclass(frozen=True, slots=True)
class Fragment:
    """Trecho com estilo único posicionado numa linha (``x`` relativo ao início)."""

    text: str
    x: float
    bold: bool
    italic: bool = False
    underline: bool = False


@dataclass(frozen=True, slots=True)
class RichLine:
    fragments: tuple[Fragment, ...]
    width: float
    is_paragraph_end: bool
    text: str  # conteúdo da linha (palavras separadas por um espaço)


def parse_bold_markup(text: str, *, base_bold: bool = False) -> list[tuple[str, bool]]:
    """Divide ``text`` em trechos alternando negrito a cada ``**``.

    Um ``**`` sem par é mantido literalmente, para não sumir com caracteres.
    """
    parts = text.split("**")
    if len(parts) % 2 == 0:  # número ímpar de marcadores: o último é literal
        parts = [*parts[:-2], parts[-2] + "**" + parts[-1]]
    segments: list[tuple[str, bool]] = []
    for i, part in enumerate(parts):
        if part:
            bold = base_bold or i % 2 == 1
            if segments and segments[-1][1] == bold:
                segments[-1] = (segments[-1][0] + part, bold)
            else:
                segments.append((part, bold))
    return segments


def _words(segments: list[tuple[str, Any]]) -> list[list[tuple[str, Any]]]:
    """Agrupa os trechos em palavras (separadas por espaço), preservando estilos."""
    words: list[list[tuple[str, Any]]] = [[]]
    for text, bold in segments:
        pieces = text.split(" ")
        for i, piece in enumerate(pieces):
            if i > 0:
                words.append([])
            if piece:
                words[-1].append((piece, bold))
    return words


def wrap_rich(
    segments: list[tuple[str, Any]],
    width: float,
    measure: StyledMeasure,
    *,
    align: str = "left",
    first_line_indent: float = 0.0,
) -> list[RichLine]:
    """Quebra texto com estilos e posiciona os fragmentos conforme o alinhamento."""
    plain = Style() if segments and isinstance(segments[0][1], Style) else False
    space_w = measure(" ", plain)
    paragraphs: list[list[tuple[str, Any]]] = [[]]
    for text, bold in segments:
        chunks = text.replace("\r\n", "\n").split("\n")
        for i, chunk in enumerate(chunks):
            if i > 0:
                paragraphs.append([])
            if chunk:
                paragraphs[-1].append((chunk, bold))

    lines: list[RichLine] = []
    for paragraph in paragraphs:
        words: list[list[tuple[str, Any]]] = []
        for word in _words(paragraph):
            if len(word) == 1 and measure(word[0][0], word[0][1]) > width:
                text, bold = word[0]

                def single(t: str, b: Any = bold) -> float:
                    return measure(t, b)

                chunks = _split_long_word(text, width, single)
                words.extend([[(chunk, bold)] for chunk in chunks])
            else:
                words.append(word)
        word_widths = [sum(measure(t, b) for t, b in w) for w in words]
        raw_lines: list[list[int]] = []
        current: list[int] = []
        current_w = 0.0
        for idx, w_width in enumerate(word_widths):
            extra = w_width if not current else space_w + w_width
            limit = width - (first_line_indent if not raw_lines else 0.0)
            if current and current_w + extra > limit:
                raw_lines.append(current)
                current, current_w = [idx], w_width
            else:
                current.append(idx)
                current_w += extra
        raw_lines.append(current)

        for line_no, indices in enumerate(raw_lines):
            is_last = line_no == len(raw_lines) - 1
            indent = first_line_indent if line_no == 0 else 0.0
            avail = width - indent
            natural = sum(word_widths[i] for i in indices) + space_w * max(len(indices) - 1, 0)
            gap = space_w
            offset = indent
            if align == "center":
                offset = indent + max((avail - natural) / 2, 0.0)
            elif align == "right":
                offset = indent + max(avail - natural, 0.0)
            elif align == "justify" and not is_last and len(indices) > 1:
                gap = space_w + max(avail - natural, 0.0) / (len(indices) - 1)
            placed: list[tuple[Fragment, Any]] = []
            x = offset
            for n, i in enumerate(indices):
                if n > 0:
                    x += gap
                for text, style in words[i]:
                    b, it, u = _flags(style)
                    placed.append((Fragment(text, x, b, it, u), style))
                    x += measure(text, style)
            # Junta fragmentos vizinhos de mesmo estilo separados por espaço simples.
            merged: list[tuple[Fragment, Any]] = []
            for frag, style in placed:
                if merged and merged[-1][1] == style and gap == space_w:
                    prev, _ = merged[-1]
                    end = prev.x + measure(prev.text, style)
                    joined = None
                    if abs(frag.x - end) < 0.01:
                        joined = prev.text + frag.text
                    elif abs(frag.x - (end + space_w)) < 0.01:
                        joined = prev.text + " " + frag.text
                    if joined is not None:
                        merged[-1] = (
                            Fragment(joined, prev.x, prev.bold, prev.italic, prev.underline),
                            style,
                        )
                        continue
                merged.append((frag, style))
            lines.append(
                RichLine(
                    fragments=tuple(f for f, _s in merged),
                    width=x - offset,
                    is_paragraph_end=is_last,
                    text=" ".join("".join(t for t, _b in words[i]) for i in indices),
                )
            )
    return lines


__all__ = [
    "Fragment",
    "Measure",
    "RichLine",
    "Style",
    "StyledMeasure",
    "parse_bold_markup",
    "parse_markup",
    "strip_markup",
    "wrap_rich",
    "wrap_text",
]
