"""Testes de integração da interface PySide6 em modo offscreen."""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication

from padroniza.bootstrap import bootstrap
from padroniza.config import AppSettings
from padroniza.core.contracts import CancellationToken, ProgressCallback, ProgressUpdate
from padroniza.services import AppStatusService
from padroniza.ui.themes import DARK_THEME, LIGHT_THEME, build_stylesheet
from padroniza.ui.windows import NAV_ITEMS, MainWindow


def _get_qapp() -> QApplication:
    app = QApplication.instance()
    if isinstance(app, QApplication):
        return app
    return QApplication([])


def _close_logger(logger: object) -> None:
    handlers = getattr(logger, "handlers", [])
    for handler in list(handlers):
        logger.removeHandler(handler)  # type: ignore[attr-defined]
        handler.close()


@pytest.mark.integration
def test_app_status_service_reflete_ambiente_real(tmp_path: Path) -> None:
    ref_dir = tmp_path / "reference" / "cruzeta"
    ref_dir.mkdir(parents=True)
    (ref_dir / "exemplo.pdf").write_bytes(b"%PDF-1.4")

    settings = AppSettings(
        environment="test",
        root_dir=tmp_path,
        storage_dir=tmp_path / "storage",
    )
    ctx = bootstrap(settings)
    try:
        snapshot = AppStatusService(ctx).get_dashboard_snapshot()
        assert snapshot.total_projects == 0
        assert snapshot.total_documents == 0
        assert snapshot.total_imports == 0
        assert snapshot.database_connected is True
        assert snapshot.has_reference_files is True
        assert snapshot.reference_files_count == 1
    finally:
        ctx.engine.dispose()
        _close_logger(ctx.logger)


@pytest.mark.integration
def test_temas_geram_qss_valido() -> None:
    light_qss = build_stylesheet(LIGHT_THEME)
    dark_qss = build_stylesheet(DARK_THEME)
    assert "#172C46" in light_qss
    assert "#3985D6" in light_qss
    assert "#121821" in dark_qss
    assert light_qss != dark_qss


@pytest.mark.integration
def test_main_window_navegacao_e_alternancia_de_tema(tmp_path: Path) -> None:
    _get_qapp()
    settings = AppSettings(
        environment="test",
        root_dir=tmp_path,
        storage_dir=tmp_path / "storage",
    )
    ctx = bootstrap(settings)
    try:
        window = MainWindow(ctx)
        assert window.current_page_id == "dashboard"
        assert window.current_theme == "light"

        for spec in NAV_ITEMS:
            window.navigate_to(spec.page_id)
            assert window.current_page_id == spec.page_id

        window.toggle_theme()
        assert window.current_theme == "dark"
        window.toggle_theme()
        assert window.current_theme == "light"

        window.close()
    finally:
        ctx.engine.dispose()
        _close_logger(ctx.logger)


@pytest.mark.integration
def test_background_worker_executa_e_reporta_resultado(tmp_path: Path) -> None:
    _get_qapp()
    settings = AppSettings(
        environment="test",
        root_dir=tmp_path,
        storage_dir=tmp_path / "storage",
    )
    ctx = bootstrap(settings)
    try:
        window = MainWindow(ctx)
        results: list[str] = []

        def _task(token: CancellationToken, report: ProgressCallback) -> str:
            report(ProgressUpdate(current=1, total=2, message="Etapa 1"))
            token.raise_if_cancelled()
            report(ProgressUpdate(current=2, total=2, message="Etapa 2"))
            return "concluido_ok"

        window.start_background_job("Teste", _task, on_finished=results.append)

        deadline = time.monotonic() + 5.0
        while not results and time.monotonic() < deadline:
            QCoreApplication.processEvents()
            time.sleep(0.01)

        assert results == ["concluido_ok"]
        window.close()
    finally:
        ctx.engine.dispose()
        _close_logger(ctx.logger)
