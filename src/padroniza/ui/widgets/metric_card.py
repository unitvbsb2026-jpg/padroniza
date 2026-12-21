"""Card informativo reutilizável para métricas do Dashboard."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout

from padroniza.ui.themes import ThemePalette, render_svg_pixmap


class MetricCard(QFrame):
    """Exibe indicador numérico com ícone, título e legenda contextual."""

    def __init__(
        self,
        label: str,
        value: str,
        subtitle: str,
        icon_name: str,
        palette: ThemePalette,
    ) -> None:
        super().__init__()
        self.setObjectName("MetricCard")
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self._icon_name = icon_name
        self._icon_label = QLabel()
        self._icon_label.setFixedSize(36, 36)
        self._icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._label = QLabel(label)
        self._label.setObjectName("MetricLabel")

        self._value = QLabel(value)
        self._value.setObjectName("MetricValue")

        self._subtitle = QLabel(subtitle)
        self._subtitle.setObjectName("MutedText")
        self._subtitle.setWordWrap(True)

        header = QHBoxLayout()
        header.setSpacing(10)
        header.addWidget(self._label, 1)
        header.addWidget(self._icon_label, 0, Qt.AlignmentFlag.AlignRight)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(6)
        layout.addLayout(header)
        layout.addWidget(self._value)
        layout.addWidget(self._subtitle)

        self.apply_palette(palette)

    def set_value(self, value: str, subtitle: str | None = None) -> None:
        """Atualiza o valor exibido e opcionalmente sua legenda."""
        self._value.setText(value)
        if subtitle is not None:
            self._subtitle.setText(subtitle)

    def apply_palette(self, palette: ThemePalette) -> None:
        """Reaplica cor de ícone e fundo suave ao alternar tema."""
        self._icon_label.setPixmap(render_svg_pixmap(self._icon_name, palette.brand_primary, 18))
        self._icon_label.setStyleSheet(
            f"background-color: {palette.brand_primary_soft}; border-radius: 8px;"
        )
