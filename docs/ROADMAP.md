# Roadmap de Implementação — PADRONIZA

Evolução controlada em fases pequenas, verificáveis e com commits Git organizados.

## Situação atual (v0.9.0)

| Fase | Situação | Observações |
|---|---|---|
| 01–05 | ✅ Concluídas | Fundação, interface, banco, importação e integridade A/B. |
| 06 | ✅ Concluída | Painel de propriedades de todos os blocos, configuração de página, escolha/reordenação/renomeação de colunas. |
| 07 | ✅ Concluída | Motor próprio de paginação, cabeçalhos repetidos, controle de órfãos, preview real com zoom e navegação. Quebra manual de página e legenda da tabela (v0.8). |
| 08 | ✅ Concluída | PDF/DOCX/XLSX/PDF-A com auditoria pós-exportação por reimportação, lote pela tela, um resultado por cargo e histórico. |
| 09 | ✅ Concluída | Biblioteca com 15 modelos (resultados, edital, retificação, convocação, portaria, ofício, ata…), perfis de órgão e padronização de documentos existentes. |
| 10 | ✅ Concluída | Suíte automatizada, CI, instalador Inno Setup e build que instala e autotesta num Windows limpo do GitHub. Manual do usuário, backup automático e OCR embutido (v0.8). |
| 11 | ✅ Concluída (prova de conceito) | API com fábrica, testes e serviços compartilhados. Sem autenticação: uso local. |


| Fase | Nome | Entregas Principais | Critério de Saída |
|---|---|---|---|
| **01** | **Fundação** | Estrutura `src/padroniza/`, `.venv` Python 3.11, `pyproject.toml`, `requirements.txt`, Git inicializado, `config/`, logging estruturado, `core/exceptions/`, `core/contracts/` base (`CellValue`), `bootstrap.py`, `scripts/`, `README.md`, `CHANGELOG.md`, `ruff`/`mypy`/`pytest` configurados. | Testes unitários base + `ruff` + `mypy` verdes; entrada mínima executável; zero dependência de PySide6 no núcleo. |
| **02** | **Interface Base** | `MainWindow`, menu lateral (8 seções), barra superior, Dashboard inicial (com estados vazios honestos), temas claro/escuro centralizados, componentes reutilizáveis (`MetricCard`, `StatusBadge`, `EmptyState`, `JobStatusBar`), infraestrutura de workers em background. | Aplicação abre com visual profissional, navegação real entre páginas e alternância de tema funcionando. |
| **03** | **Banco e Projetos** | SQLite + WAL, SQLAlchemy 2, Alembic (migração inicial), 16 entidades, repositórios, `UnitOfWork`, serviço completo de Projetos (CRUD, duplicar, arquivar, reabrir, backup/restauração, proteção de `source_files`). | Testes de integração de CRUD, migração e backup verdes; UI de Projetos conectada ao banco real. |
| **04** | **Importação Universal** | `BaseImporter`, `security/` (magic bytes, path guard, bloqueio de macros), importadores em ordem: XLSX, CSV/TSV, XLS, ODS, JSON, XML, HTML, TXT, DOCX, ODT, DOC/RTF (LibreOffice), PDF digital, OCR (Tesseract opcional). Assistente de 10 etapas + grade virtual paginada. | Casos obrigatórios de importação verdes; UI importa arquivo real em background sem travar e preserva `raw_text` e SHA-256. |
| **05** | **Integridade e Auditoria** | Hashing SHA-256, digest canônico, separação estrita Camada A/B/C, detecção de vazios/duplicidades, trilha `AuditEvents` para edições autorizadas, comparador célula-a-célula e gerador de `IntegrityReport`. | Teste de adulteração proposital retorna `REPROVADO`; alterações visuais mantêm `APROVADO`. |
| **06** | **Editor Documental** | Editor de tabelas (aparência, colunas, linhas, células), editor de cabeçalho institucional (logotipos, textos, linhas), editor de rodapé (variáveis dinâmicas), composição modular de blocos com múltiplas tabelas e reordenação. | Alterações visuais e de blocos salvas e recarregadas do SQLite sem alterar Camada A/B. |
| **07** | **Paginação e Preview** | Motor próprio de paginação (`Layout IR`), A4 retrato/paisagem, Carta, Ofício, personalizado, margens, cabeçalhos/rodapés/cabeçalho de tabela repetidos, quebras manuais/automáticas, avisos de overflow e preview fiel via PyMuPDF com miniaturas e zoom. | Documentos multipágina paginam sem linhas cortadas, títulos órfãos ou sobreposição de rodapé. |
| **08** | **Exportação** | Exportadores PDF (ReportLab a partir do `Layout IR`), DOCX (`python-docx`), XLSX (`openpyxl`), exportação em lote, proteção contra sobrescrita e **auditoria pós-exportação real** (reimportação independente). | Exportação PDF/DOCX/XLSX validada com reimportação e `IntegrityReport` real. |
| **09** | **Modelos e Cruzeta** | Biblioteca versionada de modelos (CRUD, importar/exportar) + implementação fiel de `CRUZETA_IDIB_RESULTADOS_V1` baseada nos documentos reais em `reference/cruzeta/` (agnóstico às colunas). | Comparação visual aprovada contra os documentos reais de Cruzeta/RN com diferentes schemas. |
| **10** | **Qualidade e Empacotamento** | Suíte completa (20 casos obrigatórios), benchmarks de milhares/dezenas de milhares de registros, revisão de segurança, correções, script de build PyInstaller para Windows offline e testes em máquina/pasta limpa. | Executável Windows offline testado; suíte de aceitação verde. |
| **11** | **Preparação Web** | Auditoria final de desacoplamento, contratos OpenAPI/FastAPI documentados e prova de conceito de endpoint reaproveitando `services/`. | Núcleo consumível sem alterações por futura API FastAPI. |
