"""Página de Configurações com alternância de tema e diagnóstico real."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from padroniza.config import ThemeMode
from padroniza.services import AppStatusService
from padroniza.ui.pages.base_page import BasePage
from padroniza.ui.themes import ThemePalette
from padroniza.ui.widgets import StatusBadge


class SettingsPage(BasePage):
    """Preferências visuais e diagnóstico técnico local."""

    page_id = "settings"
    page_title = "Configurações"

    def __init__(
        self,
        status_service: AppStatusService,
        palette: ThemePalette,
        *,
        on_theme_changed: Callable[[ThemeMode], None],
        on_run_diagnostics: Callable[[], None],
    ) -> None:
        super().__init__()
        self._service = status_service
        self._palette = palette
        self._on_theme_changed = on_theme_changed
        self._on_run_diagnostics = on_run_diagnostics

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(18)

        title = QLabel("Configurações")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Preferências de aparência e informações técnicas do ambiente local.")
        subtitle.setObjectName("PageSubtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        # Aparência
        appearance_card = QFrame()
        appearance_card.setObjectName("SectionCard")
        app_layout = QVBoxLayout(appearance_card)
        app_layout.setContentsMargins(20, 18, 20, 18)
        app_layout.setSpacing(12)

        sec_title = QLabel("Aparência e Idioma")
        sec_title.setObjectName("SectionTitle")
        app_layout.addWidget(sec_title)

        theme_row = QHBoxLayout()
        theme_row.addWidget(QLabel("Tema da interface"), 1)
        self._theme_combo = QComboBox()
        self._theme_combo.addItem("Tema claro", "light")
        self._theme_combo.addItem("Tema escuro", "dark")
        self._theme_combo.setCurrentIndex(0 if palette.name == "light" else 1)
        self._theme_combo.currentIndexChanged.connect(self._handle_theme_combo)
        theme_row.addWidget(self._theme_combo)
        app_layout.addLayout(theme_row)

        lang_row = QHBoxLayout()
        lang_row.addWidget(QLabel("Idioma"), 1)
        self._lang_badge = StatusBadge("Português (Brasil)", variant="info", palette=palette)
        lang_row.addWidget(self._lang_badge)
        app_layout.addLayout(lang_row)
        layout.addWidget(appearance_card)

        # Ambiente e caminhos
        env_card = QFrame()
        env_card.setObjectName("SectionCard")
        env_layout = QVBoxLayout(env_card)
        env_layout.setContentsMargins(20, 18, 20, 18)
        env_layout.setSpacing(10)

        env_title = QLabel("Diretórios e Ferramentas Locais")
        env_title.setObjectName("SectionTitle")
        env_layout.addWidget(env_title)

        self._storage_label = QLabel()
        self._storage_label.setObjectName("MutedText")
        self._storage_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._log_label = QLabel()
        self._log_label.setObjectName("MutedText")
        self._log_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._libreoffice_label = QLabel()
        self._libreoffice_label.setObjectName("MutedText")
        self._tesseract_label = QLabel()
        self._tesseract_label.setObjectName("MutedText")

        for lbl in (
            self._storage_label,
            self._log_label,
            self._libreoffice_label,
            self._tesseract_label,
        ):
            lbl.setWordWrap(True)
            env_layout.addWidget(lbl)

        diag_btn = QPushButton("Executar verificação do ambiente")
        diag_btn.setObjectName("SecondaryButton")
        diag_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        diag_btn.clicked.connect(self._on_run_diagnostics)
        env_layout.addWidget(diag_btn, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(env_card)

        layout.addStretch(1)
        scroll.setWidget(content)
        outer.addWidget(scroll)

        self.refresh()

    def _handle_theme_combo(self) -> None:
        selected = self._theme_combo.currentData()
        mode: ThemeMode = "dark" if selected == "dark" else "light"
        if mode != self._palette.name:
            self._on_theme_changed(mode)

    def refresh(self) -> None:
        snapshot = self._service.get_dashboard_snapshot(theme=self._palette.name)
        self._storage_label.setText(f"Armazenamento local: {snapshot.storage_dir}")
        self._log_label.setText(f"Arquivo de log: {self._service.get_log_file_path()}")
        lo_text = snapshot.libreoffice_path or "não encontrado"
        ts_text = snapshot.tesseract_path or "não encontrado (opcional para OCR)"
        self._libreoffice_label.setText(f"LibreOffice: {lo_text}")
        self._tesseract_label.setText(f"Tesseract OCR: {ts_text}")

    def apply_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self._lang_badge.apply_palette(palette)
        target_index = 0 if palette.name == "light" else 1
        if self._theme_combo.currentIndex() != target_index:
            self._theme_combo.blockSignals(True)
            self._theme_combo.setCurrentIndex(target_index)
            self._theme_combo.blockSignals(False)
        self.refresh()
