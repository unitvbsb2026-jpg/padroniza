"""OCR local (Tesseract) para imagens e PDFs escaneados."""

from __future__ import annotations

from pathlib import Path

import pymupdf
import pytest
from tests.conftest import SAMPLE_HEADERS, Workspace

from padroniza.core.contracts import ImportFormat, ImportOptions
from padroniza.exporters import ExportFormat
from padroniza.importers import create_default_registry
from padroniza.importers.ocr import ocr_status
from padroniza.services import ExportService, TemplateService
from padroniza.templates import CRUZETA_IDIB_RESULTADOS_V1

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not ocr_status()[0], reason="Tesseract com idioma 'por' indisponível"),
]


def _exported_pdf(ws: Workspace) -> Path:
    doc = TemplateService(ws.ctx).create_document(
        ws.project.id,
        CRUZETA_IDIB_RESULTADOS_V1.template_id,
        table_ids=[ws.table.id],
        title="Para OCR",
    )
    return ExportService(ws.ctx).export_document(doc.id, ExportFormat.PDF).path


def _scan(pdf_path: Path, target: Path, pages: int) -> Path:
    """Cria um PDF só de imagem (como um documento escaneado)."""
    src = pymupdf.open(pdf_path)
    out = pymupdf.open()
    for i in range(min(pages, src.page_count)):
        pix = src[i].get_pixmap(dpi=200, alpha=False)
        page = out.new_page(width=src[i].rect.width, height=src[i].rect.height)
        page.insert_image(page.rect, pixmap=pix)
    out.save(target)
    return target


def _values(table: object) -> list[list[str | None]]:
    return [[c.raw_text for c in row] for row in table.rows]  # type: ignore[attr-defined]


def test_pdf_escaneado_e_lido_por_ocr_com_confianca(workspace: Workspace) -> None:
    scanned = _scan(_exported_pdf(workspace), workspace.tmp / "escaneado.pdf", pages=2)
    registry = create_default_registry()
    dataset = registry.get(ImportFormat.PDF).read(
        scanned, ImportOptions(), detected_format=ImportFormat.PDF
    )
    assert dataset.parameters_used.get("ocr") is True
    assert any(i.code == "OCR_REVIEW_REQUIRED" for i in dataset.issues)
    rows: list[list[str | None]] = []
    for table in dataset.tables:
        assert table.headers == SAMPLE_HEADERS
        assert table.metadata["ocr_grid"] is True
        rows.extend(_values(table))
        for row in table.rows:
            for cell in row:
                if cell.raw_text is not None:
                    assert cell.extraction_confidence is not None
    expected = workspace.rows[: len(rows)]
    assert len(rows) > 20
    total = sum(len(r) for r in expected)
    wrong = sum(
        1 for er, ar in zip(expected, rows, strict=True) for e, a in zip(er, ar, strict=True)
        if (e or "") != (a or "")
    )  # fmt: skip
    assert wrong / total < 0.02, f"{wrong} de {total} células diferentes"


def test_imagem_de_tabela_e_importada(workspace: Workspace) -> None:
    pdf = pymupdf.open(_exported_pdf(workspace))
    image_path = workspace.tmp / "tabela.png"
    pdf[0].get_pixmap(dpi=200, alpha=False).save(image_path)
    pdf.close()
    dataset = (
        create_default_registry()
        .get(ImportFormat.IMAGE)
        .read(image_path, ImportOptions(), detected_format=ImportFormat.IMAGE)
    )
    assert len(dataset.tables) == 1
    table = dataset.tables[0]
    assert table.headers == SAMPLE_HEADERS
    values = _values(table)
    assert values[0][1] == "00000001"
    assert values[0][2] == "CANDIDATO FICTÍCIO 1 DE AÇÃO ÚNICA"
