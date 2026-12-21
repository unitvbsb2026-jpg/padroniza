# Estratégia de Testes — PADRONIZA

## 1. Pirâmide de Testes (`pytest`)
- **`tests/unit/`:** lógica pura do núcleo (`CellValue`, preservação de tipos, hashing, cálculo de diff, parser de variáveis de rodapé, paginação Layout IR, validações de segurança/path guard, modelos Pydantic). Rápidos e isolados.
- **`tests/integration/`:** SQLite/repositórios/migrações Alembic, importadores reais com fixtures sintéticas, exportadores (PDF/DOCX/XLSX), conversão LibreOffice headless (quando disponível no ambiente) e pipeline de auditoria pós-exportação.
- **`tests/regression/`:** comparação de saídas estruturais e métricas de layout contra `reference/expected_outputs/` e verificação de que mudanças em estilos (Camada C) nunca alteram o digest dos dados (Camadas A/B).
- **`tests/acceptance/`:** fluxos ponta a ponta (criar projeto → importar planilha → aplicar modelo → configurar cabeçalho/rodapé → paginar → exportar PDF/DOCX/XLSX → reimportar e auditar).

## 2. Os 20 Casos Obrigatórios
1. Inscrições com zeros à esquerda (`00012345`, `0012-3`).
2. Nomes com acentos e caracteres especiais (`João`, `Açaí`, `D'Ávila`, `Ç`, `Ñ`).
3. Nomes muito longos com quebra de linha adequada.
4. Valores decimais precisos (`7.50`, `8,75`, `10.00` sem perda de zeros finais).
5. Valores negativos (`-1.25`).
6. Campos vazios preservados (nunca virando `0` ou `None` textual).
7. Linhas duplicadas mantidas na íntegra e sinalizadas.
8. Planilhas sem cabeçalho.
9. Planilhas com múltiplas abas.
10. CSV com diferentes separadores (`,`, `;`, `\t`, `\|`).
11. CSV com diferentes codificações (UTF-8, UTF-8-BOM, Windows-1252, Latin-1).
12. Arquivos com milhares de registros (benchmark e teste de memória/paginação).
13. PDFs digitais com múltiplas páginas.
14. PDF escaneado / imagem (marcado como `skip` condicional se Tesseract não estiver instalado, mais testes com mock/camada de serviço).
15. Tabelas com muitas colunas (ex.: 20+ colunas, alerta de largura/orientação paisagem).
16. Tabelas com poucas colunas (ex.: 2–3 colunas).
17. Textos longos em células (sem corte silencioso nem divisão inadequada entre páginas).
18. Exportação multipágina (cabeçalho, rodapé e cabeçalho de tabela repetidos; `{pagina_atual}`/`{total_paginas}`).
19. Reimportação independente dos arquivos exportados (PDF, DOCX, XLSX).
20. Comparação de integridade completa com detecção de divergência injetada propositalmente (deve retornar `REPROVADO`).

## 3. Qualidade Estática e Dados de Teste
- **Fixtures:** 100% sintéticas em `tests/fixtures/` (sem dados pessoais reais de candidatos).
- **Análise estática:** `ruff check`, `ruff format --check`, `mypy src/padroniza`.
- **Verificação de arquitetura:** teste unitário garantindo que nenhum módulo em `padroniza.core` importa `PySide6`.
- **Critério de aprovação de fase:** testes da fase passando + evidência real de execução reportada.
