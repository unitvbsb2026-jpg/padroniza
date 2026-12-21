"""Testes arquiteturais garantindo separação entre núcleo e interface gráfica."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

FORBIDDEN_UI_PREFIXES = ("PySide6", "PyQt5", "PyQt6", "tkinter", "customtkinter")


@pytest.mark.unit
def test_core_nao_importa_bibliotecas_de_interface() -> None:
    core_dir = Path(__file__).resolve().parents[2] / "src" / "padroniza" / "core"
    python_files = list(core_dir.rglob("*.py"))
    assert python_files, "Nenhum arquivo encontrado em padroniza.core"

    violations: list[str] = []
    for file_path in python_files:
        tree = ast.parse(file_path.read_text(encoding="utf-8"), filename=str(file_path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.startswith(FORBIDDEN_UI_PREFIXES):
                        violations.append(f"{file_path}: import {alias.name}")
            elif (
                isinstance(node, ast.ImportFrom)
                and node.module
                and node.module.startswith(FORBIDDEN_UI_PREFIXES)
            ):
                violations.append(f"{file_path}: from {node.module} import ...")

    assert not violations, "Violações de arquitetura em core/:\n" + "\n".join(violations)
