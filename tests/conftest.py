"""Fixtures compartilhadas: contexto isolado, projeto e tabela sintética na Camada B."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from padroniza.bootstrap import ApplicationContext, bootstrap
from padroniza.config import AppSettings
from padroniza.core.contracts import (
    DataLayer,
    DataTableSummaryDTO,
    ImportOptions,
    ProjectCreateInput,
    ProjectDTO,
)
from padroniza.services import ImportService, ProjectService

SAMPLE_HEADERS = ["CLASS.", "INSCRIÇÃO", "NOME DO CANDIDATO(A)", "LP", "NOTA", "RESULTADO"]


def sample_rows(count: int = 60) -> list[list[str | None]]:
    """Dados fictícios com os casos críticos: zeros à esquerda, acentos, vírgula
    decimal, vazios, duplicidade e texto que parece fórmula."""
    rows: list[list[str | None]] = []
    for i in range(1, count + 1):
        result = "Classificado" if i <= 3 else "Não Classificado"
        rows.append(
            [
                f"{i}º" if i <= 3 else "-",
                f"{i:08d}",
                f"CANDIDATO FICTÍCIO {i} DE AÇÃO ÚNICA",
                f"{i % 10},50" if i % 7 else None,
                f"{(i * 3) % 100},00",
                result,
            ]
        )
    rows[10] = list(rows[9])  # duplicidade preservada
    rows[11][5] = "=SOMA(A1:A3)"
    return rows


def close_context(ctx: Any) -> None:
    ctx.engine.dispose()
    for handler in list(ctx.logger.handlers):
        ctx.logger.removeHandler(handler)
        handler.close()


@dataclass
class Workspace:
    ctx: ApplicationContext
    project: ProjectDTO
    table: DataTableSummaryDTO
    rows: list[list[str | None]]
    tmp: Path


@pytest.fixture()
def workspace(tmp_path: Path) -> Iterator[Workspace]:
    ctx = bootstrap(
        AppSettings(environment="test", root_dir=tmp_path, storage_dir=tmp_path / "storage")
    )
    try:
        project = ProjectService(ctx).create_project(
            ProjectCreateInput(
                name="Projeto de teste",
                institution="Prefeitura Municipal de Exemplo/RN",
                selection_process="Concurso Público",
                notice_number="01/2026",
                reference_date="10 de janeiro de 2026",
                responsible="Responsável Fictício",
            )
        )
        rows = sample_rows()
        csv_path = tmp_path / "resultado.csv"
        lines = [";".join(SAMPLE_HEADERS)]
        lines += [";".join("" if v is None else v for v in r) for r in rows]
        csv_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        _, tables = ImportService(ctx).import_file(project.id, csv_path, ImportOptions())
        working = next(t for t in tables if t.layer == DataLayer.WORKING)
        yield Workspace(ctx=ctx, project=project, table=working, rows=rows, tmp=tmp_path)
    finally:
        close_context(ctx)


def make_logo(path: Path, size: tuple[int, int] = (400, 120), color: str = "#1F4E79") -> Path:
    from PIL import Image, ImageDraw

    img = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(img)
    draw.rectangle((10, 10, size[0] - 10, size[1] - 10), fill=color)
    img.save(path)
    return path
