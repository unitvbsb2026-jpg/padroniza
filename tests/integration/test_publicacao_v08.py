"""v0.8: um resultado por cargo, filtro de linhas, legenda, quebra de página,
PDF/A, exportação em lote, revisão do OCR, backup automático e PDF em paralelo."""

from __future__ import annotations

import os
import time
from pathlib import Path

import openpyxl
import pikepdf
import pymupdf
import pytest
from PySide6.QtWidgets import QApplication
from tests.conftest import SAMPLE_HEADERS, Workspace

from padroniza.core.contracts import BlockType, DataLayer, ImportOptions
from padroniza.core.exceptions import PadronizaError
from padroniza.exporters import ExportFormat
from padroniza.services import (
    DocumentService,
    ExportService,
    ImportService,
    ProjectService,
    TemplateService,
)
from padroniza.templates import CRUZETA_IDIB_RESULTADOS_V1

pytestmark = pytest.mark.integration

RESULT_COL = SAMPLE_HEADERS.index("RESULTADO")
TEMPLATE = CRUZETA_IDIB_RESULTADOS_V1.template_id


@pytest.fixture()
def qapp() -> QApplication:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    return app if isinstance(app, QApplication) else QApplication([])


def _pdf_text(path: Path) -> str:
    with pymupdf.open(path) as pdf:
        return "\n".join(page.get_text() for page in pdf)


def _sheet_rows(path: Path) -> list[list[object]]:
    book = openpyxl.load_workbook(path, read_only=True)
    try:
        sheet = book.worksheets[0]
        return [list(r) for r in sheet.iter_rows(values_only=True)]
    finally:
        book.close()


# ------------------------------------------------------------------- grupos


def test_valores_do_grupo_com_contagem(workspace: Workspace) -> None:
    values = dict(TemplateService(workspace.ctx).group_values(workspace.table.id, RESULT_COL))
    assert values["Classificado"] == 3
    assert values["Não Classificado"] == 56
    assert values["=SOMA(A1:A3)"] == 1  # texto que parece fórmula continua sendo texto


def test_um_documento_por_grupo_publica_so_as_linhas_do_grupo(workspace: Workspace) -> None:
    docs = TemplateService(workspace.ctx).create_documents_by_group(
        workspace.project.id,
        TEMPLATE,
        table_id=workspace.table.id,
        group_column=RESULT_COL,
        groups=["Classificado", "Não Classificado"],
        title="Resultado",
    )
    assert [d.title for d in docs] == ["Resultado - Classificado", "Resultado - Não Classificado"]
    service = ExportService(workspace.ctx)
    first = service.export_document(docs[0].id, ExportFormat.XLSX)
    assert first.integrity_status in ("APROVADO", "APROVADO_COM_RESSALVAS")
    rows = _sheet_rows(first.path)
    inscricoes = [r[1] for r in rows if r and isinstance(r[1], str) and r[1].isdigit()]
    assert inscricoes == ["00000001", "00000002", "00000003"]  # zeros preservados
    second = service.export_document(docs[1].id, ExportFormat.PDF)
    assert second.integrity_status in ("APROVADO", "APROVADO_COM_RESSALVAS")
    text = _pdf_text(second.path)
    assert "00000004" in text and "00000001" not in text


def test_anexos_no_mesmo_documento(workspace: Workspace) -> None:
    doc = TemplateService(workspace.ctx).create_document(
        workspace.project.id,
        TEMPLATE,
        table_ids=[workspace.table.id],
        title="Resultado com anexos",
        sections=["Classificado", "Não Classificado"],
        group_column=RESULT_COL,
    )
    tables = [b for b in doc.blocks if b.block_type == BlockType.TABLE]
    assert len(tables) == 2
    assert [t.content["row_filter"]["values"] for t in tables] == [
        ["Classificado"],
        ["Não Classificado"],
    ]
    result = ExportService(workspace.ctx).export_document(doc.id, ExportFormat.PDF)
    assert result.integrity_status in ("APROVADO", "APROVADO_COM_RESSALVAS")
    assert result.row_counts and sum(result.row_counts.values()) == 59


# ---------------------------------------------------- legenda e quebra


def test_legenda_e_quebra_de_pagina(workspace: Workspace) -> None:
    ctx = workspace.ctx
    doc = TemplateService(ctx).create_document(
        workspace.project.id,
        TEMPLATE,
        table_ids=[workspace.table.id],
        title="Com legenda",
        table_options=[{"caption": "Legenda: LP - Língua Portuguesa (texto fictício)."}],
    )
    base = ExportService(ctx).export_document(doc.id, ExportFormat.PDF)
    assert "Legenda: LP - Língua Portuguesa" in _pdf_text(base.path)

    documents = DocumentService(ctx)
    first_table = min(b.order for b in doc.blocks if b.block_type == BlockType.TABLE)
    documents.add_block(doc.id, BlockType.PAGE_BREAK, {}, order=first_table)
    broken = ExportService(ctx).export_document(doc.id, ExportFormat.PDF)
    assert broken.integrity_status in ("APROVADO", "APROVADO_COM_RESSALVAS")
    assert (broken.page_count or 0) >= (base.page_count or 0)
    docx = ExportService(ctx).export_document(doc.id, ExportFormat.DOCX)
    assert docx.integrity_status in ("APROVADO", "APROVADO_COM_RESSALVAS")


# ------------------------------------------------------------- PDF/A e lote


def test_pdfa_tem_metadados_e_perfil_de_cor(workspace: Workspace) -> None:
    doc = TemplateService(workspace.ctx).create_document(
        workspace.project.id, TEMPLATE, table_ids=[workspace.table.id], title="Arquivo PDF-A"
    )
    result = ExportService(workspace.ctx).export_document(doc.id, ExportFormat.PDF, pdfa=True)
    assert result.integrity_status in ("APROVADO", "APROVADO_COM_RESSALVAS")
    with pikepdf.open(result.path) as pdf:
        meta = pdf.open_metadata()
        assert meta.get("pdfaid:part") == "2"
        assert meta.get("pdfaid:conformance") == "B"
        assert len(pdf.Root.OutputIntents) == 1
        assert "/ID" in pdf.trailer


def test_exportacao_em_lote_com_progresso(workspace: Workspace) -> None:
    templates = TemplateService(workspace.ctx)
    docs = [
        templates.create_document(
            workspace.project.id, TEMPLATE, table_ids=[workspace.table.id], title=f"Lote {i}"
        )
        for i in range(2)
    ]
    steps: list[tuple[int, int]] = []
    results = ExportService(workspace.ctx).export_batch(
        [d.id for d in docs],
        [ExportFormat.PDF, ExportFormat.XLSX],
        output_dir=workspace.tmp / "lote",
        progress=lambda done, total, _msg: steps.append((done, total)),
    )
    assert len(results) == 4
    assert all(r.approved for r in results)
    assert {r.document_id for r in results} == {d.id for d in docs}
    assert steps[-1] == (4, 4)


def test_exportacao_em_lote_cancelada(workspace: Workspace) -> None:
    doc = TemplateService(workspace.ctx).create_document(
        workspace.project.id, TEMPLATE, table_ids=[workspace.table.id], title="Cancelado"
    )
    results = ExportService(workspace.ctx).export_batch(
        [doc.id], [ExportFormat.PDF], output_dir=workspace.tmp / "c", cancelled=lambda: True
    )
    assert results == []


# ------------------------------------------------------------ revisão do OCR


def test_correcoes_do_ocr_ficam_registradas(workspace: Workspace) -> None:
    ocr = pytest.importorskip("padroniza.importers.ocr")
    if not ocr.ocr_status()[0]:
        pytest.skip("Tesseract com idioma 'por' indisponível")
    from tests.integration.test_ocr import _exported_pdf, _scan

    scanned = _scan(_exported_pdf(workspace), workspace.tmp / "esc.pdf", pages=1)
    service = ImportService(workspace.ctx)
    inspection, dataset = service.preview_file(scanned, ImportOptions())
    first = dataset.tables[0]
    old = first.rows[0][2].raw_text
    fix = {"table": 0, "row": 0, "col": 2, "old": old, "new": "NOME REVISADO", "confidence": 0.5}
    _session, tables = service.import_file(
        workspace.project.id,
        scanned,
        ImportOptions(),
        reviewed=(inspection, dataset),
        ocr_corrections=[fix],
    )
    working = next(t for t in tables if t.layer == DataLayer.WORKING)
    page = service.get_table_page(working.id, offset=0, limit=1, search="")
    cell = page.rows[0].cells[2]
    assert cell.display_text == "NOME REVISADO"
    assert cell.extraction_confidence == 1.0


def test_revisao_de_ocr_recusa_arquivo_trocado(workspace: Workspace, tmp_path: Path) -> None:
    service = ImportService(workspace.ctx)
    csv = tmp_path / "a.csv"
    csv.write_text("A;B\n001;x\n", encoding="utf-8")
    reviewed = service.preview_file(csv, ImportOptions())
    csv.write_text("A;B\n002;y\n", encoding="utf-8")  # trocado depois da revisão
    with pytest.raises(PadronizaError):
        service.import_file(workspace.project.id, csv, ImportOptions(), reviewed=reviewed)


def test_tela_de_revisao_libera_somente_apos_conferir(qapp: QApplication) -> None:
    from padroniza.core.contracts import CellValue, ImportedDataset, ImportedTable, ImportFormat
    from padroniza.ui.dialogs.ocr_review_dialog import OcrReviewDialog

    def cell(text: str, conf: float) -> CellValue:
        return CellValue.from_raw_text(text, source_ref="ocr").model_copy(
            update={"extraction_confidence": conf}
        )

    table = ImportedTable(
        source_name="Página 1 - OCR",
        headers=["INSCRIÇÃO", "NOME"],
        rows=[[cell("00000001", 0.99), cell("FULAN0", 0.40)]],
        original_row_count=1,
        column_count=2,
    )
    dialog = OcrReviewDialog(
        None, ImportedDataset(detected_format=ImportFormat.PDF, tables=[table])
    )
    assert not dialog._confirm.isEnabled()
    dialog._next_doubtful()
    assert dialog._confirm.isEnabled()
    dialog._grids[0].item(1, 1).setText("FULANO")
    dialog._accept()
    assert dialog.corrections == [
        {"table": 0, "row": 0, "col": 1, "old": "FULAN0", "new": "FULANO", "confidence": 0.40}
    ]


# ----------------------------------------------------------------- backup


def test_backup_automatico_diario_com_rotacao(workspace: Workspace) -> None:
    service = ProjectService(workspace.ctx)
    folder = workspace.ctx.paths.backups_dir
    assert service.auto_backup() is not None
    assert service.auto_backup() is None  # já existe um de hoje
    manual = service.create_backup(label="manual")
    for _ in range(4):
        for old in folder.glob("padroniza_automatico_*.db"):
            past = time.time() - 2 * 86400
            os.utime(old, (past, past))
        time.sleep(0.01)
        assert service.auto_backup(keep=3) is not None
    assert len(list(folder.glob("padroniza_automatico_*.db"))) == 3
    assert Path(manual.path).exists()  # o manual nunca é apagado


# ------------------------------------------------------- PDF grande em paralelo


def test_pdf_grande_em_paralelo_igual_ao_sequencial(tmp_path: Path) -> None:
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Table

    import padroniza.importers.pdf_importer as module

    rows = [["INSCRIÇÃO", "NOME"]] + [[f"{i:08d}", f"CANDIDATO {i}"] for i in range(1300)]
    path = tmp_path / "grande.pdf"
    grid = [("GRID", (0, 0), (-1, -1), 0.5, (0, 0, 0))]
    SimpleDocTemplate(str(path), pagesize=A4).build([Table(rows, repeatRows=1, style=grid)])
    with pymupdf.open(path) as pdf:
        pages = list(range(1, pdf.page_count + 1))
    assert len(pages) >= module._PARALLEL_MIN_PAGES
    parallel = module._extract_raw_tables(path, pages, None, None, len(pages))
    original = module._PARALLEL_MIN_PAGES
    try:
        module._PARALLEL_MIN_PAGES = 10**9
        sequential = module._extract_raw_tables(path, pages, None, None, len(pages))
    finally:
        module._PARALLEL_MIN_PAGES = original
    assert parallel == sequential
    assert sum(len(t[2]) for t in parallel) >= 1300


def test_ajuda_mostra_o_manual(qapp: QApplication) -> None:
    from padroniza.ui.dialogs.help_dialog import HelpDialog, load_manual

    manual = load_manual()
    assert "Um resultado por cargo" in manual
    repo_copy = Path(__file__).resolve().parents[2] / "docs" / "MANUAL_DO_USUARIO.md"
    assert repo_copy.read_text(encoding="utf-8") == manual
    dialog = HelpDialog()
    assert "Revisar OCR" in dialog.browser.toPlainText()
