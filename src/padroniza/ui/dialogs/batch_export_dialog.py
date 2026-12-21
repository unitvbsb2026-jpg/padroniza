"""Exportação em lote: vários documentos e formatos de uma vez, cada um auditado."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from padroniza.core.contracts import DocumentDTO
from padroniza.exporters import ExportFormat, ExportResult

_STATUS = {
    "APROVADO": ("Aprovado", "#26966B"),
    "APROVADO_COM_RESSALVAS": ("Aprovado c/ ressalvas", "#C9831A"),
    "REPROVADO": ("Reprovado", "#D84A4A"),
}


class BatchExportDialog(QDialog):
    """Escolha de documentos, formatos e pasta; o trabalho roda em segundo plano."""

    def __init__(
        self,
        parent: QWidget | None,
        *,
        documents: list[DocumentDTO],
        default_dir: Path,
        start: Callable[[list[str], list[ExportFormat], Path, bool], None],
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Exportar em lote")
        self.setMinimumSize(560, 520)
        self._start = start
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("<b>Documentos</b>"))
        self._docs = QListWidget()
        for doc in documents:
            item = QListWidgetItem(doc.title)
            item.setData(Qt.ItemDataRole.UserRole, doc.id)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            self._docs.addItem(item)
        layout.addWidget(self._docs, 1)

        layout.addWidget(QLabel("<b>Formatos</b>"))
        formats = QHBoxLayout()
        self._formats: dict[ExportFormat, QCheckBox] = {}
        for fmt in ExportFormat:
            box = QCheckBox(fmt.value.upper())
            box.setChecked(fmt == ExportFormat.PDF)
            formats.addWidget(box)
            self._formats[fmt] = box
        self._pdfa = QCheckBox("PDF em formato PDF/A (arquivamento)")
        formats.addWidget(self._pdfa)
        formats.addStretch(1)
        layout.addLayout(formats)

        layout.addWidget(QLabel("<b>Pasta de destino</b>"))
        folder = QHBoxLayout()
        self._folder = QLineEdit(str(default_dir))
        pick = QPushButton("Escolher…")
        pick.clicked.connect(self._pick_folder)
        folder.addWidget(self._folder, 1)
        folder.addWidget(pick)
        layout.addLayout(folder)
        hint = QLabel(
            "Arquivos existentes nunca são sobrescritos. Cada arquivo gerado é relido e "
            "conferido; os reprovados recebem o sufixo _REPROVADO. Cada um vem com o seu "
            "relatório de conferência em PDF."
        )
        hint.setWordWrap(True)
        hint.setObjectName("MutedText")
        layout.addWidget(hint)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Cancelar")
        cancel.clicked.connect(self.reject)
        go = QPushButton("Exportar")
        go.setObjectName("PrimaryButton")
        go.clicked.connect(self._go)
        buttons.addWidget(cancel)
        buttons.addWidget(go)
        layout.addLayout(buttons)

    def _pick_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Pasta de destino", self._folder.text())
        if folder:
            self._folder.setText(folder)

    def _go(self) -> None:
        ids = [
            str(self._docs.item(i).data(Qt.ItemDataRole.UserRole))
            for i in range(self._docs.count())
            if self._docs.item(i).checkState() == Qt.CheckState.Checked
        ]
        formats = [fmt for fmt, box in self._formats.items() if box.isChecked()]
        if not ids or not formats:
            QMessageBox.warning(self, "Exportar em lote", "Escolha documentos e formatos.")
            return
        folder = Path(self._folder.text().strip())
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.critical(self, "Pasta", f"Não foi possível usar a pasta: {exc}")
            return
        self._start(ids, formats, folder, self._pdfa.isChecked())
        self.accept()


class BatchResultDialog(QDialog):
    """Resumo da exportação em lote."""

    def __init__(self, parent: QWidget | None, results: list[ExportResult], titles: dict[str, Any]):
        super().__init__(parent)
        self.setWindowTitle("Resultado da exportação em lote")
        self.resize(900, 480)
        layout = QVBoxLayout(self)
        approved = sum(1 for r in results if r.approved)
        summary = QLabel(
            f"<b>{len(results)}</b> arquivo(s) gerado(s): <b>{approved}</b> aprovado(s), "
            f"<b>{len(results) - approved}</b> reprovado(s)."
        )
        layout.addWidget(summary)
        table = QTableWidget(len(results), 4)
        table.setHorizontalHeaderLabels(["Documento", "Formato", "Auditoria", "Arquivo"])
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        for row, result in enumerate(results):
            label, color = _STATUS.get(result.integrity_status or "", ("—", "#000000"))
            values = [
                str(titles.get(result.document_id or "", result.path.stem)),
                result.export_format.value.upper(),
                label,
                str(result.path),
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                if col == 2:
                    item.setForeground(QColor(color))
                table.setItem(row, col, item)
        table.resizeColumnsToContents()
        layout.addWidget(table, 1)
        buttons = QHBoxLayout()
        if results:
            folder = results[0].path.parent
            open_btn = QPushButton("Abrir pasta")
            open_btn.clicked.connect(
                lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
            )
            buttons.addWidget(open_btn)
        buttons.addStretch(1)
        close = QPushButton("Fechar")
        close.setObjectName("PrimaryButton")
        close.clicked.connect(self.accept)
        buttons.addWidget(close)
        layout.addLayout(buttons)


__all__ = ["BatchExportDialog", "BatchResultDialog"]
