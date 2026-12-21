"""Testes unitários do motor de paginação (Layout IR) e da quebra de texto."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from padroniza.core.contracts import (
    BlockDTO,
    BlockType,
    CellValue,
    DocumentDTO,
    PageConfigDTO,
    PageOrientation,
)
from padroniza.core.exceptions import ExportFileError, RenderingError
from padroniza.exporters import PdfRenderer
from padroniza.rendering import (
    PT_PER_MM,
    ItemKind,
    LayoutEngine,
    TableData,
    resolve_fonts,
    wrap_text,
)

pytestmark = pytest.mark.unit

HEADERS = ["CLASS.", "INSCRIÇÃO", "NOME DO CANDIDATO(A)", "NOTA", "RESULTADO"]


def _cell(text: str | None, ref: str) -> CellValue:
    return CellValue.from_raw_text(text, source_ref=ref)


def _table(n: int, table_id: str = "t1", name_repeat: int = 1) -> TableData:
    rows = [
        [
            _cell(f"{i}º", f"A{i}"),
            _cell(f"{i:08d}", f"B{i}"),
            _cell(" ".join(["JOÃO DA SILVA ÇÂMARA"] * name_repeat) + f" {i}", f"C{i}"),
            _cell("8,50", f"D{i}"),
            _cell(None, f"E{i}"),
        ]
        for i in range(1, n + 1)
    ]
    return TableData(table_id=table_id, name="Resultado", headers=HEADERS, rows=rows)


def _block(block_id: str, kind: BlockType, order: int, **content: Any) -> BlockDTO:
    return BlockDTO(id=block_id, block_type=kind, order=order, content=content)


def _doc(blocks: list[BlockDTO], config: PageConfigDTO | None = None) -> DocumentDTO:
    now = datetime.now(UTC)
    return DocumentDTO(
        id="doc",
        project_id="proj",
        title="Documento de teste",
        page_config=config or PageConfigDTO(),
        blocks=blocks,
        created_at=now,
        updated_at=now,
    )


def _standard_blocks(table_id: str = "t1") -> list[BlockDTO]:
    return [
        _block(
            "h",
            BlockType.HEADER,
            1,
            institution_name="ESTADO DO RIO GRANDE DO NORTE\nPREFEITURA MUNICIPAL",
            title_line="EDITAL DE RESULTADO",
        ),
        _block("txt", BlockType.TEXT, 2, text="Torna público o resultado preliminar."),
        _block("tab", BlockType.TABLE, 3, table_id=table_id),
        _block("f", BlockType.FOOTER, 4, institution_name="Prefeitura"),
    ]


# ----------------------------------------------------------------- wrap_text


def test_wrap_text_quebra_por_palavra_sem_perder_conteudo() -> None:
    text = "MARIA JOSÉ DE ALBUQUERQUE CAVALCANTI NETO"
    lines = wrap_text(text, 60, lambda s: float(len(s) * 5))
    assert len(lines) > 1
    assert " ".join(lines) == text
    assert all(len(line) * 5 <= 60 for line in lines)


def test_wrap_text_divide_palavra_longa_e_respeita_quebras_explicitas() -> None:
    lines = wrap_text("ABCDEFGHIJ\nXY", 20, lambda s: float(len(s) * 5))
    assert lines == ["ABCD", "EFGH", "IJ", "XY"]


def test_wrap_text_preserva_texto_vazio() -> None:
    assert wrap_text("", 50, lambda s: float(len(s))) == [""]


# -------------------------------------------------------------- pagination


def test_todas_as_linhas_aparecem_uma_vez_e_em_ordem() -> None:
    table = _table(500)
    pages = LayoutEngine(PageConfigDTO(), tables={"t1": table}).paginate(_doc(_standard_blocks()))
    assert len(pages) > 5
    indices = [r.row_index for p in pages for r in p.table_rows()]
    assert indices == list(range(500))
    assert all(p.total_pages == len(pages) for p in pages)


def test_cabecalho_da_tabela_repetido_em_cada_pagina() -> None:
    pages = LayoutEngine(PageConfigDTO(repeat_header_rows=1), tables={"t1": _table(200)}).paginate(
        _doc(_standard_blocks())
    )
    for page in pages:
        headers = [i for i in page.items if i.kind == ItemKind.TABLE_ROW and i.is_table_header]
        assert len(headers) == 1
        assert headers[0].cells[1].lines == ("INSCRIÇÃO",)


def test_sem_repeticao_de_cabecalho_quando_desativado() -> None:
    pages = LayoutEngine(PageConfigDTO(repeat_header_rows=0), tables={"t1": _table(200)}).paginate(
        _doc(_standard_blocks())
    )
    header_pages = [p.page_number for p in pages for i in p.items if i.is_table_header]
    assert header_pages == [1]


def test_nenhum_elemento_invade_margens_ou_rodape() -> None:
    config = PageConfigDTO(margin_top_mm=25, margin_bottom_mm=25)
    pages = LayoutEngine(config, tables={"t1": _table(300, name_repeat=4)}).paginate(
        _doc(_standard_blocks())
    )
    for page in pages:
        footer = next(i for i in page.items if i.kind == ItemKind.FOOTER)
        header = next(i for i in page.items if i.kind == ItemKind.HEADER)
        assert header.y >= 25 * PT_PER_MM - 0.01
        assert footer.y + footer.height <= page.height - 25 * PT_PER_MM + 0.01
        for item in page.items:
            if item.kind in (ItemKind.TEXT, ItemKind.TABLE_ROW):
                assert item.y >= header.y + header.height
                assert item.y + item.height <= footer.y
                assert item.x + item.width <= page.width - 15 * PT_PER_MM + 0.01


def test_linhas_multilinha_nunca_sao_cortadas() -> None:
    table = _table(120, name_repeat=6)
    pages = LayoutEngine(PageConfigDTO(), tables={"t1": table}).paginate(_doc(_standard_blocks()))
    rows = [r for p in pages for r in p.table_rows()]
    assert any(max(len(c.lines) for c in r.cells) > 1 for r in rows)
    for row in rows:
        name_cell = row.cells[2]
        original = table.rows[row.row_index or 0][2].display_text
        assert " ".join(name_cell.lines) == original


def test_valores_preservados_e_vazios_continuam_vazios() -> None:
    pages = LayoutEngine(PageConfigDTO(), tables={"t1": _table(3)}).paginate(
        _doc(_standard_blocks())
    )
    first = pages[0].table_rows()[0]
    assert first.cells[1].lines == ("00000001",)
    assert first.cells[3].lines == ("8,50",)
    assert first.cells[4].lines == ("",)
    assert first.cells[1].source_ref == "B1"


def test_numeracao_de_pagina_no_rodape() -> None:
    pages = LayoutEngine(PageConfigDTO(), tables={"t1": _table(150)}).paginate(
        _doc(_standard_blocks())
    )
    total = len(pages)
    for page in pages:
        footer = next(i for i in page.items if i.kind == ItemKind.FOOTER)
        assert footer.footer_line is not None
        assert footer.footer_line.right == f"Página {page.page_number} de {total}"


def test_texto_antes_da_tabela_nao_fica_orfao() -> None:
    blocks = [
        _block("tab1", BlockType.TABLE, 1, table_id="t1"),
        _block("titulo", BlockType.TEXT, 2, text="RESULTADO — CARGO 2", bold=True),
        _block("tab2", BlockType.TABLE, 3, table_id="t2"),
    ]
    tables = {"t1": _table(1), "t2": _table(5, table_id="t2")}
    engine = LayoutEngine(PageConfigDTO(), tables=tables)
    # Aumenta t1 até o título caber no fim da página 1 mas a tabela seguinte não.
    for n in range(30, 80):
        tables["t1"] = _table(n)
        pages = engine.paginate(_doc(blocks))
        page_of_title = next(
            p.page_number for p in pages for i in p.items if i.block_id == "titulo"
        )
        page_of_tab2 = next(p.page_number for p in pages for i in p.items if i.table_id == "t2")
        assert page_of_title == page_of_tab2


def test_paisagem_inverte_dimensoes() -> None:
    config = PageConfigDTO(orientation=PageOrientation.LANDSCAPE)
    pages = LayoutEngine(config, tables={"t1": _table(2)}).paginate(_doc(_standard_blocks()))
    assert pages[0].width_mm == pytest.approx(297.0)
    assert pages[0].height_mm == pytest.approx(210.0)


def test_documento_sem_conteudo_gera_uma_pagina_sem_texto_ficticio() -> None:
    pages = LayoutEngine(PageConfigDTO()).paginate(_doc([]))
    assert len(pages) == 1
    assert pages[0].items == []


# ------------------------------------------------------------------ errors


def test_tabela_inexistente_levanta_erro() -> None:
    with pytest.raises(RenderingError):
        LayoutEngine(PageConfigDTO(), tables={}).paginate(_doc(_standard_blocks("nao_existe")))


def test_coluna_visivel_inexistente_levanta_erro() -> None:
    blocks = [_block("tab", BlockType.TABLE, 1, table_id="t1", visible_columns=[0, 9])]
    with pytest.raises(RenderingError):
        LayoutEngine(PageConfigDTO(), tables={"t1": _table(2)}).paginate(_doc(blocks))


def test_linha_maior_que_a_pagina_levanta_erro_em_vez_de_cortar() -> None:
    table = _table(1)
    giant = "\n".join(["linha"] * 400)
    table.rows[0][2] = _cell(giant, "C1")
    with pytest.raises(RenderingError, match="mais alta"):
        LayoutEngine(PageConfigDTO(), tables={"t1": table}).paginate(_doc(_standard_blocks()))


def test_caractere_sem_glifo_interrompe_exportacao_pdf() -> None:
    table = _table(1)
    table.rows[0][2] = _cell("NOME \ue000 INVÁLIDO", "C1")
    fonts = resolve_fonts()
    pages = LayoutEngine(PageConfigDTO(), tables={"t1": table}, fonts=fonts).paginate(
        _doc(_standard_blocks())
    )
    with pytest.raises(ExportFileError, match="U\\+E000"):
        PdfRenderer(fonts).render(pages)


# --------------------------------------------------------- rich text & header


def test_marcacao_de_negrito_nao_perde_caracteres() -> None:
    from padroniza.rendering import parse_bold_markup

    assert parse_bold_markup("A **PREFEITURA**, torna **público**") == [
        ("A ", False),
        ("PREFEITURA", True),
        (", torna ", False),
        ("público", True),
    ]
    assert parse_bold_markup("**TÍTULO***") == [("TÍTULO", True), ("*", False)]
    assert parse_bold_markup("sem par ** aqui") == [("sem par ** aqui", False)]


def test_texto_justificado_ocupa_a_largura_exceto_ultima_linha() -> None:
    from padroniza.rendering import wrap_rich

    measure = lambda s, _b: float(len(s) * 5)  # noqa: E731
    lines = wrap_rich([("palavra " * 30, False)], 200, measure, align="justify")
    assert len(lines) > 2
    for line in lines[:-1]:
        last = line.fragments[-1]
        assert last.x + len(last.text) * 5 == pytest.approx(200)
    assert " ".join(line.text for line in lines).split() == ["palavra"] * 30


def test_cabecalho_com_logotipos_e_distancia_da_borda(tmp_path: Any) -> None:
    from PIL import Image

    logo = tmp_path / "logo.png"
    Image.new("RGB", (400, 100), "navy").save(logo)
    config = PageConfigDTO(
        orientation=PageOrientation.LANDSCAPE,
        margin_top_mm=35,
        header_distance_mm=8,
        footer_distance_mm=9,
        margin_bottom_mm=23,
    )
    blocks = [
        _block(
            "h",
            BlockType.HEADER,
            1,
            institution_name="ÓRGÃO\nLINHA 2",
            left_logo_path=str(logo),
            right_logo_path=str(logo),
            logo_max_width_mm=40,
            logo_max_height_mm=17.5,
            rule_color="#D4920F",
            rule_width_pt=2.25,
        ),
        _block("tab", BlockType.TABLE, 2, table_id="t1"),
        _block("f", BlockType.FOOTER, 3, legend="* legenda", center_text="site"),
    ]
    page = LayoutEngine(config, tables={"t1": _table(5)}).paginate(_doc(blocks, config))[0]
    header = next(i for i in page.items if i.kind == ItemKind.HEADER)
    assert header.y == pytest.approx(8 * PT_PER_MM)
    left, right = header.images
    assert left.width == pytest.approx(40 * PT_PER_MM)
    assert left.x == pytest.approx(15 * PT_PER_MM)
    assert right.x + right.width == pytest.approx(page.width - 15 * PT_PER_MM)
    assert header.rules[0].color == "#D4920F"
    first_row = next(i for i in page.items if i.kind == ItemKind.TABLE_ROW)
    assert first_row.y >= 35 * PT_PER_MM  # corpo começa na margem
    footer = next(i for i in page.items if i.kind == ItemKind.FOOTER)
    assert footer.y + footer.height == pytest.approx(page.height - 9 * PT_PER_MM)
    assert footer.lines[0].text == "* legenda"
    assert footer.footer_line is not None and footer.footer_line.center == "site"


def test_estilos_de_tabela_alinhamento_e_destaque() -> None:
    blocks = [
        _block(
            "tab",
            BlockType.TABLE,
            1,
            table_id="t1",
            default_align="center",
            left_align_header_keywords=["NOME"],
            emphasis_values=["8,50"],
            header_background="#595959",
            header_text_color="#FFFFFF",
        )
    ]
    page = LayoutEngine(PageConfigDTO(), tables={"t1": _table(3)}).paginate(_doc(blocks))[0]
    header = next(i for i in page.items if i.is_table_header)
    assert header.background == "#595959" and header.text_color == "#FFFFFF"
    row = page.table_rows()[0]
    assert [c.align for c in row.cells] == ["center", "center", "left", "center", "center"]
    assert row.cells[3].bold is True and row.cells[1].bold is False
