"""Diálogos reutilizáveis da interface do PADRONIZA."""

from padroniza.ui.dialogs.cell_edit_dialog import CellEditDialog
from padroniza.ui.dialogs.export_result_dialog import ExportResultDialog
from padroniza.ui.dialogs.help_dialog import HelpDialog
from padroniza.ui.dialogs.page_setup_dialog import PageSetupDialog
from padroniza.ui.dialogs.project_dialog import ProjectDialog
from padroniza.ui.dialogs.template_dialog import NewFromTemplateDialog

__all__ = [
    "CellEditDialog",
    "ExportResultDialog",
    "HelpDialog",
    "NewFromTemplateDialog",
    "PageSetupDialog",
    "ProjectDialog",
]
