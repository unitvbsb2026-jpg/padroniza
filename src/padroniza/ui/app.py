"""Inicialização da aplicação desktop PySide6."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from padroniza import __app_name__, __version__
from padroniza.bootstrap import ApplicationContext
from padroniza.ui.windows import MainWindow

ICON_DIR = Path(__file__).resolve().parent / "assets"
APP_USER_MODEL_ID = "PADRONIZA.Desktop"


def app_icon() -> QIcon:
    """Ícone do programa (janela, barra de tarefas e diálogos)."""
    icon = QIcon()
    for name in ("padroniza.ico", "padroniza.png", "padroniza_512.png"):
        path = ICON_DIR / name
        if path.is_file():
            icon.addFile(str(path))
    return icon


def _set_windows_app_id() -> None:
    """No Windows, faz a barra de tarefas mostrar o ícone do PADRONIZA (e não o do
    Python) e agrupar as janelas do programa sob o mesmo atalho."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        windll = getattr(ctypes, "windll", None)
        if windll is not None:
            windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
    except (AttributeError, OSError):
        pass


def run_desktop_app(context: ApplicationContext) -> int:
    """Inicializa o QApplication, exibe a janela principal e executa o loop de eventos."""
    _set_windows_app_id()
    app = QApplication.instance()
    if not isinstance(app, QApplication):
        app = QApplication(sys.argv)
    app.setApplicationName(__app_name__)
    app.setApplicationDisplayName(__app_name__)
    app.setApplicationVersion(__version__)
    app.setWindowIcon(app_icon())

    try:
        from padroniza.services import ProjectService

        backup = ProjectService(context).auto_backup()
        if backup is not None:
            context.logger.info("Backup automático criado: %s", backup.path)
    except Exception as exc:
        context.logger.warning("Backup automático não realizado: %s", exc)

    window = MainWindow(context)
    window.setWindowIcon(app_icon())
    window.show()
    context.logger.info("Interface gráfica PySide6 inicializada com sucesso.")
    return app.exec()
