"""Estado vazio reutilizável para módulos ainda sem dados ou em fases futuras."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QVBoxLayout

from padroniza.ui.themes import ThemePalette, render_svg_pixmap


class EmptyState(QFrame):
    """Apresenta orientação clara quando não há registros ou ação disponível."""

    def __init__(
        self,
        icon_name: str,
        title: str,
        description: str,
        palette: ThemePalette,
        *,
        action_text: str | None = None,
        on_action: Callable[[], None] | None = None,
    ) -> None:
        super().__init__()
        self.setObjectName("EmptyStateCard")
        self._icon_name = icon_name

        self._icon_label = QLabel()
        self._icon_label.setFixedSize(48, 48)
        self._icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title_label = QLabel(title)
        title_label.setObjectName("SectionTitle")
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        desc_label = QLabel(description)
        desc_label.setObjectName("MutedText")
        desc_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc_label.setWordWrap(True)
        desc_label.setMaximumWidth(520)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 36, 32, 36)
        layout.setSpacing(12)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._icon_label, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title_label, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(desc_label, 0, Qt.AlignmentFlag.AlignCenter)

        if action_text and on_action is not None:
            action_button = QPushButton(action_text)
            action_button.setObjectName("PrimaryButton")
            action_button.setCursor(Qt.CursorShape.PointingHandCursor)
            action_button.clicked.connect(on_action)
            layout.addWidget(action_button, 0, Qt.AlignmentFlag.AlignCenter)

        self.apply_palette(palette)

    def apply_palette(self, palette: ThemePalette) -> None:
        """Atualiza o ícone conforme o tema ativo."""
        self._icon_label.setPixmap(render_svg_pixmap(self._icon_name, palette.brand_primary, 24))
        self._icon_label.setStyleSheet(
            f"background-color: {palette.brand_primary_soft}; border-radius: 24px;"
        )
