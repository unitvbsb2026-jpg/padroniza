# Arquitetura do Sistema — PADRONIZA

## 1. Visão Geral em Camadas

O PADRONIZA adota **arquitetura modular em camadas (Clean/Hexagonal leve)**, garantindo independência total entre regras de negócio e interface gráfica PySide6, e preparando o núcleo para futura exposição via API FastAPI.

```text
┌──────────────────────────────────────────────────────────┐
│  Apresentação: ui/ (PySide6)  [futuro: api/ (FastAPI)]   │
└────────────────────────────┬─────────────────────────────┘
                             │ chama Services / Use Cases via Contracts (Pydantic)
┌────────────────────────────▼─────────────────────────────┐
│  Aplicação: core/application/  e  services/              │
│  Orquestração de fluxos, jobs assíncronos, eventos       │
└────────────┬───────────────┬─────────────────────────────┘
             │               │
┌────────────▼──────┐  ┌─────▼─────────────────────────────┐
│ Domínio:          │  │ Módulos de Domínio/Infraestrutura:│
│ core/domain/      │  │ importers/   integrity/  editor/  │
│ core/contracts/   │  │ rendering/   exporters/  templates/│
│ core/exceptions/  │  │ security/    config/              │
│ core/events/      │  └─────┬─────────────────────────────┘
└────────────┬──────┘        │
             │               │
┌────────────▼───────────────▼─────────────────────────────┐
│  Persistência: data/ (SQLAlchemy 2 + SQLite + Alembic)   │
│  Armazenamento local: storage/ (arquivos imutáveis/refs) │
└──────────────────────────────────────────────────────────┘
```

## 2. Regra de Dependência
- `core/` **nunca** importa `PySide6`, `SQLAlchemy`, `openpyxl`, `reportlab` ou `fastapi`.
- `data/` implementa os repositórios e `UnitOfWork` definidos em `core/contracts/`.
- `importers/`, `exporters/`, `rendering/`, `integrity/` implementam protocolos/interfaces estáveis do núcleo.
- `ui/` comunica-se **exclusivamente** com serviços de aplicação (`services/`), nunca acessa banco de dados ou arquivos de importação diretamente.

## 3. Estrutura de Diretórios

```text
PADRONIZA/
├── AGENTS.md
├── README.md
├── CHANGELOG.md
├── pyproject.toml
├── requirements.txt
├── docs/                        # Documentação técnica e ADRs
├── reference/
│   ├── cruzeta/                 # Documentos originais IMUTÁVEIS de referência
│   └── expected_outputs/        # Saídas de referência visual para regressão
├── storage/                     # Dados locais de execução (fora do Git)
│   ├── projects/
│   ├── imports/                 # Cópias imutáveis dos arquivos originais
│   ├── exports/
│   ├── templates/
│   ├── backups/
│   └── logs/
├── src/
│   └── padroniza/
│       ├── main.py              # Ponto de entrada desktop mínimo
│       ├── bootstrap.py         # Composição de dependências (DI), logging, DB
│       ├── core/
│       │   ├── domain/          # Entidades puras, value objects, regras de negócio
│       │   ├── application/     # Casos de uso (CreateProject, ImportFile, ExportDoc...)
│       │   ├── contracts/       # DTOs Pydantic e protocolos de repositório/serviço
│       │   ├── exceptions/      # Hierarquia tipada de exceções do domínio
│       │   └── events/          # Barramento leve de eventos internos
│       ├── data/
│       │   ├── models/          # Modelos ORM SQLAlchemy 2
│       │   ├── repositories/    # Implementações de repositórios
│       │   ├── migrations/      # Migrações Alembic
│       │   └── unit_of_work/    # Controle transacional Unit of Work
│       ├── importers/           # Interface BaseImporter + plugins por formato
│       ├── integrity/           # Hash SHA-256, snapshots, diff célula-a-célula, auditoria
│       ├── editor/              # Modelo de blocos, estilos, cabeçalho, rodapé, variáveis
│       ├── rendering/           # Motor próprio de paginação e composição (Layout IR)
│       ├── exporters/           # Exportadores PDF (ReportLab), DOCX, XLSX
│       ├── templates/           # Gerenciador de modelos e seed CRUZETA_IDIB_RESULTADOS_V1
│       ├── services/            # Fachadas de alto nível usadas por UI e futura API
│       ├── security/            # Path guard, magic bytes, sanitização, proteção overwrite
│       ├── config/              # Settings (pydantic-settings), paths, logging
│       └── ui/
│           ├── windows/         # MainWindow
│           ├── pages/           # Dashboard, Projetos, Importar, Editor, Modelos, Histórico, Auditoria, Config
│           ├── dialogs/         # Diálogos reutilizáveis e assistente de importação
│           ├── widgets/         # Cards, grade virtual, preview PDF, painel de propriedades
│           ├── themes/          # Tokens de tema claro/escuro e gerador QSS
│           └── assets/          # Ícones SVG e recursos gráficos
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── regression/
│   ├── fixtures/
│   └── acceptance/
└── scripts/                     # Utilitários de dev, empacotamento PyInstaller, checks
```

## 4. Decisões Arquiteturais (ADRs Resumidos)

### ADR-001: Representação Interna Própria (`CellValue`)
Pandas converte automaticamente identificadores numéricos em `int`/`float` e remove zeros à esquerda ou transforma células vazias em `NaN`. Por isso, **cada célula** será representada por uma estrutura explícita que preserva:
- `raw_text: str | None` — representação textual exata lida da origem;
- `typed_value: str | None` — valor tipado serializado com precisão (ex.: Decimal como string, nunca `float` silencioso);
- `value_type: CellType` — `EMPTY`, `TEXT`, `NUMERIC_TEXT`, `INTEGER`, `DECIMAL`, `DATE`, `TIME`, `DATETIME`, `BOOLEAN`, `FORMULA`, `ERROR`;
- `formula: str | None` e `number_format: str | None`;
- `source_ref: str` — coordenada de origem (ex.: `Aba1!B14`, `p3:t1:r4:c2`, `linha:14:col:2`);
- `extraction_confidence: float | None` (usado para OCR).

### ADR-002: Motor de Renderização Único (Layout IR → ReportLab → Preview PyMuPDF)
- O motor em `rendering/` converte o documento (blocos + dados + tema/modelo) em uma **Representação Intermediária de Layout (Layout IR)** já paginada com medidas exatas em pontos/mm, quebras de página, cabeçalhos/rodapés e linhas repetidas.
- O exportador PDF (`exporters/pdf_exporter.py`) renderiza esse `Layout IR` via **ReportLab**.
- A **pré-visualização em tempo real** renderiza os bytes/arquivo do **mesmo PDF** usando **PyMuPDF (`fitz`)** para rasterizar páginas em `QImage` nítido com zoom, miniaturas e overlays de margens/guias (sem depender de WebEngine pesado para o MVP, mantendo opção futura de PDF.js na versão web). Isso garante fidelidade 1:1 entre pré-visualização e PDF exportado e mantém o pacote PyInstaller muito mais leve e estável.

### ADR-003: Conversão de Formatos Legados via LibreOffice Headless
- `LibreOffice` está presente no ambiente em `C:\Program Files\LibreOffice\program\soffice.exe`.
- O caminho será configurável em `ApplicationSettings` com autodetecção.
- Conversões (`.doc`, `.rtf`, `.odt` quando necessário) ocorrerão sempre em diretório temporário isolado, nunca alterando o arquivo original, com registro explícito de aviso ao usuário sobre eventuais perdas de fidelidade da conversão.

### ADR-004: Processamento em Segundo Plano
- Importações, paginações grandes, geração de PDF, exportações e auditorias serão executados em workers assíncronos desacoplados (`ProgressCallback` e `CancellationToken` no núcleo; adaptados para `QRunnable`/`QThread` na UI e para filas de tarefas na futura API).

### ADR-005: Escolha de PySide6
- Licença LGPL (adequada para produto comercial), suporte oficial do projeto Qt for Python e aderência ao requisito do projeto. Será instalado em `.venv` isolado em Python 3.11.

### ADR-006: Persistência Híbrida para Grandes Volumes
- Metadados, projetos, estilos, modelos, sessões de importação, relatórios de integridade e trilha de auditoria ficam no **SQLite (SQLAlchemy 2 + Alembic)**.
- Para tabelas muito grandes (dezenas/centenas de milhares de células), as camadas `DataRows`/`DataCells` podem ser gravadas em blocos (`executemany` em lotes de 5.000 linhas) em SQLite em modo WAL com índices compostos `(table_id, row_index)` — evitando overhead de ORM linha-a-linha durante importação massiva e viabilizando paginação virtual rápida na grade. Caso benchmarks da Fase 03/10 indiquem necessidade acima de milhões de células, a interface de repositório permite evoluir o armazenamento de células para Parquet/SQLite particionado sem alterar `core/` ou `ui/`.

### ADR-007: Preparação para Versão Web (FastAPI)
- Todos os casos de uso em `core/application/` recebem e retornam DTOs Pydantic serializáveis em JSON.
- Nenhum código de negócio lê `QWidget`, `QMessageBox` ou caminhos absolutos hardcoded.
- `ui/` e uma futura camada `api/` consomem exatamente os mesmos `services/`.
