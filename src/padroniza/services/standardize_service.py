"""Padronização de documentos existentes (DOCX, TXT e PDF com texto).

O documento de origem é lido e dividido em parágrafos e tabelas, na ordem em que
aparecem. O texto é preservado exatamente — inclusive a numeração que o Word
gera automaticamente, que vira texto — e cada parágrafo guarda o texto original
para que qualquer alteração posterior apareça na auditoria. As tabelas passam
pelo mesmo caminho de importação de sempre (Camadas A e B).

O que não pode ser trazido (imagens no corpo, cabeçalho e rodapé do original,
texto de caixas flutuantes) é informado ao usuário antes de criar o documento.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from padroniza.bootstrap import ApplicationContext
from padroniza.core.contracts import (
    BlockType,
    DataLayer,
    DocumentCreateInput,
    DocumentDTO,
    DocumentUpdateInput,
    ImportFormat,
    ImportOptions,
)
from padroniza.core.exceptions import ImportFileError, PersistenceError
from padroniza.data import UnitOfWork
from padroniza.rendering.text_model import alpha, roman
from padroniza.security.file_inspector import inspect_file
from padroniza.services.import_service import ImportService
from padroniza.services.template_service import TemplateService

_MARKERS = ("**", "~~", "__")
_ALINEA = re.compile(r"^\(?[a-z]\)\s")
_ITEM = re.compile(r"^\d+(\.\d+)*\.?\s")
_ANNEX = re.compile(r"^ANEXO\s+[IVXLC]+\b")


@dataclass(slots=True)
class DraftParagraph:
    """Um parágrafo lido do documento de origem."""

    text: str  # texto exato (com a numeração automática do Word, se houver)
    markup: str  # mesmo texto com **negrito**, ~~itálico~~ e __sublinhado__
    kind: str  # "titulo", "secao", "alinea", "item", "anexo" ou "paragrafo"
    align: str = "justify"
    bold: bool = False


@dataclass(slots=True)
class DraftTable:
    index: int  # posição da tabela no arquivo (1, 2, …)
    rows: int
    columns: int


@dataclass(slots=True)
class StandardizationDraft:
    """Resultado da leitura, para revisão antes de criar o documento."""

    path: Path
    sha256: str
    detected: ImportFormat
    items: list[DraftParagraph | DraftTable] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def paragraph_count(self) -> int:
        return sum(1 for i in self.items if isinstance(i, DraftParagraph))

    @property
    def table_count(self) -> int:
        return sum(1 for i in self.items if isinstance(i, DraftTable))

    @property
    def word_count(self) -> int:
        return sum(len(i.text.split()) for i in self.items if isinstance(i, DraftParagraph))


# ------------------------------------------------------------------ leitura


def _classify(text: str, *, bold: bool, align: str, heading_style: bool, first: bool) -> str:
    stripped = text.strip()
    if _ANNEX.match(stripped):
        return "anexo"
    if _ALINEA.match(stripped):
        return "alinea"
    letters = [c for c in stripped if c.isalpha() and c.lower() != c.upper()]
    upper = bool(letters) and all(c.isupper() for c in letters)
    if heading_style or (bold and upper and len(stripped) <= 160):
        return "titulo" if (align == "center" or first) else "secao"
    if _ITEM.match(stripped):
        return "item"
    return "paragrafo"


def _format_number(value: int, fmt: str) -> str:
    if fmt == "lowerLetter":
        return alpha(value)
    if fmt == "upperLetter":
        return alpha(value).upper()
    if fmt == "lowerRoman":
        return roman(value).lower()
    if fmt == "upperRoman":
        return roman(value)
    if fmt == "bullet":
        return "•"
    if fmt == "none":
        return ""
    if fmt == "ordinal":
        return f"{value}º"
    return str(value)


class _WordNumbering:
    """Reproduz a numeração automática do Word (listas e títulos numerados)."""

    def __init__(self, document: Any) -> None:
        from docx.oxml.ns import qn

        self._qn = qn
        self._levels: dict[str, dict[int, tuple[str, str, int]]] = {}
        self._counters: dict[str, list[int]] = {}
        try:
            numbering = document.part.numbering_part.element
        except (KeyError, NotImplementedError, AttributeError):
            return
        abstract: dict[str, dict[int, tuple[str, str, int]]] = {}
        for absn in numbering.findall(qn("w:abstractNum")):
            levels: dict[int, tuple[str, str, int]] = {}
            for lvl in absn.findall(qn("w:lvl")):
                ilvl = int(lvl.get(qn("w:ilvl"), "0"))
                fmt_el = lvl.find(qn("w:numFmt"))
                text_el = lvl.find(qn("w:lvlText"))
                start_el = lvl.find(qn("w:start"))
                levels[ilvl] = (
                    fmt_el.get(qn("w:val"), "decimal") if fmt_el is not None else "decimal",
                    text_el.get(qn("w:val"), "") if text_el is not None else "",
                    int(start_el.get(qn("w:val"), "1")) if start_el is not None else 1,
                )
            abstract[absn.get(qn("w:abstractNumId"), "")] = levels
        for num in numbering.findall(qn("w:num")):
            ref = num.find(qn("w:abstractNumId"))
            if ref is not None:
                self._levels[num.get(qn("w:numId"), "")] = abstract.get(
                    ref.get(qn("w:val"), ""), {}
                )

    def label(self, paragraph: Any) -> str:
        qn = self._qn
        num_pr = paragraph._p.find(f"{qn('w:pPr')}/{qn('w:numPr')}")
        if num_pr is None and paragraph.style is not None:
            p_pr = paragraph.style.element.find(qn("w:pPr"))
            num_pr = p_pr.find(qn("w:numPr")) if p_pr is not None else None
        if num_pr is None:
            return ""
        num_id_el = num_pr.find(qn("w:numId"))
        ilvl_el = num_pr.find(qn("w:ilvl"))
        num_id = num_id_el.get(qn("w:val"), "") if num_id_el is not None else ""
        ilvl = int(ilvl_el.get(qn("w:val"), "0")) if ilvl_el is not None else 0
        levels = self._levels.get(num_id)
        if not levels or num_id == "0":
            return ""
        counters = self._counters.setdefault(num_id, [0] * 9)
        start = levels.get(ilvl, ("decimal", "", 1))[2]
        counters[ilvl] = counters[ilvl] + 1 if counters[ilvl] else start
        for deeper in range(ilvl + 1, 9):
            counters[deeper] = 0
        fmt, pattern, _start = levels.get(ilvl, ("decimal", f"%{ilvl + 1}.", 1))
        if fmt == "bullet":
            return "•"

        def replace(match: re.Match[str]) -> str:
            k = int(match.group(1)) - 1
            lvl_fmt = levels.get(k, ("decimal", "", 1))[0]
            value = counters[k] or levels.get(k, ("decimal", "", 1))[2]
            return _format_number(value, lvl_fmt)

        return re.sub(r"%(\d)", replace, pattern)


def _runs_markup(paragraph: Any, label: str) -> tuple[str, str, bool]:
    """Texto exato e texto com marcação de estilo (só quando é seguro marcar)."""
    runs = [r for r in paragraph.runs if r.text]
    plain = "".join(r.text for r in runs)
    text = f"{label} {plain}" if label else plain
    all_bold = bool(runs) and all(bool(r.bold) for r in runs if r.text.strip())
    if any(m in text for m in _MARKERS):
        return text, text, all_bold  # o próprio texto tem marcadores: não marca nada
    parts: list[str] = []
    for run in runs:
        piece = run.text
        if not piece.strip() or all_bold:
            parts.append(piece)
            continue
        lead = piece[: len(piece) - len(piece.lstrip())]
        trail = piece[len(piece.rstrip()) :]
        core = piece.strip()
        for flag, marker in ((run.bold, "**"), (run.italic, "~~"), (run.underline, "__")):
            if flag:
                core = f"{marker}{core}{marker}"
        parts.append(lead + core + trail)
    markup = "".join(parts)
    # Marcadores vizinhos se anulam visualmente: "**A****B**" → "**AB**".
    for m in _MARKERS:
        markup = markup.replace(m + m, "")
    return text, (f"{label} {markup}" if label else markup), all_bold


def read_docx(path: Path) -> tuple[list[DraftParagraph | DraftTable], list[str]]:
    import docx
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.text.paragraph import Paragraph

    try:
        document = docx.Document(str(path))
    except Exception as exc:
        raise ImportFileError(f"Não foi possível abrir '{path.name}': {exc}") from exc
    numbering = _WordNumbering(document)
    align_map = {
        WD_ALIGN_PARAGRAPH.CENTER: "center",
        WD_ALIGN_PARAGRAPH.RIGHT: "right",
        WD_ALIGN_PARAGRAPH.LEFT: "left",
    }
    items: list[DraftParagraph | DraftTable] = []
    warnings: list[str] = []
    images = 0
    floating = 0
    table_index = 0
    for child in document.element.body.iterchildren():
        if child.tag == qn("w:tbl"):
            table_index += 1
            rows = child.findall(qn("w:tr"))
            cols = max((len(r.findall(qn("w:tc"))) for r in rows), default=0)
            items.append(DraftTable(index=table_index, rows=len(rows), columns=cols))
            continue
        if child.tag != qn("w:p"):
            continue
        paragraph = Paragraph(child, document)
        images += len(child.findall(".//" + qn("w:drawing")))
        floating += len(child.findall(".//" + qn("w:txbxContent")))
        label = numbering.label(paragraph)
        text, markup, bold = _runs_markup(paragraph, label)
        if not text.strip():
            continue
        align = (
            align_map.get(paragraph.alignment, "justify")
            if paragraph.alignment is not None
            else "justify"
        )
        style_name = (paragraph.style.name if paragraph.style is not None else "").lower()
        heading = style_name.startswith(("heading", "título", "titulo", "title"))
        kind = _classify(
            text,
            bold=bold,
            align=align,
            heading_style=heading,
            first=not any(isinstance(i, DraftParagraph) for i in items),
        )
        items.append(DraftParagraph(text=text, markup=markup, kind=kind, align=align, bold=bold))
    if images:
        warnings.append(
            f"{images} imagem(ns) no corpo do documento não foram trazidas. Se forem "
            "necessárias, acrescente-as depois ou publique-as à parte."
        )
    if floating:
        warnings.append(
            f"{floating} caixa(s) de texto flutuante(s) não foram trazidas (o texto delas não "
            "faz parte do fluxo do documento). Confira o original."
        )
    section = document.sections[0]
    if any(p.text.strip() for p in section.header.paragraphs) or any(
        p.text.strip() for p in section.footer.paragraphs
    ):
        warnings.append(
            "O cabeçalho e o rodapé do original foram substituídos pelos do modelo escolhido."
        )
    return items, warnings


def read_txt(path: Path) -> tuple[list[DraftParagraph | DraftTable], list[str]]:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            content = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    items: list[DraftParagraph | DraftTable] = []
    for block in re.split(r"\n\s*\n", content.replace("\r\n", "\n")):
        text = " ".join(line.strip() for line in block.split("\n") if line.strip())
        if not text:
            continue
        kind = _classify(text, bold=False, align="justify", heading_style=False, first=not items)
        # Texto simples: nenhum trecho é marcado como negrito/itálico.
        items.append(DraftParagraph(text=text, markup=text, kind=kind, align="justify"))
    return items, []


def read_pdf(path: Path) -> tuple[list[DraftParagraph | DraftTable], list[str]]:
    """PDF com texto: parágrafos por espaçamento vertical; tabelas no lugar em que aparecem.

    Linhas repetidas no topo ou no pé de várias páginas (cabeçalho/rodapé do
    original) são retiradas e informadas.
    """
    import pdfplumber

    items: list[DraftParagraph | DraftTable] = []
    warnings: list[str] = []
    pages_lines: list[list[tuple[float, float, str, bool]]] = []
    table_counter = 0
    table_marks: list[list[tuple[float, int, int, int]]] = []
    with pdfplumber.open(str(path)) as pdf:
        for page in pdf.pages:
            tables = page.find_tables()
            bboxes = [t.bbox for t in tables]
            marks: list[tuple[float, int, int, int]] = []
            for t in tables:
                table_counter += 1
                rows = t.extract()
                marks.append(
                    (t.bbox[1], table_counter, len(rows), max((len(r) for r in rows), default=0))
                )
            table_marks.append(marks)
            words = page.extract_words(keep_blank_chars=False, extra_attrs=["size", "fontname"])
            lines: dict[int, list[dict[str, Any]]] = {}
            for w in words:
                cx, cy = (w["x0"] + w["x1"]) / 2, (w["top"] + w["bottom"]) / 2
                if any(b[0] <= cx <= b[2] and b[1] <= cy <= b[3] for b in bboxes):
                    continue
                lines.setdefault(round(w["top"] / 2), []).append(w)
            page_lines: list[tuple[float, float, str, bool]] = []
            for key in sorted(lines):
                ws = sorted(lines[key], key=lambda w: w["x0"])
                text = " ".join(w["text"] for w in ws)
                bold = all("bold" in str(w.get("fontname", "")).lower() for w in ws)
                page_lines.append((ws[0]["top"], ws[0]["bottom"] - ws[0]["top"], text, bold))
            pages_lines.append(page_lines)
        page_height = pdf.pages[0].height if pdf.pages else 842.0

    # Linhas repetidas em ao menos metade das páginas, no topo ou no pé.
    repeated: set[str] = set()
    if len(pages_lines) >= 2:
        counts: dict[str, int] = {}
        for lines_ in pages_lines:
            seen = {
                re.sub(r"\d+", "#", t)
                for top, _h, t, _b in lines_
                if top < page_height * 0.15 or top > page_height * 0.88
            }
            for pattern in seen:
                counts[pattern] = counts.get(pattern, 0) + 1
        repeated = {k for k, c in counts.items() if c >= max(2, len(pages_lines) // 2)}
    removed = 0
    hyphen = 0
    for lines_, marks in zip(pages_lines, table_marks, strict=True):
        entries: list[tuple[float, Any]] = [(m[0], m) for m in marks]
        kept: list[tuple[float, float, str, bool]] = []
        for page_line in lines_:
            if re.sub(r"\d+", "#", page_line[2]) in repeated:
                removed += 1
                continue
            kept.append(page_line)
        # Junta linhas próximas em parágrafos.
        paragraph: list[tuple[float, float, str, bool]] = []
        candidates: list[tuple[float, float, str, bool] | None] = [*kept, None]
        for current in candidates:
            if current is not None and paragraph:
                prev = paragraph[-1]
                gap = current[0] - (prev[0] + prev[1])
                starts_item = _ALINEA.match(current[2]) or _ITEM.match(current[2])
                if gap <= prev[1] * 0.9 and not starts_item:
                    paragraph.append(current)
                    continue
            if paragraph:
                text = " ".join(p[2] for p in paragraph)
                hyphen += sum(1 for p in paragraph[:-1] if p[2].endswith("-"))
                entries.append((paragraph[0][0], (text, all(p[3] for p in paragraph))))
            paragraph = [current] if current is not None else []
        for _y, entry in sorted(entries, key=lambda e: e[0]):
            if isinstance(entry, tuple) and len(entry) == 4:
                _top, index, rows, cols = entry
                items.append(DraftTable(index=index, rows=rows, columns=cols))
            else:
                text, bold = entry
                kind = _classify(text, bold=bold, align="justify", heading_style=False,
                                 first=not items)  # fmt: skip
                items.append(DraftParagraph(text=text, markup=text, kind=kind, bold=bold))
    if removed:
        warnings.append(
            f"{removed} linha(s) repetida(s) no topo/pé das páginas (cabeçalho e rodapé do "
            "original) foram retiradas; o modelo escolhido traz os próprios."
        )
    if hyphen:
        warnings.append(
            f"{hyphen} linha(s) terminavam com hífen; o texto foi mantido como estava "
            "(ex.: “concur- so”). Confira e corrija se for o caso."
        )
    warnings.append(
        "PDF: a divisão em parágrafos é feita pelo espaçamento entre linhas. Confira a "
        "pré-visualização antes de publicar."
    )
    return items, warnings


# ------------------------------------------------------------------ serviço

_KIND_STYLE: dict[str, dict[str, Any]] = {
    "titulo": {"align": "center", "bold": True, "font_size_pt": 12.0, "space_before_pt": 4.0,
               "space_after_pt": 12.0, "keep_with_next": True},
    "secao": {"align": "left", "bold": True, "space_before_pt": 10.0, "keep_with_next": True},
    "anexo": {"align": "center", "bold": True, "font_size_pt": 12.0, "page_break_before": True,
              "keep_with_next": True},
    "alinea": {"indent_mm": 8.0, "space_after_pt": 3.0},
    "item": {},
    "paragrafo": {},
}  # fmt: skip


class StandardizeService:
    """Lê um documento existente e cria um documento padronizado a partir dele."""

    def __init__(self, context: ApplicationContext) -> None:
        self._ctx = context

    def _uow(self) -> UnitOfWork:
        return UnitOfWork(self._ctx.session_factory)

    def analyze(self, path: Path) -> StandardizationDraft:
        inspection = inspect_file(path)
        detected = inspection.detected_format
        suffix = path.suffix.lower()
        if detected == ImportFormat.DOCX:
            items, warnings = read_docx(path)
        elif detected == ImportFormat.PDF:
            items, warnings = read_pdf(path)
        elif suffix in (".txt", ".md") or detected == ImportFormat.TXT:
            items, warnings = read_txt(path)
            detected = ImportFormat.TXT
        else:
            raise ImportFileError(
                "Para padronizar, use um documento DOCX, PDF com texto ou TXT. "
                "Documentos .doc/.odt/.rtf: salve antes como DOCX."
            )
        if not any(isinstance(i, DraftParagraph) for i in items) and not any(
            isinstance(i, DraftTable) for i in items
        ):
            raise ImportFileError(
                f"Nenhum texto encontrado em '{path.name}'. Se for um documento "
                "digitalizado, importe-o pela tela de importação (OCR)."
            )
        return StandardizationDraft(
            path=path,
            sha256=inspection.sha256,
            detected=detected,
            items=items,
            warnings=warnings,
        )

    def create_document(
        self,
        project_id: str,
        draft: StandardizationDraft,
        *,
        template_id: str,
        title: str,
        values: Mapping[str, str] | None = None,
        logos: Mapping[str, Path | None] | None = None,
        profile_id: str | None = None,
    ) -> DocumentDTO:
        """Cria o documento padronizado: cabeçalho, rodapé e página do modelo/perfil
        e o corpo exatamente como no original."""
        if inspect_file(draft.path).sha256 != draft.sha256:
            raise ImportFileError("O arquivo mudou depois da análise. Analise-o novamente.")
        templates = TemplateService(self._ctx)
        template = templates.get_template(template_id)

        table_ids: dict[int, str] = {}
        importer = ImportService(self._ctx)
        if draft.table_count:
            session, tables = importer.import_file(project_id, draft.path, ImportOptions())
            working = [
                t
                for t in tables
                if t.layer == DataLayer.WORKING and t.import_session_id == session.id
            ]
            if draft.detected == ImportFormat.DOCX:
                for t in working:
                    match = re.search(r"Tabela (\d+)\s*$", t.name)
                    if match:
                        table_ids[int(match.group(1))] = t.id
            elif len(working) == draft.table_count:
                order = [i.index for i in draft.items if isinstance(i, DraftTable)]
                table_ids = {idx: t.id for idx, t in zip(order, working, strict=True)}
        else:
            importer.archive_source(project_id, draft.path)  # original guardado (Camada A)

        if template.table_block_count and not table_ids:
            raise PersistenceError(
                "O modelo escolhido exige uma tabela, mas o documento não tem tabelas. "
                "Escolha um modelo sem tabela (ex.: Documento livre)."
            )
        # O modelo só fornece página, cabeçalho e rodapé; o corpo vem do original.
        first_table = next(iter(table_ids.values()), "")
        frame = templates.create_document(
            project_id,
            template_id,
            table_ids=[first_table] * template.table_block_count,
            title=title,
            values=values,
            logos=logos,
            profile_id=profile_id,
        )
        header = next((b for b in frame.blocks if b.block_type == BlockType.HEADER), None)
        footer = next((b for b in frame.blocks if b.block_type == BlockType.FOOTER), None)

        blocks: list[dict[str, Any]] = []
        if header is not None:
            blocks.append({"block_type": BlockType.HEADER, "content": header.content})
        missing_tables: list[int] = []
        for item in draft.items:
            if isinstance(item, DraftTable):
                table_id = table_ids.get(item.index)
                if table_id is None:
                    missing_tables.append(item.index)
                    continue
                blocks.append(
                    {
                        "block_type": BlockType.TABLE,
                        "content": {
                            "table_id": table_id,
                            "font_size_pt": 9.0,
                            "header_background": "#D9D9D9",
                            "cell_padding_pt": 3.0,
                            "default_align": "auto",
                        },
                    }
                )
                continue
            literal = any(m in item.text for m in _MARKERS)
            content: dict[str, Any] = {
                "text": item.text if literal else item.markup,
                "markup": not literal,
                "original_text": item.text,
                "align": item.align if item.kind == "paragrafo" else "justify",
                "font_size_pt": 11.0,
                "line_spacing": 1.3,
                "space_after_pt": 6.0,
                "keep_with_next": False,
            }
            content.update(_KIND_STYLE.get(item.kind, {}))
            if item.kind == "paragrafo" and item.align in ("center", "right"):
                content["align"] = item.align
            blocks.append({"block_type": BlockType.TEXT, "content": content})
        if footer is not None:
            blocks.append({"block_type": BlockType.FOOTER, "content": footer.content})
        if missing_tables:
            raise PersistenceError(
                "Não foi possível relacionar as tabelas "
                + ", ".join(map(str, missing_tables))
                + " do documento às tabelas importadas. Nada foi criado no documento."
            )

        with self._uow() as uow:
            uow.documents.update_document(
                frame.id,
                DocumentUpdateInput(title=DocumentCreateInput(title=title).title),
                blocks=[
                    {
                        "id": str(uuid.uuid4()),
                        "block_type": b["block_type"].value,
                        "order": order,
                        "content": b["content"],
                        "is_visible": True,
                    }
                    for order, b in enumerate(blocks)
                ],
            )
            uow.audit.record(
                action="DOCUMENT_STANDARDIZED",
                entity_type="document",
                entity_id=frame.id,
                project_id=project_id,
                reason=(
                    f"Documento '{draft.path.name}' padronizado com o modelo {template_id}: "
                    f"{draft.paragraph_count} parágrafo(s), {draft.table_count} tabela(s)."
                ),
                new_value={
                    "source": draft.path.name,
                    "sha256": draft.sha256,
                    "paragraphs": draft.paragraph_count,
                    "tables": draft.table_count,
                    "words": draft.word_count,
                    "warnings": draft.warnings,
                    "template_id": template_id,
                    "profile_id": profile_id,
                },
            )
            dto = uow.documents.get_document_dto(frame.id)
            uow.commit()
        assert dto is not None
        return dto


__all__ = [
    "DraftParagraph",
    "DraftTable",
    "StandardizationDraft",
    "StandardizeService",
    "read_docx",
    "read_pdf",
    "read_txt",
]
