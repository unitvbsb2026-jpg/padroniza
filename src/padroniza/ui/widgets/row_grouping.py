"""Escolha de valores de uma coluna: separar por cargo ou filtrar linhas publicadas."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

ValuesFn = Callable[[int], list[tuple[str, int]]]
_VALUE_ROLE = Qt.ItemDataRole.UserRole

MODE_DOCUMENTS = "documents"
MODE_SECTIONS = "sections"


class RowGroupingWidget(QWidget):
    """Coluna + valores marcados (+ modo, quando usado para separar documentos)."""

    def __init__(
        self,
        *,
        none_label: str,
        show_mode: bool,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._values_fn: ValuesFn | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._column = QComboBox()
        self._column.currentIndexChanged.connect(lambda _i: self._load_values())
        layout.addWidget(self._column)
        self._values = QListWidget()
        self._values.setMinimumHeight(110)
        layout.addWidget(self._values)
        buttons = QHBoxLayout()
        for label, state in (("Marcar todos", True), ("Desmarcar todos", False)):
            btn = QPushButton(label)
            btn.clicked.connect(lambda _c=False, s=state: self._set_all(s))
            buttons.addWidget(btn)
        layout.addLayout(buttons)
        self._none_label = none_label
        self._mode_group = QButtonGroup(self)
        self._mode_documents = QRadioButton("Um documento para cada valor")
        self._mode_sections = QRadioButton("Um anexo para cada valor, no mesmo documento")
        self._mode_sections.setChecked(True)
        self._mode_group.addButton(self._mode_documents)
        self._mode_group.addButton(self._mode_sections)
        if show_mode:
            layout.addWidget(self._mode_sections)
            layout.addWidget(self._mode_documents)
        self._hint = QLabel("")
        self._hint.setObjectName("MutedText")
        self._hint.setWordWrap(True)
        layout.addWidget(self._hint)
        self._set_enabled(False)

    def set_source(
        self,
        headers: list[str],
        values_fn: ValuesFn | None,
        *,
        column: int | None = None,
        selected: list[str] | None = None,
    ) -> None:
        self._values_fn = values_fn
        self._column.blockSignals(True)
        self._column.clear()
        self._column.addItem(self._none_label, None)
        for idx, header in enumerate(headers):
            self._column.addItem(header or f"Coluna {idx + 1}", idx)
        pos = self._column.findData(column) if column is not None else 0
        self._column.setCurrentIndex(max(pos, 0))
        self._column.blockSignals(False)
        self._load_values(selected)

    def _set_enabled(self, enabled: bool) -> None:
        self._values.setEnabled(enabled)
        self._mode_documents.setEnabled(enabled)
        self._mode_sections.setEnabled(enabled)

    def _load_values(self, selected: list[str] | None = None) -> None:
        self._values.clear()
        column = self._column.currentData()
        if column is None or self._values_fn is None:
            self._set_enabled(False)
            self._hint.setText("")
            return
        self._set_enabled(True)
        values = self._values_fn(int(column))
        chosen = set(selected) if selected is not None else None
        for value, count in values:
            item = QListWidgetItem(f"{value or '(vazio)'} — {count} linha(s)")
            item.setData(_VALUE_ROLE, value)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            checked = chosen is None or value in chosen
            item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
            self._values.addItem(item)
        self._hint.setText(f"{len(values)} valor(es) diferente(s) nesta coluna.")

    def _set_all(self, checked: bool) -> None:
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        for i in range(self._values.count()):
            self._values.item(i).setCheckState(state)

    # ------------------------------------------------------------------ data

    def column(self) -> int | None:
        data = self._column.currentData()
        return int(data) if data is not None else None

    def selected_values(self) -> list[str]:
        return [
            str(self._values.item(i).data(_VALUE_ROLE))
            for i in range(self._values.count())
            if self._values.item(i).checkState() == Qt.CheckState.Checked
        ]

    def mode(self) -> str:
        return MODE_DOCUMENTS if self._mode_documents.isChecked() else MODE_SECTIONS


__all__ = ["MODE_DOCUMENTS", "MODE_SECTIONS", "RowGroupingWidget"]
