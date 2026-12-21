"""Modelo CRUZETA_IDIB_RESULTADOS — calibrado a partir dos documentos de referência.

Medidas extraídas dos arquivos em ``reference/cruzeta/`` (Editais 01/2026 e
03/2026): A4 paisagem; margens 35,3 / 22,8 / 20 / 20 mm; cabeçalho a 7,9 mm e
rodapé a 8,8 mm da borda; Calibri; cabeçalho com logotipos nas extremidades,
texto institucional centralizado (10,5 pt, negrito) e faixa #D4920F de 2,25 pt;
tabela com cabeçalho #595959 (texto branco, 7,5 pt), corpo de 8 pt, linhas
alternadas #F2F2F2, bordas #808080 e margens internas de 3 pt; rodapé com
legenda (7,5 pt, #404040), linha #C4C6C9 e "site · e-mail" ao centro com a
numeração "1/7" à direita (8 pt, #76787C).

O modelo não fixa colunas: funciona com qualquer estrutura de tabela (os dois
editais de referência têm colunas diferentes). Logotipos não acompanham o
modelo: são escolhidos pelo usuário (ou extraídos de um DOCX de referência).
"""

from __future__ import annotations

from padroniza.core.contracts import BlockType, PageConfigDTO, PageOrientation, PageSize
from padroniza.templates.model import (
    TABLE_PLACEHOLDER,
    DocumentTemplateDTO,
    TemplateBlock,
    TemplateVariable,
)

CRUZETA_IDIB_RESULTADOS_V1 = DocumentTemplateDTO(
    template_id="CRUZETA_IDIB_RESULTADOS_V1",
    version=2,
    name="Resultado de prova — padrão Cruzeta/RN (IDIB)",
    description=(
        "Modelo institucional calibrado a partir dos resultados preliminares de Cruzeta/RN: "
        "A4 paisagem, logotipos da prefeitura e da banca, faixa dourada, tabela com "
        "cabeçalho escuro e linhas alternadas, legenda e numeração no rodapé."
    ),
    institution="Prefeitura Municipal de Cruzeta/RN · IDIB",
    page_config=PageConfigDTO(
        size=PageSize.A4,
        orientation=PageOrientation.LANDSCAPE,
        margin_top_mm=35.3,
        margin_bottom_mm=22.8,
        margin_left_mm=20.0,
        margin_right_mm=20.0,
        header_distance_mm=7.9,
        footer_distance_mm=8.8,
        repeat_header_rows=1,
        font_family="Calibri",
    ),
    logo_slots={"left": "Logotipo do órgão (esquerda)", "right": "Logotipo da banca (direita)"},
    variables=[
        TemplateVariable(
            key="instituicao",
            label="Instituição",
            default="PREFEITURA MUNICIPAL DE CRUZETA/RN",
            project_field="institution",
        ),
        TemplateVariable(
            key="processo",
            label="Tipo de processo",
            default="Concurso Público",
            project_field="selection_process",
        ),
        TemplateVariable(
            key="edital_numero",
            label="Número do edital",
            default="03/2026",
            project_field="notice_number",
        ),
        TemplateVariable(
            key="edital_data",
            label="Data do edital (por extenso)",
            default="08 de setembro de 2026",
            project_field="reference_date",
        ),
        TemplateVariable(
            key="titulo",
            label="Título do documento",
            default="RESULTADO PRELIMINAR DA PROVA OBJETIVA",
        ),
        TemplateVariable(key="cargo", label="Cargo", default="Guarda Civil Municipal"),
        TemplateVariable(key="anexo", label="Identificação do anexo", default="ANEXO I"),
        TemplateVariable(
            key="introducao",
            label="Texto introdutório",
            multiline=True,
            help_text="Use **texto** para negrito.",
            default=(
                "A **{instituicao|maiusculas}**, no uso de suas atribuições legais, torna público "
                "o **{titulo}** do {processo} regido pelo Edital nº {edital_numero}, de "
                "{edital_data}, para o cargo de {cargo}, conforme o Anexo I deste documento."
            ),
        ),
        TemplateVariable(key="cidade", label="Cidade (data de publicação)", default="Cruzeta-RN"),
        TemplateVariable(
            key="data_publicacao", label="Data de publicação", default="18 de dezembro de 2026"
        ),
        TemplateVariable(
            key="assinatura_responsavel",
            label="Responsável pela assinatura",
            default="",
            project_field="responsible",
        ),
        TemplateVariable(
            key="legenda",
            label="Legenda das abreviações (rodapé)",
            multiline=True,
            default="* CLASS. – classificação  ·  NOTA – nota final na prova objetiva",
        ),
        TemplateVariable(
            key="rodape_contato",
            label="Contato no rodapé",
            default="idib.org.br  ·  contato@idib.org.br",
        ),
    ],
    blocks=[
        TemplateBlock(
            block_type=BlockType.HEADER,
            content={
                "institution_name": (
                    "{instituicao|maiusculas}\n{processo|maiusculas}\n"
                    "EDITAL Nº {edital_numero}, DE {edital_data|maiusculas}"
                ),
                "font_size_pt": 10.5,
                "logo_max_width_mm": 40.0,
                "logo_max_height_mm": 17.5,
                "show_rule_line": True,
                "rule_color": "#D4920F",
                "rule_width_pt": 2.25,
            },
        ),
        TemplateBlock(
            block_type=BlockType.TEXT,
            content={
                "text": "{titulo}",
                "align": "center",
                "font_size_pt": 12.0,
                "bold": True,
                "underline": True,
                "space_before_pt": 6.0,
                "space_after_pt": 12.0,
                "keep_with_next": True,
            },
        ),
        TemplateBlock(
            block_type=BlockType.TEXT,
            content={
                "text": "{introducao}",
                "align": "justify",
                "font_size_pt": 11.0,
                "line_spacing": 1.32,
                "space_after_pt": 12.0,
                "keep_with_next": False,
            },
        ),
        TemplateBlock(
            block_type=BlockType.TEXT,
            content={
                "text": "{anexo}",
                "align": "center",
                "font_size_pt": 11.0,
                "bold": True,
                "underline": True,
                "line_spacing": 1.32,
                "space_after_pt": 3.0,
                "keep_with_next": True,
            },
        ),
        TemplateBlock(
            block_type=BlockType.TEXT,
            content={
                "text": "**{titulo} – {cargo|maiusculas}***",
                "align": "center",
                "font_size_pt": 11.0,
                "line_spacing": 1.32,
                "space_after_pt": 12.0,
                "keep_with_next": True,
            },
        ),
        TemplateBlock(
            block_type=BlockType.TABLE,
            content={
                "table_id": TABLE_PLACEHOLDER,
                "font_size_pt": 8.0,
                "header_font_size_pt": 7.5,
                "header_background": "#595959",
                "header_text_color": "#FFFFFF",
                "zebra_striping": True,
                "zebra_color": "#F2F2F2",
                "border_color": "#808080",
                "cell_padding_pt": 3.0,
                "cell_padding_v_pt": 2.0,
                "default_align": "center",
                "left_align_header_keywords": ["NOME"],
                "emphasis_values": ["Classificado", "Classificada", "Aprovado", "Aprovada"],
            },
        ),
        TemplateBlock(
            block_type=BlockType.TEXT,
            content={
                "text": "{cidade}, {data_publicacao}.",
                "align": "right",
                "font_size_pt": 11.0,
                "space_before_pt": 12.0,
                "space_after_pt": 30.0,
                "keep_with_next": True,
            },
        ),
        TemplateBlock(
            block_type=BlockType.TEXT,
            content={
                "text": "{instituicao|maiusculas}\n{assinatura_responsavel|maiusculas}",
                "align": "center",
                "font_size_pt": 11.0,
                "bold": True,
                "space_after_pt": 0.0,
                "keep_with_next": False,
            },
        ),
        TemplateBlock(
            block_type=BlockType.FOOTER,
            content={
                "legend": "{legenda}",
                "center_text": "{rodape_contato}",
                "page_number_text": "{pagina}/{total_paginas}",
                "font_size_pt": 8.0,
                "legend_font_size_pt": 7.5,
                "text_color": "#76787C",
                "legend_color": "#404040",
                "rule_color": "#C4C6C9",
            },
        ),
    ],
    is_builtin=True,
)

BUILTIN_TEMPLATES: tuple[DocumentTemplateDTO, ...] = (CRUZETA_IDIB_RESULTADOS_V1,)

__all__ = ["BUILTIN_TEMPLATES", "CRUZETA_IDIB_RESULTADOS_V1"]
