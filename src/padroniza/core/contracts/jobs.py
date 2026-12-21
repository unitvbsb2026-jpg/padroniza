"""Contratos para execução assíncrona, progresso e cancelamento seguro."""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass

from padroniza.core.exceptions import OperationCancelledError


@dataclass(frozen=True, slots=True)
class ProgressUpdate:
    """Atualização incremental de progresso para workers e interface."""

    current: int
    total: int | None
    message: str

    @property
    def fraction(self) -> float | None:
        """Retorna fração entre 0.0 e 1.0 quando o total é conhecido."""
        if self.total is None or self.total <= 0:
            return None
        return min(max(self.current / self.total, 0.0), 1.0)


ProgressCallback = Callable[[ProgressUpdate], None]


class CancellationToken:
    """Token thread-safe para cancelamento cooperativo de operações longas."""

    def __init__(self) -> None:
        self._event = threading.Event()

    def cancel(self) -> None:
        """Sinaliza solicitação de cancelamento."""
        self._event.set()

    @property
    def is_cancelled(self) -> bool:
        """Indica se o cancelamento já foi solicitado."""
        return self._event.is_set()

    def raise_if_cancelled(self) -> None:
        """Interrompe com ``OperationCancelledError`` se cancelado."""
        if self._event.is_set():
            raise OperationCancelledError()
