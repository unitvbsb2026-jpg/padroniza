"""Testes unitários de bootstrap, configuração, logging, exceções e eventos."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest

from padroniza.bootstrap import bootstrap
from padroniza.config import AppSettings
from padroniza.core.contracts import CancellationToken, ProgressUpdate
from padroniza.core.events import DomainEvent, EventBus
from padroniza.core.exceptions import (
    DataIntegrityError,
    OperationCancelledError,
    PadronizaError,
)


@dataclass(frozen=True, slots=True)
class SampleEvent(DomainEvent):
    value: str = ""


@pytest.mark.unit
def test_bootstrap_cria_diretorios_e_log(tmp_path: Path) -> None:
    settings = AppSettings(
        environment="test",
        root_dir=tmp_path,
        storage_dir=tmp_path / "storage",
        log_level="DEBUG",
    )
    ctx = bootstrap(settings)

    assert ctx.paths.imports_dir.is_dir()
    assert ctx.paths.exports_dir.is_dir()
    assert ctx.paths.projects_dir.is_dir()
    assert ctx.paths.templates_dir.is_dir()
    assert ctx.paths.backups_dir.is_dir()
    assert (ctx.paths.logs_dir / "padroniza.log").is_file()

    # Fecha handlers ao final do teste para liberar o arquivo no Windows.
    for handler in list(ctx.logger.handlers):
        ctx.logger.removeHandler(handler)
        handler.close()


@pytest.mark.unit
def test_event_bus_publica_e_cancela_inscricao() -> None:
    bus = EventBus()
    received: list[str] = []

    def handler(event: SampleEvent) -> None:
        received.append(event.value)

    bus.subscribe(SampleEvent, handler)
    bus.publish(SampleEvent(value="ok"))
    bus.unsubscribe(SampleEvent, handler)
    bus.publish(SampleEvent(value="nao_deve_chegar"))

    assert received == ["ok"]


@pytest.mark.unit
def test_excecoes_preservam_codigo_e_detalhes() -> None:
    err = DataIntegrityError("Divergência encontrada.", details={"linha": 4})
    assert isinstance(err, PadronizaError)
    assert err.code == "DATA_INTEGRITY_ERROR"
    assert err.details == {"linha": 4}
    assert "Divergência" in str(err)


@pytest.mark.unit
def test_cancellation_token_e_progress_update() -> None:
    token = CancellationToken()
    assert token.is_cancelled is False
    token.raise_if_cancelled()

    token.cancel()
    assert token.is_cancelled is True
    with pytest.raises(OperationCancelledError):
        token.raise_if_cancelled()

    assert ProgressUpdate(current=25, total=100, message="Lendo").fraction == 0.25
    assert ProgressUpdate(current=10, total=None, message="Indeterminado").fraction is None
