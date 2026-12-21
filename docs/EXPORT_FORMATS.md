# Formatos de Exportação — PADRONIZA

Todos os exportadores implementam `BaseExporter` em `src/padroniza/exporters/base.py`, **nunca sobrescrevem o arquivo original**, suportam execução em segundo plano com progresso e cancelamento, e retornam um `ExportResult` que é imediatamente submetido à auditoria pós-exportação (`integrity/`).

## 1. PDF (`ReportLab`)
- **Fonte de verdade visual:** consome diretamente o `Layout IR` gerado por `rendering/`.
- **Recursos:**
  - Incorporação de fontes TrueType (ex.: Arial/Liberation/DejaVu/Calibri licenciadas ou presentes no sistema) para acentuação perfeita em PT-BR e consistência offline.
  - Preservação de logotipos/imagens com resolução adequada.
  - Tabelas multipágina com repetição automática do cabeçalho da tabela.
  - Cabeçalho e rodapé institucionais repetidos com `{pagina_atual}` e `{total_paginas}` (via canvas de dois passos).
  - Margens, orientação, tamanho de papel (A4, Carta, Ofício, personalizado), bordas, cores alternadas, legendas e quebras manuais.
  - Prevenção de linhas divididas, títulos órfãos e legendas separadas.
- **Limitações informadas ao usuário:**
  - PDF é um formato de apresentação final: fórmulas de planilha não são interativas (exibem valor em cache ou aviso).
  - A reimportação para auditoria via texto depende da ausência de sobreposições; textos muito longos que quebrem em múltiplas linhas são reconstituídos pela auditoria por célula.

## 2. DOCX (`python-docx`)
- **Recursos:**
  - Tabelas nativas e editáveis do Word.
  - Configuração de página, margens e orientação.
  - Cabeçalho e rodapé nativos com campos de paginação (`PAGE` e `NUMPAGES`) e logotipos.
  - Repetição de linha de cabeçalho da tabela (`w:tblHeader`) e bloqueio de quebra de linha (`w:cantSplit`).
  - Fontes, tamanhos, alinhamentos, bordas, sombreamento de células e cores alternadas.
- **Limitações informadas ao usuário:**
  - Pequenas variações de quebra de página podem ocorrer entre Microsoft Word e LibreOffice devido a motores de tipografia diferentes.

## 3. XLSX (`OpenPyXL`)
- **Recursos:**
  - Preservação estrita de dados: valores classificados como `NUMERIC_TEXT` (inscrições, códigos com zeros à esquerda) são gravados explicitamente como tipo texto (`data_type = 's'`) com `number_format = '@'`.
  - Decimais gravados sem arredondamento binário.
  - Células vazias permanecem `None`.
  - Formatação visual completa: fontes, cores, linhas alternadas, bordas, alinhamento, quebra de texto, largura de colunas, altura de linhas, congelamento de painéis e filtros opcionais.
  - Múltiplas planilhas quando o documento tiver múltiplas tabelas.
  - Fórmulas originais preservadas apenas quando configuradas para preservação explícita e com aviso.
- **Limitações informadas ao usuário:**
  - Elementos puramente editoriais (cabeçalho institucional com múltiplos logotipos, rodapés com layout livre e numeração visual complexa) têm fidelidade menor em XLSX do que em PDF/DOCX.

## 4. Exportação em Lote e Proteção
- Suporte a exportar múltiplos formatos (ex.: PDF + DOCX + XLSX) ou múltiplos documentos do projeto em uma única fila.
- Nomenclatura configurável (ex.: `{projeto}_{documento}_{data}`).
- Se o arquivo de destino já existir, exigir confirmação ou aplicar sufixo seguro (`_v2`, timestamp) — **nunca sobrescrever o arquivo de origem**.
- Histórico completo em `ExportJobs`, vinculado ao respectivo `IntegrityReport`.

## Auditoria pós-exportação (implementada na v0.6.0)

Toda exportação passa por `integrity.audit_exported_file`:

1. O arquivo gravado é relido pelo importador correspondente (o mesmo usado para arquivos de terceiros).
2. Para cada bloco de tabela, cabeçalhos, número de linhas e cada célula são comparados com a Camada B, na ordem.
3. DOCX e XLSX exigem igualdade exata. No PDF, diferenças **apenas de espaçamento** criadas pela quebra de linha são aceitas; se o valor original tiver espaços duplos/nas pontas ou quebras de linha, a célula gera ressalva (o PDF não permite comprovar esse detalhe).
4. Colunas ocultadas visualmente geram ressalva (nunca somem em silêncio).
5. Qualquer outra diferença reprova o arquivo, que é renomeado com o sufixo `_REPROVADO`.

Limitação conhecida: o DOCX é paginado pelo Word/LibreOffice; a quantidade de linhas por página pode diferir ligeiramente do PDF, mas cabeçalho repetido, linhas indivisíveis e numeração são garantidos por propriedades nativas.
