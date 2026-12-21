"""Correção autorizada de uma célula da Camada B (dados de trabalho)."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from padroniza.core.contracts import CellValue


class CellEditDialog(QDialog):
    """Pede o novo valor e o motivo; nada é alterado sem motivo registrado."""

    def __init__(
        self, parent: QWidget | None, *, header: str, row_number: int, cell: CellValue
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Corrigir célula (correção autorizada)")
        self.setMinimumWidth(520)
        layout = QVBoxLayout(self)
        warning = QLabel(
            "O arquivo original (Camada A) nunca é alterado. A correção vale para os dados de "
            "trabalho e aparecerá como <b>correção autorizada</b> em todos os relatórios de "
            "conferência, com o motivo e o responsável."
        )
        warning.setWordWrap(True)
        layout.addWidget(warning)

        form = QFormLayout()
        form.addRow("Coluna:", QLabel(header or "—"))
        form.addRow("Linha:", QLabel(str(row_number)))
        current = QLineEdit("[vazio]" if cell.is_empty else cell.display_text)
        current.setReadOnly(True)
        form.addRow("Valor atual:", current)
        self._new = QLineEdit("" if cell.is_empty else cell.display_text)
        form.addRow("Novo valor:", self._new)
        self._empty = QCheckBox("Deixar a célula vazia")
        self._empty.toggled.connect(lambda on: self._new.setEnabled(not on))
        form.addRow("", self._empty)
        self._reason = QPlainTextEdit()
        self._reason.setPlaceholderText(
            "Obrigatório. Ex.: nome corrigido conforme requerimento nº 12/2026."
        )
        self._reason.setFixedHeight(70)
        form.addRow("Motivo:", self._reason)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Registrar correção")
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._original = None if cell.is_empty else cell.display_text

    def _accept(self) -> None:
        if len(self.reason) < 5:
            QMessageBox.warning(self, "Motivo", "Descreva o motivo da correção.")
            return
        if self.new_value == self._original:
            QMessageBox.information(self, "Sem alteração", "O novo valor é igual ao atual.")
            return
        self.accept()

    @property
    def new_value(self) -> str | None:
        return None if self._empty.isChecked() else self._new.text()

    @property
    def reason(self) -> str:
        return self._reason.toPlainText().strip()


__all__ = ["CellEditDialog"]
