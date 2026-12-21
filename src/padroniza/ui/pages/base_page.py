"""Classe base para todas as páginas da área principal."""

from __future__ import annotations

from PySide6.QtWidgets import QWidget

from padroniza.ui.themes import ThemePalette


class BasePage(QWidget):
    """Contrato comum para atualização de tema e recarregamento de estado."""

    page_id: str = ""
    page_title: str = ""

    def apply_palette(self, palette: ThemePalette) -> None:
        """Reaplica cores dinâmicas que não vêm diretamente do QSS."""
        _ = palette

    def refresh(self) -> None:
        """Atualiza informações da página a partir dos serviços de aplicação."""
