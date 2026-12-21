"""Página do editor documental (Camada C): documentos, blocos, preview e exportação."""

from __future__ import annotations

import copy
from collections.abc import Callable
from pathlib import Path
from typing import Any, ClassVar

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from padroniza.core.contracts import (
    BlockType,
    CancellationToken,
    DataLayer,
    DataTableSummaryDTO,
    DocumentCreateInput,
    DocumentDTO,
    DocumentUpdateInput,
    ProgressUpdate,
)
from padroniza.core.exceptions import PadronizaError
from padroniza.exporters import ExportFormat, ExportResult
from padroniza.services import (
    DocumentService,
    ExportService,
    ImportService,
    ProjectService,
    StandardizeService,
    TemplateService,
)
from padroniza.ui.dialogs import ExportResultDialog, NewFromTemplateDialog, PageSetupDialog
from padroniza.ui.dialogs.batch_export_dialog import BatchExportDialog, BatchResultDialog
from padroniza.ui.pages.base_page import BasePage
from padroniza.ui.themes import ThemePalette
from padroniza.ui.widgets.block_editor import BlockEditor
from padroniza.ui.widgets.document_preview import DocumentPreview

_BLOCK_ID_ROLE = Qt.ItemDataRole.UserRole


class DocumentPage(BasePage):
    """Editor documental modular da Camada C."""

    page_id = "editor"
    page_title = "Editor Documental"

    def __init__(
        self,
        document_service: DocumentService,
        project_service: ProjectService,
        palette: ThemePalette,
        *,
        export_service: ExportService,
        import_service: ImportService,
        run_background: Callable[..., Any],
        template_service: TemplateService | None = None,
    ) -> None:
        super().__init__()
        self._doc_service = document_service
        self._project_service = project_service
        self._export_service = export_service
        self._import_service = import_service
        self._template_service = template_service
        self._run_background = run_background
        self._palette = palette
        self._current_project_id: str | None = None
        self._current_document: DocumentDTO | None = None
        self._preview_request = 0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)

        # Cabeçalho
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("Editor Documental (Camada C)")
        title.setObjectName("PageTitle")
        subtitle = QLabel(
            "Componha documentos com textos, tabelas, cabeçalhos e rodapés, visualize as "
            "páginas e exporte sem alterar os dados originais (Camadas A/B)."
        )
        subtitle.setObjectName("PageSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box, 1)

        self._project_combo = QComboBox()
        self._project_combo.setMinimumWidth(220)
        self._project_combo.currentIndexChanged.connect(self._on_project_changed)
        header.addWidget(self._project_combo)

        if template_service is not None:
            from_template_btn = QPushButton("Novo a partir de modelo")
            from_template_btn.setObjectName("PrimaryButton")
            from_template_btn.clicked.connect(self._create_from_template)
            header.addWidget(from_template_btn)

        if template_service is not None:
            standardize_btn = QPushButton("Padronizar documento…")
            standardize_btn.setToolTip(
                "Traz um DOCX, PDF ou TXT existente para o padrão do órgão, sem mudar o texto."
            )
            standardize_btn.clicked.connect(self._standardize)
            header.addWidget(standardize_btn)

        new_doc_btn = QPushButton("Documento em branco")
        new_doc_btn.clicked.connect(self._create_document)
        header.addWidget(new_doc_btn)
        layout.addLayout(header)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(8)

        # Painel esquerdo: documentos e blocos
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)

        left_layout.addWidget(QLabel("Documentos do Projeto:"))
        self._doc_combo = QComboBox()
        self._doc_combo.currentIndexChanged.connect(self._on_document_changed)
        left_layout.addWidget(self._doc_combo)

        left_layout.addWidget(QLabel("Blocos do Documento:"))
        self._blocks_list = QListWidget()
        left_layout.addWidget(self._blocks_list)

        block_btn_layout = QHBoxLayout()
        add_btn = QPushButton("+ Adicionar bloco ▾")
        add_btn.setToolTip("O bloco novo entra logo depois do bloco selecionado.")
        menu = QMenu(add_btn)
        for label, preset in (
            ("Parágrafo", "paragrafo"),
            ("Título", "titulo"),
            ("Seção numerada (1. DAS…)", "secao"),
            ("Item numerado (1.1)", "item"),
            ("Subitem numerado (1.1.1)", "subitem"),
            ("Alínea (a, b, c)", "alinea"),
            ("Marcador (•)", "marcador"),
            ("Anexo (ANEXO I…)", "anexo"),
            (None, None),
            ("Tabela importada", "tabela"),
            ("Tabela digitada…", "tabela_digitada"),
            ("Assinaturas", "assinatura"),
            ("Quebra de página", "quebra"),
            (None, None),
            ("Cabeçalho", "cabecalho"),
            ("Rodapé", "rodape"),
        ):
            if label is None:
                menu.addSeparator()
                continue
            action = menu.addAction(label)
            action.triggered.connect(lambda _c=False, p=preset: self._add_preset(str(p)))
        add_btn.setMenu(menu)
        block_btn_layout.addWidget(add_btn, 1)
        left_layout.addLayout(block_btn_layout)

        block_actions = QHBoxLayout()
        up_btn = QPushButton("▲ Subir")
        up_btn.clicked.connect(lambda: self._move_block(-1))
        down_btn = QPushButton("▼ Descer")
        down_btn.clicked.connect(lambda: self._move_block(1))
        remove_block_btn = QPushButton("Remover")
        remove_block_btn.clicked.connect(self._remove_block)
        block_actions.addWidget(up_btn)
        block_actions.addWidget(down_btn)
        block_actions.addWidget(remove_block_btn)
        left_layout.addLayout(block_actions)
        if template_service is not None:
            save_tpl_btn = QPushButton("Salvar documento como modelo…")
            save_tpl_btn.clicked.connect(self._save_as_template)
            left_layout.addWidget(save_tpl_btn)

        props_form = QFormLayout()
        self._title_lbl = QLabel("-")
        props_form.addRow("Título:", self._title_lbl)
        self._size_lbl = QLabel("-")
        props_form.addRow("Papel:", self._size_lbl)
        self._orient_lbl = QLabel("-")
        props_form.addRow("Orientação:", self._orient_lbl)
        self._pages_lbl = QLabel("-")
        props_form.addRow("Páginas:", self._pages_lbl)
        left_layout.addLayout(props_form)
        page_btn = QPushButton("Configurar página…")
        page_btn.clicked.connect(self._page_setup)
        left_layout.addWidget(page_btn)

        self._block_editor = BlockEditor(
            list_tables=self._working_tables,
            store_logo=template_service.store_logo if template_service is not None else None,
            group_values=template_service.group_values if template_service is not None else None,
        )
        self._block_editor.applied.connect(self._apply_block)
        self._block_editor.error.connect(
            lambda msg: QMessageBox.warning(self, "Propriedades do bloco", msg)
        )
        editor_scroll = QScrollArea()
        editor_scroll.setWidgetResizable(True)
        editor_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        editor_scroll.setWidget(self._block_editor)
        self._blocks_list.currentItemChanged.connect(lambda *_a: self._on_block_selected())

        left_split = QSplitter(Qt.Orientation.Vertical)
        left_split.addWidget(left_widget)
        left_split.addWidget(editor_scroll)
        left_split.setSizes([380, 420])
        splitter.addWidget(left_split)

        # Painel direito: preview e exportação
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(0, 0, 0, 0)

        export_bar = QHBoxLayout()
        refresh_btn = QPushButton("Atualizar preview")
        refresh_btn.clicked.connect(self._refresh_preview)
        export_bar.addWidget(refresh_btn)
        export_bar.addStretch(1)
        self._pdfa_box = QCheckBox("PDF/A")
        self._pdfa_box.setToolTip(
            "Gera o PDF no formato PDF/A-2b, exigido para arquivamento de longo prazo."
        )
        export_bar.addWidget(self._pdfa_box)
        self._export_buttons: list[QPushButton] = []
        for fmt in ExportFormat:
            btn = QPushButton(f"Exportar {fmt.value.upper()}")
            btn.clicked.connect(lambda _checked=False, f=fmt: self._export(f))
            export_bar.addWidget(btn)
            self._export_buttons.append(btn)
        batch_btn = QPushButton("Exportar em lote…")
        batch_btn.clicked.connect(self._batch_export)
        export_bar.addWidget(batch_btn)
        right_layout.addLayout(export_bar)

        preview_card = QWidget()
        preview_card.setObjectName("SectionCard")
        prev_layout = QVBoxLayout(preview_card)
        self._preview = DocumentPreview()
        prev_layout.addWidget(self._preview)
        right_layout.addWidget(preview_card, 1)

        splitter.addWidget(right_widget)
        splitter.setSizes([460, 640])
        layout.addWidget(splitter, 1)
        self._set_export_enabled(False)

    # -------------------------------------------------------------- loading

    def refresh(self) -> None:
        """Atualiza projetos e documentos."""
        projects = self._project_service.list_projects()
        self._project_combo.blockSignals(True)
        self._project_combo.clear()
        self._project_combo.addItem("-- Selecione um projeto --", None)
        for p in projects:
            self._project_combo.addItem(f"{p.name} ({p.id[:8]})", p.id)
        self._project_combo.blockSignals(False)

        if self._current_project_id:
            idx = self._project_combo.findData(self._current_project_id)
            if idx >= 0:
                self._project_combo.setCurrentIndex(idx)

        self._refresh_documents()

    def _on_project_changed(self) -> None:
        self._current_project_id = self._project_combo.currentData()
        self._refresh_documents()

    def _refresh_documents(self) -> None:
        self._doc_combo.blockSignals(True)
        self._doc_combo.clear()
        self._doc_combo.addItem("-- Nenhum documento --", None)
        self._current_document = None
        self._blocks_list.clear()

        if self._current_project_id:
            for d in self._doc_service.list_documents(self._current_project_id):
                self._doc_combo.addItem(d.title, d.id)

        self._doc_combo.blockSignals(False)
        self._on_document_changed()

    def _on_document_changed(self) -> None:
        doc_id = self._doc_combo.currentData()
        previous_item = self._blocks_list.currentItem()
        keep_block = (
            str(previous_item.data(_BLOCK_ID_ROLE))
            if previous_item is not None
            and self._current_document is not None
            and self._current_document.id == doc_id
            else None
        )
        self._blocks_list.blockSignals(True)
        self._blocks_list.clear()
        self._blocks_list.blockSignals(False)
        self._block_editor.clear()
        self._current_document = None
        self._pages_lbl.setText("-")

        if not doc_id:
            self._title_lbl.setText("-")
            self._size_lbl.setText("-")
            self._orient_lbl.setText("-")
            self._set_export_enabled(False)
            self._preview.show_message("Selecione um documento para visualização.")
            return

        try:
            doc = self._doc_service.get_document(doc_id)
        except PadronizaError as exc:
            self._preview.show_message(f"Erro ao carregar documento: {exc}")
            return
        if doc is None:
            self._title_lbl.setText("-")
            self._preview.show_message("Documento não encontrado.")
            return

        self._current_document = doc
        self._title_lbl.setText(doc.title)
        self._size_lbl.setText(doc.page_config.size.value)
        self._orient_lbl.setText(doc.page_config.orientation.value)
        self._blocks_list.blockSignals(True)
        for b in sorted(doc.blocks, key=lambda x: x.order):
            item = QListWidgetItem(f"[{b.order}] {b.block_type.value.upper()} — {_describe(b)}")
            item.setData(_BLOCK_ID_ROLE, b.id)
            self._blocks_list.addItem(item)
            if b.id == keep_block:
                self._blocks_list.setCurrentItem(item)
        self._blocks_list.blockSignals(False)
        self._on_block_selected()
        self._set_export_enabled(True)
        self._refresh_preview()

    # ------------------------------------------------------- block editing

    def _working_tables(self) -> list[DataTableSummaryDTO]:
        if not self._current_project_id:
            return []
        return self._import_service.list_tables(self._current_project_id, layer=DataLayer.WORKING)

    def _on_block_selected(self) -> None:
        doc = self._current_document
        item = self._blocks_list.currentItem()
        if doc is None or item is None:
            self._block_editor.clear()
            return
        block_id = str(item.data(_BLOCK_ID_ROLE))
        block = next((b for b in doc.blocks if b.id == block_id), None)
        if block is None:
            self._block_editor.clear()
        else:
            self._block_editor.edit(block)

    def _apply_block(self, block_id: str, content: dict[str, Any]) -> None:
        doc = self._current_document
        if doc is None:
            return
        try:
            self._doc_service.update_block(doc.id, block_id, content=content)
        except PadronizaError as exc:
            QMessageBox.critical(self, "Erro", str(exc))
            return
        self._on_document_changed()

    def _page_setup(self) -> None:
        doc = self._current_document
        if doc is None:
            QMessageBox.warning(self, "Aviso", "Selecione um documento primeiro.")
            return
        dialog = PageSetupDialog(self, doc.page_config)
        if not dialog.exec():
            return
        try:
            self._doc_service.update_document(
                doc.id, DocumentUpdateInput(page_config=dialog.config())
            )
        except PadronizaError as exc:
            QMessageBox.critical(self, "Erro", str(exc))
            return
        self._on_document_changed()

    # -------------------------------------------------------------- preview

    def _refresh_preview(self) -> None:
        doc = self._current_document
        if doc is None:
            return
        self._preview_request += 1
        request = self._preview_request
        document_id = doc.id
        self._preview.show_message("Gerando páginas…")

        def task(_token: object, _progress: object) -> bytes:
            return self._export_service.render_pdf_bytes(document_id)

        def done(result: object) -> None:
            if request != self._preview_request or not isinstance(result, bytes):
                return  # resposta de um documento que já não está selecionado
            self._preview.show_pdf(result)
            self._pages_lbl.setText(str(self._preview.page_count))

        worker = self._run_background("Gerando preview do documento", task, on_finished=done)
        worker.signals.failed.connect(
            lambda message: self._on_preview_failed(request, str(message))
        )

    def _on_preview_failed(self, request: int, message: str) -> None:
        if request == self._preview_request:
            self._preview.show_message(f"Não foi possível gerar as páginas:\n{message}")

    # --------------------------------------------------------------- export

    def _set_export_enabled(self, enabled: bool) -> None:
        for btn in self._export_buttons:
            btn.setEnabled(enabled)

    def _export(self, fmt: ExportFormat) -> None:
        doc = self._current_document
        if doc is None:
            QMessageBox.warning(self, "Aviso", "Selecione um documento primeiro.")
            return
        document_id = doc.id
        pdfa = self._pdfa_box.isChecked()
        self._set_export_enabled(False)

        def task(_token: object, _progress: object) -> ExportResult:
            return self._export_service.export_document(document_id, fmt, pdfa=pdfa)

        def done(result: object) -> None:
            self._set_export_enabled(self._current_document is not None)
            if isinstance(result, ExportResult):
                ExportResultDialog(self, result).exec()

        def failed(message: str) -> None:
            self._set_export_enabled(self._current_document is not None)
            QMessageBox.critical(self, "Falha na exportação", message)

        worker = self._run_background(f"Exportando {fmt.value.upper()}", task, on_finished=done)
        worker.signals.failed.connect(failed)

    def _batch_export(self) -> None:
        if not self._current_project_id:
            QMessageBox.warning(self, "Aviso", "Selecione um projeto primeiro.")
            return
        documents = self._doc_service.list_documents(self._current_project_id)
        if not documents:
            QMessageBox.information(self, "Exportar em lote", "Este projeto não tem documentos.")
            return
        titles = {d.id: d.title for d in documents}

        def start(ids: list[str], formats: list[ExportFormat], folder: Path, pdfa: bool) -> None:
            def task(
                token: CancellationToken, progress: Callable[[ProgressUpdate], None]
            ) -> object:
                def report(done: int, total: int, message: str) -> None:
                    progress(ProgressUpdate(current=done, total=total, message=message))

                results = self._export_service.export_batch(
                    ids,
                    formats,
                    output_dir=folder,
                    pdfa=pdfa,
                    progress=report,
                    cancelled=lambda: token.is_cancelled,
                )
                return results

            def done(result: object) -> None:
                if isinstance(result, list):
                    BatchResultDialog(self, result, titles).exec()

            worker = self._run_background("Exportação em lote", task, on_finished=done)
            worker.signals.failed.connect(
                lambda message: QMessageBox.critical(self, "Falha na exportação em lote", message)
            )

        BatchExportDialog(
            self,
            documents=documents,
            default_dir=self._export_service.default_output_dir,
            start=start,
        ).exec()

    # --------------------------------------------------------------- blocks

    def _create_document(self) -> None:
        if not self._current_project_id:
            QMessageBox.warning(self, "Aviso", "Selecione um projeto primeiro.")
            return

        title, ok = QInputDialog.getText(self, "Novo Documento", "Título do Documento:")
        if not ok or not title.strip():
            return

        try:
            self._doc_service.create_document(
                self._current_project_id,
                DocumentCreateInput(title=title.strip()),
            )
            self._refresh_documents()
        except PadronizaError as e:
            QMessageBox.critical(self, "Erro", str(e))

    def _create_from_template(self) -> None:
        if not self._current_project_id or self._template_service is None:
            QMessageBox.warning(self, "Aviso", "Selecione um projeto primeiro.")
            return
        dialog = NewFromTemplateDialog(
            self,
            project_id=self._current_project_id,
            template_service=self._template_service,
            import_service=self._import_service,
        )
        if dialog.exec() and dialog.created is not None:
            if len(dialog.created_many) > 1:
                QMessageBox.information(
                    self,
                    "Documentos criados",
                    f"{len(dialog.created_many)} documentos criados (um por valor). "
                    'Use "Exportar em lote" para gerar todos de uma vez.',
                )
            self._refresh_documents()
            idx = self._doc_combo.findData(dialog.created.id)
            if idx >= 0:
                self._doc_combo.setCurrentIndex(idx)

    def _save_as_template(self) -> None:
        doc = self._current_document
        if doc is None or self._template_service is None:
            QMessageBox.warning(self, "Aviso", "Selecione um documento primeiro.")
            return
        name, ok = QInputDialog.getText(self, "Salvar como modelo", "Nome do modelo:")
        if not ok or not name.strip():
            return
        code = "".join(ch if ch.isalnum() else "_" for ch in name.upper()).strip("_")[:60]
        code, ok = QInputDialog.getText(
            self, "Salvar como modelo", "Identificador (A-Z, 0-9 e _):", text=code or "MODELO"
        )
        if not ok:
            return
        try:
            template = self._template_service.save_document_as_template(
                doc.id, template_id=code.strip(), name=name.strip()
            )
        except (PadronizaError, ValueError) as exc:
            QMessageBox.critical(self, "Não foi possível salvar o modelo", str(exc))
            return
        QMessageBox.information(
            self, "Modelo salvo", f"Modelo '{template.name}' salvo (versão {template.version})."
        )

    def _move_block(self, delta: int) -> None:
        doc = self._current_document
        item = self._blocks_list.currentItem()
        if doc is None or item is None:
            return
        ordered = [b.id for b in sorted(doc.blocks, key=lambda b: b.order)]
        block_id = str(item.data(_BLOCK_ID_ROLE))
        pos = ordered.index(block_id)
        target = pos + delta
        if not 0 <= target < len(ordered):
            return
        ordered[pos], ordered[target] = ordered[target], ordered[pos]
        try:
            self._doc_service.reorder_blocks(doc.id, ordered)
        except PadronizaError as exc:
            QMessageBox.critical(self, "Erro", str(exc))
            return
        self._on_document_changed()
        self._blocks_list.setCurrentRow(target)

    def _choose_table(self) -> str | None:
        if not self._current_project_id:
            return None
        tables = self._import_service.list_tables(self._current_project_id, layer=DataLayer.WORKING)
        if not tables:
            QMessageBox.information(
                self,
                "Sem tabelas",
                "Este projeto ainda não tem tabelas importadas. Importe um arquivo primeiro.",
            )
            return None
        labels = [f"{t.name} — {t.row_count} linhas ({t.id[:8]})" for t in tables]
        choice, ok = QInputDialog.getItem(
            self, "Bloco de Tabela", "Tabela de trabalho (Camada B):", labels, 0, False
        )
        if not ok:
            return None
        return tables[labels.index(choice)].id

    _PRESETS: ClassVar[dict[str, tuple[BlockType, dict[str, Any]]]] = {
        "paragrafo": (BlockType.TEXT, {"text": "Novo parágrafo.", "align": "justify",
                                       "keep_with_next": False, "line_spacing": 1.3}),
        "titulo": (BlockType.TEXT, {"text": "TÍTULO", "align": "center", "bold": True,
                                    "font_size_pt": 12.0, "space_after_pt": 12.0}),
        "secao": (BlockType.TEXT, {"text": "DA SEÇÃO", "numbering": "item", "level": 1,
                                   "bold": True, "align": "left", "space_before_pt": 10.0}),
        "item": (BlockType.TEXT, {"text": "Texto do item.", "numbering": "item", "level": 2,
                                  "align": "justify", "keep_with_next": False}),
        "subitem": (BlockType.TEXT, {"text": "Texto do subitem.", "numbering": "item",
                                     "level": 3, "align": "justify", "keep_with_next": False}),
        "alinea": (BlockType.TEXT, {"text": "texto da alínea;", "numbering": "alinea",
                                    "indent_mm": 8.0, "keep_with_next": False}),
        "marcador": (BlockType.TEXT, {"text": "Texto do marcador.", "numbering": "marcador",
                                      "indent_mm": 8.0, "keep_with_next": False}),
        "anexo": (BlockType.TEXT, {"text": "TÍTULO DO ANEXO", "numbering": "anexo",
                                   "align": "center", "bold": True, "font_size_pt": 12.0,
                                   "page_break_before": True}),
        "assinatura": (BlockType.SIGNATURE, {"place_date": "Cidade/UF, data por extenso.",
                                             "signers": [{"name": "NOME", "role": "Cargo"}]}),
        "quebra": (BlockType.PAGE_BREAK, {}),
        "cabecalho": (BlockType.HEADER, {"layout": "brasao_centro", "lines": [
            {"text": "NOME DO ÓRGÃO", "font_size_pt": 10.5, "bold": True}],
            "show_rule_line": False}),
        "rodape": (BlockType.FOOTER, {"page_number_text": "Página {pagina} de {total_paginas}"}),
    }  # fmt: skip

    def _selected_block_id(self) -> str | None:
        item = self._blocks_list.currentItem()
        return str(item.data(_BLOCK_ID_ROLE)) if item is not None else None

    def _insert_block(self, block_type: BlockType, content: dict[str, Any]) -> None:
        """Insere depois do bloco selecionado e já abre o bloco novo para edição."""
        if not self._current_document:
            QMessageBox.warning(self, "Aviso", "Selecione um documento primeiro.")
            return
        before = {b.id for b in self._current_document.blocks}
        try:
            dto = self._doc_service.add_block(
                document_id=self._current_document.id,
                block_type=block_type,
                content=content,
                after_block_id=self._selected_block_id(),
            )
        except PadronizaError as exc:
            QMessageBox.critical(self, "Erro", str(exc))
            return
        self._on_document_changed()
        new_id = next((b.id for b in dto.blocks if b.id not in before), None)
        for row in range(self._blocks_list.count()):
            item = self._blocks_list.item(row)
            if item is not None and str(item.data(_BLOCK_ID_ROLE)) == new_id:
                self._blocks_list.setCurrentItem(item)
                break

    def _add_preset(self, preset: str) -> None:
        if not self._current_document:
            QMessageBox.warning(self, "Aviso", "Selecione um documento primeiro.")
            return
        if preset == "tabela":
            table_id = self._choose_table()
            if table_id:
                self._insert_block(BlockType.TABLE, {"table_id": table_id})
            return
        if preset == "tabela_digitada":
            self._add_typed_table()
            return
        block_type, content = self._PRESETS[preset]
        self._insert_block(block_type, copy.deepcopy(content))

    def _add_block(self, block_type: BlockType) -> None:
        """Compatibilidade: adiciona um bloco padrão do tipo informado."""
        presets = {
            BlockType.TEXT: "paragrafo",
            BlockType.TABLE: "tabela",
            BlockType.HEADER: "cabecalho",
            BlockType.FOOTER: "rodape",
            BlockType.PAGE_BREAK: "quebra",
            BlockType.SIGNATURE: "assinatura",
        }
        self._add_preset(presets.get(block_type, "paragrafo"))

    def _add_typed_table(self) -> None:
        from padroniza.ui.dialogs.typed_table_dialog import TypedTableDialog

        if not self._current_project_id:
            return
        dialog = TypedTableDialog(self)
        if not dialog.exec():
            return
        try:
            table = self._import_service.create_typed_table(
                self._current_project_id, dialog.name, dialog.headers, dialog.rows
            )
        except PadronizaError as exc:
            QMessageBox.critical(self, "Tabela digitada", str(exc))
            return
        self._insert_block(
            BlockType.TABLE,
            {"table_id": table.id, "header_background": "#D9D9D9", "cell_padding_pt": 3.0},
        )

    def _standardize(self) -> None:
        from padroniza.ui.dialogs.standardize_dialog import StandardizeDialog

        if not self._current_project_id or self._template_service is None:
            QMessageBox.warning(self, "Aviso", "Selecione um projeto primeiro.")
            return
        dialog = StandardizeDialog(
            self,
            project_id=self._current_project_id,
            service=StandardizeService(self._doc_service._ctx),
            templates=self._template_service,
        )
        if dialog.exec() and dialog.created is not None:
            self._refresh_documents()
            idx = self._doc_combo.findData(dialog.created.id)
            if idx >= 0:
                self._doc_combo.setCurrentIndex(idx)

    def _remove_block(self) -> None:
        item = self._blocks_list.currentItem()
        if not item or not self._current_document:
            QMessageBox.warning(self, "Aviso", "Selecione um bloco para remover.")
            return
        block_id = item.data(_BLOCK_ID_ROLE)
        try:
            self._doc_service.remove_block(self._current_document.id, str(block_id))
            self._on_document_changed()
        except PadronizaError as e:
            QMessageBox.critical(self, "Erro ao remover bloco", str(e))


def _describe(block: Any) -> str:
    content = block.content
    if block.block_type == BlockType.TEXT:
        text = str(content.get("text", "")).replace("\n", " ")
        marks = {"item": "№ ", "alinea": "a) ", "marcador": "• ", "anexo": "ANEXO "}
        prefix = marks.get(str(content.get("numbering", "")), "")
        return prefix + text[:40] + ("…" if len(text) > 40 else "")
    if block.block_type == BlockType.TABLE:
        return f"tabela {str(content.get('table_id', ''))[:8]}"
    if block.block_type == BlockType.PAGE_BREAK:
        return "nova página"
    if block.block_type == BlockType.SIGNATURE:
        names = [str(s.get("name", "")) for s in content.get("signers") or []]
        return ", ".join(n for n in names if n)[:40] or "assinaturas"
    if block.block_type == BlockType.HEADER:
        lines = content.get("lines") or []
        first = lines[0].get("text", "") if lines else content.get("institution_name", "")
        return str(first).split("\n")[0][:40]
    if block.block_type == BlockType.FOOTER:
        return str(content.get("center_text") or content.get("institution_name") or "")[:40]
    return ""
