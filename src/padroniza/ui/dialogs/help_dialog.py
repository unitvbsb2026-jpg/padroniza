"""Ajuda: manual do usuário embutido, versão e regras de integridade."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QLabel, QPushButton, QTextBrowser, QVBoxLayout

from padroniza import __app_name__, __version__

MANUAL_PATH = Path(__file__).resolve().parent.parent / "assets" / "MANUAL_DO_USUARIO.md"


def load_manual() -> str:
    """Texto do manual em Markdown (ou um aviso, se o arquivo não estiver no pacote)."""
    try:
        return MANUAL_PATH.read_text(encoding="utf-8")
    except OSError:
        return "# Manual do usuário\n\nO manual não foi encontrado nesta instalação."


class HelpDialog(QDialog):
    """Mostra o manual do usuário (F1)."""

    def __init__(self, parent: object = None) -> None:
        super().__init__(parent)  # type: ignore[arg-type]
        self.setWindowTitle(f"Ajuda — {__app_name__}")
        self.resize(760, 680)
        self.setModal(True)

        title = QLabel(f"{__app_name__} v{__version__}")
        title.setObjectName("PageTitle")
        subtitle = QLabel(
            "Sistema de Editoração e Padronização Documental — operação 100% local e offline"
        )
        subtitle.setObjectName("PageSubtitle")

        self.browser = QTextBrowser()
        self.browser.setObjectName("ManualBrowser")
        self.browser.setOpenExternalLinks(False)
        self.browser.setMarkdown(load_manual())

        close_btn = QPushButton("Fechar")
        close_btn.setObjectName("PrimaryButton")
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.accept)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(10)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addWidget(self.browser, 1)
        layout.addWidget(close_btn, 0, Qt.AlignmentFlag.AlignRight)
