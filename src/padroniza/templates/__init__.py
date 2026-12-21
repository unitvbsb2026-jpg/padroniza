"""Biblioteca de modelos institucionais do PADRONIZA."""

from padroniza.templates.cruzeta import CRUZETA_IDIB_RESULTADOS_V1
from padroniza.templates.library import LIBRARY_TEMPLATES
from padroniza.templates.model import (
    TABLE_PLACEHOLDER,
    DocumentTemplateDTO,
    TemplateBlock,
    TemplateVariable,
)
from padroniza.templates.placeholders import (
    find_placeholders,
    render_content,
    render_placeholders,
)
from padroniza.templates.profiles import OrgProfileDTO, ProfileRegistry, make_profile_id
from padroniza.templates.registry import BUILTIN_TEMPLATES, TemplateRegistry, load_template_file

__all__ = [
    "BUILTIN_TEMPLATES",
    "CRUZETA_IDIB_RESULTADOS_V1",
    "LIBRARY_TEMPLATES",
    "TABLE_PLACEHOLDER",
    "DocumentTemplateDTO",
    "OrgProfileDTO",
    "ProfileRegistry",
    "TemplateBlock",
    "TemplateRegistry",
    "TemplateVariable",
    "find_placeholders",
    "load_template_file",
    "make_profile_id",
    "render_content",
    "render_placeholders",
]
