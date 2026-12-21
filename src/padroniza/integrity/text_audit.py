"""Auditoria do texto publicado, palavra por palavra.

Complementa a conferência das tabelas. Verifica cabeçalho, textos do corpo
(com numeração e referências já aplicadas), legendas, assinaturas e rodapé.

PDF, em duas etapas:
1. Documento → layout: cada bloco de texto aparece inteiro e na ordem no
   layout calculado (nenhuma palavra perdida na quebra de linhas ou páginas).
2. Layout → arquivo: as palavras lidas do PDF gravado, página por página e
   região por região (cabeçalho, corpo, rodapé), são as mesmas e na mesma
   ordem de leitura. O texto dentro das tabelas fica com a auditoria das tabelas.

DOCX: as palavras dos parágrafos do corpo, do cabeçalho e do rodapé são
comparadas diretamente com o documento.

XLSX: documentos só de texto vão para a aba "Texto", conferida linha a linha;
em planilhas com tabelas o texto não é exportado, e isso é informado.

Espaços múltiplos não são conferidos (o PDF não os preserva); qualquer palavra
trocada, faltando, sobrando ou fora de ordem reprova a exportação.
"""

from __future__ import annotations

import difflib
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from padroniza.core.contracts import (
    AuditSeverity,
    BlockType,
    DocumentDTO,
    FooterBlockContentDTO,
    HeaderBlockContentDTO,
    ImportFormat,
    IntegrityIssue,
    TextBlockContentDTO,
)
from padroniza.rendering import (
    ItemKind,
    LayoutEngine,
    PageLayout,
    TableData,
    compute_numbering,
    effective_text,
    expected_body_text,
    footer_texts,
    header_lines,
    plain_text,
    resolve_page_placeholders,
    text_words,
)

_LINE_FACTOR = 1.22


def plain_words(text: str) -> list[str]:
    """Palavras de um texto já impresso (sem interpretar marcação)."""
    return [w for w in text.split() if w.strip("_")]


@dataclass(slots=True)
class TextAuditResult:
    issues: list[IntegrityIssue] = field(default_factory=list)
    compared_words: int = 0


def _snippet(seq: Sequence[str], start: int, end: int, context: int = 4) -> str:
    left = max(start - context, 0)
    right = min(end + context, len(seq))
    inner = " ".join(seq[start:end])
    before = " ".join(seq[left:start])
    after = " ".join(seq[end:right])
    return f"…{before} [{inner}] {after}…".replace("  ", " ")


def compare_words(
    expected: Sequence[str], actual: Sequence[str], where: str, *, limit: int = 20
) -> list[IntegrityIssue]:
    """Diferenças palavra a palavra (trocada, faltando, sobrando)."""
    if list(expected) == list(actual):
        return []
    issues: list[IntegrityIssue] = []
    matcher = difflib.SequenceMatcher(a=expected, b=actual, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        if tag == "replace":
            message = (
                f"{where}: texto diferente — esperado {_snippet(expected, i1, i2)}, "
                f"encontrado {_snippet(actual, j1, j2)}."
            )
        elif tag == "delete":
            message = f"{where}: palavra(s) ausente(s) no arquivo: {_snippet(expected, i1, i2)}."
        else:
            message = f"{where}: palavra(s) a mais no arquivo: {_snippet(actual, j1, j2)}."
        issues.append(
            IntegrityIssue(
                code="TEXT_DIVERGENCE",
                message=message,
                severity=AuditSeverity.CRITICAL,
                location=where,
            )
        )
        if len(issues) >= limit:
            break
    return issues


# ------------------------------------------------------------ ordem de leitura


def _reading_order(entries: Iterable[tuple[float, float, float, str]]) -> list[str]:
    """Ordena palavras por linha (``y`` central) e, na linha, da esquerda para a direita.

    ``entries``: ``(y_centro, altura, x, palavra)``.
    """
    items = sorted(entries, key=lambda e: (e[0], e[2]))
    lines: list[list[tuple[float, float, float, str]]] = []
    for entry in items:
        if lines:
            current = lines[-1]
            ref_y = sum(e[0] for e in current) / len(current)
            tolerance = max(min(e[1] for e in current), entry[1]) * 0.45
            if abs(entry[0] - ref_y) <= tolerance:
                current.append(entry)
                continue
        lines.append([entry])
    out: list[str] = []
    for line in lines:
        out.extend(w for _y, _h, _x, w in sorted(line, key=lambda e: e[2]))
    return out


def _layout_words(page: PageLayout) -> dict[str, list[tuple[float, float, float, str]]]:
    """Palavras do layout com posição aproximada, separadas por região."""
    regions: dict[str, list[tuple[float, float, float, str]]] = {
        "header": [],
        "body": [],
        "footer": [],
    }
    seq = 0.0

    def add(region: str, top: float, size: float, x: float, text: str) -> None:
        nonlocal seq
        for word in plain_words(text):
            seq += 1e-6  # mantém a ordem original dentro do mesmo trecho
            regions[region].append((top + size / 2, size, x + seq, word))

    for item in page.items:
        if item.kind == ItemKind.HEADER:
            top = item.y + item.text_offset_y
            for span in item.lines:
                add("header", top, span.size, item.text_x, span.text)
                top += span.size * _LINE_FACTOR
        elif item.kind == ItemKind.TEXT:
            for i, span in enumerate(item.lines):
                top = item.y + i * item.line_height
                start = item.x + (span.fragments[0].x if span.fragments else 0.0)
                add("body", top, span.size, start, span.text)
        elif item.kind == ItemKind.FOOTER:
            top = item.y
            legend = [s for s in item.lines if not s.italic]
            notice = [s for s in item.lines if s.italic]
            for span in legend:
                add("footer", top, span.size, item.x, span.text)
                top += span.size * _LINE_FACTOR
            fl = item.footer_line
            if fl is not None:
                add("footer", fl.y, fl.size, item.x, fl.left)
                add("footer", fl.y, fl.size, item.x + item.width * 0.33, fl.center)
                add("footer", fl.y, fl.size, item.x + item.width * 0.9, fl.right)
                top = fl.y + fl.size * _LINE_FACTOR
            for span in notice:
                add("footer", top, span.size, item.x, span.text)
                top += span.size * _LINE_FACTOR
    return regions


def _region_bounds(page: PageLayout) -> tuple[float, float]:
    header_bottom = 0.0
    footer_top = page.height
    for item in page.items:
        if item.kind == ItemKind.HEADER:
            header_bottom = max(header_bottom, item.y + item.height)
        elif item.kind == ItemKind.FOOTER:
            footer_top = min(footer_top, item.y)
    return header_bottom, footer_top


# --------------------------------------------------------------- etapa 1: IR


def _check_layout(document: DocumentDTO, pages: list[PageLayout]) -> list[IntegrityIssue]:
    issues: list[IntegrityIssue] = []
    blocks = [b for b in sorted(document.blocks, key=lambda b: b.order) if b.is_visible]
    numbering = compute_numbering(document.blocks, document.page_config.item_number_format)

    by_block: dict[str, list[str]] = {}
    header_seen: list[str] | None = None
    for page in pages:
        for item in page.items:
            if item.kind == ItemKind.TEXT and item.block_id:
                bucket = by_block.setdefault(item.block_id, [])
                for span in item.lines:
                    bucket.extend(plain_words(span.text))
            elif item.kind == ItemKind.HEADER and header_seen is None:
                header_seen = [w for s in item.lines for w in plain_words(s.text)]

    header_block = next((b for b in blocks if b.block_type == BlockType.HEADER), None)
    if header_block is not None:
        content = HeaderBlockContentDTO.model_validate(header_block.content)
        expected = [w for line in header_lines(content) for w in plain_words(line.text)]
        issues.extend(compare_words(expected, header_seen or [], "Cabeçalho (layout)"))

    for n, block in enumerate(blocks, start=1):
        actual = by_block.get(block.id, [])
        if block.block_type == BlockType.TEXT:
            content_t = TextBlockContentDTO.model_validate(block.content)
            text = effective_text(content_t, numbering.labels.get(block.id), numbering.refs)
            issues.extend(
                compare_words(
                    text_words(plain_text(content_t, text)), actual, f"Bloco de texto {n} (layout)"
                )
            )
        elif block.block_type == BlockType.TABLE:
            caption = str(block.content.get("caption") or "")
            issues.extend(
                compare_words(text_words(caption), actual, f"Legenda do bloco {n} (layout)")
            )
        elif block.block_type == BlockType.SIGNATURE:
            exp: list[str] = []
            for _label, text in expected_body_text([block]):
                exp.extend(text_words(text))
            if Counter(exp) != Counter(actual):
                issues.append(
                    IntegrityIssue(
                        code="TEXT_DIVERGENCE",
                        message=(
                            f"Assinaturas do bloco {n}: o layout não contém exatamente os "
                            "nomes, cargos e local/data informados."
                        ),
                        severity=AuditSeverity.CRITICAL,
                        location=f"bloco {n}",
                    )
                )
    return issues


# -------------------------------------------------------------- etapa 2: PDF


def _pdf_issues(path: Path, pages: list[PageLayout]) -> tuple[list[IntegrityIssue], int]:
    import pymupdf

    issues: list[IntegrityIssue] = []
    compared = 0
    with pymupdf.open(path) as pdf:
        if pdf.page_count != len(pages):
            return [
                IntegrityIssue(
                    code="PAGE_COUNT_MISMATCH",
                    message=(
                        f"O PDF tem {pdf.page_count} página(s); o layout calculado tem "
                        f"{len(pages)}."
                    ),
                    severity=AuditSeverity.CRITICAL,
                    location=path.name,
                )
            ], 0
        for number, (pdf_page, layout) in enumerate(zip(pdf, pages, strict=True), start=1):
            header_bottom, footer_top = _region_bounds(layout)
            table_rects = [
                (i.x, i.y, i.x + i.width, i.y + i.height)
                for i in layout.items
                if i.kind == ItemKind.TABLE_ROW
            ]
            actual: dict[str, list[tuple[float, float, float, str]]] = {
                "header": [],
                "body": [],
                "footer": [],
            }
            for x0, y0, x1, y1, word, *_rest in pdf_page.get_text("words"):
                cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
                if any(a <= cx <= c and b <= cy <= d for a, b, c, d in table_rects):
                    continue
                for piece in plain_words(word):
                    if cy <= header_bottom + 0.5:
                        region = "header"
                    elif cy >= footer_top - 0.5:
                        region = "footer"
                    else:
                        region = "body"
                    actual[region].append((cy, y1 - y0, x0, piece))
            expected = _layout_words(layout)
            names = {"header": "Cabeçalho", "body": "Texto", "footer": "Rodapé"}
            for region, label in names.items():
                exp = _reading_order(expected[region])
                act = _reading_order(actual[region])
                compared += len(exp)
                issues.extend(compare_words(exp, act, f"{label}, página {number}"))
    return issues, compared


# ------------------------------------------------------------- DOCX e XLSX


def _expected_body_words(document: DocumentDTO) -> list[str]:
    out: list[str] = []
    for _label, text in expected_body_text(
        document.blocks, document.page_config.item_number_format
    ):
        out.extend(text_words(text))
    return out


def _docx_issues(path: Path, document: DocumentDTO) -> tuple[list[IntegrityIssue], int]:
    import docx
    from docx.oxml.ns import qn

    issues: list[IntegrityIssue] = []
    out = docx.Document(str(path))
    body = out.element.body
    actual: list[str] = []
    for child in body.iterchildren():
        if child.tag == qn("w:p"):  # tabelas (w:tbl) ficam com a auditoria das tabelas
            actual.extend(plain_words(_paragraph_text(child)))
    expected = _expected_body_words(document)
    issues.extend(compare_words(expected, actual, "Texto do documento"))
    compared = len(expected)

    blocks = [b for b in document.blocks if b.is_visible]
    section = out.sections[0]
    header_block = next((b for b in blocks if b.block_type == BlockType.HEADER), None)
    if header_block is not None:
        content = HeaderBlockContentDTO.model_validate(header_block.content)
        exp_h = [w for line in header_lines(content) for w in plain_words(line.text)]
        act_h = [
            w
            for p in section.header._element.iter(qn("w:p"))
            for w in plain_words(_paragraph_text(p))
        ]
        issues.extend(compare_words(exp_h, act_h, "Cabeçalho"))
        compared += len(exp_h)
    footer_block = next((b for b in blocks if b.block_type == BlockType.FOOTER), None)
    if footer_block is not None:
        content_f = FooterBlockContentDTO.model_validate(footer_block.content)
        # Os campos de página do Word guardam "1" como valor provisório.
        exp_f = [
            w
            for part in footer_texts(content_f)
            for w in plain_words(resolve_page_placeholders(part, 1, 1))
        ]
        act_f = [
            w
            for p in section.footer._element.iter(qn("w:p"))
            for w in plain_words(_paragraph_text(p))
        ]
        issues.extend(compare_words(exp_f, act_f, "Rodapé"))
        compared += len(exp_f)
    return issues, compared


def _paragraph_text(p_element: object) -> str:
    """Texto de um parágrafo do Word: ``w:t`` + tabulações e quebras como espaço."""
    from docx.oxml.ns import qn

    parts: list[str] = []
    for el in p_element.iter():  # type: ignore[attr-defined]
        if el.tag == qn("w:t"):
            parts.append(el.text or "")
        elif el.tag in (qn("w:tab"), qn("w:br"), qn("w:cr")):
            parts.append(" ")
    return "".join(parts)


def _xlsx_issues(path: Path, document: DocumentDTO) -> tuple[list[IntegrityIssue], int]:
    import openpyxl

    from padroniza.exporters.xlsx_exporter import TEXT_SHEET

    expected = _expected_body_words(document)
    book = openpyxl.load_workbook(path, read_only=True)
    try:
        if TEXT_SHEET not in book.sheetnames:
            if not expected:
                return [], 0
            return [
                IntegrityIssue(
                    code="TEXT_NOT_IN_XLSX",
                    message=(
                        "A planilha leva somente as tabelas; os textos do documento "
                        f"({len(expected)} palavra(s)) não fazem parte deste formato."
                    ),
                    severity=AuditSeverity.INFO,
                    location=path.name,
                )
            ], 0
        sheet = book[TEXT_SHEET]
        actual: list[str] = []
        for (value,) in sheet.iter_rows(min_col=1, max_col=1, values_only=True):
            if value is not None:
                actual.extend(plain_words(str(value)))
    finally:
        book.close()
    return compare_words(expected, actual, "Aba Texto"), len(expected)


# ---------------------------------------------------------- alterações (A x C)


def changed_since_import(document: DocumentDTO) -> list[IntegrityIssue]:
    """Textos padronizados que foram alterados depois de importados (ressalva)."""
    issues: list[IntegrityIssue] = []
    blocks = [b for b in sorted(document.blocks, key=lambda b: b.order)]
    for n, block in enumerate(blocks, start=1):
        if block.block_type != BlockType.TEXT:
            continue
        content = TextBlockContentDTO.model_validate(block.content)
        if content.original_text is None:
            continue
        current = plain_text(content, content.text)
        if not block.is_visible:
            issues.append(
                IntegrityIssue(
                    code="TEXT_HIDDEN_SINCE_IMPORT",
                    message=(
                        f"Bloco {n}: parágrafo do documento original ocultado na publicação: "
                        f"“{content.original_text[:120]}”."
                    ),
                    severity=AuditSeverity.WARNING,
                    location=f"bloco {n}",
                )
            )
        elif current.split() != content.original_text.split():
            orig = content.original_text.split()
            now = current.split()
            detail = compare_words(orig, now, f"Bloco {n}", limit=3)
            summary = "; ".join(i.message.split(": ", 1)[-1] for i in detail)
            issues.append(
                IntegrityIssue(
                    code="TEXT_CHANGED_SINCE_IMPORT",
                    message=f"Bloco {n}: texto alterado em relação ao original — {summary}",
                    severity=AuditSeverity.WARNING,
                    location=f"bloco {n}",
                )
            )
    return issues


# --------------------------------------------------------------------- API


def audit_text(
    path: Path,
    detected: ImportFormat,
    document: DocumentDTO,
    tables: Mapping[str, TableData],
    *,
    pages: list[PageLayout] | None = None,
) -> TextAuditResult:
    """Confere o texto do arquivo exportado (ver docstring do módulo)."""
    result = TextAuditResult()
    try:
        if detected == ImportFormat.PDF:
            layout = (
                pages
                if pages is not None
                else LayoutEngine(document.page_config, tables=tables).paginate(document)
            )
            result.issues.extend(_check_layout(document, layout))
            issues, compared = _pdf_issues(path, layout)
        elif detected == ImportFormat.DOCX:
            issues, compared = _docx_issues(path, document)
        elif detected == ImportFormat.XLSX:
            issues, compared = _xlsx_issues(path, document)
        else:
            return result
    except Exception as exc:
        result.issues.append(
            IntegrityIssue(
                code="TEXT_AUDIT_FAILED",
                message=f"Não foi possível conferir o texto do arquivo: {exc}",
                severity=AuditSeverity.CRITICAL,
                location=path.name,
            )
        )
        return result
    result.issues.extend(issues)
    result.compared_words = compared
    result.issues.extend(changed_since_import(document))
    return result


__all__ = ["TextAuditResult", "audit_text", "changed_since_import", "compare_words"]
