"""Página real de Importação Universal com pré-visualização e grade virtual."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from padroniza.core.contracts import (
    CancellationToken,
    DataLayer,
    DataTableSummaryDTO,
    FileInspectionResult,
    ImportedDataset,
    ImportOptions,
    ProgressCallback,
    ProjectDTO,
    TablePageSliceDTO,
    TableRowSliceDTO,
)
from padroniza.core.exceptions import PadronizaError
from padroniza.services import ImportService, IntegrityService
from padroniza.ui.dialogs.cell_edit_dialog import CellEditDialog
from padroniza.ui.dialogs.ocr_review_dialog import OcrReviewDialog
from padroniza.ui.pages.base_page import BasePage
from padroniza.ui.themes import ThemePalette
from padroniza.ui.widgets import StatusBadge, VirtualDataGrid

_FILE_FILTER = (
    "Todos os formatos suportados ("
    "*.xlsx *.xlsm *.xls *.ods *.csv *.tsv *.docx *.doc *.odt *.rtf *.pdf "
    "*.txt *.json *.xml *.html *.htm *.png *.jpg *.jpeg *.tif *.tiff);;"
    "Todos os arquivos (*.*)"
)


class ImportPage(BasePage):
    """Assistente integrado de importação, conferência de alertas e grade virtual."""

    page_id = "import"
    page_title = "Importar arquivos"

    def __init__(
        self,
        import_service: ImportService,
        palette: ThemePalette,
        *,
        get_active_project: Callable[[], ProjectDTO | None],
        run_background: Callable[..., object],
        on_data_changed: Callable[[], None],
        integrity_service: IntegrityService | None = None,
    ) -> None:
        super().__init__()
        self._integrity = integrity_service
        self._service = import_service
        self._palette = palette
        self._get_active_project = get_active_project
        self._run_background = run_background
        self._on_data_changed = on_data_changed

        self._selected_file: Path | None = None
        self._last_preview: tuple[FileInspectionResult, ImportedDataset] | None = None
        self._tables_cache: list[DataTableSummaryDTO] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(14)

        # Cabeçalho
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("Importar arquivos")
        title.setObjectName("PageTitle")
        subtitle = QLabel(
            "Selecione qualquer planilha, documento ou PDF digital. Os dados brutos são "
            "preservados com hash SHA-256 na Camada A antes de qualquer operação."
        )
        subtitle.setObjectName("PageSubtitle")
        subtitle.setWordWrap(True)
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box, 1)

        pick_btn = QPushButton("Selecionar arquivo...")
        pick_btn.setObjectName("PrimaryButton")
        pick_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        pick_btn.clicked.connect(self._pick_file)
        header.addWidget(pick_btn)
        layout.addLayout(header)

        # Painel de opções do assistente
        opts_card = QFrame()
        opts_card.setObjectName("SectionCard")
        opts_layout = QVBoxLayout(opts_card)
        opts_layout.setContentsMargins(16, 12, 16, 12)
        opts_layout.setSpacing(10)

        file_row = QHBoxLayout()
        self._file_label = QLabel("Nenhum arquivo selecionado.")
        self._file_label.setObjectName("MutedText")
        file_row.addWidget(self._file_label, 1)
        self._format_badge = StatusBadge("Aguardando", variant="neutral", palette=palette)
        file_row.addWidget(self._format_badge)
        opts_layout.addLayout(file_row)

        controls = QHBoxLayout()
        controls.setSpacing(12)

        self._has_header = QCheckBox("Primeira linha é cabeçalho")
        self._has_header.setChecked(True)
        controls.addWidget(self._has_header)

        controls.addWidget(QLabel("Linha cabeçalho:"))
        self._header_row = QSpinBox()
        self._header_row.setMinimum(1)
        self._header_row.setMaximum(500)
        self._header_row.setValue(1)
        controls.addWidget(self._header_row)

        controls.addWidget(QLabel("Separador CSV:"))
        self._delimiter = QComboBox()
        self._delimiter.addItem("Autodetectar", None)
        self._delimiter.addItem("Ponto e vírgula (;)", ";")
        self._delimiter.addItem("Vírgula (,)", ",")
        self._delimiter.addItem("Tabulação (\\t)", "\t")
        self._delimiter.addItem("Pipe (|)", "|")
        controls.addWidget(self._delimiter)

        controls.addWidget(QLabel("Codificação:"))
        self._encoding = QComboBox()
        self._encoding.addItem("Autodetectar", None)
        self._encoding.addItem("UTF-8", "utf-8")
        self._encoding.addItem("UTF-8 com BOM", "utf-8-sig")
        self._encoding.addItem("Windows-1252", "cp1252")
        self._encoding.addItem("Latin-1", "latin-1")
        controls.addWidget(self._encoding)

        controls.addStretch(1)

        self._preview_btn = QPushButton("Pré-visualizar")
        self._preview_btn.setObjectName("SecondaryButton")
        self._preview_btn.setEnabled(False)
        self._preview_btn.clicked.connect(self._run_preview)
        controls.addWidget(self._preview_btn)

        self._confirm_btn = QPushButton("Confirmar importação")
        self._confirm_btn.setObjectName("PrimaryButton")
        self._confirm_btn.setEnabled(False)
        self._confirm_btn.clicked.connect(self._confirm_import)
        controls.addWidget(self._confirm_btn)

        opts_layout.addLayout(controls)

        self._issues_label = QLabel("")
        self._issues_label.setObjectName("MutedText")
        self._issues_label.setWordWrap(True)
        opts_layout.addWidget(self._issues_label)

        layout.addWidget(opts_card)

        # Seletor de tabelas importadas do projeto
        tables_bar = QHBoxLayout()
        tables_bar.addWidget(QLabel("Tabelas salvas no projeto:"))
        self._tables_combo = QComboBox()
        self._tables_combo.setMinimumWidth(280)
        self._tables_combo.currentIndexChanged.connect(self._on_table_selected)
        tables_bar.addWidget(self._tables_combo, 1)
        layout.addLayout(tables_bar)

        # Grade virtual paginada
        self._grid = VirtualDataGrid(
            palette,
            on_fetch_page=self._fetch_page,
            on_edit_cell=self._edit_cell if integrity_service is not None else None,
        )
        layout.addWidget(self._grid, 1)

        self.refresh()

    def _build_options(self) -> ImportOptions:
        return ImportOptions(
            has_header=self._has_header.isChecked(),
            header_row_index=max(self._header_row.value() - 1, 0),
            delimiter=self._delimiter.currentData(),
            encoding=self._encoding.currentData(),
        )

    def _pick_file(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self,
            "Selecionar arquivo para importação",
            "",
            _FILE_FILTER,
        )
        if not selected:
            return
        self._selected_file = Path(selected)
        try:
            inspection = self._service.inspect_source(self._selected_file)
        except PadronizaError as exc:
            QMessageBox.critical(self, "Erro ao inspecionar arquivo", exc.message)
            return

        self._file_label.setText(
            f"{inspection.original_name}  |  {inspection.size_bytes} bytes  |  "
            f"SHA-256: {inspection.sha256[:16]}..."
        )
        self._format_badge.set_status(
            inspection.detected_format.value,
            "warning" if inspection.has_macros else "info",
            self._palette,
        )
        if inspection.warnings:
            self._issues_label.setText("Alertas: " + " | ".join(inspection.warnings))
        else:
            self._issues_label.setText("Pronto para pré-visualização.")
        self._preview_btn.setEnabled(True)
        self._confirm_btn.setEnabled(False)
        self._run_preview()

    def _run_preview(self) -> None:
        if self._selected_file is None:
            return
        file_path = self._selected_file
        options = self._build_options()

        def _task(
            token: CancellationToken,
            report: ProgressCallback,
        ) -> tuple[FileInspectionResult, ImportedDataset]:
            return self._service.preview_file(
                file_path,
                options,
                cancel_token=token,
                progress=report,
            )

        def _done(result: tuple[FileInspectionResult, ImportedDataset]) -> None:
            self._last_preview = result
            _insp, dataset = result
            if dataset.issues:
                self._issues_label.setText(
                    f"{len(dataset.issues)} aviso(s): "
                    + " | ".join(i.message for i in dataset.issues[:3])
                )
            else:
                self._issues_label.setText(
                    f"Pré-visualização OK — {len(dataset.tables)} tabela(s) identificada(s)."
                )
            is_ocr = bool(dataset.parameters_used.get("ocr"))
            self._confirm_btn.setText(
                "Revisar OCR e importar" if is_ocr else "Confirmar importação"
            )
            if dataset.tables:
                first = dataset.tables[0]
                preview_rows = [
                    TableRowSliceDTO(
                        row_id=f"preview-{idx}",
                        row_index=idx,
                        display_order=idx,
                        is_empty=idx in set(first.empty_row_indices),
                        is_duplicate=idx in set(first.duplicate_row_indices),
                        is_edited=False,
                        cells=row,
                    )
                    for idx, row in enumerate(first.rows[:100])
                ]
                self._grid.load_static_page(
                    TablePageSliceDTO(
                        table_id="preview",
                        table_name=first.source_name,
                        layer=DataLayer.ORIGINAL,
                        headers=first.headers,
                        total_rows=len(first.rows),
                        offset=0,
                        limit=100,
                        rows=preview_rows,
                    )
                )
                self._confirm_btn.setEnabled(True)
            else:
                self._grid.clear()
                self._confirm_btn.setEnabled(False)

        self._run_background(
            f"Pré-visualizando {file_path.name}...",
            _task,
            on_finished=_done,
        )

    def _confirm_import(self) -> None:
        if self._selected_file is None:
            return
        project = self._get_active_project()
        if project is None:
            QMessageBox.warning(
                self,
                "Nenhum projeto aberto",
                "Abra ou crie um projeto na aba 'Projetos' antes de confirmar a importação.",
            )
            return

        file_path = self._selected_file
        options = self._build_options()
        reviewed = None
        corrections: list[dict[str, object]] | None = None
        preview = self._last_preview
        if preview is not None and preview[1].parameters_used.get("ocr"):
            dialog = OcrReviewDialog(self, preview[1])
            if not dialog.exec():
                return
            reviewed = preview
            corrections = dialog.corrections

        def _task(
            token: CancellationToken,
            report: ProgressCallback,
        ) -> object:
            return self._service.import_file(
                project.id,
                file_path,
                options,
                cancel_token=token,
                progress=report,
                reviewed=reviewed,
                ocr_corrections=corrections,
            )

        def _done(_result: object) -> None:
            self._issues_label.setText(
                f"Arquivo '{file_path.name}' importado nas Camadas A (Original) e B (Trabalho)."
            )
            self._confirm_btn.setEnabled(False)
            self._on_data_changed()
            self.refresh()

        self._run_background(
            f"Importando {file_path.name}...",
            _task,
            on_finished=_done,
        )

    def _fetch_page(
        self,
        table_id: str,
        offset: int,
        limit: int,
        search: str,
    ) -> TablePageSliceDTO:
        return self._service.get_table_page(table_id, offset=offset, limit=limit, search=search)

    def _edit_cell(self, table_id: str, row: TableRowSliceDTO, col: int, header: str) -> None:
        if self._integrity is None or col < 0 or col >= len(row.cells):
            return
        dialog = CellEditDialog(
            self, header=header, row_number=row.row_index + 1, cell=row.cells[col]
        )
        if not dialog.exec():
            return
        try:
            self._integrity.edit_cell(
                table_id, row.row_id, col, dialog.new_value, reason=dialog.reason
            )
        except PadronizaError as exc:
            QMessageBox.critical(self, "Correção não registrada", str(exc))
            return
        self._grid.reload()
        self._on_data_changed()

    def _on_table_selected(self) -> None:
        table_id = self._tables_combo.currentData()
        if isinstance(table_id, str) and table_id:
            self._grid.load_table(table_id)

    def refresh(self) -> None:
        project = self._get_active_project()
        self._tables_combo.blockSignals(True)
        self._tables_combo.clear()
        if project is None:
            self._tables_cache = []
            self._tables_combo.addItem("Abra um projeto para ver suas tabelas", None)
        else:
            self._tables_cache = self._service.list_tables(project.id, layer=DataLayer.WORKING)
            if not self._tables_cache:
                self._tables_combo.addItem("Nenhuma tabela importada neste projeto", None)
            else:
                for tbl in self._tables_cache:
                    self._tables_combo.addItem(
                        f"{tbl.name} ({tbl.row_count} linhas x {tbl.column_count} cols)",
                        tbl.id,
                    )
        self._tables_combo.blockSignals(False)
        if self._tables_cache and self._last_preview is None:
            self._grid.load_table(self._tables_cache[0].id)

    def apply_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self._format_badge.apply_palette(palette)
        self._grid.apply_palette(palette)
