"""Testes unitários do contrato CellValue (integridade na origem)."""

from __future__ import annotations

from decimal import Decimal

import pytest
from pydantic import ValidationError

from padroniza.core.contracts import CellType, CellValue


@pytest.mark.unit
def test_preserva_zeros_a_esquerda_como_texto_numerico() -> None:
    cell = CellValue.from_raw_text("00012345", source_ref="Aba1!B2")
    assert cell.raw_text == "00012345"
    assert cell.display_text == "00012345"
    assert cell.value_type == CellType.NUMERIC_TEXT
    assert cell.is_empty is False


@pytest.mark.unit
def test_preserva_acentos_e_espacos_sem_modificacao() -> None:
    nome = "  João Antônio D'Ávila Çãõ  "
    cell = CellValue.from_raw_text(nome, source_ref="Aba1!C5")
    assert cell.raw_text == nome
    assert cell.display_text == nome
    assert cell.value_type == CellType.TEXT


@pytest.mark.unit
def test_preserva_decimal_exato_sem_arredondamento() -> None:
    cell_virgula = CellValue.from_raw_text("7,50", source_ref="Aba1!E2")
    cell_ponto = CellValue.from_raw_text("10.00", source_ref="Aba1!E3")
    cell_negativo = CellValue.from_raw_text("-1.25", source_ref="Aba1!E4")

    assert cell_virgula.raw_text == "7,50"
    assert cell_virgula.value_type == CellType.DECIMAL
    assert cell_ponto.raw_text == "10.00"
    assert cell_ponto.value_type == CellType.DECIMAL
    assert cell_negativo.raw_text == "-1.25"
    assert cell_negativo.value_type == CellType.DECIMAL


@pytest.mark.unit
def test_rejeita_float_direto_em_typed_value() -> None:
    with pytest.raises(TypeError, match="Não passe float diretamente"):
        CellValue(
            raw_text="7.50",
            typed_value=7.5,  # type: ignore[arg-type]
            value_type=CellType.DECIMAL,
            source_ref="Aba1!E2",
        )


@pytest.mark.unit
def test_aceita_decimal_em_typed_value_serializando_como_string() -> None:
    cell = CellValue(
        raw_text="7.50",
        typed_value=Decimal("7.50"),  # type: ignore[arg-type]
        value_type=CellType.DECIMAL,
        source_ref="Aba1!E2",
    )
    assert cell.typed_value == "7.50"


@pytest.mark.unit
def test_diferencia_celula_vazia_de_string_vazia_e_zero() -> None:
    vazia = CellValue.empty("Aba1!A1")
    str_vazia = CellValue.from_raw_text("", source_ref="Aba1!A2")
    zero = CellValue.from_raw_text("0", source_ref="Aba1!A3")

    assert vazia.is_empty is True
    assert vazia.raw_text is None
    assert str_vazia.is_empty is False
    assert str_vazia.raw_text == ""
    assert str_vazia.value_type == CellType.TEXT
    assert zero.is_empty is False
    assert zero.raw_text == "0"
    assert zero.value_type == CellType.INTEGER


@pytest.mark.unit
def test_preserva_formula_e_valor_em_cache() -> None:
    cell = CellValue.from_raw_text("17.50", formula="=SUM(D2:F2)", source_ref="Aba1!G2")
    assert cell.value_type == CellType.FORMULA
    assert cell.formula == "=SUM(D2:F2)"
    assert cell.raw_text == "17.50"


@pytest.mark.unit
def test_cell_value_e_imutavel() -> None:
    cell = CellValue.from_raw_text("0012", source_ref="Aba1!A1")
    with pytest.raises(ValidationError):
        cell.raw_text = "12"
