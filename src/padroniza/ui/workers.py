"""Infraestrutura de execução em segundo plano (QThreadPool/QRunnable).

Adapta o ``CancellationToken`` e o ``ProgressCallback`` do núcleo para sinais Qt,
evitando congelamento da interface durante operações pesadas.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QRunnable, Signal

from padroniza.core.contracts import CancellationToken, ProgressUpdate
from padroniza.core.exceptions import OperationCancelledError

TaskFn = Callable[[CancellationToken, Callable[[ProgressUpdate], None]], Any]


class WorkerSignals(QObject):
    """Sinais emitidos por um ``BackgroundWorker`` para a thread principal."""

    started = Signal(str)
    progress = Signal(object)  # ProgressUpdate
    finished = Signal(object)  # Resultado da tarefa
    cancelled = Signal(str)
    failed = Signal(str)


class BackgroundWorker(QRunnable):
    """Tarefa executável em ``QThreadPool`` com progresso e cancelamento seguro."""

    def __init__(self, task_name: str, fn: TaskFn) -> None:
        super().__init__()
        self.setAutoDelete(True)
        self.task_name = task_name
        self._fn = fn
        self.token = CancellationToken()
        self.signals = WorkerSignals()

    def cancel(self) -> None:
        """Solicita cancelamento cooperativo da tarefa."""
        self.token.cancel()

    def _emit_progress(self, update: ProgressUpdate) -> None:
        self.signals.progress.emit(update)

    def run(self) -> None:
        self.signals.started.emit(self.task_name)
        try:
            result = self._fn(self.token, self._emit_progress)
            self.token.raise_if_cancelled()
        except OperationCancelledError as exc:
            self.signals.cancelled.emit(exc.message)
        except Exception as exc:
            self.signals.failed.emit(str(exc))
        else:
            self.signals.finished.emit(result)
