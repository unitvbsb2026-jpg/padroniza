"""Tabela digitada ou colada no programa (cronograma, quadro de vagas, gabarito…)."""

from __future__ import annotations

from PySide6.QtGui import QGuiApplication, QKeyEvent, QKeySequence
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

PRESETS: dict[str, list[str]] = {
    "Em branco (3 colunas)": ["Coluna 1", "Coluna 2", "Coluna 3"],
    "Cronograma": ["ETAPA", "DATA"],
    "Quadro de vagas": ["CARGO", "VAGAS AC", "VAGAS PcD", "TOTAL", "REQUISITOS", "REMUNERAÇÃO"],
    "Gabarito": ["QUESTÃO", "RESPOSTA"],
    "Resposta a recursos": ["INSCRIÇÃO", "QUESTÃO", "SITUAÇÃO", "JUSTIFICATIVA"],
    "Convocados": ["INSCRIÇÃO", "NOME", "CARGO"],
}


class _PasteTable(QTableWidget):
    """Grade que aceita colar várias células do Excel/Word (Ctrl+V)."""

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - API do Qt
        if event.matches(QKeySequence.StandardKey.Paste):
            self.paste_clipboard()
            return
        super().keyPressEvent(event)

    def paste_clipboard(self) -> None:
        text = QGuiApplication.clipboard().text()
        if not text:
            return
        rows = [line.split("\t") for line in text.replace("\r\n", "\n").rstrip("\n").split("\n")]
        start_r = max(self.currentRow(), 0)
        start_c = max(self.currentColumn(), 0)
        needed_rows = start_r + len(rows)
        needed_cols = start_c + max(len(r) for r in rows)
        if needed_rows > self.rowCount():
            self.setRowCount(needed_rows)
        if needed_cols > self.columnCount():
            self.setColumnCount(needed_cols)
        for r, values in enumerate(rows):
            for c, value in enumerate(values):
                self.setItem(start_r + r, start_c + c, QTableWidgetItem(value))


class TypedTableDialog(QDialog):
    """A primeira linha da grade é o título das colunas."""

    def __init__(self, parent: QWidget | None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Tabela digitada")
        self.resize(900, 560)
        self.name = ""
        self.headers: list[str] = []
        self.rows: list[list[str]] = []

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self._name = QLineEdit("Cronograma")
        form.addRow("Nome da tabela:", self._name)
        self._preset = QComboBox()
        self._preset.addItems(list(PRESETS))
        self._preset.setCurrentText("Cronograma")
        self._preset.currentTextChanged.connect(self._apply_preset)
        form.addRow("Modelo de colunas:", self._preset)
        layout.addLayout(form)
        hint = QLabel(
            "A <b>primeira linha</b> é o título das colunas. Digite ou cole do Excel/Word "
            "(Ctrl+V cola várias células). O texto é guardado exatamente como digitado, "
            "inclusive zeros à esquerda."
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self._grid = _PasteTable(12, 2)
        self._grid.horizontalHeader().setVisible(False)
        self._grid.horizontalHeader().setDefaultSectionSize(170)
        self._grid.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self._grid, 1)

        bar = QHBoxLayout()
        for caption, action in (
            ("+ Linha", lambda: self._grid.insertRow(self._grid.rowCount())),
            ("+ Coluna", lambda: self._grid.insertColumn(self._grid.columnCount())),
            ("Remover linha", self._remove_row),
            ("Remover coluna", self._remove_column),
            ("Colar", self._grid.paste_clipboard),
        ):
            btn = QPushButton(caption)
            btn.clicked.connect(action)
            bar.addWidget(btn)
        bar.addStretch(1)
        cancel = QPushButton("Cancelar")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Criar tabela")
        ok.setObjectName("PrimaryButton")
        ok.clicked.connect(self._accept)
        bar.addWidget(cancel)
        bar.addWidget(ok)
        layout.addLayout(bar)
        self._apply_preset("Cronograma")

    def _apply_preset(self, name: str) -> None:
        headers = PRESETS.get(name, [])
        if not headers:
            return
        self._grid.setColumnCount(len(headers))
        for col, title in enumerate(headers):
            item = QTableWidgetItem(title)
            font = item.font()
            font.setBold(True)
            item.setFont(font)
            self._grid.setItem(0, col, item)
        if name != "Em branco (3 colunas)":
            self._name.setText(name)

    def _remove_row(self) -> None:
        row = self._grid.currentRow()
        if row > 0:
            self._grid.removeRow(row)

    def _remove_column(self) -> None:
        col = self._grid.currentColumn()
        if col >= 0 and self._grid.columnCount() > 1:
            self._grid.removeColumn(col)

    def table_values(self) -> tuple[list[str], list[list[str]]]:
        def text(r: int, c: int) -> str:
            item = self._grid.item(r, c)
            return item.text() if item is not None else ""

        cols = self._grid.columnCount()
        headers = [text(0, c) for c in range(cols)]
        rows = [[text(r, c) for c in range(cols)] for r in range(1, self._grid.rowCount())]
        # Colunas totalmente vazias no fim são descartadas.
        while (
            cols > 1
            and not headers[cols - 1].strip()
            and not any(r[cols - 1].strip() for r in rows)
        ):
            cols -= 1
            headers = headers[:cols]
            rows = [r[:cols] for r in rows]
        return headers, [r for r in rows if any(v.strip() for v in r)]

    def _accept(self) -> None:
        headers, rows = self.table_values()
        if not any(h.strip() for h in headers):
            QMessageBox.warning(self, "Tabela", "Preencha os títulos na primeira linha.")
            return
        if not rows:
            QMessageBox.warning(self, "Tabela", "Preencha ao menos uma linha de dados.")
            return
        self.name = self._name.text().strip() or "Tabela digitada"
        self.headers, self.rows = headers, rows
        self.accept()


__all__ = ["PRESETS", "TypedTableDialog"]
