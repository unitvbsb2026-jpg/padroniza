# AGENTS.md — Diretrizes de Desenvolvimento do PADRONIZA

## Identidade do Produto
- **Nome:** PADRONIZA
- **Descrição:** Sistema de Editoração e Padronização Documental
- **Idioma:** Português brasileiro (interface, documentação, mensagens de erro e relatórios)
- **Plataforma inicial:** Desktop Windows, 100% offline, preparado para futura API FastAPI/web.

## Regra Suprema: Integridade dos Dados
Nenhuma funcionalidade, otimização ou ajuste visual pode violar as 15 regras invioláveis definidas em `docs/DATA_INTEGRITY.md`:
1. Nunca modificar dados originais automaticamente.
2. Nunca corrigir ortografia automaticamente.
3. Nunca alterar nomes de candidatos.
4. Nunca remover acentos.
5. Nunca transformar inscrições em números.
6. Nunca remover zeros à esquerda.
7. Nunca arredondar notas.
8. Nunca recalcular resultados.
9. Nunca excluir registros duplicados.
10. Nunca excluir registros vazios automaticamente.
11. Nunca reorganizar a ordem dos registros sem autorização.
12. Nunca substituir valores vazios por zeros.
13. Nunca modificar fórmulas silenciosamente.
14. Nunca sobrescrever o arquivo original.
15. Nunca ocultar divergências durante a exportação.

**Arquitetura de três camadas obrigatória:**
- **Camada A (Dados Originais):** imutável, com arquivo original copiado para `storage/imports/` e hash SHA-256.
- **Camada B (Dados de Trabalho):** estruturada, com rastreabilidade (`source_cell_ref`) e registro de edições explícitas autorizadas.
- **Camada C (Apresentação):** estilos, cores, fontes, bordas, margens, cabeçalho, rodapé e paginação. Alterar C jamais altera A ou B.

Não usar `pandas.DataFrame` como fonte única de verdade.

## Regras de Arquitetura e Código
- Python >= 3.11 (`.venv` dedicado).
- Separação estrita entre `core/` (domínio, aplicação, contratos), `data/` (SQLAlchemy/SQLite), módulos de infraestrutura (`importers/`, `integrity/`, `editor/`, `rendering/`, `exporters/`, `templates/`, `security/`) e `ui/` (PySide6).
- **O núcleo não pode importar PySide6.**
- Não criar arquivos monolíticos; dividir por responsabilidade.
- Tipagem estática com `mypy` e lint/formatação com `ruff`.
- Sem funcionalidades falsas, sem botões sem ação, sem dados fictícios apresentados como reais.
- Sem execução de macros, código embutido ou envio de documentos a serviços externos.
- Operações pesadas devem rodar em segundo plano (`QThread` / workers), com barra de progresso e cancelamento seguro.

## Fluxo de Trabalho
1. Inspecionar arquivos existentes antes de modificar.
2. Trabalhar por fases pequenas, verificáveis e com commits Git organizados.
3. Escrever testes `pytest` para toda lógica crítica (especialmente integridade, importação e exportação).
4. Atualizar a documentação e `CHANGELOG.md` ao concluir cada entrega.
5. Ao final de cada fase, entregar o relatório completo conforme Seção 30 do prompt mestre.
6. Não avançar para a próxima fase se houver falha crítica aberta.

## Referência Visual e Dados de Teste
- Os documentos originais em `reference/cruzeta/` são **somente leitura** e nunca devem ser modificados, movidos ou sobrescritos.
- Testes automatizados usam fixtures sintéticas em `tests/fixtures/` (sem dados pessoais reais de candidatos).
