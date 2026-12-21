"""Escolha das colunas publicadas: marcar, reordenar (arrastar) e renomear.

Tudo aqui é apresentação (Camada C): os dados importados continuam completos.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

_COL_ROLE = Qt.ItemDataRole.UserRole
_ORIGINAL_ROLE = Qt.ItemDataRole.UserRole + 1


class ColumnPickerWidget(QWidget):
    """Lista de colunas com caixa de seleção, ordem arrastável e título editável."""

    changed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        hint = QLabel(
            "Marque as colunas que vão para a publicação. Arraste para mudar a ordem e "
            "clique duas vezes para mudar o título (os dados importados não mudam)."
        )
        hint.setWordWrap(True)
        hint.setObjectName("MutedText")
        layout.addWidget(hint)

        self._list = QListWidget()
        self._list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self._list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self._list.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
        )
        self._list.itemChanged.connect(lambda _i: self.changed.emit())
        self._list.model().rowsMoved.connect(lambda *_a: self.changed.emit())
        layout.addWidget(self._list, 1)

        rows = (
            (
                ("Marcar todas", lambda: self._set_all(True)),
                ("Desmarcar todas", lambda: self._set_all(False)),
            ),
            (
                ("▲ Subir", lambda: self._move(-1)),
                ("▼ Descer", lambda: self._move(1)),
                ("Título original", self._reset_title),
            ),
        )
        for row_spec in rows:
            buttons = QHBoxLayout()
            for label, slot in row_spec:
                btn = QPushButton(label)
                btn.clicked.connect(slot)
                buttons.addWidget(btn)
            layout.addLayout(buttons)

    # ------------------------------------------------------------------ data

    def set_columns(
        self,
        headers: list[str],
        visible: list[int] | None = None,
        labels: dict[int, str] | None = None,
    ) -> None:
        """Carrega as colunas: as publicadas primeiro (na ordem), depois as demais."""
        labels = labels or {}
        self._list.blockSignals(True)
        self._list.clear()
        order = list(visible) if visible is not None else list(range(len(headers)))
        order += [c for c in range(len(headers)) if c not in order]
        shown = set(visible) if visible is not None else set(range(len(headers)))
        for col in order:
            if col >= len(headers):
                continue
            original = headers[col] or f"Coluna {col + 1}"
            item = QListWidgetItem(labels.get(col) or original)
            item.setData(_COL_ROLE, col)
            item.setData(_ORIGINAL_ROLE, original)
            item.setFlags(
                item.flags()
                | Qt.ItemFlag.ItemIsUserCheckable
                | Qt.ItemFlag.ItemIsEditable
                | Qt.ItemFlag.ItemIsDragEnabled
            )
            item.setCheckState(Qt.CheckState.Checked if col in shown else Qt.CheckState.Unchecked)
            item.setToolTip(f"Coluna original: {original}")
            self._list.addItem(item)
        self._list.blockSignals(False)

    def selection(self) -> tuple[list[int] | None, dict[int, str]]:
        """(colunas publicadas em ordem — ``None`` = todas na ordem original, títulos)."""
        visible: list[int] = []
        labels: dict[int, str] = {}
        total = self._list.count()
        for i in range(total):
            item = self._list.item(i)
            col = int(item.data(_COL_ROLE))
            original = str(item.data(_ORIGINAL_ROLE))
            title = item.text().strip()
            if title and title != original:
                labels[col] = title
            if item.checkState() == Qt.CheckState.Checked:
                visible.append(col)
        if visible == list(range(total)):
            return None, labels
        return visible, labels

    def checked_count(self) -> int:
        return sum(
            1
            for i in range(self._list.count())
            if self._list.item(i).checkState() == Qt.CheckState.Checked
        )

    # --------------------------------------------------------------- actions

    def _set_all(self, checked: bool) -> None:
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        for i in range(self._list.count()):
            self._list.item(i).setCheckState(state)

    def _move(self, delta: int) -> None:
        row = self._list.currentRow()
        target = row + delta
        if row < 0 or not 0 <= target < self._list.count():
            return
        item = self._list.takeItem(row)
        self._list.insertItem(target, item)
        self._list.setCurrentRow(target)
        self.changed.emit()

    def _reset_title(self) -> None:
        item = self._list.currentItem()
        if item is not None:
            item.setText(str(item.data(_ORIGINAL_ROLE)))


__all__ = ["ColumnPickerWidget"]
