"""Diálogo de criação e edição de metadados de projeto."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)

from padroniza.core.contracts import ProjectCreateInput, ProjectDTO


class ProjectDialog(QDialog):
    """Formulário reutilizável para criar ou editar um projeto."""

    def __init__(self, parent: object = None, *, existing: ProjectDTO | None = None) -> None:
        super().__init__(parent)  # type: ignore[arg-type]
        self._existing = existing
        self.setWindowTitle("Editar projeto" if existing else "Novo projeto")
        self.setMinimumWidth(520)
        self.setModal(True)

        title = QLabel("Editar projeto" if existing else "Criar novo projeto")
        title.setObjectName("SectionTitle")

        self._name = QLineEdit(existing.name if existing else "")
        self._name.setPlaceholderText("Ex.: Concurso Prefeitura Municipal 2026")
        self._institution = QLineEdit(existing.institution if existing else "")
        self._institution.setPlaceholderText("Ex.: Prefeitura Municipal")
        self._selection = QLineEdit(existing.selection_process if existing else "")
        self._selection.setPlaceholderText("Ex.: Concurso Público")
        self._notice = QLineEdit(existing.notice_number if existing else "")
        self._notice.setPlaceholderText("Ex.: Edital nº 001/2026")
        self._date = QLineEdit(existing.reference_date if existing else "")
        self._date.setPlaceholderText("Ex.: 20/12/2026")
        self._responsible = QLineEdit(existing.responsible if existing else "")
        self._responsible.setPlaceholderText("Nome do responsável")
        self._description = QTextEdit(existing.description if existing else "")
        self._description.setFixedHeight(84)
        self._description.setPlaceholderText("Observações ou escopo do projeto (opcional).")

        form = QFormLayout()
        form.setSpacing(10)
        form.addRow("Nome do projeto *:", self._name)
        form.addRow("Instituição:", self._institution)
        form.addRow("Processo seletivo:", self._selection)
        form.addRow("Número do edital:", self._notice)
        form.addRow("Data de referência:", self._date)
        form.addRow("Responsável:", self._responsible)
        form.addRow("Descrição:", self._description)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel_btn = QPushButton("Cancelar")
        cancel_btn.setObjectName("SecondaryButton")
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)

        save_btn = QPushButton("Salvar alterações" if existing else "Criar projeto")
        save_btn.setObjectName("PrimaryButton")
        save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        save_btn.clicked.connect(self._validate_and_accept)
        buttons.addWidget(cancel_btn)
        buttons.addWidget(save_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(14)
        layout.addWidget(title)
        layout.addLayout(form)
        layout.addLayout(buttons)

    def _validate_and_accept(self) -> None:
        if not self._name.text().strip():
            QMessageBox.warning(
                self,
                "Campo obrigatório",
                "Informe o nome do projeto antes de salvar.",
            )
            self._name.setFocus()
            return
        self.accept()

    def build_input(self) -> ProjectCreateInput:
        """Retorna os dados validados preenchidos pelo usuário."""
        return ProjectCreateInput(
            name=self._name.text().strip(),
            description=self._description.toPlainText().strip(),
            institution=self._institution.text().strip(),
            selection_process=self._selection.text().strip(),
            notice_number=self._notice.text().strip(),
            reference_date=self._date.text().strip(),
            responsible=self._responsible.text().strip(),
        )
