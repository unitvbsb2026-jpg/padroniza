"""Biblioteca de modelos e modelo Cruzeta (Fase 09)."""

from __future__ import annotations

import json
from pathlib import Path

import pymupdf
import pytest
from sqlalchemy import select
from tests.conftest import Workspace, make_logo

from padroniza.core.contracts import BlockType, IntegrityStatus, PageOrientation
from padroniza.core.exceptions import PersistenceError, SecurityError
from padroniza.data import UnitOfWork
from padroniza.data.models import TemplateModel
from padroniza.exporters import ExportFormat
from padroniza.services import ExportService, TemplateService
from padroniza.templates import (
    CRUZETA_IDIB_RESULTADOS_V1,
    TemplateRegistry,
    render_content,
    render_placeholders,
)

pytestmark = pytest.mark.integration

CRUZETA = CRUZETA_IDIB_RESULTADOS_V1.template_id


# ------------------------------------------------------------- placeholders


def test_variaveis_com_maiusculas_e_marcadores_de_pagina_preservados() -> None:
    values = {"edital_data": "08 de setembro de 2026", "cargo": "Guarda Civil"}
    text = "EDITAL DE {edital_data|maiusculas} - {cargo} - {pagina}/{total_paginas} {desconhecida}"
    assert render_placeholders(text, values) == (
        "EDITAL DE 08 DE SETEMBRO DE 2026 - Guarda Civil - {pagina}/{total_paginas} {desconhecida}"
    )
    nested = render_content({"a": ["{cargo}"], "b": 3}, values)
    assert nested == {"a": ["Guarda Civil"], "b": 3}


def test_biblioteca_salva_versiona_e_protege_modelos_embutidos(tmp_path: Path) -> None:
    registry = TemplateRegistry(tmp_path)
    copy = CRUZETA_IDIB_RESULTADOS_V1.model_copy(
        update={"template_id": "MEU_MODELO", "name": "Meu modelo", "is_builtin": False}
    )
    registry.save(copy)
    registry.save(copy)
    saved = registry.get("MEU_MODELO")
    assert saved is not None and saved.version == CRUZETA_IDIB_RESULTADOS_V1.version + 1
    with pytest.raises(PersistenceError):
        registry.save(CRUZETA_IDIB_RESULTADOS_V1)
    assert registry.delete(CRUZETA) is False
    (tmp_path / "QUEBRADO.json").write_text("{não é json", encoding="utf-8")
    ids = [t.template_id for t in registry.list_templates()]
    assert CRUZETA in ids and "MEU_MODELO" in ids
    assert ids[-1] == "MEU_MODELO"  # embutidos primeiro, depois os do usuário


# ------------------------------------------------------------- service


def _create(ws: Workspace, **logos: Path | None) -> tuple[TemplateService, str]:
    service = TemplateService(ws.ctx)
    document = service.create_document(
        ws.project.id,
        CRUZETA,
        table_ids=[ws.table.id],
        title="Resultado preliminar",
        values={"cargo": "Guarda Civil Municipal"},
        logos=logos,
    )
    return service, document.id


def test_documento_do_modelo_usa_dados_do_projeto_e_tabela(workspace: Workspace) -> None:
    left = make_logo(workspace.tmp / "prefeitura.png")
    right = make_logo(workspace.tmp / "banca.png", (300, 140), "#D4920F")
    service, doc_id = _create(workspace, left=left, right=right)
    document = ExportService(workspace.ctx).load_document(doc_id)

    assert document.page_config.orientation == PageOrientation.LANDSCAPE
    assert document.page_config.font_family == "Calibri"
    header = next(b for b in document.blocks if b.block_type == BlockType.HEADER)
    assert header.content["institution_name"].splitlines() == [
        "PREFEITURA MUNICIPAL DE EXEMPLO/RN",
        "CONCURSO PÚBLICO",
        "EDITAL Nº 01/2026, DE 10 DE JANEIRO DE 2026",
    ]
    stored_left = Path(header.content["left_logo_path"])
    assert stored_left.parent == service.assets_dir and stored_left.is_file()
    table = next(b for b in document.blocks if b.block_type == BlockType.TABLE)
    assert table.content["table_id"] == workspace.table.id
    intro = [b for b in document.blocks if b.block_type == BlockType.TEXT][1]
    assert "**PREFEITURA MUNICIPAL DE EXEMPLO/RN**" in intro.content["text"]
    assert "{" not in intro.content["text"]

    with UnitOfWork(workspace.ctx.session_factory) as uow:
        assert uow._session is not None
        snapshot = uow._session.scalar(select(TemplateModel).where(TemplateModel.code == CRUZETA))
    assert snapshot is not None and document.template_id == snapshot.id


def test_pdf_do_modelo_cruzeta_e_aprovado_e_tem_identidade_visual(workspace: Workspace) -> None:
    left = make_logo(workspace.tmp / "prefeitura.png")
    right = make_logo(workspace.tmp / "banca.png", (300, 140), "#D4920F")
    _service, doc_id = _create(workspace, left=left, right=right)
    result = ExportService(workspace.ctx).export_document(doc_id, ExportFormat.PDF)
    assert result.integrity_status == IntegrityStatus.APPROVED.value

    pdf = pymupdf.open(result.path)
    first = pdf[0]
    assert first.rect.width > first.rect.height  # paisagem
    assert len(first.get_images()) == 2  # dois logotipos
    text = first.get_text()
    assert "EDITAL Nº 01/2026, DE 10 DE JANEIRO DE 2026" in text
    assert f"1/{pdf.page_count}" in text
    fonts = {f[3] for f in first.get_fonts()}
    assert any("Calibri" in f or "Carlito" in f for f in fonts)
    last = pdf[pdf.page_count - 1].get_text()
    assert "RESPONSÁVEL FICTÍCIO" in last
    pdf.close()


def test_docx_do_modelo_reaproveita_logotipos_extraidos(workspace: Workspace) -> None:
    left = make_logo(workspace.tmp / "prefeitura.png")
    right = make_logo(workspace.tmp / "banca.png", (300, 140), "#D4920F")
    service, doc_id = _create(workspace, left=left, right=right)
    result = ExportService(workspace.ctx).export_document(doc_id, ExportFormat.DOCX)
    assert result.integrity_status == IntegrityStatus.APPROVED.value
    extracted = service.extract_logos_from_docx(result.path)
    assert [p.read_bytes() for p in extracted] == [left.read_bytes(), right.read_bytes()]


def test_logotipo_invalido_e_recusado(workspace: Workspace) -> None:
    fake = workspace.tmp / "logo.png"
    fake.write_bytes(b"isto nao e uma imagem")
    with pytest.raises(SecurityError):
        _create(workspace, left=fake)


def test_salvar_documento_como_modelo_e_reutilizar(workspace: Workspace) -> None:
    service, doc_id = _create(workspace)
    template = service.save_document_as_template(
        doc_id, template_id="RESULTADO_PROPRIO", name="Resultado próprio"
    )
    assert all(
        b.content["table_id"] == "{tabela}"
        for b in template.blocks
        if b.block_type == BlockType.TABLE
    )
    exported = service.export_template("RESULTADO_PROPRIO", workspace.tmp / "modelo.json")
    assert json.loads(exported.read_text(encoding="utf-8"))["template_id"] == "RESULTADO_PROPRIO"
    again = service.create_document(
        workspace.project.id,
        "RESULTADO_PROPRIO",
        table_ids=[workspace.table.id],
        title="Cópia",
    )
    result = ExportService(workspace.ctx).export_document(again.id, ExportFormat.XLSX)
    assert result.approved


def test_modelo_exige_tabela_do_proprio_projeto(workspace: Workspace) -> None:
    service = TemplateService(workspace.ctx)
    with pytest.raises(PersistenceError):
        service.create_document(workspace.project.id, CRUZETA, table_ids=[], title="X")
