"""Página de Auditoria: histórico de exportações e relatórios de integridade."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from padroniza.core.contracts import ExportJobDTO, IntegrityStatus, ProjectDTO
from padroniza.core.exceptions import PadronizaError
from padroniza.services import ExportService
from padroniza.ui.pages.base_page import BasePage

_COLORS = {
    IntegrityStatus.APPROVED: "#26966B",
    IntegrityStatus.APPROVED_WITH_WARNINGS: "#C9831A",
    IntegrityStatus.REJECTED: "#D84A4A",
}
_LABELS = {
    IntegrityStatus.APPROVED: "Aprovado",
    IntegrityStatus.APPROVED_WITH_WARNINGS: "Aprovado c/ ressalvas",
    IntegrityStatus.REJECTED: "Reprovado",
}


class AuditPage(BasePage):
    page_id = "audit"
    page_title = "Auditoria"

    def __init__(
        self,
        export_service: ExportService,
        *,
        get_active_project: Callable[[], ProjectDTO | None],
    ) -> None:
        super().__init__()
        self._service = export_service
        self._get_project = get_active_project
        self._jobs: list[ExportJobDTO] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("Auditoria")
        title.setObjectName("PageTitle")
        subtitle = QLabel(
            "Cada arquivo exportado é relido e comparado célula a célula com a Camada B. "
            "Selecione uma exportação para ver o relatório."
        )
        subtitle.setObjectName("PageSubtitle")
        subtitle.setWordWrap(True)
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box, 1)
        report_btn = QPushButton("Relatório de conferência (PDF)")
        report_btn.clicked.connect(self._open_report)
        header.addWidget(report_btn)
        refresh = QPushButton("Atualizar")
        refresh.clicked.connect(self.refresh)
        header.addWidget(refresh)
        layout.addLayout(header)

        self._project_lbl = QLabel("")
        layout.addWidget(self._project_lbl)

        splitter = QSplitter(Qt.Orientation.Vertical)
        self._table = QTableWidget(0, 6)
        self._table.setHorizontalHeaderLabels(
            ["Data/Hora", "Documento", "Formato", "Auditoria", "Ocorrências", "Arquivo"]
        )
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.verticalHeader().setVisible(False)
        self._table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        self._table.itemSelectionChanged.connect(self._show_report)
        splitter.addWidget(self._table)
        self._issues = QListWidget()
        splitter.addWidget(self._issues)
        splitter.setSizes([400, 200])
        layout.addWidget(splitter, 1)

    def refresh(self) -> None:
        project = self._get_project()
        self._issues.clear()
        if project is None:
            self._project_lbl.setText("Abra um projeto para ver suas exportações.")
            self._jobs = []
            self._table.setRowCount(0)
            return
        self._project_lbl.setText(f"Projeto: {project.name}")
        self._jobs = self._service.list_exports(project.id)
        self._table.setRowCount(len(self._jobs))
        for row, job in enumerate(self._jobs):
            values = [
                job.created_at.astimezone().strftime("%d/%m/%Y %H:%M:%S"),
                job.document_title,
                job.export_format.upper(),
                _LABELS[job.status],
                str(job.divergence_count),
                job.output_path,
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                if col == 3:
                    item.setForeground(QColor(_COLORS[job.status]))
                self._table.setItem(row, col, item)
        self._table.resizeColumnsToContents()

    def _open_report(self) -> None:
        row = self._table.currentRow()
        if row < 0 or row >= len(self._jobs):
            QMessageBox.information(self, "Relatório", "Selecione uma exportação na lista.")
            return
        job = self._jobs[row]
        try:
            path = self._service.write_report_pdf(job.id)
        except PadronizaError as exc:
            QMessageBox.critical(self, "Relatório", str(exc))
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _show_report(self) -> None:
        self._issues.clear()
        row = self._table.currentRow()
        if row < 0 or row >= len(self._jobs):
            return
        job = self._jobs[row]
        self._issues.addItem(f"SHA-256 do arquivo: {job.sha256}")
        if job.integrity_report_id is None:
            return
        report = self._service.get_report(job.integrity_report_id)
        if report is None:
            return
        self._issues.addItem(
            f"Origem: {report.source_file_name} (SHA-256 {report.source_sha256[:16]}…) · "
            f"linhas originais {report.original_row_count} · esperadas "
            f"{report.processed_row_count} · no arquivo {report.exported_row_count}"
        )
        if not report.divergences:
            self._issues.addItem("Nenhuma ocorrência: todas as células conferem.")
        for issue in report.divergences:
            self._issues.addItem(f"[{issue.severity.value}] {issue.message}")


__all__ = ["AuditPage"]
