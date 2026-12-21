"""Relatório de conferência em PDF (anexo de cada exportação).

Documento autoexplicativo para arquivar ou enviar à comissão: o que foi
publicado, de qual arquivo de origem, com quais impressões digitais (SHA-256),
quais colunas saíram, quais correções foram autorizadas e o veredito da
auditoria que releu o arquivo publicado.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from io import BytesIO
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.platypus import (
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from padroniza.rendering import resolve_fonts

_STATUS = {
    "APROVADO": ("APROVADO", "#26966B", "Todas as células do arquivo publicado conferem."),
    "APROVADO_COM_RESSALVAS": (
        "APROVADO COM RESSALVAS",
        "#C9831A",
        "Os dados conferem; há pontos registrados que devem ser lidos (veja abaixo).",
    ),
    "REPROVADO": (
        "REPROVADO",
        "#D84A4A",
        "O arquivo publicado NÃO confere com os dados. Não deve ser divulgado.",
    ),
}
_MAX_ISSUES = 400


@dataclass(slots=True)
class PublishedTable:
    name: str
    rows: int
    columns: list[str]
    not_published: list[str] = field(default_factory=list)
    renamed: list[tuple[str, str]] = field(default_factory=list)


@dataclass(slots=True)
class AuthorizedEdit:
    row: int | None
    column: str
    previous: str | None
    new: str | None
    reason: str
    actor: str
    when: str


@dataclass(slots=True)
class ConferenceReport:
    project_name: str
    document_title: str
    export_file: str
    export_format: str
    export_sha256: str
    page_count: int | None
    generated_at: datetime
    actor: str
    status: str
    source_file: str
    source_sha256: str
    original_rows: int
    expected_rows: int
    exported_rows: int
    compared_cells: int
    app_version: str
    tables: list[PublishedTable] = field(default_factory=list)
    authorized_edits: list[AuthorizedEdit] = field(default_factory=list)
    issues: list[tuple[str, str]] = field(default_factory=list)  # (severidade, mensagem)
    issues_truncated: bool = False


def _p(text: object, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape("" if text is None else str(text)).replace("\n", "<br/>"), style)


def render_report_pdf(report: ConferenceReport) -> bytes:
    fonts = resolve_fonts("Arial")
    if fonts.is_embedded_ttf:
        registerFontFamily(
            fonts.regular,
            normal=fonts.regular,
            bold=fonts.bold,
            italic=fonts.italic,
            boldItalic=fonts.bold_italic,
        )
    base = ParagraphStyle("base", fontName=fonts.regular, fontSize=9, leading=12)
    small = ParagraphStyle("small", parent=base, fontSize=7.5, leading=9.5)
    label = ParagraphStyle("label", parent=base, fontName=fonts.bold)
    h1 = ParagraphStyle("h1", parent=base, fontName=fonts.bold, fontSize=15, leading=19)
    h2 = ParagraphStyle(
        "h2", parent=base, fontName=fonts.bold, fontSize=11, leading=14, spaceBefore=10,
        spaceAfter=4, alignment=TA_LEFT,
    )  # fmt: skip

    status_label, status_color, status_text = _STATUS.get(report.status, _STATUS["REPROVADO"])
    story: list[object] = [
        _p("Relatório de conferência da publicação", h1),
        Spacer(1, 4),
        _p(f"{report.project_name} · {report.document_title}", base),
        Spacer(1, 8),
    ]
    badge = Table(
        [[_p(f"Auditoria do arquivo: {status_label}", ParagraphStyle(
            "badge", parent=label, textColor=colors.white, fontSize=12, leading=15))],
         [_p(status_text, ParagraphStyle("badge2", parent=base, textColor=colors.white))]],
        colWidths=[170 * mm],
    )  # fmt: skip
    badge.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(status_color)),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(badge)

    facts = [
        ("Arquivo publicado", report.export_file),
        ("Formato", report.export_format.upper()),
        ("SHA-256 do arquivo publicado", report.export_sha256),
        ("Páginas", report.page_count if report.page_count else "—"),
        ("Arquivo de origem", report.source_file or "—"),
        ("SHA-256 do arquivo de origem", report.source_sha256 or "—"),
        ("Linhas no arquivo de origem", report.original_rows),
        ("Linhas esperadas na publicação", report.expected_rows),
        ("Linhas encontradas no arquivo publicado", report.exported_rows),
        ("Células conferidas uma a uma", report.compared_cells),
        ("Gerado em", report.generated_at.astimezone().strftime("%d/%m/%Y %H:%M:%S")),
        ("Responsável", report.actor),
        ("Sistema", f"PADRONIZA {report.app_version}"),
    ]
    story.append(Spacer(1, 8))
    story.append(_kv_table(facts, label, base))

    story.append(_p("Tabelas e colunas publicadas", h2))
    for table in report.tables:
        lines = [
            f"<b>{escape(table.name)}</b> — {table.rows} linha(s)",
            "Colunas publicadas: " + escape(", ".join(table.columns)),
        ]
        if table.not_published:
            lines.append(
                "Colunas não publicadas (escolha do usuário): "
                + escape(", ".join(table.not_published))
            )
        for original, title in table.renamed:
            lines.append(f"Coluna “{escape(original)}” publicada como “{escape(title)}”")
        story.append(Paragraph("<br/>".join(lines), base))
        story.append(Spacer(1, 4))
    if not report.tables:
        story.append(_p("Nenhuma tabela no documento.", base))

    story.append(_p("Correções autorizadas nos dados de trabalho", h2))
    if report.authorized_edits:
        rows: list[list[object]] = [
            [_p(h, label) for h in ("Linha", "Coluna", "Antes", "Depois", "Motivo", "Quem/quando")]
        ]
        for e in report.authorized_edits:
            rows.append(
                [
                    _p(e.row if e.row is not None else "—", small),
                    _p(e.column, small),
                    _p(e.previous if e.previous is not None else "(vazio)", small),
                    _p(e.new if e.new is not None else "(vazio)", small),
                    _p(e.reason, small),
                    _p(f"{e.actor}\n{e.when}", small),
                ]
            )
        story.append(_grid(rows, [14 * mm, 27 * mm, 30 * mm, 30 * mm, 40 * mm, 29 * mm]))
    else:
        story.append(
            _p("Nenhuma: os dados publicados são idênticos aos do arquivo de origem.", base)
        )

    story.append(_p("Ocorrências da conferência", h2))
    if report.issues:
        rows = [[_p("Tipo", label), _p("Descrição", label)]]
        for severity, message in report.issues[:_MAX_ISSUES]:
            rows.append([_p(_severity_label(severity), small), _p(message, small)])
        story.append(_grid(rows, [28 * mm, 142 * mm]))
        if report.issues_truncated or len(report.issues) > _MAX_ISSUES:
            story.append(_p("Lista truncada; a íntegra está no banco do PADRONIZA.", small))
    else:
        story.append(_p("Nenhuma ocorrência.", base))

    story.append(Spacer(1, 12))
    story.append(
        KeepTogether(
            _p(
                "Método: o arquivo publicado foi reaberto pelos importadores do PADRONIZA e cada "
                "célula foi comparada, na ordem, com os dados de trabalho (Camada B); os dados de "
                "trabalho foram comparados com o arquivo de origem (Camada A). Qualquer diferença "
                "não autorizada reprova a publicação.",
                small,
            )
        )
    )

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"Conferência — {report.document_title}",
        author="PADRONIZA",
    )

    def footer(canvas: Any, document: Any) -> None:
        canvas.saveState()
        canvas.setFont(fonts.regular, 7)
        canvas.setFillColor(colors.HexColor("#76787C"))
        canvas.drawString(
            20 * mm,
            10 * mm,
            f"Conferência de {report.export_file} · SHA-256 {report.export_sha256[:16]}…",
        )
        canvas.drawRightString(A4[0] - 20 * mm, 10 * mm, f"Página {document.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()


def _severity_label(severity: str) -> str:
    return {"CRITICAL": "Divergência", "WARNING": "Ressalva", "INFO": "Registro"}.get(
        severity, severity
    )


def _kv_table(
    items: Sequence[tuple[str, object]], label: ParagraphStyle, base: ParagraphStyle
) -> Table:
    table = Table([[_p(k, label), _p(v, base)] for k, v in items], colWidths=[62 * mm, 108 * mm])
    table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#DCE2E9")),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    return table


def _grid(rows: list[list[object]], widths: list[float]) -> Table:
    table = Table(rows, colWidths=widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8ECF1")),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#B8C0CA")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    return table


__all__ = [
    "AuthorizedEdit",
    "ConferenceReport",
    "PublishedTable",
    "render_report_pdf",
]
