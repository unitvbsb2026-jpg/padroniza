"""Barra discreta de status de tarefas em segundo plano com cancelamento."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton

from padroniza.core.contracts import ProgressUpdate


class JobStatusBar(QFrame):
    """Exibe progresso de workers em background sem bloquear a navegação."""

    cancel_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("JobStatusBar")
        self.setFixedHeight(34)

        self._message = QLabel("Pronto — operação local offline.")
        self._message.setObjectName("MutedText")

        self._progress = QProgressBar()
        self._progress.setFixedWidth(180)
        self._progress.setVisible(False)
        self._progress.setTextVisible(False)

        self._cancel_button = QPushButton("Cancelar")
        self._cancel_button.setObjectName("IconButton")
        self._cancel_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._cancel_button.setVisible(False)
        self._cancel_button.clicked.connect(self.cancel_requested.emit)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 4, 16, 4)
        layout.setSpacing(12)
        layout.addWidget(self._message, 1)
        layout.addWidget(self._progress)
        layout.addWidget(self._cancel_button)

    def set_idle(self, message: str = "Pronto — operação local offline.") -> None:
        """Restaura o estado ocioso da barra."""
        self._message.setText(message)
        self._progress.setVisible(False)
        self._cancel_button.setVisible(False)

    def set_busy(self, message: str, *, cancellable: bool = True) -> None:
        """Ativa modo indeterminado durante o início de uma tarefa."""
        self._message.setText(message)
        self._progress.setRange(0, 0)
        self._progress.setVisible(True)
        self._cancel_button.setVisible(cancellable)

    def update_progress(self, update: ProgressUpdate) -> None:
        """Atualiza mensagem e progresso percentual ou indeterminado."""
        self._message.setText(update.message)
        self._progress.setVisible(True)
        if update.total is None or update.total <= 0:
            self._progress.setRange(0, 0)
        else:
            self._progress.setRange(0, update.total)
            self._progress.setValue(min(update.current, update.total))
