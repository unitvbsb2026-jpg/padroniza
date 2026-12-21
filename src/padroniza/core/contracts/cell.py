"""Representação interna fiel de células — independente de pandas.DataFrame.

Preserva integralmente ``raw_text``, zeros à esquerda, acentos, fórmulas,
precisão decimal (como string, nunca float silencioso), células vazias e a
referência de origem (``source_ref``).
"""

from __future__ import annotations

from decimal import Decimal
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CellType(StrEnum):
    """Classificação semântica sem coerção destrutiva do dado bruto."""

    EMPTY = "EMPTY"
    TEXT = "TEXT"
    NUMERIC_TEXT = "NUMERIC_TEXT"  # Ex.: inscrição "00012345", CPF, código
    INTEGER = "INTEGER"
    DECIMAL = "DECIMAL"
    DATE = "DATE"
    TIME = "TIME"
    DATETIME = "DATETIME"
    BOOLEAN = "BOOLEAN"
    FORMULA = "FORMULA"
    ERROR = "ERROR"


class CellValue(BaseModel):
    """Valor imutável de uma célula preservando sua representação original."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    raw_text: str | None = Field(
        default=None,
        description="Texto exato lido da origem; None indica célula genuinamente vazia.",
    )
    typed_value: str | None = Field(
        default=None,
        description="Representação tipada exata (ex.: Decimal serializado em string).",
    )
    value_type: CellType = CellType.EMPTY
    formula: str | None = None
    number_format: str | None = None
    source_ref: str = Field(
        min_length=1,
        description="Coordenada de rastreabilidade (ex.: 'Aba1!B14', 'linha:5:col:2').",
    )
    extraction_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    is_edited: bool = False

    @field_validator("typed_value", mode="before")
    @classmethod
    def _reject_float_coercion(cls, value: Any) -> Any:
        if isinstance(value, Decimal):
            return str(value)
        if isinstance(value, float):
            raise TypeError(
                "Não passe float diretamente para typed_value; use str ou Decimal "
                "para evitar arredondamento binário silencioso."
            )
        return value

    @property
    def is_empty(self) -> bool:
        """Retorna True apenas para células genuinamente vazias."""
        return self.value_type == CellType.EMPTY and self.raw_text is None

    @property
    def display_text(self) -> str:
        """Texto seguro para exibição/renderização sem inventar valores."""
        return "" if self.raw_text is None else self.raw_text

    @classmethod
    def empty(cls, source_ref: str) -> CellValue:
        """Cria uma célula vazia preservando a referência de origem."""
        return cls(
            raw_text=None, typed_value=None, value_type=CellType.EMPTY, source_ref=source_ref
        )

    @classmethod
    def from_raw_text(
        cls,
        raw_text: str | None,
        *,
        source_ref: str,
        number_format: str | None = None,
        formula: str | None = None,
        extraction_confidence: float | None = None,
    ) -> CellValue:
        """Constrói um ``CellValue`` a partir de texto bruto sem modificar caracteres.

        Regras conservadoras:
        - ``None`` permanece ``EMPTY``.
        - ``""`` (string vazia explícita) permanece ``TEXT`` com ``raw_text=""``.
        - Sequências apenas numéricas iniciadas por ``0`` (e tamanho > 1) são
          classificadas como ``NUMERIC_TEXT`` para impedir perda de zeros à esquerda.
        - Nenhum espaço, acento ou separador é alterado.
        """
        if formula is not None:
            return cls(
                raw_text=raw_text,
                typed_value=raw_text,
                value_type=CellType.FORMULA,
                formula=formula,
                number_format=number_format,
                source_ref=source_ref,
                extraction_confidence=extraction_confidence,
            )

        if raw_text is None:
            return cls(
                raw_text=None,
                typed_value=None,
                value_type=CellType.EMPTY,
                number_format=number_format,
                source_ref=source_ref,
                extraction_confidence=extraction_confidence,
            )

        value_type = _classify_raw_text(raw_text)
        return cls(
            raw_text=raw_text,
            typed_value=raw_text,
            value_type=value_type,
            number_format=number_format,
            source_ref=source_ref,
            extraction_confidence=extraction_confidence,
        )


def _classify_raw_text(raw_text: str) -> CellType:
    """Classifica texto bruto de modo conservador, sem jamais transformá-lo."""
    if not raw_text:
        return CellType.TEXT

    stripped = raw_text.strip()
    if not stripped:
        return CellType.TEXT

    # Zeros à esquerda devem ser sempre preservados como texto numérico.
    digits_only = stripped.lstrip("+-")
    if digits_only.isascii() and digits_only.isdigit():
        if len(digits_only) > 1 and digits_only.startswith("0"):
            return CellType.NUMERIC_TEXT
        return CellType.INTEGER

    # Decimal simples com vírgula ou ponto (sem alterar o separador original).
    normalized = digits_only.replace(",", ".", 1) if digits_only.count(",") == 1 else digits_only
    if (
        "." in normalized
        and normalized.count(".") == 1
        and all(part.isascii() and part.isdigit() for part in normalized.split(".") if part)
        and any(part for part in normalized.split("."))
    ):
        return CellType.DECIMAL

    return CellType.TEXT
