"""Repositório de preferências persistidas em ``application_settings``."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from padroniza.data.models import ApplicationSettingModel, TemplateModel


class SettingsRepository:
    """Leitura e gravação chave-valor das configurações locais do aplicativo."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, key: str, default: Any = None) -> Any:
        row = self._session.get(ApplicationSettingModel, key)
        return default if row is None else row.value_json

    def set(self, key: str, value: Any, *, description: str = "") -> None:
        row = self._session.get(ApplicationSettingModel, key)
        if row is None:
            row = ApplicationSettingModel(key=key, value_json=value, description=description)
            self._session.add(row)
        else:
            row.value_json = value
            if description:
                row.description = description
        self._session.flush()

    def count_templates(self) -> int:
        return int(self._session.scalar(select(func.count(TemplateModel.id))) or 0)
