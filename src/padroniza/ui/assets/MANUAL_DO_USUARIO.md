# Manual do usuário — PADRONIZA

O PADRONIZA padroniza qualquer documento de concurso ou ato administrativo — resultados,
editais, retificações, convocações, portarias, ofícios, atas — no padrão visual de cada órgão,
e confere o arquivo publicado (PDF, Word ou Excel) para garantir que nenhum dado ou palavra
mudou. Tudo funciona no seu computador, sem internet.

## 1. Como o programa protege os dados

O programa guarda cada tabela em três camadas:

- **Camada A — Original.** Uma cópia exata do arquivo importado, com a impressão digital
  (SHA-256) gravada. Ninguém altera esta camada.
- **Camada B — Trabalho.** É a tabela usada na publicação. Uma correção só é aceita com
  motivo escrito, e fica registrada no Histórico com quem corrigiu, quando e o valor anterior.
- **Camada C — Apresentação.** Fontes, cores, cabeçalho, rodapé, colunas visíveis. Mexer na
  aparência nunca muda um valor.

Zeros à esquerda (por exemplo, a inscrição `00012345`), acentos e vírgulas decimais são
mantidos exatamente como vieram.

## 2. Fluxo básico, do arquivo ao PDF

1. **Projetos** → *Novo projeto*. Dê o nome do concurso (ex.: "Concurso Prefeitura 2026").
2. **Importar arquivos** → escolha o arquivo (XLSX, XLS, CSV, DOCX, PDF ou imagem
   digitalizada). Confira a pré-visualização: linha de cabeçalho, colunas e avisos.
   Clique em **Importar**.
3. **Editor documental** → *Novo a partir de modelo* → escolha um modelo (ex.: "Resultado
   Final — Cruzeta"), preencha as variáveis (órgão, edital, data) e escolha a tabela.
4. Na mesma janela, em **Colunas publicadas**, desmarque as colunas que não devem sair na
   publicação (CPF, e-mail, telefone etc.) e, se quiser, renomeie os títulos e mude a ordem.
5. Confira a pré-visualização à direita e clique em **Exportar PDF** (ou DOCX/XLSX).
6. O programa relê o arquivo gerado e compara cada célula com a Camada B e cada palavra do
   texto (cabeçalho, corpo, assinaturas e rodapé, página por página). O resultado
   aparece na hora:
   - **Aprovado** — o arquivo confere com os dados.
   - **Aprovado com ressalvas** — confere, mas há algo a saber (ex.: correções autorizadas,
     colunas ocultas, linhas filtradas).
   - **Reprovado** — há divergência. O arquivo recebe o sufixo `_REPROVADO` no nome e não
     deve ser publicado.
7. Clique em **Relatório de conferência** para gerar o PDF de conferência, que pode ser
   arquivado junto com a publicação.

## 3. Um resultado por cargo

Quando a tabela traz todos os cargos juntos, use a seção **Separar por coluna** ao criar o
documento a partir do modelo:

- Escolha a coluna (ex.: "CARGO") e marque os valores que devem sair.
- **Um documento por valor:** cria um documento separado para cada cargo, com o título
  "Resultado - Professor", "Resultado - Enfermeiro" etc.
- **Anexos no mesmo documento:** repete o título e a tabela para cada cargo, numerados como
  ANEXO I, ANEXO II…, dentro de um único arquivo.

Nos textos do modelo, `{cargo}` é trocado pelo nome do cargo e `{anexo}` pelo número do anexo.

Também é possível filtrar uma tabela já criada: selecione o bloco da tabela e use
**Publicar somente as linhas com:**.

## 4. Modelos de documento

Em **Modelos**, aba *Modelos de documento*, ficam os tipos prontos. Cada tipo existe em três
padrões — escolha o padrão no topo da tela de criação:

- **IDIB** e **IDECAN**: o padrão das publicações das bancas (logotipo do órgão à esquerda e da
  banca à direita, linha dourada/azul, itens com recuo pendurado, rodapé com o nome da banca);
- **Genérico**: brasão centralizado com o nome do órgão abaixo.

Tipos disponíveis:

| Modelo | Para quê |
|---|---|
| Resultado — brasão centralizado | resultado preliminar ou final com tabela |
| Resultado — padrão Cruzeta/RN | resultado com logotipos nas laterais e faixa dourada |
| Edital de abertura | itens numerados, alíneas, referências e anexos |
| Retificação | formato "onde se lê / leia-se" |
| Comunicado / aviso | comunicado, aviso ou nota oficial |
| Convocação | convocação para etapa, com a lista de convocados |
| Homologação | homologação do resultado final |
| Resposta aos recursos | deferido/indeferido com justificativa |
| Gabarito, Cronograma, Quadro de vagas | tabelas de apoio |
| Resultado (consulta na Área do Candidato) | resultado sem lista, com prazo de recurso |
| Inscrições / isenções | pedidos deferidos e indeferidos |
| Convocação para a prova | data, horários, consulta do local e orientações |
| Heteroidentificação, Avaliação biopsicossocial (PcD), Prova de títulos, TAF | convocações específicas |
| Retificação do cronograma | republica o anexo do cronograma |
| Cumprimento de decisão judicial | reintegração, inclusão, nova nota… |
| Prorrogação da validade, Convocação para posse | atos finais do certame |
| Ata, Portaria, Ofício | atos administrativos |
| Documento livre | qualquer outro documento com o padrão do órgão |

Para criar: **Editor documental → Novo a partir de modelo**. Os textos entre colchetes
(ex.: "[nome da banca]") são orientações: troque-os pelo texto definitivo.

Qualquer documento pode virar modelo: **Salvar documento como modelo…**.

## 5. Perfis de órgão (cabeçalho, logotipos e rodapé)

O perfil guarda a identidade de um órgão uma única vez e serve para qualquer modelo.

1. **Modelos → Perfis de órgão → Novo perfil…**
2. Escolha o **formato do cabeçalho**:
   - *Brasão centralizado, linhas abaixo* (brasão no topo e o nome do órgão embaixo);
   - *Logotipos nas laterais* (órgão de um lado, banca do outro);
   - *Logotipo à esquerda, texto ao lado*;
   - *Somente texto*.
3. Digite as **linhas do cabeçalho**, cada uma com tamanho, negrito e itálico próprios.
   Linhas longas quebram sozinhas e continuam centralizadas.
4. Escolha os logotipos, a fonte, o texto do rodapé e os **valores padrão** (instituição,
   cidade, quem assina…).
5. Confira o cabeçalho na pré-visualização à direita e clique em **Salvar perfil**.

Já existem dois perfis prontos: **IDIB — padrão das publicações** e **IDECAN — padrão das
publicações**. Abra-os em **Editar…** e escolha os logotipos (ou extraia-os de um PDF publicado).

Dica: **Criar a partir de um DOCX ou PDF publicado…** lê um documento já publicado — por
exemplo, qualquer PDF do site da banca — e traz logotipos, linhas do cabeçalho, linha
divisória, rodapé e fonte para você revisar. Na criação de documentos, o botão **Extrair
logotipos de um DOCX ou PDF já publicado…** faz o mesmo só com os logotipos.

Ao criar um documento, escolha o **Perfil do órgão** — o cabeçalho, o rodapé, a fonte e os
valores do perfil substituem os do modelo.

## 6. Documentos de texto: numeração, assinaturas e anexos

No Editor documental, **+ Adicionar bloco ▾** insere o bloco logo depois do selecionado:

- **Seção numerada** (1. DAS INSCRIÇÕES), **Item** (1.1) e **Subitem** (1.1.1): a numeração é
  automática e se refaz sozinha ao inserir, remover ou mover itens. O formato (1. / 1.1 ou
  1.1. / 1.1.1.) fica em *Configurar página*.
- **Alínea** (a), b), c)…) e **Inciso** (I., II., III.): recomeçam a cada nova sequência.
- **Recuo pendurado**: com um valor em *Recuo pendurado do número*, o número fica à esquerda e
  todas as linhas do texto alinham depois dele, como nos editais.
- **Anexo**: vira "ANEXO I", "ANEXO II"… e começa em página nova.
- **Referência a outro item**: dê uma *âncora* ao item (ex.: `inscricoes`) e escreva
  `{ref:inscricoes}` no texto — sai "item 4", e o número acompanha se o item mudar de lugar.
- **Assinaturas**: local e data e um ou mais assinantes (nome, cargo, detalhe), em até três
  colunas. O bloco nunca é dividido entre páginas.
- **Quebra de página** e **Começar em nova página** (propriedade do texto).

Estilos no texto: selecione um trecho e use **N** (negrito), **I** (itálico) ou **S**
(sublinhado). No texto aparecem como `**negrito**`, `~~itálico~~` e `__sublinhado__`.
Recuo do bloco e recuo da primeira linha ficam nas propriedades.

## 7. Tabela digitada (cronograma, vagas, gabarito)

**+ Adicionar bloco ▾ → Tabela digitada…** abre uma grade:

- escolha um modelo de colunas (Cronograma, Quadro de vagas, Gabarito, Resposta a recursos…);
- a **primeira linha** é o título das colunas;
- digite ou **cole do Excel/Word** (Ctrl+V cola várias células de uma vez).

A tabela fica guardada como qualquer tabela importada (original e dados de trabalho) e é
conferida na exportação. Zeros à esquerda e textos como "=SOMA(…)" são mantidos como estão.

## 8. Padronizar um documento existente

**Editor documental → Padronizar documento…**

1. Escolha um **DOCX**, **PDF com texto** ou **TXT**.
2. Confira a lista do que foi lido (títulos, itens, parágrafos, tabelas) e os **avisos** do
   que não pôde ser trazido (imagens no corpo, caixas de texto, cabeçalho antigo).
3. Escolha o modelo (página, cabeçalho e rodapé) e o perfil do órgão.
4. Clique em **Criar documento padronizado**.

O texto é mantido **exatamente** como no original — inclusive a numeração automática do Word,
negritos e itálicos. Cada parágrafo guarda o texto original: se você alterar algo depois,
a auditoria mostra a alteração como ressalva, com o trecho antes e depois. Parágrafos
ocultados também aparecem.

Documentos .doc, .odt ou .rtf: salve antes como DOCX. Documentos digitalizados (imagem):
use a importação com OCR.

## 9. Ajustes de página e de tabela

- **Configurar página:** tamanho do papel, orientação, margens, cabeçalho e rodapé.
- **Bloco de tabela** (selecione a tabela na lista de blocos):
  - colunas visíveis, títulos e alinhamento;
  - tamanho da fonte, espaçamento das células e cor das linhas alternadas;
  - **legenda abaixo da tabela** (ex.: "Legenda: AUS — ausente; ELIM — eliminado");
  - valores em destaque (ex.: "APROVADO" em negrito).
- **+ Quebra:** força o próximo bloco a começar em uma página nova.
- **+ Texto:** parágrafos livres, com variáveis do tipo `{orgao}` ou `{orgao|maiusculas}`.

A tabela continua automaticamente nas páginas seguintes, repetindo o cabeçalho.

## 10. Exportar vários documentos de uma vez

No Editor documental, clique em **Exportar em lote…**:

1. marque os documentos;
2. escolha os formatos (PDF, DOCX, XLSX);
3. escolha a pasta de destino e, se precisar, **PDF/A**;
4. clique em **Exportar**.

Cada arquivo é auditado separadamente. No final, uma tabela mostra o resultado de cada um,
com o botão **Abrir pasta**. Nenhum arquivo existente é sobrescrito.

## 11. PDF/A (arquivamento)

Marque **PDF/A** ao lado dos botões de exportação para gerar o PDF no padrão PDF/A-2b,
exigido por muitos diários oficiais e sistemas de arquivamento. As fontes ficam embutidas
no arquivo e os metadados (título, autor) são preenchidos automaticamente.

## 12. PDF digitalizado ou foto (OCR)

Quando o arquivo é uma imagem ou um PDF escaneado, o programa lê o texto com OCR
(reconhecimento de caracteres), que já vem instalado junto com o programa.

O OCR pode errar. Por isso, antes de importar, abre-se a tela **Revisar OCR**:

- células em **vermelho** têm baixa confiança e células em **amarelo** têm confiança média;
  as células que você corrigir ficam em **azul**;
- ao clicar numa célula, aparece à direita o recorte da imagem original;
- **Próxima célula duvidosa** leva à próxima célula que precisa ser conferida;
- o botão de confirmar só é liberado depois que todas as células duvidosas forem vistas.

Cada correção fica registrada no Histórico (valor lido, valor corrigido, confiança).

**Dica:** sempre que existir, prefira a planilha ou o PDF original com texto. O OCR é o
último recurso.

## 13. Correção de um valor

Em **Importar arquivos**, escolha a tabela já importada e dê um duplo clique na célula.
Digite o valor correto (ou marque "Deixar a célula vazia") e o motivo, com pelo menos
5 caracteres (ex.: "Nome corrigido conforme requerimento nº 12/2026").

A correção vale só para a Camada B; o original continua intacto. Ela aparece como
**correção autorizada** em todos os relatórios de conferência, com o motivo e o responsável.
Qualquer diferença entre original e trabalho que **não** tenha passado por esta tela é tratada
como adulteração e reprova a exportação.

## 14. Backup

- O programa faz um **backup automático** uma vez por dia, ao abrir, e guarda os 14 mais
  recentes.
- Em **Projetos** é possível criar um backup manual a qualquer momento ou restaurar
  um backup. Antes de restaurar, o programa salva uma cópia de segurança do estado atual.
- Os backups ficam na pasta `backups` dentro da pasta de dados do programa
  (`%LOCALAPPDATA%\PADRONIZA`).

## 15. Atalhos

| Atalho          | Ação                                |
|-----------------|-------------------------------------|
| Ctrl+1 a Ctrl+8 | Ir para os módulos do menu lateral  |
| F1              | Abrir esta ajuda                    |

## 16. Problemas comuns

- **"Arquivo reprovado"** — abra o relatório de conferência. A lista mostra a linha, a
  coluna, o valor esperado e o valor encontrado.
- **A tabela do PDF não foi reconhecida** — o PDF pode ser uma imagem. O programa
  passa a usar o OCR automaticamente.
- **"Referência não corresponde a nenhum item"** — confira a âncora do item citado com
  `{ref:…}` (a âncora fica nas propriedades do bloco).
- **Colunas desalinhadas na importação** — na pré-visualização, ajuste o campo da linha do
  cabeçalho.
- **O programa não abre** — execute `PADRONIZA.exe --smoke-test` em um prompt de comando.
  O autoteste indica qual componente falhou.

## 17. Privacidade

Nenhum dado sai do computador. O programa não envia arquivos para a internet e não executa
macros de planilhas ou documentos.
