# Modelo de Banco de Dados — PADRONIZA

- **Motor inicial:** SQLite 3 (modo WAL, `foreign_keys=ON`, índices compostos para paginação).
- **ORM / Migrações:** SQLAlchemy 2.0 + Alembic.
- **Chaves primárias:** UUID (string de 36 caracteres) para compatibilidade futura com PostgreSQL na versão web.
- **Arquivos grandes:** armazenados no sistema de arquivos (`storage/imports/`, `storage/exports/`, `storage/templates/`); o banco armazena metadados, caminhos relativos seguros e hashes SHA-256.

## Entidades Principais

| Entidade (Tabela) | Responsabilidade | Relacionamentos-Chave |
|---|---|---|
| `projects` | Projeto de padronização (nome, descrição, instituição, processo seletivo, edital, data, responsável, status: ativo/arquivado). | 1:N `import_sessions`, `documents`, `export_jobs`, `integrity_reports`, `audit_events` |
| `source_files` | Metadados do arquivo físico imutável (caminho relativo em `storage/imports/`, nome original, tamanho, MIME/magic, hash SHA-256, ref_count). | 1:N `import_sessions` (permite não apagar arquivo compartilhado) |
| `import_sessions` | Cada importação realizada (formato detectado, parâmetros usados como encoding/separador, status, alertas JSON, data, `source_file_id`). | N:1 `projects`, N:1 `source_files`, 1:N `data_tables` |
| `data_tables` | Tabela lógica vinculada a uma importação e camada (`ORIGINAL` ou `WORKING`), com digest canônico, contagem de linhas/colunas e `origin_table_id`. | N:1 `import_sessions`, 1:N `data_columns`, `data_rows` |
| `data_columns` | Metadados de cada coluna (índice, nome original, nome exibido, tipo predominante, largura sugerida, visibilidade). | N:1 `data_tables` |
| `data_rows` | Linha da tabela (`row_index` original, `display_order`, flags de duplicidade/vazia/editada). | N:1 `data_tables`, 1:N `data_cells` |
| `data_cells` | Célula individual (`row_id`, `col_index`, `raw_text`, `typed_value`, `value_type`, `formula`, `number_format`, `source_ref`, `confidence`, `is_edited`). | N:1 `data_rows` (índice composto `(table_id, row_index, col_index)`) |
| `documents` | Documento em editoração (título, blocos JSON ordenados, configuração de página/margens, vínculo com `template_id`, `header_config_id`, `footer_config_id`). | N:1 `projects`, N:1 `templates` |
| `templates` | Biblioteca versionada de modelos (id lógico, versão, tipo: institucional/cabeçalho/rodapé/tabela/completo/relatório, definição JSON, `is_default`, `is_builtin`). | 1:N `documents` |
| `header_configs` | Configurações reutilizáveis de cabeçalho (logotipos com caminho/posição/escala, textos institucionais, fontes, cores, linhas, margens). | 1:N `documents` |
| `footer_configs` | Configurações reutilizáveis de rodapé (áreas esq./centro/dir., variáveis dinâmicas, legendas, divisórias, estilos). | 1:N `documents` |
| `table_styles` | Estilos reutilizáveis de tabela (cores, bordas, fontes, alturas, larguras de coluna, alinhamentos, quebras e overrides visuais de célula). | vinculado aos blocos de tabela em `documents` |
| `export_jobs` | Histórico de exportações (formato, caminho de saída, status, timestamp, duração, opções, `integrity_report_id`). | N:1 `projects`, N:1 `documents` |
| `integrity_reports` | Resultado de auditoria (hash original, ID importação, contagens orig./proc./exp., status, divergências JSON, alterações autorizadas JSON, timestamp). | N:1 `projects`, N:1 `import_sessions`, 0:1 `export_jobs` |
| `audit_events` | Trilha imutável (append-only) de eventos e alterações autorizadas (ator, ação, entidade, `entity_id`, valor anterior, novo valor, motivo, timestamp). | N:1 `projects` (opcional) |
| `application_settings` | Preferências globais em chave-valor tipado (tema, idioma, diretórios padrão, caminho LibreOffice/Tesseract, preferências de importação/exportação). | independente |

## Estratégia de Desempenho para Tabelas Grandes
- Inserção em lotes (`executemany` / SQLAlchemy Core) com transação por chunk de 5.000 linhas em vez de instanciar centenas de milhares de objetos ORM.
- Leitura paginada (`LIMIT/OFFSET` por janela de `row_index` indexado) para a grade virtual do PySide6.
- Índices obrigatórios: `data_rows(table_id, row_index)`, `data_cells(table_id, row_id, col_index)`, `audit_events(project_id, created_at)`, `source_files(sha256)`.
- Backup seguro via API nativa `sqlite3.Connection.backup()` antes de migrações e por ação manual do usuário em `storage/backups/`.
