"""Contratos da biblioteca de modelos (Camada C).

Um modelo descreve a aparência e a composição de um documento: configuração de
página e blocos com variáveis (``{instituicao}``, ``{edital_numero}``...). Nunca
contém dados de candidatos: a tabela é vinculada apenas quando o documento é
criado a partir do modelo.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from padroniza.core.contracts import BlockType, PageConfigDTO

TABLE_PLACEHOLDER = "{tabela}"
_ID_PATTERN = re.compile(r"^[A-Z0-9_]{3,80}$")


class TemplateVariable(BaseModel):
    """Variável preenchida pelo usuário ao criar um documento a partir do modelo."""

    model_config = ConfigDict(frozen=True)

    key: str = Field(pattern=r"^[a-z][a-z0-9_]{1,40}$")
    label: str
    default: str = ""
    # Campo do projeto usado como valor inicial (ex.: "institution", "notice_number").
    project_field: str | None = None
    multiline: bool = False
    help_text: str = ""


class TemplateBlock(BaseModel):
    """Bloco de um modelo; ``content`` pode conter variáveis entre chaves."""

    model_config = ConfigDict(frozen=True)

    block_type: BlockType
    content: dict[str, Any] = Field(default_factory=dict)
    is_visible: bool = True


class DocumentTemplateDTO(BaseModel):
    """Definição versionada de um modelo de documento."""

    model_config = ConfigDict(frozen=True)

    template_id: str
    version: int = Field(default=1, ge=1)
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    institution: str = ""
    page_config: PageConfigDTO = Field(default_factory=PageConfigDTO)
    variables: list[TemplateVariable] = Field(default_factory=list)
    blocks: list[TemplateBlock] = Field(default_factory=list)
    # Papéis de logotipo que o modelo espera (ex.: "Prefeitura", "Banca").
    logo_slots: dict[str, str] = Field(default_factory=dict)
    is_builtin: bool = False

    @field_validator("template_id")
    @classmethod
    def _check_id(cls, value: str) -> str:
        if not _ID_PATTERN.match(value):
            raise ValueError(
                "O identificador do modelo deve ter de 3 a 80 caracteres: letras maiúsculas, "
                "números e '_'."
            )
        return value

    @property
    def table_block_count(self) -> int:
        return sum(1 for b in self.blocks if b.block_type == BlockType.TABLE)


__all__ = ["TABLE_PLACEHOLDER", "DocumentTemplateDTO", "TemplateBlock", "TemplateVariable"]
