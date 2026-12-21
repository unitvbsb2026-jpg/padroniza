# Changelog

Todas as mudanças relevantes do PADRONIZA serão registradas neste arquivo.
Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e versionamento semântico.

## [0.10.1] — 2026-12-20 — Ícone próprio

### Adicionado
- **Ícone do PADRONIZA** (documento com cabeçalho, texto e tabela e um selo verde de conferência, sobre fundo azul-marinho), desenhado em vetor e gerado em 10 tamanhos (16 a 256 px) por `scripts/make_icon.py`.
- O ícone aparece no executável, no instalador, nos atalhos da área de trabalho e do menu Iniciar, na janela e na barra de tarefas. O identificador de aplicativo do Windows faz a barra de tarefas mostrar o PADRONIZA e não o Python.
- Informações de versão do executável ("PADRONIZA — Padronização Documental"), visíveis nas propriedades do arquivo e no Gerenciador de Tarefas.

## [0.10.0] — 2026-12-20 — Modelos prontos IDIB e IDECAN

### Adicionado
- **Padrões IDIB e IDECAN**, levantados a partir das publicações recentes das duas bancas: A4, margens de 20 mm, Calibri 11, cabeçalho com o logotipo do órgão à esquerda e o da banca à direita, texto central em negrito 8 pt e linha colorida (dourada no IDIB, azul no IDECAN), título sublinhado, itens "1.1." com recuo pendurado e rodapé com o nome da banca e "Página X de Y".
- **76 modelos prontos**: 25 tipos de documento em três padrões (genérico com brasão centralizado, IDIB e IDECAN). Tipos novos: resultado com lista, resultado com consulta na Área do Candidato, inscrições/isenções, convocação para a prova (local e horário), heteroidentificação, avaliação biopsicossocial (PcD), prova de títulos, TAF, retificação do cronograma, cumprimento de decisão judicial, prorrogação da validade e convocação para posse.
- **Perfis prontos** "IDIB — padrão das publicações" e "IDECAN — padrão das publicações". Só faltam os logotipos; ao editar um perfil pronto, o programa salva uma cópia sua.
- **Criar perfil e extrair logotipos de um PDF já publicado**: o programa lê os logotipos, as linhas do cabeçalho (tamanho e negrito), o formato, a cor da linha divisória, o rodapé e a fonte.
- **Recuo pendurado** do número dos itens (o texto alinha depois do número) e **incisos** (I., II., III.).
- Filtro por padrão (IDIB, IDECAN, genérico, Cruzeta, meus modelos) na criação de documentos.

## [0.9.0] — 2026-12-20 — Documentos de todos os tipos

### Adicionado
- **Formatos de cabeçalho:** brasão centralizado com linhas abaixo, logotipos nas laterais, logotipo à esquerda e somente texto. Cada linha tem tamanho, negrito, itálico e cor próprios, e as linhas longas quebram sozinhas.
- **Perfis de órgão:** cabeçalho, logotipos, rodapé, fonte, cor de destaque e valores padrão (instituição, cidade, assinante…) cadastrados uma vez e aplicados a qualquer modelo. O cadastro tem pré-visualização ao vivo e pode ser montado a partir de um DOCX já publicado.
- **Biblioteca com 14 modelos novos:** resultado com brasão centralizado, edital de abertura, retificação, comunicado/aviso, convocação, homologação, resposta aos recursos, gabarito, cronograma, quadro de vagas, ata, portaria, ofício e documento livre.
- **Texto completo:** numeração automática de itens (1. / 1.1 / 1.1.1 / 1.1.1.1, em três formatos), alíneas, marcadores e anexos (ANEXO I, II…); referências cruzadas `{ref:âncora}`; itálico e sublinhado, além do negrito (botões N/I/S); recuo do bloco e da primeira linha; começo em nova página.
- **Bloco de assinaturas:** local e data e assinantes (nome, cargo, detalhe) em até 3 colunas, nunca divididos entre páginas.
- **Tabela digitada** (cronograma, vagas, gabarito, recursos…): a tabela pode ser colada do Excel/Word e segue o mesmo caminho das tabelas importadas (Camadas A/B e auditoria).
- **Padronizar documento existente** (DOCX, PDF com texto, TXT): o texto é mantido exatamente, inclusive a numeração automática do Word, os negritos e os itálicos, e as tabelas vão no lugar em que aparecem. O programa avisa sobre o que não pôde ser trazido (imagens, caixas de texto, cabeçalho antigo), e alterações feitas depois da importação aparecem como ressalva.
- **Auditoria de texto palavra por palavra** em PDF (cabeçalho, corpo e rodapé, página por página), DOCX e XLSX, somada à conferência das tabelas. Qualquer palavra trocada, faltando ou sobrando reprova a exportação.
- Editor: menu "+ Adicionar bloco" com blocos prontos, que entram logo depois do bloco selecionado.
- O autoteste agora inclui um edital (texto numerado, anexos e assinatura) auditado em PDF e DOCX.

## [0.8.0] — 2026-12-20 — OCR completo, um resultado por cargo e lote

### Adicionado
- **OCR pronto para uso:** o build do Windows embute o Tesseract e o idioma português dentro do programa (pasta `tesseract\`); não é preciso instalar nada. O workflow desinstala a cópia do sistema e roda o autoteste com `--require-ocr`, que só aprova se a tabela digitalizada for relida corretamente.
- **Tela de revisão do OCR** antes de importar: células coloridas por confiança, recorte da imagem original ao lado, "Próxima célula duvidosa", e importação liberada só depois de todas as células de baixa confiança serem conferidas. As correções ficam no histórico (`OCR_REVIEWED`), e o arquivo é reverificado (mesmo SHA-256) na importação.
- **Um resultado por cargo:** ao criar pelo modelo, separe por uma coluna em *um documento por valor* ou em *anexos no mesmo documento* (ANEXO I, II…; variáveis `{cargo}` e `{anexo}`). Também há o filtro "Publicar somente as linhas com:" no painel da tabela. A auditoria informa quantas linhas foram publicadas e o filtro usado.
- **Legenda abaixo da tabela** e **quebra manual de página** (botão "+ Quebra"), em PDF, DOCX e na pré-visualização.
- **Exportação em lote pela tela:** marque documentos e formatos e escolha a pasta. Roda em segundo plano, com progresso e cancelamento, e termina com um resumo das auditorias.
- **PDF/A-2b** (opção na barra de exportação e no lote): fontes embutidas, perfil de cor sRGB e metadados XMP. O CI tem um job informativo que valida com o veraPDF.
- **Backup automático** diário ao abrir o programa, mantendo os 14 mais recentes. Backups manuais nunca são apagados.
- **Auditoria de PDFs grandes mais rápida:** a releitura de PDFs com 24 páginas ou mais usa vários núcleos (cerca de 2× mais rápida em 2 núcleos) e produz resultado idêntico ao sequencial.
- **Manual do usuário** (`docs/MANUAL_DO_USUARIO.md`), aberto pela Ajuda (F1).
- `installer/AVISOS_DE_TERCEIROS.txt` com as licenças dos componentes distribuídos.

### Corrigido
- Tema escuro: botões sem papel definido, listas, abas, campos numéricos, menus e o canto das tabelas ficavam com cores do sistema, e o texto ficava ilegível.
- O número de linhas exportadas mostrado no resultado agora conta só as linhas publicadas, respeitando filtros e anexos.

### Atenção
- O PyMuPDF (pré-visualização) é licenciado em **AGPL-3.0**. Para distribuir o programa a terceiros, cumpra a AGPL (código-fonte disponível) ou adquira a licença comercial da Artifex.

## [0.7.0] — 2026-12-20 — Pronto para o dia a dia

### Adicionado
- **Escolha das colunas publicadas** depois da importação: marcar/desmarcar, reordenar (arrastar) e renomear o título apenas na publicação. Disponível ao criar o documento pelo modelo e no painel da tabela. Os dados importados continuam completos; a escolha é registrada (sem ressalva) na auditoria e no relatório.
- **Painel de propriedades** no Editor Documental para cabeçalho (textos, logotipos, faixa), texto (negrito com `**`, alinhamento, espaçamentos…), tabela (tabela de origem, colunas, cores, fontes, margens, alinhamento, destaques) e rodapé (legenda, textos, numeração, cores). Toda alteração é validada antes de salvar e o preview é atualizado.
- **Configurar página**: papel, orientação, margens, distâncias de cabeçalho/rodapé, repetição do cabeçalho da tabela e fonte.
- **Relatório de conferência em PDF** gerado junto com cada exportação (`<arquivo>_conferencia.pdf`): veredito, SHA-256 do arquivo publicado e da origem, contagens, colunas publicadas/não publicadas/renomeadas, correções autorizadas (antes → depois, motivo, responsável, data) e ocorrências. Também pode ser gerado de novo pela página Auditoria.
- **Correção de células pela tela** (Importar arquivos → "Corrigir célula…" ou duplo clique): exige motivo, registra responsável e aparece como correção autorizada em todas as auditorias. O arquivo original (Camada A) nunca muda.
- A auditoria pós-exportação agora também compara **Camada A × Camada B**: correções autorizadas viram ressalva; qualquer alteração sem autorização reprova a publicação.
- Configuração `operator_name` (padrão: usuário do Windows) usada como responsável na trilha de auditoria e nos relatórios.
- **Autoteste ponta a ponta** (`PADRONIZA.exe --smoke-test --smoke-output arquivo.txt`).
- **Instalador Windows** (Inno Setup, por usuário, sem administrador) e workflow `Build Windows` que gera o executável, roda o autoteste, gera o instalador, instala num Windows limpo do GitHub e roda o autoteste de novo na versão instalada.

### Corrigido
- O parâmetro `authorized` de `edit_cell` não era gravado: uma edição "não autorizada" justificava divergências como se fosse autorizada.
- No aplicativo instalado, os dados iriam para a pasta do programa (sem permissão de escrita). Agora ficam em `%LOCALAPPDATA%\PADRONIZA`.
- Empacotamento: migrações do banco e modelos internos do python-docx não eram incluídos no executável (o banco não seria criado e a exportação DOCX falharia). Tamanho do pacote reduzido de 1,3 GB para cerca de 600 MB.
- Removidos `rendering/document_preview.py` e `templates/cruzeta_template.py` (versões antigas).

## [0.6.0] — 2026-12-20 — Consolidação das Fases 06 a 11

### Adicionado — auditoria pós-exportação (regra 15)
- `integrity/export_audit.py`: todo arquivo exportado (PDF, DOCX, XLSX) é **relido pelos importadores do PADRONIZA** e comparado célula a célula com a Camada B: contagem de linhas e colunas, ordem, cabeçalhos, vazios e conteúdo.
- Status `APROVADO`, `APROVADO_COM_RESSALVAS` (ex.: colunas ocultadas, espaçamento irregular que o PDF não comprova) ou `REPROVADO`. Arquivo reprovado é renomeado com o sufixo `_REPROVADO`.
- Cada exportação gera `IntegrityReport` + `ExportJob` (SHA-256, páginas, duração, células conferidas) e evento `DOCUMENT_EXPORTED` com o resultado.
- `ExportService.export_batch` (exportação em lote) e `list_exports` (histórico).
- Página **Auditoria** com o histórico de exportações e o relatório de cada arquivo; diálogo de resultado com o veredito ao exportar.

### Adicionado — modelos e fidelidade ao padrão Cruzeta
- Biblioteca de modelos (`templates/`): modelos embutidos + modelos do usuário em JSON (importar, exportar, excluir, versionar). Cada documento guarda no banco a cópia exata da versão do modelo usada.
- `CRUZETA_IDIB_RESULTADOS_V1` (v2) recalibrado a partir dos DOCX de referência: **A4 paisagem**, margens 35,3/22,8/20/20 mm, cabeçalho a 7,9 mm e rodapé a 8,8 mm, Calibri, logotipos nas extremidades, faixa `#D4920F`, tabela com cabeçalho `#595959`/texto branco, zebra `#F2F2F2`, bordas `#808080`, "Classificado" em negrito, legenda e "1/7" no rodapé. Agnóstico às colunas.
- Variáveis de modelo (`{instituicao}`, `{edital_numero}`, `{edital_data|maiusculas}`…) preenchidas a partir do projeto.
- `TemplateService`: criar documento a partir de modelo, salvar documento como modelo, validar/armazenar logotipos (SHA-256, verificação de imagem) e **extrair logotipos do cabeçalho de um DOCX de referência**.
- Editor: "Novo a partir de modelo", "Salvar documento como modelo", subir/descer blocos. Página **Modelos** real.

### Adicionado — layout e exportação
- Cabeçalho com logotipos esquerdo/direito, faixa colorida configurável e distâncias de cabeçalho/rodapé como no Word.
- Texto com `**negrito**` embutido, sublinhado, cor, entrelinha, espaço antes/depois, justificado real e `keep_with_next` encadeado.
- Tabela: cores de cabeçalho/texto/zebra/bordas, margens internas, alinhamento por coluna ou por palavra-chave do cabeçalho, valores em destaque.
- Rodapé: legenda, texto à esquerda/centro e numeração à direita.
- Fontes por família com equivalentes métricos (Calibri→Carlito, Arial→Liberation Sans).
- Preview: ajustar à largura, primeira/última página.

### Adicionado — OCR real
- `importers/ocr.py`: Tesseract (`por`) com uma leitura por página; grade da tabela detectada por OpenCV (inclusive cabeçalho de fundo escuro); releitura de células curtas; correção de traços "-" e de bordas lidas como "|". Confiança por célula (`extraction_confidence`), aviso de baixa confiança e **revisão humana sempre obrigatória**.
- Imagens (PNG, JPG, TIFF multipágina) e **PDFs escaneados** (rasterizados a 300 dpi).

### Adicionado — API, CI e empacotamento
- API FastAPI com fábrica `create_app` (nada é inicializado no import): saúde, projetos, documentos, modelos, exportar com auditoria, histórico e relatórios. Testes com `TestClient`.
- GitHub Actions: ruff, formatação, mypy e testes em Ubuntu (Python 3.11/3.12, com Tesseract) e Windows.
- Script PyInstaller revisado (ponto de entrada correto, coleta de dependências).

### Corrigido
- `add_block` gerava novos IDs para todos os blocos existentes a cada inclusão.
- `reorder_blocks` não alterava a ordem efetiva (o campo `order` não era renumerado).
- Versão única (`padroniza.__version__` → `pyproject.toml`), dependências reorganizadas (núcleo + grupos `ui`, `ocr`, `api`, `build`, `dev`, `all`), `requirements.txt` completo.
- Removido `rendering/document_preview.py` (versão antiga e quebrada).

## Paginação e exportação reais (Fases 07 e 08)

### Corrigido
- O motor de paginação (`LayoutEngine`) usava alturas fixas (40 mm por tabela, qualquer que fosse o número de linhas). Agora pagina as **linhas reais da Camada B**: mede o texto com a fonte que será incorporada, quebra linhas dentro das células, nunca corta uma linha entre páginas, repete o cabeçalho da tabela (`repeat_header_rows`), reserva a área do cabeçalho institucional e do rodapé e evita título órfão antes de tabela.
- Os exportadores PDF/DOCX/XLSX escreviam apenas `[Tabela: <id>]` no lugar dos dados. Agora exportam a tabela completa, preservando exatamente `raw_text` (zeros à esquerda, vírgula decimal, acentos, células vazias).
- O preview chamava `fitz.Page(None, ...)` (inválido no PyMuPDF) e não desenhava nada. Foi substituído por `ui/widgets/document_preview.py`, que rasteriza o PDF real, com navegação entre páginas e zoom.
- `scripts/build_windows.py` apontava para `ui/app.py`, que não tem ponto de entrada; agora usa `padroniza/main.py`.
- Barra de tarefas ficava presa em "processando" quando a tarefa tinha callback de conclusão.
- Erros de `ruff` e `mypy` das fases 06–11.

### Adicionado
- `rendering/fonts.py`: resolução de fonte TrueType (Arial no Windows; DejaVu/Liberation no Linux) e verificação de glifos. Se um caractere não puder ser desenhado, a exportação PDF é interrompida com erro explícito (regra 15: nunca ocultar divergências).
- `rendering/text_wrap.py`: quebra de linha que não altera o texto.
- `exporters/pdf_exporter.py`, `docx_exporter.py`, `xlsx_exporter.py`:
  - PDF desenhado a partir do Layout IR (o preview mostra exatamente o arquivo exportado);
  - DOCX com cabeçalho de tabela repetido (`w:tblHeader`), linhas indivisíveis (`w:cantSplit`) e numeração por campos `PAGE`/`NUMPAGES`;
  - XLSX com todos os valores gravados como texto literal (um texto iniciado por `=` nunca vira fórmula), linha de títulos repetida na impressão e painel congelado.
- `DocumentExporter`: gravação atômica, nunca sobrescreve (`nome_v2.pdf`), SHA-256 do arquivo.
- `ExportService`: carrega o documento e as tabelas da Camada B (recusa tabelas da Camada A ou de outro projeto), exporta e registra `DOCUMENT_EXPORTED` na trilha de auditoria com o SHA-256.
- Editor documental: preview real em segundo plano, botões Exportar PDF/DOCX/XLSX, escolha da tabela por lista (em vez de digitar o ID) e remoção de bloco pelo ID real.
- Testes: `tests/unit/test_layout_engine.py` e `tests/integration/test_layout_and_export.py`. Cada formato exportado é **reimportado pelos importadores do PADRONIZA e comparado célula a célula** com a Camada B; o relatório de integridade continua `APROVADO` após exportar.

## [0.5.0] — 2026-12-20 (Fase 05 — Integridade e Auditoria)

### Adicionado
- Contratos de integridade: `IntegrityStatus` (APROVADO / APROVADO_COM_RESSALVAS / REPROVADO), `CellDivergence`, `IntegrityIssue`, `IntegrityReportDTO`.
- `IntegrityService` com comparação célula-a-célula entre Camada A (Original) e Camada B (Trabalho), detecção de adulterações não autorizadas e geração de `IntegrityReport` persistido em `integrity_reports`.
- `edit_cell` para editar células da Camada B com registro obrigatório de `AuditEvent` (ação `TABLE_CELL_EDITED`, valores anterior e novo, motivo, ator).
- Edição na Camada A (Original) é bloqueada por `DataIntegrityError` (imutável).
- Relatório de integridade: status `REPROVADO` para divergências críticas não autorizadas, `APROVADO_COM_RESSALVAS` para alterações autorizadas ou avisos, `APROVADO` quando não há divergências.
- Testes de integração em `tests/integration/test_integrity_and_audit.py`.

## [0.4.0] — 2026-12-20 (Fase 04 — Importação Universal)

### Adicionado
- Importadores universais para XLSX, XLS, ODS, CSV, TSV, DOCX, DOC, ODT, RTF, PDF digital, TXT, JSON, XML, HTML e imagem, com detecção de PDF escaneado e aviso de OCR.
- Segurança local: inspeção por magic bytes, detecção de macros (XLSM), bloqueio de XXE e traversal de caminho, cópia imutável nomeada por SHA-256 em `storage/imports/` com desduplicação segura.
- Camadas A (Original imutável) e B (Trabalho) com `DatasetRepository`, `UnitOfWork` transacional, paginação e busca em grandes volumes.
- `ImportService` orquestrando inspeção, pré-visualização, importação e leitura paginada de tabelas.
- Nova página real `ImportPage` com grade virtual (`VirtualDataGrid`), pré-visualização em segundo plano, alertas de linhas vazias/duplicadas preservadas e confirmação de importação.
- Repositório `DatasetRepository` integrado a `UnitOfWork` e `ProjectService` com histórico append-only de `audit_events`.
- Testes de integração em `tests/integration/test_importers_and_security.py`.

## [0.3.0] — 2026-12-20 (Fase 03 — Banco de Dados e Projetos)

### Adicionado
- `SQLAlchemy 2.1.10` e `alembic 1.20.1` instalados no `.venv`.
- Banco SQLite em modo WAL com `foreign_keys=ON`, `busy_timeout=5000` e UUIDs textuais compatíveis com PostgreSQL.
- Modelos ORM completos das 16 entidades definidas em `docs/DATABASE.md` com índices compostos para grandes volumes.
- Migração inicial Alembic (`0001_initial_schema`) aplicada automaticamente no `bootstrap()`.
- Repositórios (`ProjectRepository`, `AuditEventRepository`, `SettingsRepository`) e `UnitOfWork` transacional.
- Backup e restauração consistentes via `sqlite3.Connection.backup()`, com validação de integridade (`PRAGMA integrity_check`) e cópia prévia de segurança.
- `ProjectService` completo: criar, listar, pesquisar, editar, duplicar, arquivar/reabrir, excluir preservando `source_files`, histórico append-only (`audit_events`) e persistência de tema/último projeto.
- Novas páginas reais: `ProjectsPage` (+ `ProjectDialog`) e `HistoryPage`, além de integração de `DashboardPage` e `MainWindow` com dados persistidos no SQLite.
- Testes de integração em `tests/integration/test_database_and_projects.py`.

## [0.2.0] — 2026-12-20 (Fase 02 — Interface Base)

### Adicionado
- `PySide6` adicionado às dependências de UI e instalado no `.venv`.
- Sistema centralizado de temas claro/escuro (`padroniza.ui.themes`) com tokens de cor, QSS dinâmico e 15 ícones SVG inline.
- Infraestrutura de workers em segundo plano (`BackgroundWorker` com `QThreadPool`/`QRunnable`, progresso e cancelamento seguro).
- Serviço de diagnóstico real `AppStatusService` (`padroniza.services`) sem dados fictícios.
- Componentes reutilizáveis: `MetricCard`, `StatusBadge`, `EmptyState`, `JobStatusBar`.
- `MainWindow` com menu lateral de 8 módulos, barra superior, atalhos `Ctrl+1` a `Ctrl+8`, alternância de tema e diálogo `HelpDialog`.
- `DashboardPage` com indicadores reais e ações rápidas, `SettingsPage` com alternância de tema e diagnóstico do ambiente, e páginas honestas para módulos das próximas fases.
- Entrada `python -m padroniza.main` abrindo a interface desktop (e `--cli` para diagnóstico sem janela).
- Testes de integração headless (`QT_QPA_PLATFORM=offscreen`) validando navegação, alternância de tema, `AppStatusService` e `BackgroundWorker`.

## [0.1.0] — 2026-12-20 (Fase 01 — Fundação)

### Adicionado
- Estrutura modular inicial em `src/padroniza/` separando núcleo (`core/`), infraestrutura, dados e interface (`ui/`).
- Documentação completa de arquitetura e planejamento em `docs/` e `AGENTS.md`.
- Ambiente virtual Python 3.11 (`.venv`), `pyproject.toml`, `requirements.txt`, `README.md` e `.gitignore`.
- Configuração centralizada (`padroniza.config`) com `pydantic-settings`, gerenciamento seguro de diretórios locais e detecção de ferramentas externas (LibreOffice e Tesseract).
- Logging estruturado com rotação em `storage/logs/`.
- Hierarquia tipada de exceções em português brasileiro (`padroniza.core.exceptions`).
- Barramento leve de eventos de domínio (`padroniza.core.events`).
- Contratos base do núcleo (`padroniza.core.contracts`): `CellValue`, `CellType`, `DataLayer`, `AuditSeverity`, `CancellationToken`, `ProgressCallback` e `ProgressUpdate`.
- `bootstrap.py` e ponto de entrada mínimo `main.py` sem dependência de PySide6.
- Testes unitários iniciais e teste arquitetural garantindo que `padroniza.core` não importa `PySide6`.
