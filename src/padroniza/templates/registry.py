"""Biblioteca de modelos: modelos embutidos + modelos do usuário em JSON.

Os modelos do usuário ficam em ``storage/templates/<ID>.json`` e podem ser
copiados entre computadores (importar/exportar). Um modelo embutido nunca é
sobrescrito: salvar com o mesmo identificador cria uma nova versão do usuário.
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import ValidationError

from padroniza.core.exceptions import PersistenceError
from padroniza.templates.cruzeta import BUILTIN_TEMPLATES as _CRUZETA
from padroniza.templates.library import LIBRARY_TEMPLATES
from padroniza.templates.model import DocumentTemplateDTO

BUILTIN_TEMPLATES = (*_CRUZETA, *LIBRARY_TEMPLATES)

_MAX_TEMPLATE_BYTES = 2 * 1024 * 1024


def load_template_file(path: Path) -> DocumentTemplateDTO:
    """Lê e valida um modelo em JSON (sem executar nada do arquivo)."""
    if path.stat().st_size > _MAX_TEMPLATE_BYTES:
        raise PersistenceError(f"Arquivo de modelo grande demais: {path.name}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        template = DocumentTemplateDTO.model_validate(data)
    except (OSError, json.JSONDecodeError, ValidationError) as exc:
        raise PersistenceError(f"Modelo inválido em '{path.name}': {exc}") from exc
    return template.model_copy(update={"is_builtin": False})


class TemplateRegistry:
    """Registro de modelos disponíveis."""

    def __init__(self, user_dir: Path | None = None) -> None:
        self._user_dir = user_dir
        self._builtin = {t.template_id: t for t in BUILTIN_TEMPLATES}

    def _user_templates(self) -> dict[str, DocumentTemplateDTO]:
        found: dict[str, DocumentTemplateDTO] = {}
        if self._user_dir is None or not self._user_dir.is_dir():
            return found
        for path in sorted(self._user_dir.glob("*.json")):
            try:
                template = load_template_file(path)
            except PersistenceError:
                continue  # arquivo inválido não derruba a biblioteca inteira
            found[template.template_id] = template
        return found

    def list_templates(self) -> list[DocumentTemplateDTO]:
        merged = dict(self._builtin)
        for template_id, template in self._user_templates().items():
            if template_id not in self._builtin:
                merged[template_id] = template
        return sorted(merged.values(), key=lambda t: (not t.is_builtin, t.name.lower()))

    def get(self, template_id: str) -> DocumentTemplateDTO | None:
        if template_id in self._builtin:
            return self._builtin[template_id]
        return self._user_templates().get(template_id)

    def save(self, template: DocumentTemplateDTO) -> Path:
        if self._user_dir is None:
            raise PersistenceError("Biblioteca de modelos sem pasta configurada.")
        if template.template_id in self._builtin:
            raise PersistenceError(
                f"'{template.template_id}' é um modelo embutido; escolha outro identificador."
            )
        self._user_dir.mkdir(parents=True, exist_ok=True)
        path = self._user_dir / f"{template.template_id}.json"
        existing = self.get(template.template_id)
        version = existing.version + 1 if existing else template.version
        payload = template.model_copy(update={"version": version, "is_builtin": False})
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(payload.model_dump_json(indent=2), encoding="utf-8")
        tmp.replace(path)
        return path

    def delete(self, template_id: str) -> bool:
        if template_id in self._builtin or self._user_dir is None:
            return False
        path = self._user_dir / f"{template_id}.json"
        if not path.is_file():
            return False
        path.unlink()
        return True


__all__ = ["TemplateRegistry", "load_template_file"]
