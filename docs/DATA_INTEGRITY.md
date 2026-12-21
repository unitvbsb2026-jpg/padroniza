# Estratégia de Integridade dos Dados — PADRONIZA

A integridade dos dados é o **requisito arquitetural mais importante** do PADRONIZA. Em resultados de concursos públicos e documentos oficiais, qualquer alteração silenciosa pode gerar consequências administrativas e jurídicas graves.

## 1. As 15 Regras Invioláveis
1. Nunca modificar os dados originais automaticamente.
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

## 2. Separação em Três Camadas

| Camada | Mutabilidade | Conteúdo | Proteção |
|---|---|---|---|
| **A — Dados Originais** | Imutável | Cópia do arquivo original + metadados + snapshot bruto das tabelas/células importadas | Hash SHA-256 do arquivo e digest canônico do dataset; permissões somente leitura na lógica de domínio |
| **B — Dados de Trabalho** | Controlada | Estrutura utilizada no documento, vinculada à origem por `source_ref` | Toda alteração (edição manual, ordenação explícita, ocultação de coluna) gera `AuditEvent` com usuário, timestamp, motivo, valor anterior e novo valor |
| **C — Apresentação** | Livre | Fontes, cores, bordas, alinhamento, larguras, cabeçalho, rodapé, margens, paginação | Completamente isolada de A e B; mudanças em C nunca invalidam os dados |

## 3. Preservação Técnica por Tipo de Dado
- **Textos e acentos:** preservação Unicode NFC/original sem normalização destrutiva; espaços significativos preservados (alertas visuais sem remoção automática).
- **Inscrições / Códigos / CPFs / Zeros à esquerda:** classificados como `NUMERIC_TEXT` quando houver zeros à esquerda ou formato texto; armazenados sempre com `raw_text` intacto.
- **Notas e decimais:** preservados como representação exata (`raw_text` + string decimal sem arredondamento binário de `float`).
- **Células vazias:** `value_type = EMPTY`, `raw_text = None` (ou `""` se string vazia explícita na origem — diferenciados!). Nunca convertidos em `0`, `"-"` ou `"N/A"`.
- **Fórmulas (XLSX/ODS):** armazenam simultaneamente a fórmula (`=SUM(...)`) e o último valor em cache disponibilizado pelo arquivo; nunca recalculadas silenciosamente. Se não houver valor em cache, emitir alerta explícito.
- **Duplicidades:** detectadas e sinalizadas visualmente na grade e no relatório de importação, mas **sempre mantidas** na ordem original.
- **Ordem dos registros:** `row_index` preserva a ordem exata da origem. Ordenação solicitada pelo usuário é registrada como operação explícita na Camada B.

## 4. Pipeline de Auditoria Pós-Exportação
A auditoria **não confia apenas na memória interna**. Ela executa:
1. Releitura do **arquivo efetivamente exportado** (reimportação independente):
   - **XLSX:** lê cada aba/célula via `openpyxl` (`data_only=False` + `data_only=True`).
   - **DOCX:** lê cada tabela/linha/célula via `python-docx`.
   - **PDF:** extrai texto estruturado via `PyMuPDF`/`pdfplumber` validando presença, ordem e integridade dos tokens/linhas de cada célula e comparando contra o snapshot esperado (informando limitações inerentes à extração textual de PDF quando houver quebra de linha interna).
2. Comparação estruturada célula-a-célula entre Camada B (e opcionalmente Camada A + lista de alterações autorizadas) e o conteúdo relido:
   - Quantidade de registros e colunas.
   - Ordem dos registros.
   - Conteúdo textual exato de cada célula.
   - Campos vazios preservados.
   - Zeros à esquerda e separadores decimais preservados.
   - Duplicidades preservadas.
   - Registros ausentes ou adicionados.
3. Geração do `IntegrityReport` contendo:
   - Nome e hash SHA-256 do arquivo original.
   - ID da importação e data/hora.
   - Contagens: original, processada, exportada.
   - Lista detalhada de divergências (severidade: `INFO`, `WARNING`, `CRITICAL`).
   - Alterações autorizadas aplicadas (separadas das divergências não autorizadas).
   - **Status final:**
     - `APROVADO` — zero divergências não autorizadas.
     - `APROVADO_COM_RESSALVAS` — apenas avisos não críticos (ex.: truncamento de visualização, perda de fórmula em PDF, OCR com baixa confiança revisado, alteração explícita autorizada).
     - `REPROVADO` — qualquer divergência crítica (registro faltante/extra, alteração de texto/número/nota/inscrição, troca de ordem não autorizada). Bloqueia a aprovação formal da exportação.
