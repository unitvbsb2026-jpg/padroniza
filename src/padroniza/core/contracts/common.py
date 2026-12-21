"""Enumerações e tipos compartilhados pelos contratos do PADRONIZA."""

from __future__ import annotations

from enum import StrEnum


class DataLayer(StrEnum):
    """Camadas independentes exigidas pela arquitetura de integridade."""

    ORIGINAL = "ORIGINAL"  # Camada A — imutável
    WORKING = "WORKING"  # Camada B — rastreável, alterações apenas autorizadas
    PRESENTATION = "PRESENTATION"  # Camada C — apenas estilos e layout


class AuditSeverity(StrEnum):
    """Severidade de alertas e divergências de importação/auditoria."""

    INFO = "INFO"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


class AuditStatus(StrEnum):
    """Status final de um relatório de auditoria de integridade."""

    APPROVED = "APROVADO"
    APPROVED_WITH_WARNINGS = "APROVADO_COM_RESSALVAS"
    REJECTED = "REPROVADO"
