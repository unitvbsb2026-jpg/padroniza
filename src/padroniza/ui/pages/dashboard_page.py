"""Página de Dashboard com estado real do sistema (sem dados fictícios)."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from padroniza.services import AppStatusService, DashboardSnapshot
from padroniza.ui.pages.base_page import BasePage
from padroniza.ui.themes import ThemePalette
from padroniza.ui.widgets import MetricCard, StatusBadge


class DashboardPage(BasePage):
    """Visão geral do workspace, indicadores reais e ações rápidas."""

    page_id = "dashboard"
    page_title = "Dashboard"

    def __init__(
        self,
        status_service: AppStatusService,
        palette: ThemePalette,
        *,
        on_navigate: Callable[[str], None],
        on_run_diagnostics: Callable[[], None],
    ) -> None:
        super().__init__()
        self._service = status_service
        self._palette = palette
        self._on_navigate = on_navigate
        self._on_run_diagnostics = on_run_diagnostics

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(20)

        # Cabeçalho
        header = QVBoxLayout()
        header.setSpacing(4)
        title = QLabel("Dashboard")
        title.setObjectName("PageTitle")
        subtitle = QLabel(
            "Visão geral do ambiente local do PADRONIZA. Todos os contadores refletem "
            "exclusivamente dados reais registrados no sistema."
        )
        subtitle.setObjectName("PageSubtitle")
        subtitle.setWordWrap(True)
        header.addWidget(title)
        header.addWidget(subtitle)
        layout.addLayout(header)

        # Banner de integridade
        banner = QFrame()
        banner.setObjectName("InfoBanner")
        banner_layout = QHBoxLayout(banner)
        banner_layout.setContentsMargins(14, 10, 14, 10)
        banner_text = QLabel(
            "Arquitetura de três camadas ativa: Dados Originais (Camada A) são imutáveis "
            "e protegidos por hash SHA-256; alterações visuais jamais modificam os dados."
        )
        banner_text.setWordWrap(True)
        banner_layout.addWidget(banner_text, 1)
        self._integrity_badge = StatusBadge("Pronto", variant="success", palette=palette)
        banner_layout.addWidget(self._integrity_badge)
        layout.addWidget(banner)

        # Grade de métricas reais
        metrics_grid = QGridLayout()
        metrics_grid.setSpacing(14)
        for col in range(4):
            metrics_grid.setColumnStretch(col, 1)
        self._card_projects = MetricCard(
            "Projetos",
            "0",
            "Salvos no banco SQLite local",
            "projects",
            palette,
        )
        self._card_imports = MetricCard(
            "Arquivos importados",
            "0",
            "Importador universal na Fase 04",
            "import",
            palette,
        )
        self._card_documents = MetricCard(
            "Documentos gerados",
            "0",
            "Documentos compostos no editor",
            "editor",
            palette,
        )
        self._card_templates = MetricCard(
            "Modelos disponíveis",
            "0",
            "Modelos embutidos e do usuário",
            "templates",
            palette,
        )
        metrics_grid.addWidget(self._card_projects, 0, 0)
        metrics_grid.addWidget(self._card_imports, 0, 1)
        metrics_grid.addWidget(self._card_documents, 0, 2)
        metrics_grid.addWidget(self._card_templates, 0, 3)
        layout.addLayout(metrics_grid)

        # Ações rápidas e Diagnóstico lado a lado
        lower_grid = QGridLayout()
        lower_grid.setSpacing(14)

        actions_card = QFrame()
        actions_card.setObjectName("SectionCard")
        actions_layout = QVBoxLayout(actions_card)
        actions_layout.setContentsMargins(20, 18, 20, 18)
        actions_layout.setSpacing(12)
        actions_title = QLabel("Ações rápidas")
        actions_title.setObjectName("SectionTitle")
        actions_layout.addWidget(actions_title)

        btn_row = QGridLayout()
        btn_row.setSpacing(10)
        quick_actions = [
            ("Ir para Projetos", "projects", True),
            ("Importar arquivo", "import", False),
            ("Abrir Modelos", "templates", False),
            ("Abrir Configurações", "settings", False),
        ]
        for idx, (label, target, is_primary) in enumerate(quick_actions):
            btn = QPushButton(label)
            btn.setObjectName("PrimaryButton" if is_primary else "SecondaryButton")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _checked=False, page=target: self._on_navigate(page))
            btn_row.addWidget(btn, idx // 2, idx % 2)
        actions_layout.addLayout(btn_row)

        diag_btn = QPushButton("Verificar ambiente em segundo plano")
        diag_btn.setObjectName("SecondaryButton")
        diag_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        diag_btn.clicked.connect(self._on_run_diagnostics)
        actions_layout.addWidget(diag_btn)
        actions_layout.addStretch(1)

        env_card = QFrame()
        env_card.setObjectName("SectionCard")
        env_layout = QVBoxLayout(env_card)
        env_layout.setContentsMargins(20, 18, 20, 18)
        env_layout.setSpacing(10)
        env_title = QLabel("Diagnóstico do ambiente local")
        env_title.setObjectName("SectionTitle")
        env_layout.addWidget(env_title)

        self._env_rows: dict[str, tuple[QLabel, StatusBadge]] = {}
        for key, label in (
            ("version", "Versão do sistema"),
            ("database", "Banco SQLite local"),
            ("libreoffice", "LibreOffice headless"),
            ("tesseract", "Tesseract OCR (opcional)"),
            ("reference", "Referências em reference/cruzeta/"),
        ):
            row = QHBoxLayout()
            name_lbl = QLabel(label)
            badge = StatusBadge("...", variant="neutral", palette=palette)
            row.addWidget(name_lbl, 1)
            row.addWidget(badge)
            env_layout.addLayout(row)
            self._env_rows[key] = (name_lbl, badge)
        env_layout.addStretch(1)

        lower_grid.addWidget(actions_card, 0, 0)
        lower_grid.addWidget(env_card, 0, 1)
        lower_grid.setColumnStretch(0, 1)
        lower_grid.setColumnStretch(1, 1)
        layout.addLayout(lower_grid)

        layout.addStretch(1)
        scroll.setWidget(content)
        outer.addWidget(scroll)

        self.refresh()

    def refresh(self) -> None:
        snapshot = self._service.get_dashboard_snapshot(theme=self._palette.name)
        self._apply_snapshot(snapshot)

    def _apply_snapshot(self, s: DashboardSnapshot) -> None:
        self._card_projects.set_value(
            str(s.total_projects),
            "Salvos no SQLite local" if s.database_connected else "Banco desconectado",
        )
        self._card_imports.set_value(str(s.total_imports))
        self._card_documents.set_value(str(s.total_documents))
        self._card_templates.set_value(str(s.total_templates))

        self._env_rows["version"][1].set_status(f"v{s.app_version}", "info", self._palette)
        if s.database_connected:
            self._env_rows["database"][1].set_status("Conectado", "success", self._palette)
        else:
            self._env_rows["database"][1].set_status("Fase 03", "neutral", self._palette)

        if s.libreoffice_available:
            self._env_rows["libreoffice"][1].set_status("Disponível", "success", self._palette)
        else:
            self._env_rows["libreoffice"][1].set_status("Não encontrado", "warning", self._palette)

        if s.tesseract_available:
            self._env_rows["tesseract"][1].set_status("Disponível", "success", self._palette)
        else:
            self._env_rows["tesseract"][1].set_status(
                "Opcional / ausente", "warning", self._palette
            )

        if s.has_reference_files:
            self._env_rows["reference"][1].set_status(
                f"{s.reference_files_count} arquivo(s)", "success", self._palette
            )
        else:
            self._env_rows["reference"][1].set_status("Aguardando arquivos", "info", self._palette)

    def apply_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self._integrity_badge.apply_palette(palette)
        for card in (
            self._card_projects,
            self._card_imports,
            self._card_documents,
            self._card_templates,
        ):
            card.apply_palette(palette)
        self.refresh()
