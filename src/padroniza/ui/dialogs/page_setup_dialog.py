"""Configuração de página do documento (papel, orientação, margens e fonte)."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QVBoxLayout,
    QWidget,
)

from padroniza.core.contracts import PageConfigDTO, PageOrientation, PageSize

_FONTS = ["Arial", "Calibri", "DejaVu Sans"]


def _spin(value: float, maximum: float = 100.0) -> QDoubleSpinBox:
    spin = QDoubleSpinBox()
    spin.setRange(0, maximum)
    spin.setDecimals(1)
    spin.setSuffix(" mm")
    spin.setValue(value)
    return spin


class PageSetupDialog(QDialog):
    def __init__(self, parent: QWidget | None, config: PageConfigDTO) -> None:
        super().__init__(parent)
        self.setWindowTitle("Configurar página")
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self._size = QComboBox()
        for size in (PageSize.A4, PageSize.CARTA, PageSize.OFICIO):
            self._size.addItem(size.value, size)
        self._size.setCurrentIndex(max(self._size.findData(config.size), 0))
        self._orientation = QComboBox()
        self._orientation.addItem("Retrato", PageOrientation.PORTRAIT)
        self._orientation.addItem("Paisagem", PageOrientation.LANDSCAPE)
        self._orientation.setCurrentIndex(max(self._orientation.findData(config.orientation), 0))
        self._top = _spin(config.margin_top_mm)
        self._bottom = _spin(config.margin_bottom_mm)
        self._left = _spin(config.margin_left_mm)
        self._right = _spin(config.margin_right_mm)
        self._header_auto = QCheckBox("Automático: cabeçalho começa na margem superior")
        self._header_auto.setChecked(config.header_distance_mm is None)
        self._header_dist = _spin(config.header_distance_mm or 8.0, 60)
        self._footer_auto = QCheckBox("Automático: rodapé termina na margem inferior")
        self._footer_auto.setChecked(config.footer_distance_mm is None)
        self._footer_dist = _spin(config.footer_distance_mm or 9.0, 60)
        self._header_auto.toggled.connect(lambda on: self._header_dist.setEnabled(not on))
        self._footer_auto.toggled.connect(lambda on: self._footer_dist.setEnabled(not on))
        self._header_dist.setEnabled(config.header_distance_mm is not None)
        self._footer_dist.setEnabled(config.footer_distance_mm is not None)
        self._repeat = QCheckBox("Repetir o cabeçalho da tabela em cada página")
        self._repeat.setChecked(config.repeat_header_rows > 0)
        self._font = QComboBox()
        self._font.addItems(_FONTS)
        if config.font_family not in _FONTS:
            self._font.addItem(config.font_family)
        self._font.setCurrentText(config.font_family)

        form.addRow("Papel:", self._size)
        form.addRow("Orientação:", self._orientation)
        form.addRow("Margem superior:", self._top)
        form.addRow("Margem inferior:", self._bottom)
        form.addRow("Margem esquerda:", self._left)
        form.addRow("Margem direita:", self._right)
        form.addRow("Cabeçalho:", self._header_auto)
        form.addRow("Distância do cabeçalho à borda:", self._header_dist)
        form.addRow("Rodapé:", self._footer_auto)
        form.addRow("Distância do rodapé à borda:", self._footer_dist)
        form.addRow("", self._repeat)
        form.addRow("Fonte:", self._font)
        self._numbering = QComboBox()
        for value, label in (
            ("ponto", "1.  /  1.1  /  1.1.1"),
            ("ponto_final", "1.  /  1.1.  /  1.1.1."),
            ("sem_ponto", "1  /  1.1  /  1.1.1"),
        ):
            self._numbering.addItem(label, value)
        self._numbering.setCurrentIndex(max(self._numbering.findData(config.item_number_format), 0))
        form.addRow("Numeração dos itens:", self._numbering)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def config(self) -> PageConfigDTO:
        return PageConfigDTO(
            size=self._size.currentData(),
            orientation=self._orientation.currentData(),
            margin_top_mm=self._top.value(),
            margin_bottom_mm=self._bottom.value(),
            margin_left_mm=self._left.value(),
            margin_right_mm=self._right.value(),
            header_distance_mm=None if self._header_auto.isChecked() else self._header_dist.value(),
            footer_distance_mm=None if self._footer_auto.isChecked() else self._footer_dist.value(),
            repeat_header_rows=1 if self._repeat.isChecked() else 0,
            font_family=self._font.currentText(),
            item_number_format=str(self._numbering.currentData()),
        )


__all__ = ["PageSetupDialog"]
