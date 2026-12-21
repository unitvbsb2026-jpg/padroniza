"""Resultado de uma exportação, com o veredito da auditoria pós-exportação."""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from padroniza.exporters import ExportResult

_STATUS_TEXT = {
    "APROVADO": ("Aprovado", "#26966B", "Todas as células do arquivo conferem com a Camada B."),
    "APROVADO_COM_RESSALVAS": (
        "Aprovado com ressalvas",
        "#C9831A",
        "Os dados conferem, mas há pontos que exigem atenção (veja abaixo).",
    ),
    "REPROVADO": (
        "Reprovado",
        "#D84A4A",
        "O arquivo NÃO confere com os dados. Ele foi marcado com o sufixo _REPROVADO "
        "e não deve ser publicado.",
    ),
}


class ExportResultDialog(QDialog):
    def __init__(self, parent: QWidget | None, result: ExportResult) -> None:
        super().__init__(parent)
        self.setWindowTitle("Exportação concluída")
        self.setMinimumWidth(640)
        status = result.integrity_status or "REPROVADO"
        label, color, explanation = _STATUS_TEXT.get(status, _STATUS_TEXT["REPROVADO"])

        layout = QVBoxLayout(self)
        badge = QLabel(f"Auditoria do arquivo: {label}")
        badge.setStyleSheet(
            f"font-size: 16px; font-weight: 600; color: white; background: {color};"
            "padding: 8px 12px; border-radius: 6px;"
        )
        layout.addWidget(badge)
        info = QLabel(explanation)
        info.setWordWrap(True)
        layout.addWidget(info)

        details = [
            f"<b>Arquivo:</b> {result.path}",
            f"<b>Formato:</b> {result.export_format.value.upper()}",
        ]
        if result.page_count:
            details.append(f"<b>Páginas:</b> {result.page_count}")
        rows = sum(result.row_counts.values())
        details.append(f"<b>Linhas de dados:</b> {rows}")
        details.append(f"<b>SHA-256:</b> <code>{result.sha256}</code>")
        if result.report_path is not None:
            details.append(f"<b>Relatório de conferência:</b> {result.report_path.name}")
        text = QLabel("<br>".join(details))
        text.setWordWrap(True)
        text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(text)

        if result.audit_issues:
            layout.addWidget(QLabel("Ocorrências da conferência:"))
            issues = QListWidget()
            issues.addItems(list(result.audit_issues))
            layout.addWidget(issues, 1)

        buttons = QHBoxLayout()
        if result.report_path is not None:
            report_path = result.report_path
            open_report = QPushButton("Abrir relatório de conferência")
            open_report.clicked.connect(
                lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(report_path)))
            )
            buttons.addWidget(open_report)
        open_folder = QPushButton("Abrir pasta")
        open_folder.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(result.path.parent)))
        )
        buttons.addWidget(open_folder)
        buttons.addStretch(1)
        close = QPushButton("Fechar")
        close.setObjectName("PrimaryButton")
        close.clicked.connect(self.accept)
        buttons.addWidget(close)
        layout.addLayout(buttons)


__all__ = ["ExportResultDialog"]
