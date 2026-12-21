"""v0.10: modelos prontos no padrão IDIB e IDECAN, perfis prontos, recuo pendurado,
incisos e leitura de cabeçalho/logotipos de PDFs publicados."""

from __future__ import annotations

import os

import docx
import pymupdf
import pytest
from PySide6.QtWidgets import QApplication
from tests.conftest import Workspace, make_logo

from padroniza.core.contracts import BlockType, HeaderLayout
from padroniza.exporters import ExportFormat
from padroniza.rendering import compute_numbering
from padroniza.services import ExportService, TemplateService
from padroniza.templates import LIBRARY_TEMPLATES

pytestmark = pytest.mark.integration


@pytest.fixture()
def qapp() -> QApplication:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    return app if isinstance(app, QApplication) else QApplication([])


def _ids(prefix: str) -> set[str]:
    return {t.template_id for t in LIBRARY_TEMPLATES if t.template_id.startswith(prefix)}


def test_catalogo_tem_os_mesmos_tipos_nas_tres_familias() -> None:
    idib = {i.removeprefix("IDIB_") for i in _ids("IDIB_")}
    idecan = {i.removeprefix("IDECAN_") for i in _ids("IDECAN_")}
    assert len(idib) >= 25 and idib == idecan
    generic = {t.template_id for t in LIBRARY_TEMPLATES} - _ids("IDIB_") - _ids("IDECAN_")
    assert idib <= generic
    for wanted in (
        "HETEROIDENTIFICACAO_V1",
        "PERICIA_PCD_V1",
        "LOCAL_PROVA_V1",
        "TAF_V1",
        "CUMPRIMENTO_JUDICIAL_V1",
        "RETIFICACAO_CRONOGRAMA_V1",
        "INSCRICOES_V1",
        "PRORROGACAO_VALIDADE_V1",
        "CONVOCACAO_POSSE_V1",
    ):
        assert wanted in idib


def _banca_pdf(workspace: Workspace, template_id: str) -> tuple[object, object]:
    org = make_logo(workspace.tmp / "org.png", (200, 240), "#1F4E79")
    banca = make_logo(workspace.tmp / "banca.png", (420, 110), "#2498D3")
    ts = TemplateService(workspace.ctx)
    template = ts.get_template(template_id)
    doc = ts.create_document(
        workspace.project.id,
        template_id,
        table_ids=[workspace.table.id] * template.table_block_count,
        title="Banca",
        logos={"left": org, "right": banca},
    )
    return doc, ExportService(workspace.ctx)


def test_padrao_idib_recuo_pendurado_e_aprovado(workspace: Workspace) -> None:
    doc, service = _banca_pdf(workspace, "IDIB_EDITAL_ABERTURA_V1")
    results = {fmt: service.export_document(doc.id, fmt) for fmt in ExportFormat}  # type: ignore[attr-defined]
    for fmt, result in results.items():
        assert result.integrity_status == "APROVADO", (fmt, result.audit_issues)
    pdf = results[ExportFormat.PDF].path
    with pymupdf.open(pdf) as rendered:
        page = rendered[0]
        words = page.get_text("words")
        drawings = page.get_drawings()
        footer = page.get_text("text")
    number = next(w for w in words if w[4] == "1.1.")
    first = next(w for w in words if w[4] == "O" and abs(w[1] - number[1]) < 2)
    # Número em recuo de 10 mm e texto 10 mm depois dele (padrão IDIB).
    assert first[0] - number[0] == pytest.approx(10 * 72 / 25.4, abs=1.5)
    gold = [
        d
        for d in drawings
        if d.get("color") and tuple(round(c, 2) for c in d["color"]) == (0.83, 0.57, 0.06)
    ]
    assert gold, "linha dourada do cabeçalho IDIB"
    assert "Instituto de Desenvolvimento Institucional Brasileiro \u2013 IDIB" in footer
    assert "Página 1 de" in footer

    out = docx.Document(str(results[ExportFormat.DOCX].path))
    item = next(p for p in out.paragraphs if p.text.startswith("1.1.\t"))
    assert item.paragraph_format.first_line_indent < 0
    assert item.paragraph_format.left_indent > 0


def test_padrao_idecan_incisos_e_convocados(workspace: Workspace) -> None:
    doc, service = _banca_pdf(workspace, "IDECAN_HETEROIDENTIFICACAO_V1")
    labels = compute_numbering(doc.blocks, doc.page_config.item_number_format).labels  # type: ignore[attr-defined]
    assert {"I.", "II."} <= set(labels.values())
    assert "1.1." in labels.values() and "ANEXO I" in labels.values()
    for fmt in ExportFormat:
        result = service.export_document(doc.id, fmt)  # type: ignore[attr-defined]
        assert result.integrity_status == "APROVADO", (fmt, result.audit_issues)


def test_perfis_prontos_das_bancas(workspace: Workspace) -> None:
    ts = TemplateService(workspace.ctx)
    ids = {p.profile_id for p in ts.list_profiles()}
    assert {"IDIB_PADRAO", "IDECAN_PADRAO"} <= ids
    idecan = ts.get_profile("IDECAN_PADRAO")
    assert idecan.header_layout == HeaderLayout.SIDES and idecan.rule_color == "#2498D3"
    # Editar um perfil pronto salva uma cópia do usuário com os logotipos.
    logo = make_logo(workspace.tmp / "l.png")
    edited = ts.save_profile(idecan, logos={"left": logo, "right": logo})
    assert ts.get_profile("IDECAN_PADRAO").left_logo_path == edited.left_logo_path
    assert ts.delete_profile("IDECAN_PADRAO")  # remove só a cópia do usuário
    assert ts.get_profile("IDECAN_PADRAO").left_logo_path is None
    assert ts.delete_profile("IDECAN_PADRAO") is False  # o pronto não é apagado

    doc = ts.create_document(
        workspace.project.id, "COMUNICADO_V1", table_ids=[], title="C", profile_id="IDIB_PADRAO"
    )
    footer = next(b for b in doc.blocks if b.block_type == BlockType.FOOTER)
    assert "IDIB" in footer.content["institution_name"]
    result = ExportService(workspace.ctx).export_document(doc.id, ExportFormat.PDF)
    assert result.integrity_status == "APROVADO", result.audit_issues


def test_perfil_e_logotipos_a_partir_de_pdf_publicado(workspace: Workspace) -> None:
    doc, service = _banca_pdf(workspace, "IDECAN_COMUNICADO_V1")
    pdf = service.export_document(doc.id, ExportFormat.PDF).path  # type: ignore[attr-defined]
    ts = TemplateService(workspace.ctx)
    logos = ts.extract_logos_from_reference(pdf)
    assert len(logos) == 2  # órgão à esquerda, banca à direita
    profile = ts.profile_from_reference(pdf)
    assert profile.header_layout == HeaderLayout.SIDES
    assert profile.rule_color == "#2498D3" and profile.show_rule_line
    assert profile.font_family == "Calibri"
    assert profile.header_lines[0].text == "PREFEITURA MUNICIPAL DE EXEMPLO/RN"
    assert profile.header_lines[0].bold and profile.header_lines[0].font_size_pt == 8.0
    assert "IDECAN" in profile.footer_left
    assert profile.left_logo_path and profile.right_logo_path


def test_filtro_por_padrao_na_criacao(qapp: QApplication, workspace: Workspace) -> None:
    from padroniza.services import ImportService
    from padroniza.ui.dialogs.template_dialog import NewFromTemplateDialog

    dialog = NewFromTemplateDialog(
        None,
        project_id=workspace.project.id,
        template_service=TemplateService(workspace.ctx),
        import_service=ImportService(workspace.ctx),
    )
    dialog._style_combo.setCurrentIndex(dialog._style_combo.findData("IDIB_"))
    ids = {dialog._template_combo.itemData(i) for i in range(dialog._template_combo.count())}
    assert ids == _ids("IDIB_")
    dialog._style_combo.setCurrentIndex(dialog._style_combo.findData(""))
    generic = {dialog._template_combo.itemData(i) for i in range(dialog._template_combo.count())}
    assert "EDITAL_ABERTURA_V1" in generic and not any(i.startswith("IDIB_") for i in generic)


def test_icone_do_programa(qapp: QApplication) -> None:
    from pathlib import Path

    from PIL import Image

    from padroniza.ui.app import ICON_DIR, app_icon

    icon = app_icon()
    assert not icon.isNull()
    assert not icon.pixmap(32, 32).isNull()
    ico = Image.open(Path(ICON_DIR) / "padroniza.ico")
    assert {(16, 16), (32, 32), (48, 48), (256, 256)} <= set(ico.info["sizes"])
    build = (Path(__file__).resolve().parents[2] / "scripts" / "build_windows.py").read_text(
        encoding="utf-8"
    )
    assert "--icon=" in build and "--version-file=" in build
    iss = (Path(__file__).resolve().parents[2] / "installer" / "padroniza.iss").read_text(
        encoding="utf-8"
    )
    assert "SetupIconFile=" in iss and "AppUserModelID" in iss
