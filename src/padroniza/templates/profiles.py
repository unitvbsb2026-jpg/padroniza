"""Perfis de órgão: identidade visual cadastrada uma vez e usada em qualquer modelo.

Um perfil guarda o cabeçalho (formato, linhas, logotipos), o rodapé, a fonte e
valores padrão das variáveis (instituição, cidade, assinante…). Ao criar um
documento com um perfil, o cabeçalho e o rodapé do modelo são substituídos
pelos do perfil, e os valores do perfil preenchem as variáveis do modelo.

Os perfis ficam em ``storage/profiles/<ID>.json``; os logotipos, na pasta de
recursos dos modelos (copiados e validados, nome pelo SHA-256).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from padroniza.core.contracts import HeaderLayout, HeaderLineDTO
from padroniza.core.exceptions import PersistenceError

_ID_PATTERN = re.compile(r"^[A-Z0-9_]{3,60}$")
_HEX = r"^#?[0-9A-Fa-f]{6}$"
_MAX_PROFILE_BYTES = 1024 * 1024


class OrgProfileDTO(BaseModel):
    """Identidade de um órgão ou banca."""

    model_config = ConfigDict(frozen=True)

    profile_id: str
    name: str = Field(min_length=1, max_length=200)
    header_layout: HeaderLayout = HeaderLayout.CENTER_STACK
    header_lines: list[HeaderLineDTO] = Field(default_factory=list)
    header_align: str = Field(default="center", pattern="^(left|center|right)$")
    left_logo_path: str | None = None
    right_logo_path: str | None = None
    center_logo_path: str | None = None
    logo_max_width_mm: float = Field(default=40.0, gt=0.0, le=150.0)
    logo_max_height_mm: float = Field(default=18.0, gt=0.0, le=80.0)
    show_rule_line: bool = True
    rule_color: str = Field(default="#000000", pattern=_HEX)
    rule_width_pt: float = Field(default=0.8, gt=0.0, le=10.0)
    footer_left: str = ""
    footer_center: str = ""
    font_family: str | None = Field(default=None, max_length=60)
    accent_color: str | None = Field(default=None, pattern=_HEX)  # fundo do cabeçalho das tabelas
    # Valores padrão das variáveis (instituicao, cidade, assinante_nome…).
    values: dict[str, str] = Field(default_factory=dict)

    @field_validator("profile_id")
    @classmethod
    def _check_id(cls, value: str) -> str:
        if not _ID_PATTERN.match(value):
            raise ValueError(
                "O identificador do perfil deve ter de 3 a 60 caracteres: letras maiúsculas, "
                "números e '_'."
            )
        return value

    def header_content(self) -> dict[str, Any]:
        """Conteúdo do bloco de cabeçalho correspondente ao perfil."""
        return {
            "layout": self.header_layout.value,
            "lines": [line.model_dump() for line in self.header_lines],
            "text_align": self.header_align,
            "left_logo_path": self.left_logo_path,
            "right_logo_path": self.right_logo_path,
            "center_logo_path": self.center_logo_path,
            "logo_max_width_mm": self.logo_max_width_mm,
            "logo_max_height_mm": self.logo_max_height_mm,
            "show_rule_line": self.show_rule_line,
            "rule_color": self.rule_color,
            "rule_width_pt": self.rule_width_pt,
            # Campos do formato antigo zerados: as linhas acima mandam.
            "institution_name": "",
            "title_line": "",
            "subtitle_line": "",
            "institution_logo_path": None,
        }


def make_profile_id(name: str) -> str:
    """Identificador a partir do nome (ex.: "Prefeitura de X" → PREFEITURA_DE_X)."""
    import unicodedata

    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    ident = re.sub(r"[^A-Z0-9]+", "_", plain.upper()).strip("_")[:60]
    return ident if len(ident) >= 3 else f"PERFIL_{ident}".strip("_")


def _banca_profile(profile_id: str, name: str, banca: str, rule: str, site: str) -> OrgProfileDTO:
    return OrgProfileDTO(
        profile_id=profile_id,
        name=name,
        header_layout=HeaderLayout.SIDES,
        header_lines=[
            HeaderLineDTO(text="{instituicao|maiusculas}", font_size_pt=8.0, bold=True),
            HeaderLineDTO(text="{departamento|maiusculas}", font_size_pt=8.0, bold=True),
            HeaderLineDTO(text="{processo|maiusculas}", font_size_pt=8.0, bold=True),
            HeaderLineDTO(
                text="EDITAL Nº {edital_numero}, DE {edital_data|maiusculas}",
                font_size_pt=8.0,
                bold=True,
            ),
        ],
        logo_max_width_mm=38.0,
        logo_max_height_mm=15.0,
        show_rule_line=True,
        rule_color=rule,
        rule_width_pt=1.5,
        footer_left=banca,
        font_family="Calibri",
        values={"banca_nome": banca, "site_banca": site},
    )


# Perfis prontos das bancas: só faltam os logotipos (escolha-os ou extraia-os de um PDF
# publicado em "Editar…"). Editar um perfil pronto salva uma cópia do usuário.
BUILTIN_PROFILES: tuple[OrgProfileDTO, ...] = (
    _banca_profile(
        "IDIB_PADRAO",
        "IDIB — padrão das publicações",
        "Instituto de Desenvolvimento Institucional Brasileiro – IDIB",
        "#D4920F",
        "https://concurso.idib.org.br/",
    ),
    _banca_profile(
        "IDECAN_PADRAO",
        "IDECAN — padrão das publicações",
        "Instituto de Desenvolvimento Educacional, Cultural e Assistencial Nacional – IDECAN",
        "#2498D3",
        "https://concurso.idecan.org.br/",
    ),
)


class ProfileRegistry:
    """Perfis prontos (embutidos) + perfis salvos em JSON na pasta do usuário.

    Um perfil do usuário com o mesmo identificador de um perfil pronto o substitui.
    """

    def __init__(self, folder: Path | None) -> None:
        self._folder = folder
        self._builtin = {p.profile_id: p for p in BUILTIN_PROFILES}

    def is_builtin(self, profile_id: str) -> bool:
        return profile_id in self._builtin

    def list_profiles(self) -> list[OrgProfileDTO]:
        found: dict[str, OrgProfileDTO] = dict(self._builtin)
        if self._folder is not None and self._folder.is_dir():
            for path in sorted(self._folder.glob("*.json")):
                try:
                    profile = self._load(path)
                except PersistenceError:
                    continue
                found[profile.profile_id] = profile
        return sorted(found.values(), key=lambda p: p.name.lower())

    @staticmethod
    def _load(path: Path) -> OrgProfileDTO:
        if path.stat().st_size > _MAX_PROFILE_BYTES:
            raise PersistenceError(f"Perfil grande demais: {path.name}")
        try:
            return OrgProfileDTO.model_validate(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError, ValidationError) as exc:
            raise PersistenceError(f"Perfil inválido em '{path.name}': {exc}") from exc

    def get(self, profile_id: str) -> OrgProfileDTO | None:
        if self._folder is not None:
            path = self._folder / f"{profile_id}.json"
            if path.is_file():
                return self._load(path)
        return self._builtin.get(profile_id)

    def save(self, profile: OrgProfileDTO) -> Path:
        if self._folder is None:
            raise PersistenceError("Pasta de perfis não configurada.")
        self._folder.mkdir(parents=True, exist_ok=True)
        path = self._folder / f"{profile.profile_id}.json"
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(profile.model_dump_json(indent=2), encoding="utf-8")
        tmp.replace(path)
        return path

    def delete(self, profile_id: str) -> bool:
        if self._folder is None:
            return False
        path = self._folder / f"{profile_id}.json"
        if not path.is_file():
            return False
        path.unlink()
        return True


__all__ = ["BUILTIN_PROFILES", "OrgProfileDTO", "ProfileRegistry", "make_profile_id"]
