"""Repositório append-only de eventos de auditoria e histórico."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from padroniza.core.contracts.projects import AuditEventDTO
from padroniza.data.models import AuditEventModel


class AuditEventRepository:
    """Registra e consulta eventos imutáveis da trilha de auditoria."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def record(
        self,
        *,
        action: str,
        entity_type: str,
        entity_id: str | None = None,
        project_id: str | None = None,
        actor: str = "usuario_local",
        reason: str = "",
        previous_value: dict[str, Any] | None = None,
        new_value: dict[str, Any] | None = None,
    ) -> AuditEventModel:
        event = AuditEventModel(
            project_id=project_id,
            actor=actor,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            reason=reason,
            previous_value_json=previous_value,
            new_value_json=new_value,
        )
        self._session.add(event)
        self._session.flush()
        return event

    def list_recent(
        self,
        *,
        project_id: str | None = None,
        limit: int = 200,
    ) -> list[AuditEventDTO]:
        stmt = select(AuditEventModel).order_by(AuditEventModel.created_at.desc()).limit(limit)
        if project_id is not None:
            stmt = stmt.where(AuditEventModel.project_id == project_id)
        rows = self._session.scalars(stmt).all()
        return [
            AuditEventDTO(
                id=row.id,
                project_id=row.project_id,
                actor=row.actor,
                action=row.action,
                entity_type=row.entity_type,
                entity_id=row.entity_id,
                reason=row.reason,
                previous_value=row.previous_value_json,
                new_value=row.new_value_json,
                created_at=row.created_at,
            )
            for row in rows
        ]
