"""Modelos embutidos para os documentos de concursos e atos administrativos.

Cada tipo de documento é descrito uma única vez (``_SPECS``) e gerado em três
estilos de casa (``STYLES``):

- **Genérico** — brasão centralizado com o nome do órgão abaixo (troque pelo
  perfil do órgão);
- **IDIB** e **IDECAN** — o padrão das publicações das duas bancas: A4, margens de
  20 mm, Calibri 11, cabeçalho com o logotipo do órgão à esquerda e o da banca à
  direita, texto central em negrito 8 pt e linha colorida (dourada no IDIB, azul no
  IDECAN), título sublinhado, itens "1.1." com recuo pendurado e rodapé com o nome
  da banca e "Página X de Y".

Os textos entre colchetes são orientações para quem vai preencher o documento.
Nenhum modelo contém dados de candidatos.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from padroniza.core.contracts import BlockType, PageConfigDTO, PageOrientation, PageSize
from padroniza.templates.model import (
    TABLE_PLACEHOLDER,
    DocumentTemplateDTO,
    TemplateBlock,
    TemplateVariable,
)

# ------------------------------------------------------------------ estilos


def _var(key: str, label: str, default: str = "", **kw: Any) -> TemplateVariable:
    return TemplateVariable(key=key, label=label, default=default, **kw)


@dataclass(frozen=True)
class HouseStyle:
    """Aparência de uma família de modelos."""

    prefix: str  # prefixo do identificador ("" = genérico)
    label: str
    page: PageConfigDTO
    header: dict[str, Any]
    footer: dict[str, Any]
    logo_slots: dict[str, str]
    title: dict[str, Any] = field(default_factory=dict)
    section: dict[str, Any] = field(default_factory=dict)  # item de nível 1
    item: dict[str, Any] = field(default_factory=dict)  # itens 1.1 / 1.1.1
    signature: dict[str, Any] = field(default_factory=dict)
    table: dict[str, Any] = field(default_factory=dict)
    text: dict[str, Any] = field(default_factory=dict)
    variables: tuple[TemplateVariable, ...] = ()


_BANCA_HEADER_LINES = [
    {"text": "{instituicao|maiusculas}", "font_size_pt": 8.0, "bold": True},
    {"text": "{departamento|maiusculas}", "font_size_pt": 8.0, "bold": True},
    {"text": "{processo|maiusculas}", "font_size_pt": 8.0, "bold": True},
    {
        "text": "EDITAL Nº {edital_numero}, DE {edital_data|maiusculas}",
        "font_size_pt": 8.0,
        "bold": True,
    },
]

_BANCA_PAGE = PageConfigDTO(
    size=PageSize.A4,
    orientation=PageOrientation.PORTRAIT,
    margin_top_mm=36.0,
    margin_bottom_mm=20.0,
    margin_left_mm=20.0,
    margin_right_mm=19.0,
    header_distance_mm=11.0,
    footer_distance_mm=9.0,
    repeat_header_rows=1,
    font_family="Calibri",
    item_number_format="ponto_final",
)


def _banca_style(
    prefix: str, label: str, name: str, rule: str, site: str, indent: float, hanging: float
) -> HouseStyle:
    return HouseStyle(
        prefix=prefix,
        label=label,
        page=_BANCA_PAGE,
        header={
            "layout": "laterais",
            "lines": _BANCA_HEADER_LINES,
            "logo_max_width_mm": 38.0,
            "logo_max_height_mm": 15.0,
            "show_rule_line": True,
            "rule_color": rule,
            "rule_width_pt": 1.5,
        },
        footer={
            "institution_name": name,
            "page_number_text": "Página {pagina} de {total_paginas}",
            "font_size_pt": 8.0,
            "text_color": "#76787C",
            "rule_color": "#C2C5CA",
        },
        logo_slots={"left": "Logotipo do órgão (esquerda)", "right": f"Logotipo do {label}"},
        title={"underline": True, "font_size_pt": 12.0},
        section={"hanging_indent_mm": hanging, "indent_mm": 0.0},
        item={"hanging_indent_mm": hanging, "indent_mm": indent},
        signature={"place_date_align": "center", "show_line": False, "signature_space_pt": 26.0},
        table={
            "font_size_pt": 10.0,
            "header_background": "#BFBFBF",
            "header_text_color": "#000000",
            "zebra_striping": False,
            "border_color": "#000000",
        },
        text={"line_spacing": 1.33},
        variables=(
            _var("site_banca", f"Endereço eletrônico do {label}", site),
            _var("banca_nome", "Nome da banca", name),
        ),
    )


GENERIC_STYLE = HouseStyle(
    prefix="",
    label="Genérico",
    page=PageConfigDTO(
        size=PageSize.A4,
        orientation=PageOrientation.PORTRAIT,
        margin_top_mm=20.0,
        margin_bottom_mm=18.0,
        margin_left_mm=25.0,
        margin_right_mm=20.0,
        header_distance_mm=10.0,
        footer_distance_mm=8.0,
        repeat_header_rows=1,
        font_family="Arial",
    ),
    header={
        "layout": "brasao_centro",
        "lines": [
            {"text": "{instituicao|maiusculas}", "font_size_pt": 10.5, "bold": True},
            {"text": "{departamento|maiusculas}", "font_size_pt": 10.0},
            {"text": "{processo|maiusculas}", "font_size_pt": 10.0},
        ],
        "logo_max_width_mm": 30.0,
        "logo_max_height_mm": 20.0,
        "show_rule_line": False,
    },
    footer={
        "center_text": "{rodape_contato}",
        "page_number_text": "Página {pagina} de {total_paginas}",
        "font_size_pt": 8.0,
        "text_color": "#555555",
        "rule_color": "#BBBBBB",
    },
    logo_slots={"center": "Brasão / logotipo do órgão (centro)"},
    variables=(
        _var("site_banca", "Endereço eletrônico para consulta", "[endereço eletrônico]"),
        _var("banca_nome", "Nome da banca organizadora", "[banca organizadora]"),
    ),
)

IDIB_STYLE = _banca_style(
    "IDIB_",
    "IDIB",
    "Instituto de Desenvolvimento Institucional Brasileiro – IDIB",
    "#D4920F",
    "https://concurso.idib.org.br/",
    indent=10.0,
    hanging=10.0,
)
IDECAN_STYLE = _banca_style(
    "IDECAN_",
    "IDECAN",
    "Instituto de Desenvolvimento Educacional, Cultural e Assistencial Nacional – IDECAN",
    "#2498D3",
    "https://concurso.idecan.org.br/",
    indent=5.0,
    hanging=7.5,
)

STYLES: tuple[HouseStyle, ...] = (GENERIC_STYLE, IDIB_STYLE, IDECAN_STYLE)


def common_variables(*extra: TemplateVariable) -> list[TemplateVariable]:
    base = [
        _var(
            "instituicao",
            "Instituição",
            "PREFEITURA MUNICIPAL DE EXEMPLO",
            project_field="institution",
        ),
        _var("departamento", "Departamento / secretaria (opcional)", ""),
        _var("processo", "Processo", "Concurso Público", project_field="selection_process"),
        _var("edital_numero", "Número do edital", "01/2026", project_field="notice_number"),
        _var(
            "edital_data",
            "Data do edital (por extenso)",
            "10 de janeiro de 2026",
            project_field="reference_date",
        ),
        _var("cidade", "Cidade/UF da assinatura", "Cidade/UF"),
        _var("data_publicacao", "Data da publicação (por extenso)", "10 de janeiro de 2026"),
        _var(
            "assinante_nome",
            "Nome de quem assina",
            "NOME DO RESPONSÁVEL",
            project_field="responsible",
        ),
        _var("assinante_cargo", "Cargo de quem assina", "Presidente da Comissão"),
        _var("rodape_contato", "Contato no rodapé (site, e-mail)", ""),
    ]
    keys = {v.key for v in extra}
    return [v for v in base if v.key not in keys] + list(extra)


# ---------------------------------------------------------------- construtor


class B:
    """Monta blocos no estilo escolhido."""

    def __init__(self, style: HouseStyle) -> None:
        self.s = style

    def text(self, value: str, **kw: Any) -> TemplateBlock:
        content: dict[str, Any] = {
            "text": value,
            "align": "justify",
            "font_size_pt": 11.0,
            "line_spacing": 1.3,
            "space_after_pt": 6.0,
            "keep_with_next": False,
        }
        content.update(self.s.text)
        content.update(kw)
        return TemplateBlock(block_type=BlockType.TEXT, content=content)

    def title(self, value: str, **kw: Any) -> TemplateBlock:
        return self.text(
            value,
            **{
                "align": "center",
                "bold": True,
                "font_size_pt": 12.0,
                "space_before_pt": 4.0,
                "space_after_pt": 12.0,
                "keep_with_next": True,
                **self.s.title,
                **kw,
            },
        )

    def subtitle(self, value: str, **kw: Any) -> TemplateBlock:
        return self.text(
            value,
            **{
                "align": "center",
                "bold": True,
                "keep_with_next": True,
                "space_before_pt": 6.0,
                **kw,
            },
        )

    def section(self, value: str, **kw: Any) -> TemplateBlock:
        return self.text(
            value,
            **{
                "numbering": "item",
                "level": 1,
                "bold": True,
                "align": "left",
                "space_before_pt": 10.0,
                "keep_with_next": True,
                **self.s.section,
                **kw,
            },
        )

    def item(self, value: str, level: int = 2, **kw: Any) -> TemplateBlock:
        style = dict(self.s.item)
        if "indent_mm" in style and level > 2:
            style["indent_mm"] = float(style["indent_mm"]) * (level - 1)
        return self.text(value, **{"numbering": "item", "level": level, **style, **kw})

    def alinea(self, value: str, **kw: Any) -> TemplateBlock:
        indent = float(self.s.item.get("indent_mm", 0.0)) + 8.0
        return self.text(
            value, **{"numbering": "alinea", "indent_mm": indent, "space_after_pt": 3.0, **kw}
        )

    def inciso(self, value: str, **kw: Any) -> TemplateBlock:
        indent = float(self.s.item.get("indent_mm", 0.0)) + 8.0
        return self.text(
            value,
            **{
                "numbering": "inciso",
                "indent_mm": indent,
                "hanging_indent_mm": 7.0,
                "space_after_pt": 3.0,
                **kw,
            },
        )

    def annex(self, value: str, **kw: Any) -> TemplateBlock:
        return self.title(value, **{"numbering": "anexo", "page_break_before": True, **kw})

    def signature(self, **kw: Any) -> TemplateBlock:
        content: dict[str, Any] = {
            "place_date": "{cidade}, {data_publicacao}.",
            "place_date_align": "right",
            "signers": [{"name": "{assinante_nome|maiusculas}", "role": "{assinante_cargo}"}],
            "columns": 1,
        }
        content.update(self.s.signature)
        content.update(kw)
        return TemplateBlock(block_type=BlockType.SIGNATURE, content=content)

    def table(self, **kw: Any) -> TemplateBlock:
        content: dict[str, Any] = {
            "table_id": TABLE_PLACEHOLDER,
            "font_size_pt": 9.0,
            "header_background": "#D9D9D9",
            "header_text_color": "#000000",
            "zebra_striping": True,
            "zebra_color": "#F2F2F2",
            "border_color": "#808080",
            "cell_padding_pt": 3.0,
            "cell_padding_v_pt": 2.0,
            "default_align": "center",
            "left_align_header_keywords": [
                "NOME",
                "CARGO",
                "ETAPA",
                "JUSTIFICATIVA",
                "ATIVIDADE",
                "DESCRIÇÃO",
                "LOCAL",
            ],
        }
        content.update(self.s.table)
        content.update(kw)
        return TemplateBlock(block_type=BlockType.TABLE, content=content)

    # Trechos padronizados -----------------------------------------------

    def preamble(self, objeto: str) -> TemplateBlock:
        return self.text(
            "A **{instituicao}**, no uso de suas atribuições legais, torna público "
            + objeto
            + ", referente ao {processo} regido pelo Edital nº {edital_numero}, de "
            "{edital_data}."
        )

    def consult(self) -> TemplateBlock:
        return self.text(
            "Os candidatos poderão consultar o resultado acessando a sua Área do Candidato, "
            "no endereço eletrônico **{site_banca}**."
        )

    def appeal(self) -> TemplateBlock:
        return self.text(
            "Fica aberto, no período de {recurso_inicio} a {recurso_fim}, o prazo para "
            "interposição de recursos, exclusivamente por meio da Área do Candidato, no "
            "endereço eletrônico **{site_banca}**."
        )


_APPEAL_VARS = (
    _var("recurso_inicio", "Início do prazo de recurso", "[dd/mm/aaaa]"),
    _var("recurso_fim", "Fim do prazo de recurso", "[dd/mm/aaaa]"),
)


@dataclass(frozen=True)
class Spec:
    """Um tipo de documento."""

    key: str
    name: str
    description: str
    build: Callable[[B], list[TemplateBlock]]
    variables: tuple[TemplateVariable, ...] = ()
    landscape: bool = False
    styles: tuple[str, ...] = ("", "IDIB_", "IDECAN_")


# ------------------------------------------------------------------ tipos


def _resultado_lista(b: B) -> list[TemplateBlock]:
    return [
        b.title("{titulo|maiusculas}"),
        b.preamble("o **{titulo}**"),
        b.table(),
        b.appeal(),
        b.signature(),
    ]


def _resultado_area(b: B) -> list[TemplateBlock]:
    return [
        b.title("{titulo|maiusculas}", font_size_pt=14.0),
        b.preamble("o **{titulo}**"),
        b.consult(),
        b.appeal(),
        b.signature(),
    ]


def _edital(b: B) -> list[TemplateBlock]:
    return [
        b.title("EDITAL Nº {edital_numero}, DE {edital_data|maiusculas}"),
        b.text(
            "A **{instituicao}**, no uso de suas atribuições legais, torna pública a "
            "realização de {processo} para provimento de cargos do seu quadro de pessoal, "
            "mediante as condições estabelecidas neste Edital."
        ),
        b.section("DAS DISPOSIÇÕES PRELIMINARES"),
        b.item(
            "O {processo} será regido por este Edital e executado pelo **{banca_nome}**.",
            anchor="regencia",
        ),
        b.item("A seleção compreenderá as etapas descritas no item {ref:provas} deste Edital."),
        b.item(
            "Toda menção a horário neste Edital terá como referência o horário oficial de "
            "Brasília/DF."
        ),
        b.section("DOS CARGOS E DAS VAGAS"),
        b.item("Os cargos, as vagas, os requisitos e a remuneração constam do Anexo {ref:vagas}."),
        b.section("DOS REQUISITOS PARA A INVESTIDURA"),
        b.item("São requisitos para a investidura no cargo:"),
        b.alinea("ser aprovado no {processo};"),
        b.alinea("ter nacionalidade brasileira ou portuguesa, nos termos da lei;"),
        b.alinea("estar em dia com as obrigações eleitorais e militares;"),
        b.alinea("possuir a escolaridade exigida para o cargo na data da posse."),
        b.section("DAS INSCRIÇÕES"),
        b.item(
            "As inscrições serão realizadas exclusivamente pela internet, no endereço "
            "eletrônico **{site_banca}**, no período previsto no Anexo {ref:cronograma}."
        ),
        b.item("O valor da taxa de inscrição será de [valor] para todos os cargos."),
        b.section("DA RESERVA DE VAGAS"),
        b.item(
            "Serão reservadas vagas às pessoas com deficiência e às pessoas negras, nos "
            "termos da legislação vigente."
        ),
        b.section("DAS PROVAS", anchor="provas"),
        b.item("[Descreva as provas, os conteúdos, a pontuação e os critérios de aprovação.]"),
        b.section("DOS RECURSOS"),
        b.item(
            "Caberá recurso contra o gabarito preliminar e os resultados preliminares, no "
            "prazo previsto no Anexo {ref:cronograma}."
        ),
        b.section("DAS DISPOSIÇÕES FINAIS"),
        b.item("Os casos omissos serão resolvidos pela Comissão do {processo}."),
        b.item("Este Edital entra em vigor na data de sua publicação."),
        b.signature(),
        b.annex("QUADRO DE CARGOS E VAGAS", anchor="vagas"),
        b.text("[Insira aqui a tabela de cargos e vagas — use “Tabela digitada”.]"),
        b.annex("CRONOGRAMA PREVISTO", anchor="cronograma"),
        b.text("[Insira aqui o cronograma — use “Tabela digitada”.]"),
    ]


def _retificacao(b: B) -> list[TemplateBlock]:
    return [
        b.title("RETIFICAÇÃO Nº {retificacao_numero}, DE {data_publicacao|maiusculas}"),
        b.text(
            "A **{instituicao}**, no uso de suas atribuições legais, torna pública a "
            "**RETIFICAÇÃO Nº {retificacao_numero}** ao Edital nº {edital_numero}, de "
            "{edital_data}, que rege o {processo}, conforme a seguir."
        ),
        b.section("No subitem [número], **onde se lê:**", bold=False),
        b.text("“[texto original]”", indent_mm=10.0, italic=True),
        b.text("**Leia-se:**", indent_mm=0.0),
        b.text("“[texto corrigido]”", indent_mm=10.0, italic=True),
        b.section(
            "Ratificam-se integralmente os demais itens, subitens e anexos do Edital nº "
            "{edital_numero}, não expressamente alterados por meio desta Retificação."
        ),
        b.section("Esta Retificação vigorará a partir da data de sua publicação."),
        b.signature(),
    ]


def _retificacao_cronograma(b: B) -> list[TemplateBlock]:
    return [
        b.title("RETIFICAÇÃO Nº {retificacao_numero}, DE {data_publicacao|maiusculas}"),
        b.text(
            "A **{instituicao}**, no uso de suas atribuições legais, torna pública a "
            "**RETIFICAÇÃO Nº {retificacao_numero}** ao Edital nº {edital_numero}, de "
            "{edital_data}, que rege o {processo}, conforme a seguir."
        ),
        b.section(
            "Fica retificado o Anexo {anexo_cronograma} do Edital nº {edital_numero}, que "
            "trata do cronograma de execução, o qual passa a vigorar com a redação a "
            "seguir:",
            bold=False,
        ),
        b.subtitle("ANEXO {anexo_cronograma}"),
        b.subtitle("CRONOGRAMA PREVISTO DE EXECUÇÃO*"),
        b.table(
            caption="( * ) As datas e os períodos deste cronograma são previstos e "
            "poderão ser alterados mediante publicação de retificação."
        ),
        b.section(
            "Ratificam-se integralmente os demais itens, subitens e anexos do Edital, não "
            "expressamente alterados por meio desta Retificação."
        ),
        b.section("Esta Retificação vigorará a partir da data de sua publicação."),
        b.signature(),
    ]


def _comunicado(b: B) -> list[TemplateBlock]:
    return [
        b.title("{tipo_ato|maiusculas}"),
        b.preamble("o seguinte comunicado"),
        b.text("[Escreva aqui o comunicado.]"),
        b.signature(),
    ]


def _convocacao(b: B) -> list[TemplateBlock]:
    return [
        b.title("EDITAL DE CONVOCAÇÃO PARA {etapa|maiusculas}"),
        b.preamble("o **EDITAL DE CONVOCAÇÃO PARA {etapa|maiusculas}**"),
        b.section("DA CONVOCAÇÃO"),
        b.item(
            "Ficam convocados para {etapa} os candidatos relacionados no Anexo Único deste Edital."
        ),
        b.item("A etapa será realizada em {data_etapa}, às {horario}, no seguinte local: {local}."),
        b.item(
            "O candidato deverá comparecer com antecedência mínima de 30 (trinta) minutos, "
            "portando:"
        ),
        b.alinea("documento oficial de identidade original com foto;"),
        b.alinea("[outros documentos exigidos]."),
        b.section("DAS DISPOSIÇÕES FINAIS"),
        b.item("O não comparecimento implicará a eliminação do candidato do {processo}."),
        b.signature(),
        b.annex("RELAÇÃO DOS CANDIDATOS CONVOCADOS"),
        b.table(),
    ]


def _local_prova(b: B) -> list[TemplateBlock]:
    return [
        b.title("EDITAL DE CONVOCAÇÃO PARA A {prova|maiusculas}"),
        b.preamble("o **EDITAL DE CONVOCAÇÃO PARA A {prova|maiusculas}**"),
        b.section("DA DATA, DO HORÁRIO E DO LOCAL"),
        b.item(
            "A {prova} será aplicada em {data_etapa}, com abertura dos portões às "
            "{horario_abertura} e fechamento às {horario} (horário oficial de Brasília/DF)."
        ),
        b.item(
            "O local de prova de cada candidato estará disponível na Área do Candidato, no "
            "endereço eletrônico **{site_banca}**, a partir de {data_consulta}."
        ),
        b.section("DAS ORIENTAÇÕES"),
        b.item("O candidato deverá comparecer ao local de prova portando:"),
        b.alinea("documento oficial de identidade original com foto;"),
        b.alinea("caneta esferográfica de tinta preta, fabricada em material transparente."),
        b.item("Não será permitida a entrada de candidatos após o fechamento dos portões."),
        b.item(
            "Durante a prova, não será permitido o uso de aparelhos eletrônicos, relógios, "
            "bonés ou similares, sob pena de eliminação."
        ),
        b.signature(),
    ]


def _heteroidentificacao(b: B) -> list[TemplateBlock]:
    return [
        b.title("EDITAL DE CONVOCAÇÃO PARA O PROCEDIMENTO DE HETEROIDENTIFICAÇÃO"),
        b.preamble("o **EDITAL DE CONVOCAÇÃO PARA O PROCEDIMENTO DE HETEROIDENTIFICAÇÃO**"),
        b.section("DA CONVOCAÇÃO"),
        b.item(
            "O procedimento de heteroidentificação será constituído pelas seguintes "
            "etapas obrigatórias:"
        ),
        b.inciso(
            "envio, pela Área do Candidato, do formulário de autodeclaração e de "
            "fotografia com documento de identidade; e"
        ),
        b.inciso("validação fenotípica da autodeclaração pela comissão de heteroidentificação."),
        b.item(
            "Ficam convocados os candidatos inscritos para as vagas reservadas às pessoas "
            "negras relacionados no Anexo Único deste Edital."
        ),
        b.item("O procedimento será realizado em {data_etapa}, {local}."),
        b.section("DAS DISPOSIÇÕES FINAIS"),
        b.item(
            "O candidato que não comparecer ou cuja autodeclaração não for confirmada "
            "concorrerá apenas às vagas de ampla concorrência, se tiver nota para tanto."
        ),
        b.signature(),
        b.annex("CANDIDATOS CONVOCADOS"),
        b.table(),
    ]


def _pericia_pcd(b: B) -> list[TemplateBlock]:
    return [
        b.title("EDITAL DE CONVOCAÇÃO PARA A AVALIAÇÃO BIOPSICOSSOCIAL"),
        b.preamble(
            "o **EDITAL DE CONVOCAÇÃO PARA A AVALIAÇÃO BIOPSICOSSOCIAL** dos candidatos "
            "inscritos para as vagas reservadas às pessoas com deficiência"
        ),
        b.section("DA CONVOCAÇÃO"),
        b.item(
            "A avaliação será realizada em {data_etapa}, às {horario}, no seguinte local: {local}."
        ),
        b.item("O candidato deverá apresentar:"),
        b.alinea("documento oficial de identidade original com foto;"),
        b.alinea(
            "laudo médico original ou cópia autenticada, emitido nos últimos 12 (doze) "
            "meses, com a CID e a descrição da deficiência;"
        ),
        b.alinea("exames complementares que comprovem a deficiência, se houver."),
        b.item(
            "O candidato não considerado pessoa com deficiência continuará concorrendo às "
            "vagas de ampla concorrência."
        ),
        b.signature(),
        b.annex("CANDIDATOS CONVOCADOS"),
        b.table(),
    ]


def _titulos(b: B) -> list[TemplateBlock]:
    return [
        b.title("EDITAL DE CONVOCAÇÃO PARA A PROVA DE TÍTULOS"),
        b.preamble("o **EDITAL DE CONVOCAÇÃO PARA A PROVA DE TÍTULOS**"),
        b.section("DO ENVIO DOS TÍTULOS"),
        b.item(
            "Os candidatos relacionados no Anexo Único deverão enviar os documentos "
            "comprobatórios no período de {data_etapa}, exclusivamente pela Área do "
            "Candidato, no endereço eletrônico **{site_banca}**."
        ),
        b.item(
            "Serão aceitos somente arquivos em formato PDF, legíveis, com tamanho máximo de "
            "[tamanho] por arquivo."
        ),
        b.item(
            "Os títulos serão avaliados conforme os critérios e as pontuações previstos no "
            "Edital de abertura."
        ),
        b.signature(),
        b.annex("CANDIDATOS CONVOCADOS"),
        b.table(),
    ]


def _taf(b: B) -> list[TemplateBlock]:
    return [
        b.title("EDITAL DE CONVOCAÇÃO PARA O TESTE DE APTIDÃO FÍSICA"),
        b.preamble("o **EDITAL DE CONVOCAÇÃO PARA O TESTE DE APTIDÃO FÍSICA**"),
        b.section("DA CONVOCAÇÃO"),
        b.item(
            "O teste será realizado em {data_etapa}, no seguinte local: {local}, conforme "
            "horário individual informado no Anexo Único."
        ),
        b.item(
            "O candidato deverá apresentar-se com trajes apropriados para a prática de "
            "atividade física, portando:"
        ),
        b.alinea("documento oficial de identidade original com foto;"),
        b.alinea(
            "atestado médico emitido há, no máximo, 30 (trinta) dias, que o declare apto "
            "a realizar o teste."
        ),
        b.item(
            "Não haverá segunda chamada nem repetição de testes, salvo previsão no Edital "
            "de abertura."
        ),
        b.signature(),
        b.annex("CANDIDATOS CONVOCADOS"),
        b.table(),
    ]


def _cumprimento(b: B) -> list[TemplateBlock]:
    return [
        b.title("EDITAL DE CUMPRIMENTO DE DECISÃO JUDICIAL Nº {numero_ato}"),
        b.text(
            "A **{instituicao}**, no uso de suas atribuições legais, **em cumprimento à decisão "
            "judicial** proferida nos autos do processo nº {processo_judicial}, torna pública "
            "{providencia} do(a) candidato(a) {candidato}, inscrição nº {inscricao}, no "
            "{processo} regido pelo Edital nº {edital_numero}, de {edital_data}."
        ),
        b.text(
            "O cumprimento da decisão judicial não implica reconhecimento de direito, ficando "
            "a situação do(a) candidato(a) condicionada ao resultado final da ação."
        ),
        b.signature(),
    ]


def _homologacao(b: B) -> list[TemplateBlock]:
    return [
        b.title("EDITAL DE HOMOLOGAÇÃO DO RESULTADO FINAL"),
        b.text(
            "A **{instituicao}**, no uso de suas atribuições legais, **HOMOLOGA** o resultado "
            "final do {processo} regido pelo Edital nº {edital_numero}, de {edital_data}, "
            "conforme relação a seguir, em ordem de classificação."
        ),
        b.table(),
        b.signature(),
    ]


def _recursos(b: B) -> list[TemplateBlock]:
    return [
        b.title("RESPOSTA AOS RECURSOS – {objeto_recurso|maiusculas}"),
        b.preamble("o resultado da análise dos recursos interpostos contra o {objeto_recurso}"),
        b.table(
            emphasis_values=["DEFERIDO", "Deferido"],
            left_align_header_keywords=["JUSTIFICATIVA", "FUNDAMENTA", "NOME"],
        ),
        b.text("Não caberá novo recurso contra esta decisão.", space_before_pt=8.0),
        b.signature(),
    ]


def _gabarito(b: B) -> list[TemplateBlock]:
    return [
        b.title("GABARITO {tipo_gabarito|maiusculas} – {cargo|maiusculas}"),
        b.preamble("o **GABARITO {tipo_gabarito|maiusculas}** da prova objetiva"),
        b.table(font_size_pt=10.0),
        b.signature(),
    ]


def _inscricoes(b: B) -> list[TemplateBlock]:
    return [
        b.title("{titulo|maiusculas}"),
        b.preamble("o **{titulo}**"),
        b.table(emphasis_values=["DEFERIDO", "DEFERIDA", "Deferido", "Deferida"]),
        b.appeal(),
        b.signature(),
    ]


def _cronograma(b: B) -> list[TemplateBlock]:
    return [
        b.title("CRONOGRAMA PREVISTO"),
        b.table(),
        b.text(
            "As datas são prováveis e podem ser alteradas mediante publicação de retificação.",
            font_size_pt=9.0,
            italic=True,
            space_before_pt=6.0,
        ),
    ]


def _vagas(b: B) -> list[TemplateBlock]:
    return [
        b.title("QUADRO DE CARGOS E VAGAS"),
        b.table(caption="AC – ampla concorrência; PcD – pessoas com deficiência."),
    ]


def _ata(b: B) -> list[TemplateBlock]:
    return [
        b.title("ATA DA {reuniao|maiusculas}"),
        b.text(
            "Aos {data_reuniao}, às {horario}, em {local}, reuniram-se [participantes] para "
            "[finalidade]. [Relate o que foi tratado e decidido.]",
            first_line_indent_mm=12.5,
        ),
        b.text(
            "Nada mais havendo a tratar, foi lavrada a presente ata, que, lida e aprovada, "
            "vai assinada pelos presentes.",
            first_line_indent_mm=12.5,
        ),
        b.signature(
            place_date="",
            columns=2,
            show_line=True,
            signers=[
                {"name": "{assinante_nome|maiusculas}", "role": "{assinante_cargo}"},
                {"name": "[NOME]", "role": "[Cargo]"},
            ],
        ),
    ]


def _portaria(b: B) -> list[TemplateBlock]:
    return [
        b.title("PORTARIA Nº {numero_ato}, DE {data_publicacao|maiusculas}", underline=False),
        b.text("{ementa}", indent_mm=75.0, space_after_pt=12.0),
        b.text(
            "O(A) **{autoridade|maiusculas}**, no uso das atribuições que lhe confere "
            "[fundamento legal], e",
            first_line_indent_mm=12.5,
        ),
        b.text("**CONSIDERANDO** [motivo];", first_line_indent_mm=12.5),
        b.text("**RESOLVE:**", first_line_indent_mm=12.5),
        b.text("**Art. 1º** [Disposição.]", first_line_indent_mm=12.5),
        b.text(
            "**Art. 2º** Esta Portaria entra em vigor na data de sua publicação.",
            first_line_indent_mm=12.5,
        ),
        b.signature(place_date=""),
    ]


def _prorrogacao(b: B) -> list[TemplateBlock]:
    return [
        b.title("PORTARIA Nº {numero_ato}, DE {data_publicacao|maiusculas}", underline=False),
        b.text(
            "O(A) **{autoridade|maiusculas}**, no uso de suas atribuições legais, e",
            first_line_indent_mm=12.5,
        ),
        b.text(
            "**CONSIDERANDO** o prazo de validade do {processo} regido pelo Edital nº "
            "{edital_numero}, de {edital_data}, contado da homologação do resultado final;",
            first_line_indent_mm=12.5,
        ),
        b.text("**RESOLVE:**", first_line_indent_mm=12.5),
        b.text(
            "**Art. 1º** Prorrogar a validade do {processo} regido pelo Edital nº "
            "{edital_numero} por mais {prazo_prorrogacao}, contados do término do prazo "
            "original.",
            first_line_indent_mm=12.5,
        ),
        b.text(
            "**Art. 2º** Esta Portaria entra em vigor na data de sua publicação.",
            first_line_indent_mm=12.5,
        ),
        b.signature(place_date="{cidade}, {data_publicacao}."),
    ]


def _oficio(b: B) -> list[TemplateBlock]:
    return [
        b.text("Ofício nº {numero_ato}", align="left", bold=True, keep_with_next=True),
        b.text("{cidade}, {data_publicacao}.", align="right", space_after_pt=14.0),
        b.text("{destinatario}", align="left", space_after_pt=12.0),
        b.text("**Assunto:** {assunto}", align="left", space_after_pt=12.0),
        b.text("{vocativo},", align="left"),
        b.text("[Escreva aqui o texto do ofício.]", first_line_indent_mm=12.5),
        b.text("Atenciosamente,", first_line_indent_mm=12.5, space_before_pt=6.0),
        b.signature(place_date=""),
    ]


def _nomeacao(b: B) -> list[TemplateBlock]:
    return [
        b.title("EDITAL DE CONVOCAÇÃO PARA POSSE Nº {numero_ato}"),
        b.text(
            "A **{instituicao}**, no uso de suas atribuições legais, **CONVOCA** os candidatos "
            "aprovados no {processo} regido pelo Edital nº {edital_numero}, de {edital_data}, "
            "relacionados a seguir, para apresentação dos documentos necessários à posse."
        ),
        b.section("DA APRESENTAÇÃO"),
        b.item(
            "Os candidatos deverão comparecer em {local}, no período de {data_etapa}, "
            "das {horario}, munidos dos documentos relacionados no Edital de abertura."
        ),
        b.item("O não comparecimento no prazo implicará a perda do direito à posse."),
        b.table(),
        b.signature(),
    ]


def _livre(b: B) -> list[TemplateBlock]:
    return [b.title("{titulo|maiusculas}"), b.text("[Escreva aqui o texto.]"), b.signature()]


_DATA = _var("data_etapa", "Data / período", "20 de janeiro de 2026")
_HORA = _var("horario", "Horário", "9h")
_LOCAL = _var("local", "Local", "[endereço completo]")
_NUM = _var("numero_ato", "Número deste ato", "02/2026")

_SPECS: tuple[Spec, ...] = (
    Spec(
        "RESULTADO_LISTA_V1",
        "Resultado (com lista)",
        "Resultado preliminar ou definitivo com a relação dos candidatos e o prazo de recurso.",
        _resultado_lista,
        (_var("titulo", "Título", "Resultado preliminar da prova objetiva"), *_APPEAL_VARS),
    ),
    Spec(
        "RESULTADO_AREA_CANDIDATO_V1",
        "Resultado (consulta na Área do Candidato)",
        "Resultado sem lista: informa a consulta individual e o prazo de recurso.",
        _resultado_area,
        (_var("titulo", "Título", "Resultado preliminar da prova de títulos"), *_APPEAL_VARS),
    ),
    Spec(
        "EDITAL_ABERTURA_V1",
        "Edital de abertura",
        "Edital completo com itens numerados, alíneas, referências entre itens e anexos.",
        _edital,
    ),
    Spec(
        "EDITAL_RETIFICACAO_V1",
        "Retificação de edital",
        "Retificação no formato “onde se lê / leia-se”.",
        _retificacao,
        (_var("retificacao_numero", "Número da retificação", "01"),),
    ),
    Spec(
        "RETIFICACAO_CRONOGRAMA_V1",
        "Retificação do cronograma",
        "Retificação que republica o anexo do cronograma (tabela).",
        _retificacao_cronograma,
        (
            _var("retificacao_numero", "Número da retificação", "01"),
            _var("anexo_cronograma", "Número do anexo do cronograma", "III"),
        ),
    ),
    Spec(
        "COMUNICADO_V1",
        "Comunicado / aviso",
        "Comunicado, aviso ou nota oficial.",
        _comunicado,
        (_var("tipo_ato", "Tipo (comunicado, aviso, nota…)", "Comunicado oficial"),),
    ),
    Spec(
        "CONVOCACAO_V1",
        "Convocação para etapa",
        "Convocação para qualquer etapa (exame de saúde, investigação social, entrega de "
        "documentos…), com orientações e a lista de convocados.",
        _convocacao,
        (_var("etapa", "Etapa", "a entrega de documentos"), _DATA, _HORA, _LOCAL),
    ),
    Spec(
        "LOCAL_PROVA_V1",
        "Convocação para a prova (local e horário)",
        "Data, horários, consulta do local na Área do Candidato e orientações.",
        _local_prova,
        (
            _var("prova", "Prova", "prova objetiva"),
            _DATA,
            _var("horario_abertura", "Abertura dos portões", "7h30"),
            _var("horario", "Fechamento dos portões", "8h"),
            _var("data_consulta", "Consulta do local a partir de", "15 de janeiro de 2026"),
        ),
    ),
    Spec(
        "HETEROIDENTIFICACAO_V1",
        "Convocação para heteroidentificação",
        "Procedimento de heteroidentificação, com incisos e a lista de convocados.",
        _heteroidentificacao,
        (_DATA, _var("local", "Local / forma", "de forma telepresencial")),
    ),
    Spec(
        "PERICIA_PCD_V1",
        "Convocação para avaliação biopsicossocial (PcD)",
        "Avaliação das pessoas com deficiência, com documentos exigidos e convocados.",
        _pericia_pcd,
        (_DATA, _HORA, _LOCAL),
    ),
    Spec(
        "TITULOS_V1",
        "Convocação para a prova de títulos",
        "Envio dos títulos pela Área do Candidato, com a lista de convocados.",
        _titulos,
        (_var("data_etapa", "Período de envio", "10 a 12 de janeiro de 2026"),),
    ),
    Spec(
        "TAF_V1",
        "Convocação para o teste de aptidão física",
        "TAF com trajes, atestado médico e horários individuais.",
        _taf,
        (_DATA, _LOCAL),
    ),
    Spec(
        "CUMPRIMENTO_JUDICIAL_V1",
        "Cumprimento de decisão judicial",
        "Edital de cumprimento de decisão judicial (reintegração, inclusão, nova nota…).",
        _cumprimento,
        (
            _NUM,
            _var("processo_judicial", "Processo judicial nº", "[número]"),
            _var("providencia", "Providência", "a reintegração"),
            _var("candidato", "Candidato(a)", "[NOME]"),
            _var("inscricao", "Inscrição nº", "[número]"),
        ),
    ),
    Spec(
        "HOMOLOGACAO_V1",
        "Homologação do resultado final",
        "Ato de homologação com a relação dos aprovados.",
        _homologacao,
    ),
    Spec(
        "RESPOSTA_RECURSOS_V1",
        "Resposta aos recursos",
        "Decisão dos recursos (deferido/indeferido) com justificativa.",
        _recursos,
        (_var("objeto_recurso", "Objeto dos recursos", "gabarito preliminar da prova objetiva"),),
    ),
    Spec(
        "GABARITO_V1",
        "Gabarito",
        "Gabarito preliminar ou definitivo.",
        _gabarito,
        (
            _var("tipo_gabarito", "Tipo de gabarito", "preliminar"),
            _var("cargo", "Cargo", "Todos os cargos"),
        ),
    ),
    Spec(
        "INSCRICOES_V1",
        "Inscrições / isenções (deferidas e indeferidas)",
        "Resultado dos pedidos de inscrição, isenção, atendimento especial ou cotas.",
        _inscricoes,
        (_var("titulo", "Título", "Resultado preliminar dos pedidos de isenção"), *_APPEAL_VARS),
    ),
    Spec("CRONOGRAMA_V1", "Cronograma", "Cronograma de etapas e datas.", _cronograma),
    Spec(
        "QUADRO_VAGAS_V1",
        "Quadro de cargos e vagas",
        "Cargos, vagas, requisitos e remuneração (paisagem).",
        _vagas,
        landscape=True,
    ),
    Spec(
        "CONVOCACAO_POSSE_V1",
        "Convocação para posse",
        "Convocação dos aprovados para entrega de documentos e posse.",
        _nomeacao,
        (
            _NUM,
            _var("data_etapa", "Período", "20 a 24 de janeiro de 2026"),
            _var("horario", "Horário de atendimento", "8h às 12h"),
            _LOCAL,
        ),
    ),
    Spec(
        "ATA_V1",
        "Ata",
        "Ata de reunião, sessão pública ou sorteio.",
        _ata,
        (
            _var("reuniao", "Reunião", "Sessão pública"),
            _var(
                "data_reuniao",
                "Data por extenso",
                "dez dias do mês de janeiro de dois mil e vinte e seis",
            ),
            _HORA,
            _LOCAL,
        ),
    ),
    Spec(
        "PORTARIA_V1",
        "Portaria",
        "Portaria com ementa, considerandos e artigos.",
        _portaria,
        (
            _var("numero_ato", "Número da portaria", "01/2026"),
            _var(
                "ementa",
                "Ementa",
                "Designa a Comissão do Concurso Público e dá outras providências.",
            ),
            _var("autoridade", "Autoridade", "Prefeito Municipal"),
        ),
    ),
    Spec(
        "PRORROGACAO_VALIDADE_V1",
        "Prorrogação da validade",
        "Portaria de prorrogação do prazo de validade do certame.",
        _prorrogacao,
        (
            _var("numero_ato", "Número da portaria", "01/2026"),
            _var("autoridade", "Autoridade", "Prefeito Municipal"),
            _var("prazo_prorrogacao", "Prorrogação", "2 (dois) anos"),
        ),
    ),
    Spec(
        "OFICIO_V1",
        "Ofício",
        "Ofício com número, local e data, destinatário e assunto.",
        _oficio,
        (
            _var("numero_ato", "Número do ofício", "01/2026"),
            _var(
                "destinatario",
                "Destinatário",
                "A Sua Senhoria o(a) Senhor(a)\n[Nome]\n[Cargo]",
                multiline=True,
            ),
            _var("assunto", "Assunto", "[assunto]"),
            _var("vocativo", "Vocativo", "Senhor(a)"),
        ),
    ),
    Spec(
        "DOCUMENTO_LIVRE_V1",
        "Documento livre",
        "Cabeçalho, rodapé e assinatura com o corpo livre (declaração, parecer, nota…).",
        _livre,
        (_var("titulo", "Título", "Título do documento"),),
    ),
)


def build_template(spec: Spec, style: HouseStyle) -> DocumentTemplateDTO:
    page = style.page
    if spec.landscape:
        page = page.model_copy(update={"orientation": PageOrientation.LANDSCAPE})
    names = {"": "", "IDIB_": "IDIB · ", "IDECAN_": "IDECAN · "}
    blocks = [
        TemplateBlock(block_type=BlockType.HEADER, content=dict(style.header)),
        *spec.build(B(style)),
        TemplateBlock(block_type=BlockType.FOOTER, content=dict(style.footer)),
    ]
    return DocumentTemplateDTO(
        template_id=f"{style.prefix}{spec.key}",
        version=1,
        name=f"{names.get(style.prefix, '')}{spec.name}",
        description=spec.description,
        institution=style.label,
        page_config=page,
        variables=common_variables(*style.variables, *spec.variables),
        blocks=blocks,
        logo_slots=dict(style.logo_slots),
        is_builtin=True,
    )


# O modelo genérico de resultado com brasão (nome mantido por compatibilidade).
_RESULTADO_BRASAO = Spec(
    "RESULTADO_BRASAO_CENTRO_V1",
    "Resultado — cabeçalho com brasão centralizado",
    "Resultado (preliminar ou final) com brasão no topo e o nome do órgão centralizado "
    "abaixo, texto de abertura, tabela e assinatura.",
    lambda b: [
        b.title("{titulo|maiusculas}"),
        b.preamble("o **{titulo}**"),
        b.table(),
        b.signature(),
    ],
    (_var("titulo", "Título", "Resultado preliminar da prova objetiva"),),
)

LIBRARY_TEMPLATES: tuple[DocumentTemplateDTO, ...] = (
    build_template(_RESULTADO_BRASAO, GENERIC_STYLE),
    *(
        build_template(spec, style)
        for style in STYLES
        for spec in _SPECS
        if style.prefix in spec.styles
    ),
)

__all__ = [
    "GENERIC_STYLE",
    "IDECAN_STYLE",
    "IDIB_STYLE",
    "LIBRARY_TEMPLATES",
    "STYLES",
    "HouseStyle",
    "build_template",
    "common_variables",
]
