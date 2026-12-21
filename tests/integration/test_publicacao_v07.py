"""v0.7: escolha de colunas, correções autorizadas, relatório de conferência e editor."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import docx
import pymupdf
import pytest
from openpyxl import load_workbook
from tests.conftest import Workspace

from padroniza.config import AppSettings
from padroniza.config import settings as settings_module
from padroniza.core.contracts import BlockType, IntegrityStatus
from padroniza.core.exceptions import DataIntegrityError
from padroniza.exporters import ExportFormat
from padroniza.services import ExportService, ImportService, IntegrityService, TemplateService
from padroniza.templates import CRUZETA_IDIB_RESULTADOS_V1

pytestmark = pytest.mark.integration


def _doc(ws: Workspace, visible: list[int] | None, labels: dict[int, str] | None = None) -> str:
    doc = TemplateService(ws.ctx).create_document(
        ws.project.id,
        CRUZETA_IDIB_RESULTADOS_V1.template_id,
        table_ids=[ws.table.id],
        title="Publicação",
        table_options=[{"visible_columns": visible, "column_labels": labels or {}}],
    )
    return doc.id


def _first_row_id(ws: Workspace, row: int = 0) -> str:
    page = ImportService(ws.ctx).get_table_page(ws.table.id, offset=0, limit=row + 1)
    return page.rows[row].row_id


# -------------------------------------------------------- escolha de colunas


def test_somente_colunas_escolhidas_saem_na_ordem_e_com_novo_titulo(workspace: Workspace) -> None:
    doc_id = _doc(workspace, [1, 2, 4], {4: "NOTA FINAL"})
    service = ExportService(workspace.ctx)

    xlsx = service.export_document(doc_id, ExportFormat.XLSX)
    assert xlsx.integrity_status == IntegrityStatus.APPROVED.value
    ws = load_workbook(xlsx.path).worksheets[0]
    assert [c.value for c in ws[1]] == ["INSCRIÇÃO", "NOME DO CANDIDATO(A)", "NOTA FINAL"]
    assert ws["A2"].value == "00000001"

    out = service.export_document(doc_id, ExportFormat.DOCX)
    table = docx.Document(str(out.path)).tables[0]
    assert [c.text for c in table.rows[0].cells] == [
        "INSCRIÇÃO",
        "NOME DO CANDIDATO(A)",
        "NOTA FINAL",
    ]

    pdf = service.export_document(doc_id, ExportFormat.PDF)
    assert pdf.integrity_status == IntegrityStatus.APPROVED.value
    header = pymupdf.open(pdf.path)[0].find_tables().tables[0].extract()[0]
    assert header == ["INSCRIÇÃO", "NOME DO CANDIDATO(A)", "NOTA FINAL"]
    assert any("não publicada" in m for m in pdf.audit_issues)


def test_reordenar_colunas_muda_apenas_a_apresentacao(workspace: Workspace) -> None:
    doc_id = _doc(workspace, [2, 1, 0])
    result = ExportService(workspace.ctx).export_document(doc_id, ExportFormat.XLSX)
    ws = load_workbook(result.path).worksheets[0]
    assert [c.value for c in ws[1]] == ["NOME DO CANDIDATO(A)", "INSCRIÇÃO", "CLASS."]
    assert result.integrity_status == IntegrityStatus.APPROVED.value


# ------------------------------------------------------- correções na Camada B


def test_correcao_autorizada_aparece_no_relatorio(workspace: Workspace) -> None:
    IntegrityService(workspace.ctx).edit_cell(
        workspace.table.id,
        _first_row_id(workspace, 4),
        2,
        "CANDIDATO FICTÍCIO 5 DE AÇÃO ÚNICA JÚNIOR",
        reason="Nome corrigido conforme requerimento nº 12/2026",
    )
    doc_id = _doc(workspace, None)
    result = ExportService(workspace.ctx).export_document(doc_id, ExportFormat.PDF)
    assert result.integrity_status == IntegrityStatus.APPROVED_WITH_WARNINGS.value
    assert "JÚNIOR" in pymupdf.open(result.path).get_page_text(0)
    assert result.report_path is not None and result.report_path.is_file()
    report_text = "".join(page.get_text() for page in pymupdf.open(result.report_path))
    assert "APROVADO COM RESSALVAS" in report_text
    assert "requerimento nº 12/2026" in report_text
    assert result.sha256[:16] in report_text


def test_alteracao_sem_autorizacao_reprova(workspace: Workspace) -> None:
    IntegrityService(workspace.ctx).edit_cell(
        workspace.table.id,
        _first_row_id(workspace),
        1,
        "1",
        reason="Teste de adulteração",
        authorized=False,
    )
    doc_id = _doc(workspace, None)
    result = ExportService(workspace.ctx).export_document(doc_id, ExportFormat.XLSX)
    assert result.integrity_status == IntegrityStatus.REJECTED.value
    assert result.path.stem.endswith("_REPROVADO")
    assert any("SEM autorização" in m for m in result.audit_issues)


def test_correcao_exige_motivo(workspace: Workspace) -> None:
    with pytest.raises(DataIntegrityError):
        IntegrityService(workspace.ctx).edit_cell(
            workspace.table.id, _first_row_id(workspace), 2, "X", reason="  "
        )


# ------------------------------------------------- relatório de conferência


def test_relatorio_pdf_identifica_responsavel_e_nao_sobrescreve(workspace: Workspace) -> None:
    doc_id = _doc(workspace, [0, 1, 2])
    service = ExportService(workspace.ctx)
    result = service.export_document(doc_id, ExportFormat.DOCX, actor="Maria Revisora")
    assert result.report_path is not None
    assert result.report_path.name == f"{result.path.stem}_conferencia.pdf"
    text = "".join(p.get_text() for p in pymupdf.open(result.report_path))
    assert "Maria Revisora" in text and "NOTA" in text and "Colunas não publicadas" in text
    again = service.write_report_pdf(result.export_job_id or "")
    assert again != result.report_path and again.is_file()


# ------------------------------------------------------------- configuração


def test_dados_ficam_na_pasta_do_usuario_quando_instalado(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert settings_module._detect_default_root() == tmp_path / "PADRONIZA"
    monkeypatch.delenv("LOCALAPPDATA")
    assert AppSettings(operator_name="Fulano").operator_name == "Fulano"
    assert os.environ.get("LOCALAPPDATA") is None


# ------------------------------------------------------------ editor (Qt)


def test_editor_de_blocos_salva_colunas_e_estilos(workspace: Workspace) -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from padroniza.services import DocumentService
    from padroniza.ui.widgets.block_editor import BlockEditor

    app = QApplication.instance() or QApplication([])
    doc_id = _doc(workspace, None)
    document = ExportService(workspace.ctx).load_document(doc_id)
    block = next(b for b in document.blocks if b.block_type == BlockType.TABLE)

    editor = BlockEditor(
        list_tables=lambda: ImportService(workspace.ctx).list_tables(workspace.project.id)
    )
    editor.edit(block)
    assert editor._picker is not None
    picker_list = editor._picker._list
    for i in range(picker_list.count()):
        item = picker_list.item(i)
        if item.text() == "LP":
            item.setCheckState(Qt.CheckState.Unchecked)
        if item.text() == "NOTA":
            item.setText("NOTA FINAL")
    content = editor.collect()
    assert content["visible_columns"] == [0, 1, 2, 4, 5]
    assert content["column_labels"] == {"4": "NOTA FINAL"}
    assert content["header_background"] == "#595959"

    DocumentService(workspace.ctx).update_block(doc_id, block.id, content=content)
    result = ExportService(workspace.ctx).export_document(doc_id, ExportFormat.XLSX)
    ws = load_workbook(result.path).worksheets[0]
    assert "LP" not in [c.value for c in ws[1]] and "NOTA FINAL" in [c.value for c in ws[1]]
    assert app is not None
