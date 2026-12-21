"""DTOs e contratos puros de Projetos, Auditoria/Histórico e Configurações."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ProjectStatus(StrEnum):
    """Ciclo de vida de um projeto no PADRONIZA."""

    ACTIVE = "ATIVO"
    ARCHIVED = "ARQUIVADO"


class ProjectCreateInput(BaseModel):
    """Dados de entrada para criação de um projeto."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    institution: str = Field(default="", max_length=250)
    selection_process: str = Field(default="", max_length=250)
    notice_number: str = Field(default="", max_length=100)
    reference_date: str = Field(default="", max_length=40)
    responsible: str = Field(default="", max_length=180)


class ProjectUpdateInput(BaseModel):
    """Campos editáveis de um projeto existente."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    institution: str | None = Field(default=None, max_length=250)
    selection_process: str | None = Field(default=None, max_length=250)
    notice_number: str | None = Field(default=None, max_length=100)
    reference_date: str | None = Field(default=None, max_length=40)
    responsible: str | None = Field(default=None, max_length=180)


class ProjectDTO(BaseModel):
    """Representação serializável de um projeto (pronta para UI e futura API)."""

    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    description: str
    institution: str
    selection_process: str
    notice_number: str
    reference_date: str
    responsible: str
    status: ProjectStatus
    default_template_id: str | None = None
    created_at: datetime
    updated_at: datetime
    imports_count: int = 0
    documents_count: int = 0
    exports_count: int = 0


class AuditEventDTO(BaseModel):
    """Evento imutável (append-only) da trilha de auditoria e histórico."""

    model_config = ConfigDict(frozen=True)

    id: str
    project_id: str | None
    actor: str
    action: str
    entity_type: str
    entity_id: str | None
    reason: str
    previous_value: dict[str, Any] | None = None
    new_value: dict[str, Any] | None = None
    created_at: datetime


class BackupInfo(BaseModel):
    """Metadados de um backup SQLite criado localmente."""

    model_config = ConfigDict(frozen=True)

    path: str
    size_bytes: int
    created_at: datetime
