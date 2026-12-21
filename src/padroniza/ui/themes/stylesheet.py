"""Gerador de folha de estilo Qt (QSS) a partir dos tokens da paleta."""

from __future__ import annotations

from padroniza.ui.themes.palette import ThemePalette


def build_stylesheet(p: ThemePalette) -> str:
    """Gera QSS consistente e limpo para o tema informado."""
    return f"""
/* Base global */
QMainWindow, QWidget#AppRoot {{
    background-color: {p.bg_app};
    color: {p.text_primary};
    font-family: {p.font_family};
    font-size: 13px;
}}

QWidget {{
    font-family: {p.font_family};
    color: {p.text_primary};
}}

/* Menu lateral */
QFrame#Sidebar {{
    background-color: {p.brand_navy};
    border: none;
}}

QLabel#BrandTitle {{
    color: {p.text_on_navy};
    font-size: 16px;
    font-weight: 700;
    letter-spacing: 0.6px;
}}

QLabel#BrandSubtitle {{
    color: {p.text_on_navy_muted};
    font-size: 11px;
}}

QLabel#SidebarFooter {{
    color: {p.text_on_navy_muted};
    font-size: 11px;
}}

QPushButton[navItem="true"] {{
    background-color: transparent;
    color: {p.text_on_navy_muted};
    border: none;
    border-left: 3px solid transparent;
    border-radius: {p.radius_sm}px;
    padding: 10px 14px;
    text-align: left;
    font-size: 13px;
    font-weight: 500;
}}

QPushButton[navItem="true"]:hover {{
    background-color: {p.brand_navy_hover};
    color: {p.text_on_navy};
}}

QPushButton[navItem="true"]:checked {{
    background-color: {p.brand_navy_active};
    color: {p.text_on_navy};
    border-left: 3px solid {p.brand_primary};
    font-weight: 600;
}}

/* Barra superior */
QFrame#TopBar {{
    background-color: {p.bg_surface};
    border-bottom: 1px solid {p.border_subtle};
}}

QLabel#TopBarProject {{
    font-size: 14px;
    font-weight: 600;
    color: {p.text_primary};
}}

QLabel#TopBarSubtitle {{
    font-size: 11px;
    color: {p.text_muted};
}}

/* Cards e superfícies */
QFrame#Card, QFrame#MetricCard, QFrame#EmptyStateCard, QFrame#SectionCard {{
    background-color: {p.bg_surface};
    border: 1px solid {p.border_subtle};
    border-radius: {p.radius_md}px;
}}

QFrame#InfoBanner {{
    background-color: {p.brand_primary_soft};
    border: 1px solid {p.border_subtle};
    border-left: 3px solid {p.brand_primary};
    border-radius: {p.radius_sm}px;
}}

QLabel#PageTitle {{
    font-size: 22px;
    font-weight: 700;
    color: {p.text_primary};
}}

QLabel#PageSubtitle {{
    font-size: 13px;
    color: {p.text_muted};
}}

QLabel#SectionTitle {{
    font-size: 15px;
    font-weight: 600;
    color: {p.text_primary};
}}

QLabel#MetricValue {{
    font-size: 24px;
    font-weight: 700;
    color: {p.text_primary};
}}

QLabel#MetricLabel {{
    font-size: 12px;
    font-weight: 500;
    color: {p.text_muted};
}}

QLabel#MutedText {{
    color: {p.text_muted};
    font-size: 12px;
}}

/* Botões */
/* Botões sem papel definido: seguem o tema (antes ficavam no estilo do sistema,
   ilegíveis no modo escuro). */
QPushButton {{
    background-color: {p.bg_surface_alt};
    color: {p.text_primary};
    border: 1px solid {p.border_strong};
    border-radius: {p.radius_sm}px;
    padding: 7px 14px;
}}

QPushButton:hover {{
    border-color: {p.brand_primary};
}}

QPushButton:disabled {{
    color: {p.text_muted};
    border-color: {p.border_subtle};
}}

QPushButton:checked {{
    background-color: {p.brand_primary_soft};
    border-color: {p.brand_primary};
}}

/* Listas, árvores, textos longos e campos numéricos */
QListView, QListWidget, QTreeView, QTreeWidget, QPlainTextEdit, QTextBrowser {{
    background-color: {p.bg_input};
    color: {p.text_primary};
    border: 1px solid {p.border_subtle};
    border-radius: {p.radius_sm}px;
    selection-background-color: {p.brand_primary_soft};
    selection-color: {p.text_primary};
}}

QListView::item, QListWidget::item {{
    padding: 3px 4px;
}}

QCheckBox::indicator, QTableView::indicator, QListView::indicator {{
    width: 15px;
    height: 15px;
    border: 1px solid {p.text_secondary};
    border-radius: 3px;
    background-color: {p.bg_input};
}}

QCheckBox::indicator:checked, QTableView::indicator:checked, QListView::indicator:checked {{
    background-color: {p.brand_primary};
    border-color: {p.brand_primary};
    image: none;
}}

QSpinBox, QDoubleSpinBox {{
    background-color: {p.bg_input};
    color: {p.text_primary};
    border: 1px solid {p.border_subtle};
    border-radius: {p.radius_sm}px;
    padding: 5px 8px;
}}

QComboBox QAbstractItemView {{
    background-color: {p.bg_surface};
    color: {p.text_primary};
    selection-background-color: {p.brand_primary_soft};
    selection-color: {p.text_primary};
    border: 1px solid {p.border_strong};
}}

QTabWidget::pane {{
    border: 1px solid {p.border_subtle};
    border-radius: {p.radius_sm}px;
    background-color: {p.bg_surface};
}}

QTabBar::tab {{
    background-color: {p.bg_surface_alt};
    color: {p.text_secondary};
    border: 1px solid {p.border_subtle};
    border-bottom: none;
    padding: 6px 14px;
    border-top-left-radius: {p.radius_sm}px;
    border-top-right-radius: {p.radius_sm}px;
}}

QTabBar::tab:selected {{
    background-color: {p.bg_surface};
    color: {p.text_primary};
}}

QGroupBox {{
    color: {p.text_primary};
    border: 1px solid {p.border_subtle};
    border-radius: {p.radius_sm}px;
    margin-top: 14px;
    padding-top: 6px;
}}

QGroupBox::title {{
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
}}

QMenu {{
    background-color: {p.bg_surface};
    color: {p.text_primary};
    border: 1px solid {p.border_strong};
}}

QMenu::item:selected {{
    background-color: {p.brand_primary_soft};
}}

QToolTip {{
    background-color: {p.bg_surface_alt};
    color: {p.text_primary};
    border: 1px solid {p.border_strong};
    padding: 4px 6px;
}}

QMessageBox {{
    background-color: {p.bg_surface};
}}

QPushButton#PrimaryButton {{
    background-color: {p.brand_primary};
    color: {p.text_on_primary};
    border: none;
    border-radius: {p.radius_sm}px;
    padding: 8px 16px;
    font-weight: 600;
}}

QPushButton#PrimaryButton:hover {{
    background-color: {p.brand_primary_hover};
}}

QPushButton#PrimaryButton:disabled {{
    background-color: {p.border_strong};
    color: {p.bg_surface};
}}

QPushButton#SecondaryButton {{
    background-color: {p.bg_surface};
    color: {p.text_primary};
    border: 1px solid {p.border_strong};
    border-radius: {p.radius_sm}px;
    padding: 7px 14px;
    font-weight: 500;
}}

QPushButton#SecondaryButton:hover {{
    background-color: {p.bg_surface_alt};
    border-color: {p.brand_primary};
}}

QPushButton#IconButton {{
    background-color: transparent;
    color: {p.text_secondary};
    border: 1px solid transparent;
    border-radius: {p.radius_sm}px;
    padding: 6px 10px;
    font-weight: 500;
}}

QPushButton#IconButton:hover {{
    background-color: {p.bg_surface_alt};
    border-color: {p.border_subtle};
    color: {p.text_primary};
}}

/* Campos de entrada */
QLineEdit, QComboBox, QTextEdit {{
    background-color: {p.bg_input};
    color: {p.text_primary};
    border: 1px solid {p.border_subtle};
    border-radius: {p.radius_sm}px;
    padding: 7px 10px;
}}

QLineEdit:focus, QComboBox:focus, QTextEdit:focus {{
    border-color: {p.brand_primary};
}}

/* Barra de status de tarefas */
QFrame#JobStatusBar {{
    background-color: {p.bg_surface};
    border-top: 1px solid {p.border_subtle};
}}

QProgressBar {{
    background-color: {p.bg_surface_alt};
    border: 1px solid {p.border_subtle};
    border-radius: 4px;
    height: 10px;
    text-align: center;
    font-size: 10px;
}}

QProgressBar::chunk {{
    background-color: {p.brand_primary};
    border-radius: 3px;
}}

/* Scroll areas discretas */
QScrollArea {{
    background-color: transparent;
    border: none;
}}

QScrollArea > QWidget > QWidget {{
    background-color: transparent;
}}

QScrollBar:vertical {{
    background-color: transparent;
    width: 10px;
    margin: 2px;
}}

QScrollBar::handle:vertical {{
    background-color: {p.border_strong};
    border-radius: 5px;
    min-height: 28px;
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

/* Tabelas */
QTableView, QTableWidget {{
    background-color: {p.bg_surface};
    alternate-background-color: {p.bg_surface_alt};
    border: 1px solid {p.border_subtle};
    border-radius: {p.radius_sm}px;
    gridline-color: {p.border_subtle};
    selection-background-color: {p.brand_primary_soft};
    selection-color: {p.text_primary};
}}

QHeaderView {{
    background-color: {p.bg_surface_alt};
}}

QTableCornerButton::section {{
    background-color: {p.bg_surface_alt};
    border: none;
}}

QHeaderView::section {{
    background-color: {p.bg_surface_alt};
    color: {p.text_secondary};
    font-weight: 600;
    border: none;
    border-right: 1px solid {p.border_subtle};
    border-bottom: 1px solid {p.border_subtle};
    padding: 8px;
}}

/* Diálogos */
QDialog {{
    background-color: {p.bg_surface};
    color: {p.text_primary};
}}

/* Separadores */
QFrame#Divider {{
    background-color: {p.border_subtle};
    max-height: 1px;
    min-height: 1px;
}}
"""
