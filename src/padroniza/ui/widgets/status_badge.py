"""Selo visual compacto de status (Aprovado, Ressalvas, Reprovado, Info)."""

from __future__ import annotations

from typing import Literal

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel

from padroniza.ui.themes import ThemePalette

BadgeVariant = Literal["success", "warning", "error", "info", "neutral"]


class StatusBadge(QLabel):
    """Rótulo estilizado em pílula para exibir estados e indicadores."""

    def __init__(
        self,
        text: str,
        *,
        variant: BadgeVariant = "neutral",
        palette: ThemePalette,
    ) -> None:
        super().__init__(text)
        self._variant = variant
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.apply_palette(palette)

    def set_status(
        self,
        text: str,
        variant: BadgeVariant,
        palette: ThemePalette,
    ) -> None:
        """Atualiza texto, variante semântica e estilo do selo."""
        self.setText(text)
        self._variant = variant
        self.apply_palette(palette)

    def apply_palette(self, palette: ThemePalette) -> None:
        """Aplica as cores da paleta atual conforme a variante do selo."""
        color_map: dict[BadgeVariant, tuple[str, str]] = {
            "success": (palette.status_success, palette.status_success_bg),
            "warning": (palette.status_warning, palette.status_warning_bg),
            "error": (palette.status_error, palette.status_error_bg),
            "info": (palette.status_info, palette.status_info_bg),
            "neutral": (palette.text_secondary, palette.bg_surface_alt),
        }
        fg, bg = color_map[self._variant]
        self.setStyleSheet(
            f"background-color: {bg};"
            f"color: {fg};"
            f"border-radius: 10px;"
            f"padding: 3px 10px;"
            f"font-size: 11px;"
            f"font-weight: 600;"
        )
