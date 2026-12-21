"""Substituição de variáveis de modelos (``{chave}`` e ``{chave|maiusculas}``).

Apenas variáveis conhecidas são substituídas; ``{pagina}`` e ``{total_paginas}``
continuam no texto para serem resolvidas a cada página na renderização.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

_PATTERN = re.compile(r"\{([a-z][a-z0-9_]*)(?:\|(maiusculas|minusculas))?\}")


def render_placeholders(text: str, values: Mapping[str, str]) -> str:
    def replace(match: re.Match[str]) -> str:
        key, transform = match.group(1), match.group(2)
        if key not in values:
            return match.group(0)
        value = values[key]
        if transform == "maiusculas":
            return value.upper()
        if transform == "minusculas":
            return value.lower()
        return value

    return _PATTERN.sub(replace, text)


def render_content(content: Any, values: Mapping[str, str]) -> Any:
    """Aplica a substituição em todas as strings de uma estrutura JSON."""
    if isinstance(content, str):
        return render_placeholders(content, values)
    if isinstance(content, list):
        return [render_content(item, values) for item in content]
    if isinstance(content, dict):
        return {key: render_content(item, values) for key, item in content.items()}
    return content


def find_placeholders(content: Any) -> set[str]:
    """Chaves de variáveis usadas numa estrutura JSON."""
    found: set[str] = set()
    if isinstance(content, str):
        found |= {m.group(1) for m in _PATTERN.finditer(content)}
    elif isinstance(content, list):
        for item in content:
            found |= find_placeholders(item)
    elif isinstance(content, dict):
        for item in content.values():
            found |= find_placeholders(item)
    return found


__all__ = ["find_placeholders", "render_content", "render_placeholders"]
