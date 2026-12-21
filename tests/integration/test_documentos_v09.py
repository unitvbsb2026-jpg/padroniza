"""v0.9: documentos de todos os tipos — cabeçalhos, numeração, assinaturas, perfis,
biblioteca de modelos, tabelas digitadas, padronização e auditoria de texto."""

from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path

import docx
import openpyxl
import pymupdf
import pytest
from PySide6.QtWidgets import QApplication
from tests.conftest import Workspace, make_logo

from padroniza.core.contracts import (
    BlockDTO,
    BlockType,
    DocumentDTO,
    HeaderLayout,
    HeaderLineDTO,
    PageConfigDTO,
)
from padroniza.core.exceptions import PadronizaError, RenderingError
from padroniza.exporters import ExportFormat
from padroniza.integrity.export_audit import audit_exported_file
from padroniza.rendering import compute_numbering, parse_markup, strip_markup
from padroniza.rendering.text_model import effective_text, resolve_refs
from padroniza.services import (
    DocumentService,
    ExportService,
    ImportService,
    StandardizeService,
    TemplateService,
)
from padroniza.templates import LIBRARY_TEMPLATES, OrgProfileDTO

pytestmark = pytest.mark.integration
OK = ("APROVADO", "APROVADO_COM_RESSALVAS")


@pytest.fixture()
def qapp() -> QApplication:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    return app if isinstance(app, QApplication) else QApplication([])


def _doc(blocks: list[tuple[BlockType, dict]], **page: object) -> DocumentDTO:
    now = datetime.now(tz=UTC)
    return DocumentDTO(
        id="d",
        project_id="p",
        title="t",
        page_config=PageConfigDTO(**page),
        blocks=[
            BlockDTO(id=f"b{i}", block_type=t, order=i, content=c)
            for i, (t, c) in enumerate(blocks)
        ],
        created_at=now,
        updated_at=now,
    )


def _text(text: str, **kw: object) -> tuple[BlockType, dict]:
    return BlockType.TEXT, {"text": text, **kw}


# --------------------------------------------------------------- numeração


def test_numeracao_automatica_de_itens_alineas_e_anexos() -> None:
    doc = _doc(
        [
            _text("DAS DISPOSIÇÕES", numbering="item", level=1),
            _text("primeiro", numbering="item", level=2, anchor="prim"),
            _text("a", numbering="alinea"),
            _text("b", numbering="alinea"),
            _text("segundo", numbering="item", level=2),
            _text("c", numbering="alinea"),  # nova sequência de alíneas
            _text("sub", numbering="item", level=3),
            _text("DOS CARGOS", numbering="item", level=1),
            _text("terceiro", numbering="item", level=2),
            _text("VAGAS", numbering="anexo", anchor="vagas"),
            _text("CRONOGRAMA", numbering="anexo"),
        ]
    )
    n = compute_numbering(doc.blocks)
    labels = [n.labels.get(f"b{i}") for i in range(11)]
    assert labels == ["1.", "1.1", "a)", "b)", "1.2", "a)", "1.2.1", "2.", "2.1",
                      "ANEXO I", "ANEXO II"]  # fmt: skip
    assert resolve_refs("ver item {ref:prim} e Anexo {ref:vagas}", n.refs) == (
        "ver item 1.1 e Anexo I"
    )
    with pytest.raises(RenderingError):
        resolve_refs("{ref:inexistente}", n.refs)
    assert compute_numbering(doc.blocks, "ponto_final").labels["b1"] == "1.1."
    assert compute_numbering(doc.blocks, "sem_ponto").labels["b0"] == "1"


def test_ancora_repetida_e_erro() -> None:
    doc = _doc([_text("x", numbering="item", anchor="a"), _text("y", numbering="item",
                                                                   anchor="a")])  # fmt: skip
    with pytest.raises(RenderingError):
        compute_numbering(doc.blocks)


def test_marcacao_negrito_italico_sublinhado() -> None:
    parts = parse_markup("A **negrito** e ~~itálico~~ e __sub__ fim")
    styles = [(t, s.bold, s.italic, s.underline) for t, s in parts]
    assert ("negrito", True, False, False) in styles
    assert ("itálico", False, True, False) in styles
    assert ("sub", False, False, True) in styles
    assert strip_markup("sem par ** aqui") == "sem par ** aqui"
    assert strip_markup("**a** ~~b~~ __c__") == "a b c"


# ------------------------------------------------------- cabeçalhos e PDFs


@pytest.mark.parametrize("layout", list(HeaderLayout))
def test_todos_os_formatos_de_cabecalho_sao_aprovados(
    workspace: Workspace, layout: HeaderLayout
) -> None:
    logo = make_logo(workspace.tmp / "brasao.png", (240, 280), "#B22222")
    ts = TemplateService(workspace.ctx)
    profile = OrgProfileDTO(
        profile_id=f"P_{layout.name}",
        name=f"Órgão {layout.value}",
        header_layout=layout,
        header_lines=[
            HeaderLineDTO(text="ÓRGÃO FICTÍCIO DE EXEMPLO", font_size_pt=11, bold=True),
            HeaderLineDTO(text="Departamento de Seleção", font_size_pt=10, italic=True),
        ],
    )
    ts.save_profile(profile, logos={"center": logo, "left": logo, "right": logo})
    doc = ts.create_document(
        workspace.project.id,
        "COMUNICADO_V1",
        table_ids=[],
        title="C",
        profile_id=profile.profile_id,
    )
    for fmt in ExportFormat:
        result = ExportService(workspace.ctx).export_document(doc.id, fmt)
        assert result.integrity_status in OK, result.audit_issues
    pdf = ExportService(workspace.ctx).export_document(doc.id, ExportFormat.PDF)
    with pymupdf.open(pdf.path) as rendered:
        text = rendered[0].get_text()
        images = rendered[0].get_images()
    assert "ÓRGÃO FICTÍCIO DE EXEMPLO" in text and "Departamento de Seleção" in text
    expected_images = {HeaderLayout.TEXT_ONLY: 0, HeaderLayout.SIDES: 1}.get(layout, 1)
    assert len(images) >= expected_images


def test_biblioteca_completa_exporta_e_e_aprovada(workspace: Workspace) -> None:
    ts = TemplateService(workspace.ctx)
    service = ExportService(workspace.ctx)
    assert len(LIBRARY_TEMPLATES) >= 14
    for template in LIBRARY_TEMPLATES:
        doc = ts.create_document(
            workspace.project.id,
            template.template_id,
            table_ids=[workspace.table.id] * template.table_block_count,
            title=template.name,
        )
        for fmt in (ExportFormat.PDF, ExportFormat.DOCX):
            result = service.export_document(doc.id, fmt)
            assert result.integrity_status in OK, (template.template_id, result.audit_issues)


def test_edital_tem_numeracao_e_referencias_no_pdf(workspace: Workspace) -> None:
    doc = TemplateService(workspace.ctx).create_document(
        workspace.project.id, "EDITAL_ABERTURA_V1", table_ids=[], title="Edital"
    )
    pdf = ExportService(workspace.ctx).export_document(doc.id, ExportFormat.PDF)
    with pymupdf.open(pdf.path) as rendered:
        text = " ".join(page.get_text() for page in rendered).replace("\n", " ")
    assert "1. DAS DISPOSIÇÕES PRELIMINARES" in text
    assert "descritas no item 6 deste Edital" in text
    assert "constam do Anexo I" in text and "ANEXO II" in text
    assert "a) ser aprovado" in text


def test_assinaturas_em_duas_colunas(workspace: Workspace) -> None:
    doc = TemplateService(workspace.ctx).create_document(
        workspace.project.id, "ATA_V1", table_ids=[], title="Ata"
    )
    sig = next(b for b in doc.blocks if b.block_type == BlockType.SIGNATURE)
    DocumentService(workspace.ctx).update_block(
        doc.id,
        sig.id,
        content={
            **sig.content,
            "signers": [
                {"name": "PESSOA FICTÍCIA UM", "role": "Presidente"},
                {"name": "PESSOA FICTÍCIA DOIS", "role": "Membro", "detail": "Mat. 0012"},
                {"name": "PESSOA FICTÍCIA TRÊS", "role": "Secretária"},
            ],
        },
    )
    for fmt in (ExportFormat.PDF, ExportFormat.DOCX):
        result = ExportService(workspace.ctx).export_document(doc.id, fmt)
        assert result.integrity_status in OK, result.audit_issues


# ------------------------------------------------------- auditoria de texto


def test_auditoria_de_texto_reprova_palavra_alterada(workspace: Workspace) -> None:
    ts = TemplateService(workspace.ctx)
    doc = ts.create_document(workspace.project.id, "COMUNICADO_V1", table_ids=[], title="C")
    service = ExportService(workspace.ctx)
    tables = service.load_tables(doc)
    pdf = service.export_document(doc.id, ExportFormat.PDF).path
    docx_path = service.export_document(doc.id, ExportFormat.DOCX).path

    block = next(b for b in doc.blocks if b.content.get("text") == "[Escreva aqui o comunicado.]")
    changed = doc.model_copy(
        update={
            "blocks": [
                b.model_copy(update={"content": {**b.content, "text": "[Escreva aqui o AVISO.]"}})
                if b.id == block.id
                else b
                for b in doc.blocks
            ]
        }
    )
    for path in (pdf, docx_path):
        audit = audit_exported_file(path, changed, tables)
        assert audit.status.value == "REPROVADO"
        assert any(i.code == "TEXT_DIVERGENCE" for i in audit.issues)

    # Arquivo adulterado depois de exportado também é reprovado.
    tampered = docx.Document(str(docx_path))
    for p in tampered.paragraphs:
        if "comunicado" in p.text:
            p.runs[0].text = p.runs[0].text.replace("comunicado", "convite")
    tampered_path = workspace.tmp / "adulterado.docx"
    tampered.save(tampered_path)
    audit = audit_exported_file(tampered_path, doc, tables)
    assert audit.status.value == "REPROVADO"


def test_auditoria_confere_cabecalho_e_rodape_por_pagina(workspace: Workspace) -> None:
    doc = TemplateService(workspace.ctx).create_document(
        workspace.project.id, "EDITAL_ABERTURA_V1", table_ids=[], title="E"
    )
    result = ExportService(workspace.ctx).export_document(doc.id, ExportFormat.PDF)
    assert result.integrity_status == "APROVADO"
    service = ExportService(workspace.ctx)
    header = next(b for b in doc.blocks if b.block_type == BlockType.HEADER)
    lines = [dict(line) for line in header.content["lines"]]
    lines[0]["text"] = "OUTRO ÓRGÃO"
    changed = doc.model_copy(
        update={
            "blocks": [
                b.model_copy(update={"content": {**b.content, "lines": lines}})
                if b.id == header.id
                else b
                for b in doc.blocks
            ]
        }
    )
    audit = audit_exported_file(result.path, changed, service.load_tables(doc))
    assert audit.status.value == "REPROVADO"
    assert any("Cabeçalho" in (i.location or "") for i in audit.issues)


# ------------------------------------------------------------------ perfis


def test_perfil_aplica_cabecalho_rodape_fonte_e_valores(workspace: Workspace) -> None:
    ts = TemplateService(workspace.ctx)
    logo = make_logo(workspace.tmp / "b.png")
    profile = ts.save_profile(
        OrgProfileDTO(
            profile_id="ORGAO_TESTE",
            name="Órgão Teste",
            header_lines=[HeaderLineDTO(text="{instituicao|maiusculas}", bold=True)],
            footer_center="www.exemplo.gov.br",
            font_family="Calibri",
            accent_color="#8B0000",
            values={"instituicao": "Órgão de Teste", "cidade": "Cidade Teste/UF"},
        ),
        logos={"center": logo},
    )
    assert profile.center_logo_path and Path(profile.center_logo_path).is_file()
    assert "ORGAO_TESTE" in [p.profile_id for p in ts.list_profiles()]
    doc = ts.create_document(
        workspace.project.id,
        "RESULTADO_BRASAO_CENTRO_V1",
        table_ids=[workspace.table.id],
        title="R",
        profile_id="ORGAO_TESTE",
    )
    header = next(b for b in doc.blocks if b.block_type == BlockType.HEADER)
    footer = next(b for b in doc.blocks if b.block_type == BlockType.FOOTER)
    table = next(b for b in doc.blocks if b.block_type == BlockType.TABLE)
    sig = next(b for b in doc.blocks if b.block_type == BlockType.SIGNATURE)
    assert header.content["lines"][0]["text"] == "ÓRGÃO DE TESTE"
    assert header.content["center_logo_path"] == profile.center_logo_path
    assert footer.content["center_text"] == "www.exemplo.gov.br"
    assert table.content["header_background"] == "#8B0000"
    assert sig.content["place_date"].startswith("Cidade Teste/UF,")
    assert doc.page_config.font_family == "Calibri"
    result = ExportService(workspace.ctx).export_document(doc.id, ExportFormat.PDF)
    assert result.integrity_status in OK
    assert ts.delete_profile("ORGAO_TESTE")
    assert {p.profile_id for p in ts.list_profiles()} == {"IDIB_PADRAO", "IDECAN_PADRAO"}


def test_perfil_a_partir_de_docx(workspace: Workspace) -> None:
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    ref = docx.Document()
    header = ref.sections[0].header
    p = header.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(str(make_logo(workspace.tmp / "x.png")))
    line = header.add_paragraph()
    line.add_run("SECRETARIA FICTÍCIA DE EXEMPLO").bold = True
    header.add_paragraph("Comissão Organizadora")
    ref.sections[0].footer.paragraphs[0].text = "www.exemplo.gov.br"
    path = workspace.tmp / "referencia.docx"
    ref.save(path)
    profile = TemplateService(workspace.ctx).profile_from_docx(path)
    assert profile.header_layout == HeaderLayout.CENTER_STACK
    assert [line.text for line in profile.header_lines] == [
        "SECRETARIA FICTÍCIA DE EXEMPLO",
        "Comissão Organizadora",
    ]
    assert profile.header_lines[0].bold and not profile.header_lines[1].bold
    assert profile.center_logo_path is not None
    assert profile.footer_center == "www.exemplo.gov.br"


# ------------------------------------------------------- tabela digitada


def test_tabela_digitada_preserva_texto_e_e_auditada(workspace: Workspace) -> None:
    table = ImportService(workspace.ctx).create_typed_table(
        workspace.project.id,
        "Gabarito",
        ["QUESTÃO", "RESPOSTA"],
        [["001", "A"], ["002", "=SOMA(A1)"], ["003", "Anulada; ver nota"], ["", ""]],
    )
    assert table.row_count == 3 and table.headers == ["QUESTÃO", "RESPOSTA"]
    page = ImportService(workspace.ctx).get_table_page(table.id, offset=0, limit=10, search="")
    values = [[c.display_text for c in r.cells] for r in page.rows]
    assert values == [["001", "A"], ["002", "=SOMA(A1)"], ["003", "Anulada; ver nota"]]
    doc = TemplateService(workspace.ctx).create_document(
        workspace.project.id, "GABARITO_V1", table_ids=[table.id], title="G"
    )
    for fmt in ExportFormat:
        result = ExportService(workspace.ctx).export_document(doc.id, fmt)
        assert result.integrity_status in OK, result.audit_issues
    with pytest.raises(PadronizaError):
        ImportService(workspace.ctx).create_typed_table(workspace.project.id, "x", ["A"], [])


def test_bloco_inserido_depois_do_selecionado(workspace: Workspace) -> None:
    ts = TemplateService(workspace.ctx)
    doc = ts.create_document(workspace.project.id, "COMUNICADO_V1", table_ids=[], title="C")
    first_text = next(b for b in sorted(doc.blocks, key=lambda b: b.order)
                      if b.block_type == BlockType.TEXT)  # fmt: skip
    updated = DocumentService(workspace.ctx).add_block(
        doc.id, BlockType.PAGE_BREAK, {}, after_block_id=first_text.id
    )
    ordered = sorted(updated.blocks, key=lambda b: b.order)
    idx = next(i for i, b in enumerate(ordered) if b.id == first_text.id)
    assert ordered[idx + 1].block_type == BlockType.PAGE_BREAK
    assert [b.order for b in ordered] == list(range(len(ordered)))


# ------------------------------------------------------------ padronização


def _source_docx(path: Path, logo: Path) -> Path:
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    d = docx.Document()
    d.sections[0].header.paragraphs[0].text = "CABEÇALHO ANTIGO"
    p = d.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run("EDITAL Nº 05/2026 - CONVOCAÇÃO").bold = True
    p = d.add_paragraph("A ")
    p.add_run("Prefeitura de Exemplo").bold = True
    p.add_run(", no uso de suas atribuições, ")
    p.add_run("convoca").italic = True
    p.add_run(" os candidatos.")
    d.add_paragraph("Primeiro item.", style="List Number")
    d.add_paragraph("Segundo item.", style="List Number")
    d.add_paragraph("a) alínea digitada;")
    d.add_paragraph("Texto com **asteriscos** e ____ linha.")
    t = d.add_table(rows=3, cols=2)
    for i, (a, b) in enumerate([("INSCRIÇÃO", "NOME"), ("00012345", "CANDIDATA FICTÍCIA"),
                                ("00099881", "CANDIDATO FICTÍCIO")]):  # fmt: skip
        t.cell(i, 0).text = a
        t.cell(i, 1).text = b
    d.add_paragraph().add_run().add_picture(str(logo))
    d.add_paragraph("Cidade, 10 de janeiro de 2026.")
    d.save(path)
    return path


def test_padronizar_docx_preserva_texto_numeracao_e_tabelas(workspace: Workspace) -> None:
    src = _source_docx(workspace.tmp / "original.docx", make_logo(workspace.tmp / "i.png"))
    service = StandardizeService(workspace.ctx)
    draft = service.analyze(src)
    texts = [i.text for i in draft.items if hasattr(i, "text")]
    assert "1. Primeiro item." in texts and "2. Segundo item." in texts
    assert draft.table_count == 1
    assert any("imagem" in w for w in draft.warnings)
    assert any("cabeçalho" in w.lower() for w in draft.warnings)
    doc = service.create_document(
        workspace.project.id, draft, template_id="DOCUMENTO_LIVRE_V1", title="Padronizado"
    )
    text_blocks = [b for b in doc.blocks if b.block_type == BlockType.TEXT]
    literal = next(b for b in text_blocks if "asteriscos" in b.content["text"])
    assert literal.content["markup"] is False
    rich = next(b for b in text_blocks if "Prefeitura" in b.content["text"])
    assert "**Prefeitura de Exemplo**" in rich.content["text"]
    assert "~~convoca~~" in rich.content["text"]
    for fmt in ExportFormat:
        result = ExportService(workspace.ctx).export_document(doc.id, fmt)
        assert result.integrity_status == "APROVADO", result.audit_issues
    pdf = ExportService(workspace.ctx).export_document(doc.id, ExportFormat.PDF).path
    with pymupdf.open(pdf) as rendered:
        page_text = rendered[0].get_text()
    assert "Texto com **asteriscos** e ____ linha." in page_text
    assert "00012345" in page_text and "CABEÇALHO ANTIGO" not in page_text

    # Alteração depois da importação vira ressalva, com o trecho alterado.
    DocumentService(workspace.ctx).update_block(
        doc.id,
        rich.id,
        content={
            **rich.content,
            "text": rich.content["text"].replace("convoca", "CONVOCA"),
        },
    )
    result = ExportService(workspace.ctx).export_document(doc.id, ExportFormat.PDF)
    assert result.integrity_status == "APROVADO_COM_RESSALVAS"
    assert any("alterado em relação ao original" in i for i in result.audit_issues)
    DocumentService(workspace.ctx).update_block(doc.id, literal.id, is_visible=False)
    result = ExportService(workspace.ctx).export_document(doc.id, ExportFormat.DOCX)
    assert any("ocultado" in i for i in result.audit_issues)


def test_padronizar_txt_e_pdf(workspace: Workspace) -> None:
    txt = workspace.tmp / "aviso.txt"
    txt.write_text(
        "AVISO\n\nA Comissão torna público que\na prova será adiada.\n\n1. Novo prazo: 10 dias.\n",
        encoding="utf-8",
    )
    service = StandardizeService(workspace.ctx)
    draft = service.analyze(txt)
    assert [getattr(i, "text", "") for i in draft.items] == [
        "AVISO",
        "A Comissão torna público que a prova será adiada.",
        "1. Novo prazo: 10 dias.",
    ]
    doc = service.create_document(
        workspace.project.id, draft, template_id="COMUNICADO_V1", title="Aviso"
    )
    result = ExportService(workspace.ctx).export_document(doc.id, ExportFormat.PDF)
    assert result.integrity_status == "APROVADO", result.audit_issues

    # PDF com texto: o exportado do próprio aviso volta a ser padronizado.
    draft_pdf = service.analyze(result.path)
    words = " ".join(getattr(i, "text", "") for i in draft_pdf.items)
    assert "A Comissão torna público que a prova será adiada." in words
    assert any("PDF" in w for w in draft_pdf.warnings)


def test_padronizar_formato_nao_suportado(workspace: Workspace) -> None:
    path = workspace.tmp / "planilha.xlsx"
    openpyxl.Workbook().save(path)
    with pytest.raises(PadronizaError):
        StandardizeService(workspace.ctx).analyze(path)


# --------------------------------------------------------------------- telas


def test_telas_de_perfil_tabela_digitada_e_blocos(qapp: QApplication, workspace: Workspace) -> None:
    from padroniza.ui.dialogs.profile_dialog import ProfileDialog
    from padroniza.ui.dialogs.standardize_dialog import StandardizeDialog
    from padroniza.ui.dialogs.typed_table_dialog import TypedTableDialog
    from padroniza.ui.widgets.block_editor import BlockEditor

    ts = TemplateService(workspace.ctx)
    dialog = ProfileDialog(None, ts)
    dialog._name.setText("Perfil de Tela")
    dialog._refresh_preview()
    assert dialog._preview.pixmap() is not None and not dialog._preview.pixmap().isNull()
    dialog._save()
    assert dialog.saved is not None and dialog.saved.profile_id == "PERFIL_DE_TELA"

    typed = TypedTableDialog(None)
    typed._grid.setRowCount(3)
    from PySide6.QtWidgets import QTableWidgetItem

    typed._grid.setItem(1, 0, QTableWidgetItem("Inscrições"))
    typed._grid.setItem(1, 1, QTableWidgetItem("01/02/2026"))
    headers, rows = typed.table_values()
    assert headers == ["ETAPA", "DATA"] and rows == [["Inscrições", "01/02/2026"]]

    doc = ts.create_document(workspace.project.id, "ATA_V1", table_ids=[], title="A")
    editor = BlockEditor(list_tables=lambda: [])
    sig = next(b for b in doc.blocks if b.block_type == BlockType.SIGNATURE)
    editor.edit(sig)
    collected = editor.collect()
    assert collected["columns"] == 2 and len(collected["signers"]) == 2
    header = next(b for b in doc.blocks if b.block_type == BlockType.HEADER)
    editor.edit(header)
    content = editor.collect()
    assert content["layout"] == "brasao_centro" and content["lines"]
    text = next(b for b in doc.blocks if b.block_type == BlockType.TEXT)
    editor.edit(text)
    assert editor.collect()["text"] == text.content["text"]

    src = workspace.tmp / "s.docx"
    d = docx.Document()
    d.add_paragraph("Parágrafo único.")
    d.save(src)
    std = StandardizeDialog(
        None, project_id=workspace.project.id, service=StandardizeService(workspace.ctx),
        templates=ts,
    )  # fmt: skip
    std.load(src)
    std._create()
    assert std.created is not None


def test_texto_efetivo_com_anexo_em_duas_linhas() -> None:
    from padroniza.core.contracts import TextBlockContentDTO

    content = TextBlockContentDTO(text="QUADRO DE VAGAS", numbering="anexo")
    assert effective_text(content, "ANEXO I", {}) == "ANEXO I\nQUADRO DE VAGAS"
