"""Auditoria pós-exportação: o arquivo gravado é relido e comparado com a Camada B."""

from __future__ import annotations

from pathlib import Path

import pytest
from openpyxl import load_workbook
from tests.conftest import Workspace

from padroniza.core.contracts import DocumentCreateInput, IntegrityStatus, PageConfigDTO
from padroniza.exporters import ExportFormat, XlsxRenderer
from padroniza.integrity import audit_exported_file
from padroniza.services import DocumentService, ExportService, TemplateService
from padroniza.services.export_service import REJECTED_SUFFIX
from padroniza.templates import CRUZETA_IDIB_RESULTADOS_V1

pytestmark = pytest.mark.integration


def _document(ws: Workspace, **table_options: object) -> str:
    docs = DocumentService(ws.ctx)
    doc = docs.create_document(
        ws.project.id, DocumentCreateInput(title="Resultado", page_config=PageConfigDTO())
    )
    docs.add_table_block(doc.id, ws.table.id, **table_options)  # type: ignore[arg-type]
    return doc.id


def _export_and_load(ws: Workspace, doc_id: str, fmt: ExportFormat) -> tuple[Path, object, object]:
    service = ExportService(ws.ctx)
    document = service.load_document(doc_id)
    tables = service.load_tables(document)
    content, _ = service._exporter().render_bytes(document, tables, fmt)
    path = ws.tmp / f"saida.{fmt.value}"
    path.write_bytes(content)
    return path, document, tables


@pytest.mark.parametrize("fmt", list(ExportFormat))
def test_arquivo_integro_e_aprovado(workspace: Workspace, fmt: ExportFormat) -> None:
    doc_id = _document(workspace)
    path, document, tables = _export_and_load(workspace, doc_id, fmt)
    audit = audit_exported_file(path, document, tables)  # type: ignore[arg-type]
    assert audit.status == IntegrityStatus.APPROVED, [i.message for i in audit.issues]
    assert audit.compared_cells == len(workspace.rows) * 6
    assert audit.exported_rows == len(workspace.rows)


def test_celula_adulterada_no_arquivo_reprova(workspace: Workspace) -> None:
    doc_id = _document(workspace)
    path, document, tables = _export_and_load(workspace, doc_id, ExportFormat.XLSX)
    wb = load_workbook(path)
    ws = wb.worksheets[0]
    ws["B2"].value = "1"  # "00000001" perdeu os zeros à esquerda
    wb.save(path)
    audit = audit_exported_file(path, document, tables)  # type: ignore[arg-type]
    assert audit.status == IntegrityStatus.REJECTED
    assert any(i.code == "CELL_DIVERGENCE" and "'00000001'" in i.message for i in audit.issues)


def test_linha_removida_no_arquivo_reprova(workspace: Workspace) -> None:
    doc_id = _document(workspace)
    path, document, tables = _export_and_load(workspace, doc_id, ExportFormat.XLSX)
    wb = load_workbook(path)
    wb.worksheets[0].delete_rows(5)
    wb.save(path)
    audit = audit_exported_file(path, document, tables)  # type: ignore[arg-type]
    assert audit.status == IntegrityStatus.REJECTED
    assert any(i.code == "ROW_COUNT_MISMATCH" for i in audit.issues)


def test_colunas_escolhidas_sao_registradas_sem_ressalva(workspace: Workspace) -> None:
    doc_id = _document(workspace, visible_columns=[1, 2, 4], column_labels={4: "NOTA FINAL"})
    result = ExportService(workspace.ctx).export_document(doc_id, ExportFormat.PDF)
    assert result.integrity_status == IntegrityStatus.APPROVED.value
    assert any("não publicada" in m and "LP" in m for m in result.audit_issues)
    assert any("'NOTA FINAL'" in m for m in result.audit_issues)
    import pymupdf

    text = pymupdf.open(result.path)[0].get_text()
    assert "NOTA FINAL" in text and "RESULTADO" not in text


def test_exportacao_divergente_e_marcada_como_reprovada(
    workspace: Workspace, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = XlsxRenderer.render

    def defeituoso(self: XlsxRenderer, document: object, tables: dict) -> bytes:  # type: ignore[type-arg]
        # Simula um exportador com defeito que "arredonda" uma nota.
        from io import BytesIO

        content = original(self, document, tables)  # type: ignore[arg-type]
        wb = load_workbook(BytesIO(content))
        wb.worksheets[0]["E3"].value = "6"
        out = BytesIO()
        wb.save(out)
        return out.getvalue()

    monkeypatch.setattr(XlsxRenderer, "render", defeituoso)
    doc_id = _document(workspace)
    service = ExportService(workspace.ctx)
    result = service.export_document(doc_id, ExportFormat.XLSX)

    assert result.integrity_status == IntegrityStatus.REJECTED.value
    assert not result.approved
    assert result.path.stem.endswith(REJECTED_SUFFIX)
    assert result.path.is_file()
    assert not (result.path.parent / "Resultado.xlsx").exists()

    jobs = service.list_exports(workspace.project.id)
    assert jobs[0].status == IntegrityStatus.REJECTED
    report = service.get_report(jobs[0].integrity_report_id or "")
    assert report is not None and report.status == IntegrityStatus.REJECTED
    assert report.exported_row_count == len(workspace.rows)


def test_historico_registra_todas_as_exportacoes(workspace: Workspace) -> None:
    doc = TemplateService(workspace.ctx).create_document(
        workspace.project.id,
        CRUZETA_IDIB_RESULTADOS_V1.template_id,
        table_ids=[workspace.table.id],
        title="Lote",
    )
    service = ExportService(workspace.ctx)
    results = service.export_batch([doc.id], list(ExportFormat))
    assert [r.integrity_status for r in results] == [IntegrityStatus.APPROVED.value] * 3
    jobs = service.list_exports(workspace.project.id)
    assert {j.export_format for j in jobs} == {"pdf", "docx", "xlsx"}
    assert all(j.sha256 and j.document_title == "Lote" for j in jobs)
