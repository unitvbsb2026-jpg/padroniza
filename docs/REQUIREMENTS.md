# Requisitos do Sistema — PADRONIZA

## 1. Requisitos Funcionais (RF)

| ID | Módulo | Descrição | Prioridade |
|---|---|---|---|
| RF-01 | Projetos | Criar, editar, duplicar, arquivar, reabrir, excluir (com confirmação e sem apagar originais compartilhados), backup e restauração de projetos. | Alta |
| RF-02 | Dashboard | Exibir totais, projetos recentes, documentos gerados, importações, modelos, atividades, exportações recentes, indicadores de integridade e ações rápidas com busca. | Média |
| RF-03 | Importação | Assistente de importação em 10 etapas para XLSX, XLS, CSV, TSV, ODS, DOCX, DOC, ODT, RTF, PDF digital, PDF escaneado (OCR), TXT, JSON, XML, HTML e imagens (PNG/JPG/JPEG/TIFF). | Alta |
| RF-04 | Importação CSV | Detectar e permitir escolher separador, codificação (UTF-8, UTF-8-BOM, Windows-1252, Latin-1 etc.), delimitador de texto, cabeçalho, decimal e quebra de linha. | Alta |
| RF-05 | Importação PDF/OCR | Extração tabular nativa para PDF digital; OCR local (Tesseract + OpenCV) opcional para escaneados, com seleção de páginas/áreas, indicador de confiança e revisão manual obrigatória. | Alta |
| RF-06 | Grade de Dados | Visualização paginada/sob demanda, cabeçalho congelado, zoom, busca, filtros de visualização, ordenação autorizada, destaque de vazios e duplicidades (sem remover), distinção entre dado original e editado. | Alta |
| RF-07 | Edição Autorizada | Qualquer alteração de conteúdo deve ser explícita, autorizada e registrada em trilha de auditoria (`AuditEvents`), preservando o valor original intacto. | Alta |
| RF-08 | Editor de Tabela | Configuração visual de aparência geral, colunas (largura fixa/auto/individual, alinhamento, quebra, visibilidade, margens internas, bordas), cabeçalho repetido, linhas alternadas e estilos de célula sem alterar dados. | Alta |
| RF-09 | Editor de Cabeçalho | Logotipos (esq./centro/dir.), órgão, banca, tipo de concurso, edital, data, título, subtítulo, introdução, linhas e elementos gráficos; salvar cabeçalhos reutilizáveis. | Alta |
| RF-10 | Editor de Rodapé | Site, e-mail, telefone, texto institucional, legendas, observações, numeração, linhas divisórias e variáveis dinâmicas (`{pagina_atual}`, `{total_paginas}`, `{nome_projeto}`, `{instituicao}`, `{edital}`). | Alta |
| RF-11 | Editor de Documentos | Composição modular de blocos (cabeçalho, títulos, textos, anexos, múltiplas tabelas, legendas, observações, rodapé), reordenação visual, espaçamento e duplicação de blocos. | Alta |
| RF-12 | Motor de Paginação | Suporte a A4 retrato/paisagem, Carta, Ofício e personalizado; margens; repetição de cabeçalho/rodapé/cabeçalho de tabela; numeração e total de páginas; quebras manuais/automáticas; prevenção de linhas cortadas e títulos/legendas órfãos; avisos claros em vez de redução silenciosa de fonte. | Alta |
| RF-13 | Pré-visualização | Miniaturas, navegação, zoom, ajustar à página/largura, exibição de margens e quebras, usando o mesmo motor de renderização do PDF exportado. | Alta |
| RF-14 | Modelos | Biblioteca versionada (institucionais, cabeçalho, rodapé, tabela, completos, relatórios) com CRUD, importação/exportação e padrão. Primeiro modelo: `CRUZETA_IDIB_RESULTADOS_V1` (agnóstico ao número/nome de colunas). | Alta |
| RF-15 | Exportação | Exportação individual e em lote para PDF, DOCX e XLSX, com nomeação personalizada, diretório de destino, histórico, proteção contra sobrescrita e relatório de limitações por formato. | Alta |
| RF-16 | Auditoria | Comparação origem × trabalho × arquivo efetivamente exportado; relatório com hash, contagens, divergências e status (`Aprovado`, `Aprovado com ressalvas`, `Reprovado`). Divergências críticas bloqueiam aprovação. | Alta |
| RF-17 | Configurações | Tema claro/escuro, idioma, diretórios padrão, preferências de importação/exportação/visualização, backup, logs e versão. | Média |

## 2. Requisitos Não Funcionais (RNF)

| ID | Categoria | Requisito |
|---|---|---|
| RNF-01 | Integridade | Zero perda ou modificação silenciosa de dados entre importação, persistência, renderização e exportação. |
| RNF-02 | Offline | Operação 100% local sem dependência de internet ou APIs externas. |
| RNF-03 | Desempenho | Suporte a dezenas de milhares de registros (arquitetura preparada para centenas de milhares) via processamento em lotes, workers em segundo plano, cancelamento seguro e paginação virtual na UI. |
| RNF-04 | Segurança | Validação de caminhos (path traversal), detecção de formato por magic bytes (não apenas extensão), bloqueio de macros e código embutido, proteção contra sobrescrita, tratamento seguro de exceções e XML (`defusedxml`). |
| RNF-05 | Arquitetura | Núcleo desacoplado de PySide6, contratos Pydantic claros e camada de serviços pronta para futura exposição via FastAPI. |
| RNF-06 | Qualidade | Cobertura automatizada com Pytest (unitário, integração, regressão, aceitação), lint/formatação com Ruff e checagem de tipos com mypy. |
| RNF-07 | Empacotamento | Compatível com PyInstaller para distribuição desktop Windows. |
