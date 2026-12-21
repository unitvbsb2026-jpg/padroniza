"""Página modular honesta para módulos previstos nas próximas fases."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import QLabel, QVBoxLayout

from padroniza.ui.pages.base_page import BasePage
from padroniza.ui.themes import ThemePalette
from padroniza.ui.widgets import EmptyState


class ModulePlaceholderPage(BasePage):
    """Apresenta claramente o escopo e a fase prevista de um módulo futuro."""

    def __init__(
        self,
        page_id: str,
        title: str,
        subtitle: str,
        icon_name: str,
        empty_title: str,
        empty_description: str,
        palette: ThemePalette,
        *,
        on_back_dashboard: Callable[[], None],
    ) -> None:
        super().__init__()
        self.page_id = page_id
        self.page_title = title

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(18)

        title_lbl = QLabel(title)
        title_lbl.setObjectName("PageTitle")
        sub_lbl = QLabel(subtitle)
        sub_lbl.setObjectName("PageSubtitle")
        sub_lbl.setWordWrap(True)

        self._empty_state = EmptyState(
            icon_name,
            empty_title,
            empty_description,
            palette,
            action_text="Voltar ao Dashboard",
            on_action=on_back_dashboard,
        )

        layout.addWidget(title_lbl)
        layout.addWidget(sub_lbl)
        layout.addWidget(self._empty_state, 1)

    def apply_palette(self, palette: ThemePalette) -> None:
        self._empty_state.apply_palette(palette)
