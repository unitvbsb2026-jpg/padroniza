"""Contratos de exportação (histórico e auditoria pós-exportação)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from padroniza.core.contracts.integrity import IntegrityStatus


class ExportJobDTO(BaseModel):
    """Uma exportação registrada, com o resultado da auditoria do arquivo gravado."""

    model_config = ConfigDict(frozen=True)

    id: str
    project_id: str
    document_id: str | None
    document_title: str
    export_format: str
    output_path: str
    status: IntegrityStatus
    integrity_report_id: str | None
    divergence_count: int
    sha256: str
    page_count: int | None
    duration_ms: int | None
    created_at: datetime


__all__ = ["ExportJobDTO"]
