"""Tokens de design e paletas centralizadas (tema claro e tema escuro)."""

from __future__ import annotations

from dataclasses import dataclass

from padroniza.config import ThemeMode


@dataclass(frozen=True, slots=True)
class ThemePalette:
    """Tokens semânticos de cores e tipografia utilizados em toda a UI."""

    name: ThemeMode
    brand_navy: str
    brand_navy_hover: str
    brand_navy_active: str
    brand_primary: str
    brand_primary_hover: str
    brand_primary_soft: str
    bg_app: str
    bg_surface: str
    bg_surface_alt: str
    bg_input: str
    border_subtle: str
    border_strong: str
    text_primary: str
    text_secondary: str
    text_muted: str
    text_on_navy: str
    text_on_navy_muted: str
    text_on_primary: str
    status_success: str
    status_success_bg: str
    status_warning: str
    status_warning_bg: str
    status_error: str
    status_error_bg: str
    status_info: str
    status_info_bg: str
    font_family: str = '"Segoe UI", "Inter", "Arial", sans-serif'
    radius_sm: int = 6
    radius_md: int = 10
    radius_lg: int = 12


LIGHT_THEME = ThemePalette(
    name="light",
    brand_navy="#172C46",
    brand_navy_hover="#203B5C",
    brand_navy_active="#284B75",
    brand_primary="#3985D6",
    brand_primary_hover="#2E74C0",
    brand_primary_soft="#EBF3FC",
    bg_app="#F4F6F9",
    bg_surface="#FFFFFF",
    bg_surface_alt="#F8FAFC",
    bg_input="#FFFFFF",
    border_subtle="#DCE2E9",
    border_strong="#C3CDD8",
    text_primary="#253247",
    text_secondary="#475569",
    text_muted="#64748B",
    text_on_navy="#F8FAFC",
    text_on_navy_muted="#A9BACD",
    text_on_primary="#FFFFFF",
    status_success="#26966B",
    status_success_bg="#E8F5EF",
    status_warning="#B7791F",
    status_warning_bg="#FDF4E3",
    status_error="#D84A4A",
    status_error_bg="#FCECEC",
    status_info="#3985D6",
    status_info_bg="#EBF3FC",
)

DARK_THEME = ThemePalette(
    name="dark",
    brand_navy="#0F1D2E",
    brand_navy_hover="#182C45",
    brand_navy_active="#223C5C",
    brand_primary="#4C96E6",
    brand_primary_hover="#63A6EC",
    brand_primary_soft="#1B314A",
    bg_app="#121821",
    bg_surface="#1A222E",
    bg_surface_alt="#202A38",
    bg_input="#151C26",
    border_subtle="#2B3646",
    border_strong="#3C4B60",
    text_primary="#E6ECF2",
    text_secondary="#C2CDD9",
    text_muted="#8B9BB0",
    text_on_navy="#F1F5F9",
    text_on_navy_muted="#94A3B8",
    text_on_primary="#FFFFFF",
    status_success="#34B281",
    status_success_bg="#163329",
    status_warning="#E0A338",
    status_warning_bg="#3A2D14",
    status_error="#E56565",
    status_error_bg="#3A1D1F",
    status_info="#5CA3EE",
    status_info_bg="#1B314A",
)


def get_palette(mode: ThemeMode) -> ThemePalette:
    """Retorna a paleta correspondente ao modo solicitado."""
    return DARK_THEME if mode == "dark" else LIGHT_THEME
