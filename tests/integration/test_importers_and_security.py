"""Testes de integração de segurança, importadores universais e paginação A/B."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pymupdf
import pytest
from docx import Document
from openpyxl import Workbook

from padroniza.bootstrap import bootstrap
from padroniza.config import AppSettings
from padroniza.core.contracts import (
    CellType,
    DataLayer,
    ImportFormat,
    ImportOptions,
    ProjectCreateInput,
)
from padroniza.core.exceptions import ImportFileError, SecurityError
from padroniza.security import (
    ensure_within_directory,
    inspect_file,
    resolve_non_overwriting_path,
)
from padroniza.services import ImportService, ProjectService


def _close_ctx(ctx: object) -> None:
    ctx.engine.dispose()  # type: ignore[attr-defined]
    logger = ctx.logger  # type: ignore[attr-defined]
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()


def _make_ctx(tmp_path: Path) -> object:
    settings = AppSettings(
        environment="test",
        root_dir=tmp_path,
        storage_dir=tmp_path / "storage",
    )
    return bootstrap(settings)


@pytest.mark.integration
def test_path_guard_e_nao_sobrescrita(tmp_path: Path) -> None:
    base = tmp_path / "imports"
    base.mkdir()
    ok = ensure_within_directory(base, base / "arquivo.csv")
    assert ok.parent == base.resolve()

    with pytest.raises(SecurityError):
        ensure_within_directory(base, tmp_path / "fora.csv")

    existing = base / "saida.pdf"
    existing.write_bytes(b"1")
    candidate = resolve_non_overwriting_path(existing)
    assert candidate.name == "saida_v2.pdf"


@pytest.mark.integration
def test_inspect_file_detecta_magic_bytes_e_macros(tmp_path: Path) -> None:
    fake_pdf = tmp_path / "disfarcado.txt"
    fake_pdf.write_bytes(b"%PDF-1.4\n%fake")
    insp = inspect_file(fake_pdf)
    assert insp.detected_format == ImportFormat.PDF
    assert insp.extension_matches is False
    assert insp.warnings

    xlsm = tmp_path / "com_macro.xlsm"
    with zipfile.ZipFile(xlsm, "w") as zf:
        zf.writestr("xl/workbook.xml", "<workbook/>")
        zf.writestr("xl/vbaProject.bin", b"macro-bytes")
    insp_macro = inspect_file(xlsm)
    assert insp_macro.detected_format == ImportFormat.XLSX
    assert insp_macro.has_macros is True
    assert any("Macros" in w for w in insp_macro.warnings)


@pytest.mark.integration
@pytest.mark.parametrize(
    ("encoding", "delimiter"),
    [
        ("utf-8", ";"),
        ("utf-8-sig", ","),
        ("cp1252", "\t"),
    ],
)
def test_csv_preserva_zeros_acentos_decimais_vazios_e_duplicidades(
    tmp_path: Path,
    encoding: str,
    delimiter: str,
) -> None:
    ctx = _make_ctx(tmp_path)
    try:
        csv_path = tmp_path / f"dados_{encoding}.csv"
        nota_campo = '"7,50"' if delimiter == "," else "7,50"
        lines = [
            delimiter.join(["INSCRIÇÃO", "NOME", "NOTA", "OBS"]),
            delimiter.join(["00012345", "João Antônio D'Ávila", nota_campo, ""]),
            delimiter.join(["00012345", "João Antônio D'Ávila", nota_campo, ""]),  # duplicada
            delimiter.join(["00099881", "Maria Conceição Çãõ", "-1.25", "10.00"]),
            delimiter.join(["", "", "", ""]),  # linha vazia
        ]
        csv_path.write_bytes("\n".join(lines).encode(encoding))

        proj = ProjectService(ctx).create_project(ProjectCreateInput(name="Teste CSV"))  # type: ignore[arg-type]
        imp_svc = ImportService(ctx)  # type: ignore[arg-type]
        session, tables = imp_svc.import_file(proj.id, csv_path, ImportOptions())
        assert session.detected_format == "CSV"
        assert len(tables) == 1

        tbl = tables[0]
        assert tbl.row_count == 4  # não exclui duplicada nem vazia!
        assert tbl.duplicate_count == 1
        assert tbl.empty_row_count == 1

        page = imp_svc.get_table_page(tbl.id, offset=0, limit=10)
        assert page.rows[0].cells[0].raw_text == "00012345"
        assert page.rows[0].cells[0].value_type == CellType.NUMERIC_TEXT
        assert page.rows[0].cells[1].raw_text == "João Antônio D'Ávila"
        assert page.rows[0].cells[2].raw_text == "7,50"
        assert page.rows[0].cells[3].is_empty is True
        assert page.rows[1].is_duplicate is True
        assert page.rows[2].cells[2].raw_text == "-1.25"
        assert page.rows[2].cells[3].raw_text == "10.00"
        assert page.rows[3].is_empty is True
    finally:
        _close_ctx(ctx)


@pytest.mark.integration
def test_csv_sem_cabecalho(tmp_path: Path) -> None:
    ctx = _make_ctx(tmp_path)
    try:
        csv_path = tmp_path / "sem_header.csv"
        csv_path.write_text("001;Ana\n002;Beto\n", encoding="utf-8")
        proj = ProjectService(ctx).create_project(ProjectCreateInput(name="Sem Header"))  # type: ignore[arg-type]
        imp_svc = ImportService(ctx)  # type: ignore[arg-type]
        _, tables = imp_svc.import_file(proj.id, csv_path, ImportOptions(has_header=False))
        assert tables[0].headers == ["Coluna 1", "Coluna 2"]
        assert tables[0].row_count == 2
    finally:
        _close_ctx(ctx)


@pytest.mark.integration
def test_xlsx_multiplas_abas_formulas_e_deduplicacao_sha256(tmp_path: Path) -> None:
    ctx = _make_ctx(tmp_path)
    try:
        xlsx_path = tmp_path / "multi.xlsx"
        wb = Workbook()
        ws1 = wb.active
        assert ws1 is not None
        ws1.title = "Resultado"
        ws1.append(["INSC", "NOME", "P1", "P2", "TOTAL"])
        ws1.append(["00077", "José Silva", 4.5, 5.25, "=C2+D2"])
        ws1["A2"].number_format = "@"
        ws1.append(["00078", "Clara Souza", None, 8.0, "=C3+D3"])
        ws2 = wb.create_sheet("Resumo")
        ws2.append(["CHAVE", "VALOR"])
        ws2.append(["TOTAL_CAND", "2"])
        wb.save(xlsx_path)

        proj = ProjectService(ctx).create_project(ProjectCreateInput(name="Teste XLSX"))  # type: ignore[arg-type]
        imp_svc = ImportService(ctx)  # type: ignore[arg-type]
        session1, tables = imp_svc.import_file(proj.id, xlsx_path, ImportOptions())
        assert len(tables) == 2
        res = next(t for t in tables if t.name == "Resultado")
        page = imp_svc.get_table_page(res.id)
        assert page.rows[0].cells[0].raw_text == "00077"
        assert page.rows[0].cells[0].value_type == CellType.NUMERIC_TEXT
        assert page.rows[0].cells[4].formula == "=C2+D2"
        assert page.rows[0].cells[4].value_type == CellType.FORMULA
        assert page.rows[1].cells[2].is_empty is True

        # Verifica existência tanto da Camada A (ORIGINAL) quanto da Camada B (WORKING).
        orig_tables = imp_svc.list_tables(proj.id, layer=DataLayer.ORIGINAL)
        assert len(orig_tables) == 2

        # Reimportar arquivo idêntico reutiliza o source_file pelo SHA-256.
        session2, _ = imp_svc.import_file(proj.id, xlsx_path, ImportOptions())
        assert session1.source_sha256 == session2.source_sha256
        assert session1.source_file_id == session2.source_file_id
    finally:
        _close_ctx(ctx)


@pytest.mark.integration
def test_json_xml_xxe_html_docx_e_pdf_digital(tmp_path: Path) -> None:
    ctx = _make_ctx(tmp_path)
    try:
        proj = ProjectService(ctx).create_project(ProjectCreateInput(name="Multi Formatos"))  # type: ignore[arg-type]
        imp_svc = ImportService(ctx)  # type: ignore[arg-type]

        # JSON preservando decimal exato
        json_path = tmp_path / "lista.json"
        json_path.write_text(
            json.dumps([{"insc": "0012", "nota": "10.00"}, {"insc": "0013", "nota": None}]),
            encoding="utf-8",
        )
        _, json_tables = imp_svc.import_file(proj.id, json_path, ImportOptions())
        j_page = imp_svc.get_table_page(json_tables[0].id)
        assert j_page.rows[0].cells[0].raw_text == "0012"
        assert j_page.rows[0].cells[1].raw_text == "10.00"
        assert j_page.rows[1].cells[1].is_empty is True

        # XML seguro (XXE bloqueado!)
        xxe_path = tmp_path / "xxe.xml"
        xxe_path.write_text(
            '<?xml version="1.0"?>'
            '<!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>'
            "<root><row><a>&xxe;</a></row></root>",
            encoding="utf-8",
        )
        with pytest.raises(ImportFileError):
            imp_svc.preview_file(xxe_path, ImportOptions())

        # HTML com múltiplas tabelas e script ignorado
        html_path = tmp_path / "pagina.html"
        html_path.write_text(
            "<html><script>alert(1)</script>"
            "<table><tr><th>COD</th><th>NOME</th></tr><tr><td>009</td><td>Álex</td></tr></table>"
            "<table><tr><th>X</th></tr><tr><td>1</td></tr></table></html>",
            encoding="utf-8",
        )
        _, html_ds = imp_svc.preview_file(html_path, ImportOptions())
        assert len(html_ds.tables) == 2
        assert html_ds.tables[0].rows[0][0].raw_text == "009"

        # DOCX com tabela nativa
        docx_path = tmp_path / "resultado.docx"
        doc = Document()
        tbl = doc.add_table(rows=2, cols=2)
        tbl.cell(0, 0).text = "INSC"
        tbl.cell(0, 1).text = "NOME"
        tbl.cell(1, 0).text = "00045"
        tbl.cell(1, 1).text = "Beatriz Nogueira"
        doc.save(str(docx_path))
        _, docx_ds = imp_svc.preview_file(docx_path, ImportOptions())
        assert len(docx_ds.tables) == 1
        assert docx_ds.tables[0].rows[0][0].raw_text == "00045"

        # PDF digital com grade vetorial multipágina
        pdf_path = tmp_path / "digital.pdf"
        with pymupdf.open() as pdf:
            for pnum in (1, 2):
                page = pdf.new_page(width=595, height=842)
                x_coords = [50, 170, 380]
                y_coords = [60, 90, 120]
                for y in y_coords:
                    page.draw_line((x_coords[0], y), (x_coords[-1], y))
                for x in x_coords:
                    page.draw_line((x, y_coords[0]), (x, y_coords[-1]))
                page.insert_text((60, 80), "INSC")
                page.insert_text((180, 80), "NOME")
                page.insert_text((60, 110), f"000{pnum}1")
                page.insert_text((180, 110), f"Candidato {pnum}")
            pdf.save(str(pdf_path))

        _, pdf_ds = imp_svc.preview_file(pdf_path, ImportOptions())
        assert len(pdf_ds.tables) == 2
        assert pdf_ds.tables[0].rows[0][0].raw_text == "00011"
        assert pdf_ds.tables[1].rows[0][0].raw_text == "00021"
    finally:
        _close_ctx(ctx)


@pytest.mark.integration
def test_paginacao_grande_volume_sintetico(tmp_path: Path) -> None:
    ctx = _make_ctx(tmp_path)
    try:
        csv_path = tmp_path / "grande.csv"
        header = "INSC;NOME;NOTA\n"
        body = "".join(f"{i:06d};Candidato Teste {i};8,50\n" for i in range(1, 3001))
        csv_path.write_text(header + body, encoding="utf-8")

        proj = ProjectService(ctx).create_project(ProjectCreateInput(name="Grande Volume"))  # type: ignore[arg-type]
        imp_svc = ImportService(ctx)  # type: ignore[arg-type]
        _, tables = imp_svc.import_file(proj.id, csv_path, ImportOptions())
        assert tables[0].row_count == 3000

        page_2 = imp_svc.get_table_page(tables[0].id, offset=100, limit=50)
        assert len(page_2.rows) == 50
        assert page_2.rows[0].cells[0].raw_text == "000101"

        filtered = imp_svc.get_table_page(tables[0].id, offset=0, limit=50, search="002500")
        assert filtered.total_rows == 1
        assert filtered.rows[0].cells[1].raw_text == "Candidato Teste 2500"
    finally:
        _close_ctx(ctx)
