# Formatos de Importação — PADRONIZA

Todos os importadores implementam o contrato comum `BaseImporter` em `src/padroniza/importers/base.py`, produzindo `ImportPreview` (para o assistente) e `ImportedDataset` (camada A imutável com `CellValue`, `source_ref` e lista de alertas `ImportIssue`).

A detecção de formato usa **magic bytes + inspeção estrutural**, nunca confiando apenas na extensão.

## Matriz de Formatos

| Categoria | Formato | Biblioteca / Estratégia | Preservação e Limitações |
|---|---|---|---|
| Planilha | `.xlsx` | `openpyxl` (`read_only` + modo fórmulas e valores em cache) | Preserva abas, fórmulas, `number_format`, textos, zeros à esquerda, vazios e coordenadas (`Aba!B14`). Macros `.xlsm` são ignoradas/bloqueadas com aviso. |
| Planilha | `.xls` | `xlrd` (ou conversão temporária via LibreOffice) | Preserva abas, tipos e textos; fórmulas podem não ter todos os metadados modernos (emitir aviso). |
| Planilha | `.ods` | `odfpy` | Preserva abas, textos e células repetidas; fórmulas e estilos complexos sinalizados com aviso. |
| Planilha/Texto | `.csv`, `.tsv` | Parser `csv` padrão + `charset-normalizer`/`chardet` | Detecção e escolha manual de codificação (UTF-8, UTF-8-BOM, Windows-1252, Latin-1 etc.), separador (`,`, `;`, `\t`, `\|`), delimitador, decimal, quebra de linha e presença/linha de cabeçalho. **Sem conversão automática de strings para números.** |
| Documento | `.docx` | `python-docx` | Extrai múltiplas tabelas e blocos de texto; células mescladas são detectadas e relatadas claramente. |
| Documento | `.doc`, `.rtf` | Conversão headless isolada via LibreOffice → `.docx`/`.odt` (fallback `striprtf` para `.rtf` simples) | Conversão ocorre em diretório temporário; usuário é avisado de que layouts legados podem sofrer alterações. |
| Documento | `.odt` | `odfpy` (ou conversão via LibreOffice) | Extrai tabelas e parágrafos preservando ordem. |
| PDF | PDF digital | `PyMuPDF` + `pdfplumber` | Extração textual e detecção tabular por página/área. Sem garantia absoluta em tabelas sem grade — revisão obrigatória antes de confirmar. |
| PDF / Imagem | PDF escaneado, `.png`, `.jpg`, `.jpeg`, `.tiff` | `Tesseract OCR` + `OpenCV` (local, opcional) | Exige instalação local do Tesseract (não encontrado atualmente no ambiente). Permite escolher páginas/regiões, exibe confiança por célula e exige revisão manual obrigatória. |
| Texto estruturado | `.json` | `json` stdlib (com `parse_float=Decimal` / `str` preservando precisão) | Suporta listas de objetos, matrizes e seleção de caminho JSON. |
| Texto estruturado | `.xml` | `defusedxml` / `lxml` (entidades externas bloqueadas) | Proteção contra XXE/XML bombs; permite selecionar nó repetitivo de registro. |
| Texto estruturado | `.html` | `BeautifulSoup` (`lxml`/`html.parser`) | Extrai múltiplas tabelas `<table>` preservando textos exatos e ignorando scripts/estilos. |
| Texto | `.txt` | Leitor com detecção de encoding | Suporta delimitado, largura fixa ou linhas livres, com assistente de revisão. |

## Fluxo do Assistente de Importação (10 Etapas)
1. Seleção do arquivo.
2. Identificação automática do formato (magic bytes) e cálculo do hash SHA-256.
3. Leitura segura (cópia imutável para `storage/imports/` + verificação de macros/erros).
4. Seleção de planilha(s), página(s) ou tabela(s).
5. Identificação da linha de cabeçalho (ou opção "sem cabeçalho").
6. Mapeamento opcional de colunas (preservando os nomes originais).
7. Pré-visualização paginada com tipos inferidos sem coerção destrutiva.
8. Relatório de problemas/alertas (vazios, duplicidades, codificação, fórmulas sem cache, células mescladas, OCR).
9. Validação de integridade da leitura.
10. Confirmação e gravação nas Camadas A (imutável) e B (trabalho).

## OCR (imagens e PDFs escaneados) — v0.6.0

- Requer o programa Tesseract com o idioma `por` e o grupo opcional `ocr` (`pytesseract`, `opencv-python-headless`).
- PDFs sem texto selecionável são rasterizados a 300 dpi; imagens TIFF multipágina geram uma tabela por página.
- Tabelas com bordas: a grade é detectada (inclusive cabeçalho com fundo escuro) e cada palavra é encaixada na célula correta. Sem bordas: colunas estimadas pelos espaços entre palavras (aviso explícito).
- Cada célula traz `extraction_confidence`. Células abaixo de 80% são listadas. **Toda importação por OCR exige revisão humana** (`OCR_REVIEW_REQUIRED`).
