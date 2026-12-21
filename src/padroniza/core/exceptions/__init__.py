"""Hierarquia tipada de exceções do PADRONIZA (mensagens em PT-BR)."""

from __future__ import annotations

from typing import Any


class PadronizaError(Exception):
    """Exceção base de domínio do PADRONIZA."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "PADRONIZA_ERROR",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.details: dict[str, Any] = details or {}


class ConfigurationError(PadronizaError):
    """Erro em configurações locais ou diretórios da aplicação."""

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code="CONFIGURATION_ERROR", details=details)


class SecurityError(PadronizaError):
    """Violação de regra de segurança local (path traversal, macro, sobrescrita)."""

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code="SECURITY_ERROR", details=details)


class DataIntegrityError(PadronizaError):
    """Violação ou divergência crítica nas regras de integridade dos dados."""

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code="DATA_INTEGRITY_ERROR", details=details)


class ImportFileError(PadronizaError):
    """Erro durante leitura, identificação ou validação de arquivo importado."""

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code="IMPORT_ERROR", details=details)


class ExportFileError(PadronizaError):
    """Erro durante geração ou validação de arquivo exportado."""

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code="EXPORT_ERROR", details=details)


class RenderingError(PadronizaError):
    """Erro durante paginação ou composição visual do documento."""

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code="RENDERING_ERROR", details=details)


class PersistenceError(PadronizaError):
    """Erro de persistência no banco de dados ou armazenamento local."""

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code="PERSISTENCE_ERROR", details=details)


class OperationCancelledError(PadronizaError):
    """Operação longa cancelada de forma segura pelo usuário."""

    def __init__(self, message: str = "Operação cancelada pelo usuário.") -> None:
        super().__init__(message, code="OPERATION_CANCELLED")
