"""Janela principal do aplicativo desktop PADRONIZA."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QSize, Qt, QThreadPool
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from padroniza import __app_name__, __version__
from padroniza.bootstrap import ApplicationContext
from padroniza.config import ThemeMode
from padroniza.core.contracts import (
    CancellationToken,
    ProgressCallback,
    ProgressUpdate,
    ProjectDTO,
)
from padroniza.services import (
    AppStatusService,
    DashboardSnapshot,
    DocumentService,
    ExportService,
    ImportService,
    IntegrityService,
    ProjectService,
    TemplateService,
)
from padroniza.ui.dialogs import HelpDialog
from padroniza.ui.pages import (
    AuditPage,
    BasePage,
    DashboardPage,
    DocumentPage,
    HistoryPage,
    ImportPage,
    ProjectsPage,
    SettingsPage,
    TemplatesPage,
)
from padroniza.ui.themes import (
    ThemePalette,
    build_stylesheet,
    get_icon,
    get_palette,
    render_svg_pixmap,
)
from padroniza.ui.widgets import BadgeVariant, JobStatusBar, StatusBadge
from padroniza.ui.workers import BackgroundWorker


@dataclass(frozen=True, slots=True)
class NavItemSpec:
    """Definição de um item do menu lateral."""

    page_id: str
    label: str
    icon_name: str


NAV_ITEMS: tuple[NavItemSpec, ...] = (
    NavItemSpec("dashboard", "Dashboard", "dashboard"),
    NavItemSpec("projects", "Projetos", "projects"),
    NavItemSpec("import", "Importar arquivos", "import"),
    NavItemSpec("editor", "Editor documental", "editor"),
    NavItemSpec("templates", "Modelos", "templates"),
    NavItemSpec("history", "Histórico", "history"),
    NavItemSpec("audit", "Auditoria", "audit"),
    NavItemSpec("settings", "Configurações", "settings"),
)


class MainWindow(QMainWindow):
    """Shell principal com menu lateral, barra superior, páginas e status de jobs."""

    def __init__(self, context: ApplicationContext) -> None:
        super().__init__()
        self._ctx = context
        self._status_service = AppStatusService(context)
        self._project_service = ProjectService(context)
        self._document_service = DocumentService(context)
        self._import_service = ImportService(context)
        self._export_service = ExportService(context)
        self._template_service = TemplateService(context)
        self._active_project: ProjectDTO | None = None
        saved_theme = self._project_service.get_saved_theme()
        self._palette: ThemePalette = get_palette(saved_theme)
        self._thread_pool = QThreadPool.globalInstance()
        self._active_worker: BackgroundWorker | None = None

        self._nav_buttons: dict[str, QPushButton] = {}
        self._pages: dict[str, BasePage] = {}
        self._page_order: list[str] = []

        self.setWindowTitle(f"{__app_name__} v{__version__} — Editoração e Padronização Documental")
        self.resize(1280, 800)
        self.setMinimumSize(980, 640)

        self._build_ui()
        self._setup_shortcuts()
        self.apply_theme(self._palette.name, persist=False)
        self._restore_last_project()
        self.navigate_to("dashboard")

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("AppRoot")
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Menu lateral
        sidebar = self._build_sidebar()
        root_layout.addWidget(sidebar)

        # Coluna direita: TopBar + Conteúdo + JobStatusBar
        right_column = QVBoxLayout()
        right_column.setContentsMargins(0, 0, 0, 0)
        right_column.setSpacing(0)

        top_bar = self._build_top_bar()
        right_column.addWidget(top_bar)

        self._stack = QStackedWidget()
        self._register_pages()
        right_column.addWidget(self._stack, 1)

        self._job_bar = JobStatusBar()
        self._job_bar.cancel_requested.connect(self.cancel_active_job)
        right_column.addWidget(self._job_bar)

        root_layout.addLayout(right_column, 1)
        self.setCentralWidget(root)

    def _build_sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(236)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(12, 18, 12, 16)
        layout.setSpacing(6)

        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(6, 0, 6, 12)
        brand_row.setSpacing(10)

        self._logo_label = QLabel()
        self._logo_label.setFixedSize(28, 28)
        brand_text = QVBoxLayout()
        brand_text.setSpacing(0)
        brand_title = QLabel(__app_name__)
        brand_title.setObjectName("BrandTitle")
        brand_sub = QLabel("Padronização Documental")
        brand_sub.setObjectName("BrandSubtitle")
        brand_text.addWidget(brand_title)
        brand_text.addWidget(brand_sub)

        brand_row.addWidget(self._logo_label)
        brand_row.addLayout(brand_text, 1)
        layout.addLayout(brand_row)

        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)

        for spec in NAV_ITEMS:
            btn = QPushButton(f"  {spec.label}")
            btn.setProperty("navItem", True)
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setIconSize(QSize(18, 18))
            btn.clicked.connect(lambda _checked=False, pid=spec.page_id: self.navigate_to(pid))
            self._nav_group.addButton(btn)
            self._nav_buttons[spec.page_id] = btn
            layout.addWidget(btn)

        layout.addStretch(1)

        footer = QLabel(f"Versão {__version__} • Modo offline")
        footer.setObjectName("SidebarFooter")
        footer.setContentsMargins(8, 6, 8, 0)
        layout.addWidget(footer)

        return sidebar

    def _build_top_bar(self) -> QFrame:
        top_bar = QFrame()
        top_bar.setObjectName("TopBar")
        top_bar.setFixedHeight(60)

        layout = QHBoxLayout(top_bar)
        layout.setContentsMargins(24, 8, 20, 8)
        layout.setSpacing(12)

        project_box = QVBoxLayout()
        project_box.setSpacing(0)
        self._project_title = QLabel("Nenhum projeto aberto")
        self._project_title.setObjectName("TopBarProject")
        self._page_crumb = QLabel("Dashboard")
        self._page_crumb.setObjectName("TopBarSubtitle")
        project_box.addWidget(self._project_title)
        project_box.addWidget(self._page_crumb)

        layout.addLayout(project_box, 1)

        self._save_badge = StatusBadge("Modo local", variant="neutral", palette=self._palette)
        layout.addWidget(self._save_badge)

        self._theme_btn = QPushButton("Tema escuro")
        self._theme_btn.setObjectName("IconButton")
        self._theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._theme_btn.clicked.connect(self.toggle_theme)
        layout.addWidget(self._theme_btn)

        self._help_btn = QPushButton("Ajuda")
        self._help_btn.setObjectName("IconButton")
        self._help_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._help_btn.clicked.connect(self._open_help_dialog)
        layout.addWidget(self._help_btn)

        return top_bar

    def _register_pages(self) -> None:
        pages: list[BasePage] = [
            DashboardPage(
                self._status_service,
                self._palette,
                on_navigate=self.navigate_to,
                on_run_diagnostics=self.run_environment_diagnostics,
            ),
            ProjectsPage(
                self._project_service,
                self._ctx.paths.backups_dir,
                self._palette,
                on_project_opened=self.set_active_project,
                on_data_changed=self._refresh_all_pages,
            ),
            ImportPage(
                self._import_service,
                self._palette,
                get_active_project=lambda: self._active_project,
                run_background=self.start_background_job,
                on_data_changed=self._refresh_all_pages,
                integrity_service=IntegrityService(self._ctx),
            ),
            DocumentPage(
                self._document_service,
                self._project_service,
                self._palette,
                export_service=self._export_service,
                import_service=self._import_service,
                template_service=self._template_service,
                run_background=self.start_background_job,
            ),
            TemplatesPage(self._template_service),
            HistoryPage(self._project_service),
            AuditPage(
                self._export_service,
                get_active_project=lambda: self._active_project,
            ),
            SettingsPage(
                self._status_service,
                self._palette,
                on_theme_changed=self.apply_theme,
                on_run_diagnostics=self.run_environment_diagnostics,
            ),
        ]

        for page in pages:
            self._pages[page.page_id] = page
            self._page_order.append(page.page_id)
            self._stack.addWidget(page)

    def _setup_shortcuts(self) -> None:
        for index, spec in enumerate(NAV_ITEMS, start=1):
            shortcut = QShortcut(QKeySequence(f"Ctrl+{index}"), self)
            shortcut.activated.connect(lambda pid=spec.page_id: self.navigate_to(pid))
        help_shortcut = QShortcut(QKeySequence("F1"), self)
        help_shortcut.activated.connect(self._open_help_dialog)

    @property
    def current_page_id(self) -> str:
        """Retorna o identificador da página ativa."""
        widget = self._stack.currentWidget()
        if isinstance(widget, BasePage):
            return widget.page_id
        return ""

    def _restore_last_project(self) -> None:
        last_id = self._project_service.get_last_project_id()
        if last_id is None:
            return
        project = self._project_service.get_project(last_id)
        self.set_active_project(project)

    def set_active_project(self, project: ProjectDTO | None) -> None:
        """Atualiza o projeto ativo exibido na barra superior."""
        self._active_project = project
        if project is None:
            self._project_title.setText("Nenhum projeto aberto")
            self._save_badge.set_status("Modo local", "neutral", self._palette)
        else:
            self._project_title.setText(project.name)
            status_label = "Salvo" if project.status.value == "ATIVO" else "Arquivado"
            variant: BadgeVariant = "success" if project.status.value == "ATIVO" else "warning"
            self._save_badge.set_status(status_label, variant, self._palette)

    def _refresh_all_pages(self) -> None:
        for page in self._pages.values():
            page.refresh()

    @property
    def current_theme(self) -> ThemeMode:
        """Retorna o modo de tema ativo."""
        return self._palette.name

    def navigate_to(self, page_id: str) -> None:
        """Alterna para a página solicitada e sincroniza o menu lateral."""
        page = self._pages.get(page_id)
        if page is None:
            return
        self._stack.setCurrentWidget(page)
        self._page_crumb.setText(page.page_title)
        button = self._nav_buttons.get(page_id)
        if button is not None:
            button.setChecked(True)
        page.refresh()

    def toggle_theme(self) -> None:
        """Alterna entre tema claro e tema escuro."""
        next_mode: ThemeMode = "dark" if self._palette.name == "light" else "light"
        self.apply_theme(next_mode, persist=True)

    def apply_theme(self, mode: ThemeMode, *, persist: bool = True) -> None:
        """Aplica paleta, folha de estilo e ícones em toda a janela."""
        self._palette = get_palette(mode)
        if persist:
            self._project_service.save_theme(mode)
        app = QApplication.instance()
        stylesheet = build_stylesheet(self._palette)
        if isinstance(app, QApplication):
            app.setStyleSheet(stylesheet)
        else:
            self.setStyleSheet(stylesheet)

        self._logo_label.setPixmap(render_svg_pixmap("logo", self._palette.brand_primary, 24))
        for spec in NAV_ITEMS:
            btn = self._nav_buttons[spec.page_id]
            btn.setIcon(get_icon(spec.icon_name, self._palette.text_on_navy_muted, 18))

        if mode == "dark":
            self._theme_btn.setText("Tema claro")
            self._theme_btn.setIcon(get_icon("sun", self._palette.text_secondary, 16))
        else:
            self._theme_btn.setText("Tema escuro")
            self._theme_btn.setIcon(get_icon("moon", self._palette.text_secondary, 16))

        self._help_btn.setIcon(get_icon("help", self._palette.text_secondary, 16))
        self._save_badge.apply_palette(self._palette)

        for page in self._pages.values():
            page.apply_palette(self._palette)

    def start_background_job(
        self,
        task_name: str,
        fn: object,
        *,
        on_finished: object | None = None,
    ) -> BackgroundWorker:
        """Executa uma tarefa em segundo plano com progresso e cancelamento."""
        worker = BackgroundWorker(task_name, fn)  # type: ignore[arg-type]
        self._active_worker = worker
        worker.signals.started.connect(lambda name: self._job_bar.set_busy(name))
        worker.signals.progress.connect(self._job_bar.update_progress)
        worker.signals.cancelled.connect(self._on_job_cancelled)
        worker.signals.failed.connect(self._on_job_failed)
        worker.signals.finished.connect(lambda result: self._on_job_finished(result, on_finished))
        self._thread_pool.start(worker)
        return worker

    def cancel_active_job(self) -> None:
        """Solicita cancelamento seguro da tarefa em andamento."""
        if self._active_worker is not None:
            self._active_worker.cancel()

    def _on_job_finished(self, result: object, callback: object | None) -> None:
        self._active_worker = None
        self._job_bar.set_idle("Concluído.")
        if callable(callback):
            callback(result)

    def _on_job_cancelled(self, message: str) -> None:
        self._active_worker = None
        self._job_bar.set_idle(message)

    def _on_job_failed(self, error_message: str) -> None:
        self._active_worker = None
        self._ctx.logger.error("Falha em tarefa de segundo plano: %s", error_message)
        self._job_bar.set_idle(f"Erro: {error_message}")

    def run_environment_diagnostics(self) -> None:
        """Executa diagnóstico real do ambiente local usando BackgroundWorker."""

        def _task(token: CancellationToken, report: ProgressCallback) -> DashboardSnapshot:
            report(ProgressUpdate(current=1, total=3, message="Verificando armazenamento local..."))
            token.raise_if_cancelled()
            self._ctx.paths.ensure_directories()
            report(
                ProgressUpdate(
                    current=2, total=3, message="Inspecionando ferramentas e referências..."
                )
            )
            token.raise_if_cancelled()
            snapshot = self._status_service.get_dashboard_snapshot(theme=self._palette.name)
            report(ProgressUpdate(current=3, total=3, message="Finalizando diagnóstico..."))
            return snapshot

        def _done(snapshot: DashboardSnapshot) -> None:
            lo = "OK" if snapshot.libreoffice_available else "ausente"
            ts = "OK" if snapshot.tesseract_available else "opcional"
            self._job_bar.set_idle(
                f"Diagnóstico concluído — LibreOffice: {lo} | Tesseract: {ts} | "
                f"Referências: {snapshot.reference_files_count}"
            )
            for page in self._pages.values():
                page.refresh()

        self.start_background_job("Verificando ambiente local...", _task, on_finished=_done)

    def _open_help_dialog(self) -> None:
        dialog = HelpDialog(self)
        dialog.exec()
