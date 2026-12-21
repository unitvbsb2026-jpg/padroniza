"""Testes de integração de paginação e exportação (Fases 07 e 08).

Cada formato exportado é relido pelos importadores do próprio PADRONIZA e
comparado célula a célula com a Camada B: nenhum valor pode mudar, sumir ou
ganhar zeros, e células vazias devem continuar vazias.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import docx
import pytest
from docx.oxml.ns import qn
from openpyxl import load_workbook

from padroniza.bootstrap import bootstrap
from padroniza.config import AppSettings
from padroniza.core.contracts import (
    BlockType,
    DataLayer,
    DocumentCreateInput,
    ImportOptions,
    IntegrityStatus,
    PageConfigDTO,
    ProjectCreateInput,
)
from padroniza.core.exceptions import RenderingError
from padroniza.exporters import ExportFormat
from padroniza.services import (
    DocumentService,
    ExportService,
    ImportService,
    IntegrityService,
    ProjectService,
)

pytestmark = pytest.mark.integration

ROWS = 180
HEADERS = ["CLASS.", "INSCRIÇÃO", "NOME DO CANDIDATO(A)", "NOTA", "OBS"]


def _expected_rows() -> list[list[str | None]]:
    rows: list[list[str | None]] = []
    for i in range(1, ROWS + 1):
        obs: str | None = None
        if i == 7:
            obs = "=SOMA(A1:A3)"  # texto que não pode virar fórmula
        elif i % 25 == 0:
            obs = "ELIMINADO(A)"
        rows.append(
            [f"{i}º", f"{i:08d}", f"CANDIDATO FICTÍCIO {i} DE AÇÃO ÚNICA", f"{i % 10},50", obs]
        )
    return rows


def _close_ctx(ctx: Any) -> None:
    ctx.engine.dispose()
    for handler in list(ctx.logger.handlers):
        ctx.logger.removeHandler(handler)
        handler.close()


@pytest.fixture()
def setup(tmp_path: Path) -> Any:
    ctx = bootstrap(
        AppSettings(environment="test", root_dir=tmp_path, storage_dir=tmp_path / "storage")
    )
    try:
        project = ProjectService(ctx).create_project(ProjectCreateInput(name="Exportação"))
        csv_path = tmp_path / "resultado.csv"
        lines = [";".join(HEADERS)]
        lines += [";".join("" if v is None else v for v in r) for r in _expected_rows()]
        csv_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        _, tables = ImportService(ctx).import_file(project.id, csv_path, ImportOptions())
        working = next(t for t in tables if t.layer == DataLayer.WORKING)

        docs = DocumentService(ctx)
        document = docs.create_document(
            project.id,
            DocumentCreateInput(title="Resultado Preliminar", page_config=PageConfigDTO()),
        )
        docs.add_block(
            document.id,
            BlockType.HEADER,
            {
                "institution_name": "ESTADO DO RIO GRANDE DO NORTE\nPREFEITURA MUNICIPAL",
                "title_line": "EDITAL DE RESULTADO PRELIMINAR",
            },
        )
        docs.add_text_block(document.id, "Torna público o resultado preliminar das provas.")
        docs.add_table_block(document.id, working.id)
        docs.add_block(document.id, BlockType.FOOTER, {"institution_name": "Prefeitura"})
        yield ctx, project, working, document
    finally:
        _close_ctx(ctx)


def _reimport(ctx: Any, path: Path) -> list[list[str | None]]:
    _, dataset = ImportService(ctx).preview_file(path, ImportOptions(max_preview_rows=5000))
    rows: list[list[str | None]] = []
    for table in dataset.tables:
        assert table.headers == HEADERS
        rows.extend([c.raw_text if c.raw_text != "" else None for c in r] for r in table.rows)
    return rows


@pytest.mark.parametrize("fmt", list(ExportFormat))
def test_exportacao_reimportada_e_identica_a_camada_b(setup: Any, fmt: ExportFormat) -> None:
    ctx, _project, _working, document = setup
    result = ExportService(ctx).export_document(document.id, fmt)
    assert result.path.is_file()
    assert result.path.suffix == f".{fmt.value}"
    assert _reimport(ctx, result.path) == _expected_rows()


def test_pdf_tem_paginas_numeradas_e_cabecalho_repetido(setup: Any) -> None:
    import pymupdf

    ctx, _project, _working, document = setup
    result = ExportService(ctx).export_document(document.id, ExportFormat.PDF)
    pdf = pymupdf.open(result.path)
    assert result.page_count == pdf.page_count > 1
    for number, page in enumerate(pdf, start=1):
        text = page.get_text()
        assert f"Página {number} de {pdf.page_count}" in text
        assert "INSCRIÇÃO" in text
        assert "PREFEITURA MUNICIPAL" in text
    pdf.close()


def test_docx_marca_cabecalho_repetido_e_linhas_inteiras(setup: Any) -> None:
    ctx, _project, _working, document = setup
    result = ExportService(ctx).export_document(document.id, ExportFormat.DOCX)
    out = docx.Document(str(result.path))
    table = out.tables[0]
    assert len(table.rows) == ROWS + 1
    assert table.rows[0]._tr.trPr.find(qn("w:tblHeader")) is not None
    assert all(r._tr.trPr.find(qn("w:cantSplit")) is not None for r in table.rows)
    footer_xml = out.sections[0].footer._element.xml
    assert "PAGE" in footer_xml and "NUMPAGES" in footer_xml


def test_xlsx_grava_valores_como_texto_literal(setup: Any) -> None:
    ctx, _project, _working, document = setup
    result = ExportService(ctx).export_document(document.id, ExportFormat.XLSX)
    ws = load_workbook(result.path).worksheets[0]
    assert ws["B2"].value == "00000001"
    assert ws["D2"].value == "1,50"
    assert ws["E8"].value == "=SOMA(A1:A3)"
    assert ws["E8"].data_type == "s"
    assert ws["E2"].value is None
    assert ws.max_row == ROWS + 1


def test_exportacao_nunca_sobrescreve_e_registra_auditoria(setup: Any) -> None:
    ctx, project, _working, document = setup
    service = ExportService(ctx)
    first = service.export_document(document.id, ExportFormat.PDF)
    original_bytes = first.path.read_bytes()
    second = service.export_document(document.id, ExportFormat.PDF)
    assert first.path != second.path
    assert first.path.read_bytes() == original_bytes

    events = ProjectService(ctx).list_audit_events(project_id=project.id)
    exported = [e for e in events if e.action == "DOCUMENT_EXPORTED"]
    assert len(exported) == 2
    assert {e.new_value["sha256"] for e in exported if e.new_value} == {
        first.sha256,
        second.sha256,
    }


def test_exportacao_nao_altera_camadas_a_e_b(setup: Any) -> None:
    ctx, project, working, document = setup
    for fmt in ExportFormat:
        ExportService(ctx).export_document(document.id, fmt)
    report = IntegrityService(ctx).generate_report(project.id, working.id)
    assert report.status == IntegrityStatus.APPROVED
    assert report.divergence_count == 0


def test_documento_nao_pode_usar_camada_original(setup: Any) -> None:
    ctx, project, _working, document = setup
    original = ImportService(ctx).list_tables(project.id, layer=DataLayer.ORIGINAL)[0]
    DocumentService(ctx).add_table_block(document.id, original.id)
    with pytest.raises(RenderingError, match="Camada B"):
        ExportService(ctx).export_document(document.id, ExportFormat.PDF)
