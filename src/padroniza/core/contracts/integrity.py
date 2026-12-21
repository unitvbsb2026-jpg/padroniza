"""Contratos puros de integridade e auditoria de dados."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from padroniza.core.contracts.common import AuditSeverity


class IntegrityStatus(StrEnum):
    """Status final de um relatório de integridade."""

    APPROVED = "APROVADO"
    APPROVED_WITH_WARNINGS = "APROVADO_COM_RESSALVAS"
    REJECTED = "REPROVADO"


class CellDivergence(BaseModel):
    """Divergência célula-a-célula entre camadas ou entre exportação e snapshot."""

    model_config = ConfigDict(frozen=True)

    table_id: str
    table_name: str
    row_index: int
    col_index: int
    source_ref: str
    expected_raw_text: str | None
    actual_raw_text: str | None
    expected_value_type: str | None
    actual_value_type: str | None
    is_authorized: bool = False
    severity: AuditSeverity


class IntegrityIssue(BaseModel):
    """Alerta ou divergência no relatório de integridade."""

    model_config = ConfigDict(frozen=True)

    code: str
    message: str
    severity: AuditSeverity
    location: str | None = None
    is_authorized: bool = False


class IntegrityReportDTO(BaseModel):
    """Relatório de integridade serializável (pronto para UI e futura API)."""

    model_config = ConfigDict(frozen=True)

    id: str
    project_id: str
    import_session_id: str | None
    source_file_name: str
    source_sha256: str
    original_row_count: int
    processed_row_count: int
    exported_row_count: int
    divergence_count: int
    status: IntegrityStatus
    divergences: list[IntegrityIssue] = Field(default_factory=list)
    authorized_changes: list[IntegrityIssue] = Field(default_factory=list)
    created_at: datetime


__all__ = [
    "CellDivergence",
    "IntegrityIssue",
    "IntegrityReportDTO",
    "IntegrityStatus",
]
