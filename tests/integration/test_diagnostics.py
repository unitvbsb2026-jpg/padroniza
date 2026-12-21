"""Autoteste usado pelo instalador e pelo build do Windows."""

from __future__ import annotations

import pytest

from padroniza.diagnostics import run_smoke_test
from padroniza.main import main

pytestmark = pytest.mark.integration


def test_autoteste_ponta_a_ponta_aprova() -> None:
    lines: list[str] = []
    assert run_smoke_test(lines.append) is True
    assert lines[-1] == "RESULTADO: APROVADO"
    assert sum("auditoria APROVADO" in line for line in lines) == 4  # PDF, DOCX, XLSX, PDF/A
    assert sum("palavra por palavra APROVADO" in line for line in lines) == 2  # edital
    assert any("relido em paralelo" in line and line.startswith("✔") for line in lines)


def test_linha_de_comando_grava_resultado(tmp_path: object) -> None:
    from pathlib import Path

    output = Path(str(tmp_path)) / "autoteste.txt"
    assert main(["--smoke-test", "--smoke-output", str(output)]) == 0
    assert "RESULTADO: APROVADO" in output.read_text(encoding="utf-8")
