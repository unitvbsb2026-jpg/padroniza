"""Autoteste ponta a ponta (sem interface): usado no instalador e no CI do Windows.

Cria um ambiente temporário e isolado, importa uma planilha sintética, monta um
documento pelo modelo Cruzeta, exporta PDF/DOCX/XLSX e confere que a auditoria
pós-exportação aprovou os três arquivos. Nada é gravado na pasta do usuário.
"""

from __future__ import annotations

import tempfile
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Any

from padroniza import __version__

_CSV = (
    "CLASS.;INSCRIÇÃO;NOME DO CANDIDATO(A);NOTA;RESULTADO\n"
    "1º;00012345;JOSÉ DA CONCEIÇÃO ARAÚJO;8,50;Classificado\n"
    "2º;00099881;MARIA DAS GRAÇAS ÁVILA;7,00;Classificado\n"
    "-;00000007;JOÃO ÍTALO SEM NOTA;;Ausente\n"
)


def _smoke_ocr(service: Any, pdf_path: Path, workdir: Path, log: Callable[[str], None]) -> bool:
    """Rasteriza a página publicada e confere se o OCR lê os dados de volta."""
    import pymupdf

    from padroniza.core.contracts import ImportOptions

    image = workdir / "pagina.png"
    with pymupdf.open(pdf_path) as pdf:
        pdf[0].get_pixmap(dpi=200, alpha=False).save(image)
    _insp, dataset = service.preview_file(image, ImportOptions())
    values = {c.raw_text for t in dataset.tables for row in t.rows for c in row}
    expected = {"00012345", "00099881", "JOSÉ DA CONCEIÇÃO ARAÚJO", "MARIA DAS GRAÇAS ÁVILA"}
    missing = expected - values
    if missing:
        log(f"✘ OCR: não reconheceu {sorted(missing)}")
        return False
    log("✔ OCR: tabela relida corretamente da imagem (acentos e zeros à esquerda)")
    return True


def _is_pdfa(path: Path) -> bool:
    import pikepdf

    with pikepdf.open(path) as pdf:
        meta = pdf.open_metadata()
        return meta.get("pdfaid:part") == "2" and len(pdf.Root.get("/OutputIntents", [])) == 1


def _smoke_parallel_pdf(root: Path, log: Callable[[str], None]) -> bool:
    """Releitura de um PDF grande em vários processos (como na auditoria) = sequencial."""
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Table

    import padroniza.importers.pdf_importer as pdf_importer

    rows = [["INSCRIÇÃO", "NOME"]] + [[f"{i:08d}", f"CANDIDATO {i}"] for i in range(1300)]
    path = root / "grande.pdf"
    grid = [("GRID", (0, 0), (-1, -1), 0.5, (0, 0, 0))]
    SimpleDocTemplate(str(path), pagesize=A4).build([Table(rows, repeatRows=1, style=grid)])
    import pymupdf

    with pymupdf.open(path) as pdf:
        pages = list(range(1, pdf.page_count + 1))
    parallel = pdf_importer._extract_raw_tables(path, pages, None, None, len(pages))
    original = pdf_importer._PARALLEL_MIN_PAGES
    try:
        pdf_importer._PARALLEL_MIN_PAGES = 10**9
        sequential = pdf_importer._extract_raw_tables(path, pages, None, None, len(pages))
    finally:
        pdf_importer._PARALLEL_MIN_PAGES = original
    found = sum(len(t[2]) for t in parallel)
    ok = parallel == sequential and found >= 1300
    mark = "✔" if ok else "✘"
    log(f"{mark} PDF grande ({len(pages)} páginas) relido em paralelo: {found} linhas")
    return ok


def run_smoke_test(log: Callable[[str], None] = print, *, require_ocr: bool = False) -> bool:
    """Executa o autoteste; retorna True se tudo foi aprovado."""
    from padroniza.bootstrap import bootstrap
    from padroniza.config import AppSettings
    from padroniza.core.contracts import DataLayer, ImportOptions, ProjectCreateInput
    from padroniza.exporters import ExportFormat
    from padroniza.services import ExportService, ImportService, ProjectService, TemplateService
    from padroniza.templates import CRUZETA_IDIB_RESULTADOS_V1

    log(f"PADRONIZA {__version__} — autoteste")
    with tempfile.TemporaryDirectory(prefix="padroniza-smoke-") as tmp:
        root = Path(tmp)
        ctx = bootstrap(
            AppSettings(environment="test", root_dir=root, storage_dir=root / "storage")
        )
        try:
            log("✔ banco de dados criado e migrado")
            project = ProjectService(ctx).create_project(ProjectCreateInput(name="Autoteste"))
            source = root / "resultado.csv"
            source.write_text(_CSV, encoding="utf-8")
            _, tables = ImportService(ctx).import_file(project.id, source, ImportOptions())
            working = next(t for t in tables if t.layer == DataLayer.WORKING)
            log(f"✔ importação: {working.row_count} linhas, {working.column_count} colunas")
            document = TemplateService(ctx).create_document(
                project.id,
                CRUZETA_IDIB_RESULTADOS_V1.template_id,
                table_ids=[working.id],
                title="Autoteste",
                table_options=[{"visible_columns": [1, 2, 3, 4], "column_labels": {}}],
            )
            log("✔ documento criado a partir do modelo Cruzeta")
            ok = True
            service = ExportService(ctx)
            pdf_path: Path | None = None
            for fmt in ExportFormat:
                result = service.export_document(document.id, fmt, actor="autoteste")
                if fmt == ExportFormat.PDF:
                    pdf_path = result.path
                approved = result.integrity_status == "APROVADO"
                ok = ok and approved and result.report_path is not None
                mark = "✔" if approved else "✘"
                log(f"{mark} {fmt.value.upper()}: auditoria {result.integrity_status}")
                for issue in result.audit_issues[:5]:
                    log(f"    {issue}")
            pdfa = service.export_document(document.id, ExportFormat.PDF, pdfa=True)
            pdfa_ok = pdfa.integrity_status == "APROVADO" and _is_pdfa(pdfa.path)
            ok = ok and pdfa_ok
            log(f"{'✔' if pdfa_ok else '✘'} PDF/A-2b: auditoria {pdfa.integrity_status}")
            ok = _smoke_parallel_pdf(root, log) and ok

            edital = TemplateService(ctx).create_document(
                project.id, "EDITAL_ABERTURA_V1", table_ids=[], title="Edital de autoteste"
            )
            for fmt in (ExportFormat.PDF, ExportFormat.DOCX):
                text_result = service.export_document(edital.id, fmt, actor="autoteste")
                text_ok = text_result.integrity_status == "APROVADO"
                ok = ok and text_ok
                log(
                    f"{'✔' if text_ok else '✘'} Edital (texto numerado, anexos, assinatura) "
                    f"{fmt.value.upper()}: auditoria palavra por palavra "
                    f"{text_result.integrity_status}"
                )
                for issue in text_result.audit_issues[:3]:
                    log(f"    {issue}")

            from padroniza.importers.ocr import ocr_status

            ocr_ok, ocr_message = ocr_status()
            if ocr_ok and pdf_path is not None:
                ok = _smoke_ocr(ImportService(ctx), pdf_path, root, log) and ok
            elif require_ocr:
                log(f"✘ OCR obrigatório indisponível: {ocr_message}")
                ok = False
            else:
                log(f"• OCR não testado: {ocr_message}")
            log("RESULTADO: APROVADO" if ok else "RESULTADO: FALHOU")
            return ok
        except Exception:
            log(traceback.format_exc())
            log("RESULTADO: FALHOU")
            return False
        finally:
            ctx.engine.dispose()
            for handler in list(ctx.logger.handlers):
                ctx.logger.removeHandler(handler)
                handler.close()


__all__ = ["run_smoke_test"]
