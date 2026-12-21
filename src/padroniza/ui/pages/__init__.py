"""Páginas principais da interface gráfica do PADRONIZA."""

from padroniza.ui.pages.audit_page import AuditPage
from padroniza.ui.pages.base_page import BasePage
from padroniza.ui.pages.dashboard_page import DashboardPage
from padroniza.ui.pages.document_page import DocumentPage
from padroniza.ui.pages.history_page import HistoryPage
from padroniza.ui.pages.import_page import ImportPage
from padroniza.ui.pages.module_page import ModulePlaceholderPage
from padroniza.ui.pages.projects_page import ProjectsPage
from padroniza.ui.pages.settings_page import SettingsPage
from padroniza.ui.pages.templates_page import TemplatesPage

__all__ = [
    "AuditPage",
    "BasePage",
    "DashboardPage",
    "DocumentPage",
    "HistoryPage",
    "ImportPage",
    "ModulePlaceholderPage",
    "ProjectsPage",
    "SettingsPage",
    "TemplatesPage",
]
