# PADRONIZA

**Sistema de Editoração e Padronização Documental**

Aplicativo desktop Windows 100% offline voltado à importação, organização, padronização visual, editoração, auditoria de integridade e publicação de documentos oficiais, especialmente tabelas, planilhas e resultados de concursos públicos.

## Princípio Fundamental: Integridade dos Dados

O PADRONIZA opera com três camadas independentes:
- **Camada A (Dados Originais):** imutável, com arquivo copiado para `storage/imports/` e hash SHA-256.
- **Camada B (Dados de Trabalho):** estruturada, com rastreabilidade (`source_ref`) e registro explícito de alterações autorizadas.
- **Camada C (Apresentação):** estilos, cores, fontes, bordas, cabeçalho, rodapé e paginação. Alterar C jamais modifica A ou B.

As 15 regras invioláveis estão documentadas em [`docs/DATA_INTEGRITY.md`](docs/DATA_INTEGRITY.md).

## O que o PADRONIZA faz hoje

1. **Importa** XLSX, XLS, ODS, CSV/TSV, DOCX, DOC, ODT, RTF, PDF digital, **PDF escaneado e imagens (OCR local com Tesseract)**, TXT, JSON, XML e HTML — preservando texto exato, zeros à esquerda, acentos, vazios e duplicidades.
2. **Compõe documentos** a partir de modelos (ex.: `CRUZETA_IDIB_RESULTADOS_V1`, calibrado nos editais de Cruzeta/RN): logotipos, faixa institucional, texto com **negrito**, tabela com cabeçalho repetido, legenda e numeração no rodapé.
3. **Pagina** com motor próprio: nenhuma linha cortada entre páginas, cabeçalho da tabela repetido, títulos não ficam órfãos, nada invade cabeçalho/rodapé.
4. **Exporta** PDF, DOCX e XLSX com a tabela completa (nunca sobrescreve arquivos).
5. **Publica só o que você escolher:** depois de importar, marque as colunas que saem na publicação, mude a ordem e o título — os dados importados continuam completos.
6. **Corrige com rastreabilidade:** uma célula pode ser corrigida pela tela, com motivo obrigatório; o original nunca muda e a correção aparece em todos os relatórios.
7. **Documentos de todos os tipos:** editais, retificações, comunicados, convocações, homologações, respostas a recursos, gabaritos, cronogramas, quadros de vagas, atas, portarias e ofícios, com numeração automática de itens, alíneas, anexos, referências cruzadas e assinaturas.
8. **Perfis de órgão:** cabeçalho (com brasão centralizado, logotipos nas laterais…), rodapé, fonte e valores cadastrados uma vez e usados em qualquer modelo.
9. **Padroniza documentos existentes** (DOCX, PDF, TXT) sem mudar uma palavra, e confere o texto publicado palavra por palavra.
10. **Um resultado por cargo:** separe a tabela por uma coluna em documentos distintos ou em anexos (ANEXO I, II…) no mesmo arquivo.
11. **Exporta em lote**, inclusive em **PDF/A** para arquivamento, com o resumo das auditorias de todos os arquivos.
12. **Lê documentos escaneados (OCR)** com o Tesseract embutido no instalador, com uma tela de revisão célula a célula antes de importar.
13. **Audita cada exportação:** o arquivo gravado é **relido** e comparado célula a célula com os dados de trabalho. Resultado: *Aprovado*, *Aprovado com ressalvas* ou *Reprovado* — arquivos reprovados recebem o sufixo `_REPROVADO`. Tudo fica no histórico (página **Auditoria**) e cada exportação gera um **relatório de conferência em PDF** para arquivar ou enviar à comissão.

## Instalação para desenvolvimento

```powershell
# Python >= 3.11
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Tudo (interface, OCR, API e ferramentas de qualidade)
pip install -e ".[all]"

# Aplicativo desktop
python -m padroniza.main          # ou: padroniza
python -m padroniza.main --cli    # diagnóstico sem janela

# API local (prova de conceito web)
uvicorn --factory padroniza.api.main:create_app --host 127.0.0.1 --port 8000

# Qualidade e testes
pytest
ruff check src tests
ruff format --check src tests
mypy src/padroniza
```

Grupos opcionais: `ui` (PySide6), `ocr` (pytesseract, OpenCV), `api` (FastAPI, Uvicorn), `build` (PyInstaller), `dev`.

**OCR:** no instalador, o Tesseract com português já vem embutido. Em desenvolvimento, além do grupo `ocr`, instale o [Tesseract](https://github.com/UB-Mannheim/tesseract/wiki) com o idioma **português**. Sem ele, o restante do sistema funciona e a importação de imagens explica o que falta.

**Licenças:** veja `installer/AVISOS_DE_TERCEIROS.txt`. O PyMuPDF é AGPL-3.0: para distribuir o programa a terceiros, cumpra a AGPL ou adquira a licença comercial da Artifex.

**Fontes:** o modelo Cruzeta usa Calibri (Windows). Em Linux, o equivalente métrico Carlito é usado automaticamente (`fonts-crosextra-carlito`).

## Executável e instalador Windows

O jeito mais simples: no GitHub, aba **Actions → Build Windows → Run workflow**. Ao final, baixe o artefato com o instalador `PADRONIZA-<versão>-instalador.exe` (o workflow já instalou e testou o programa num Windows limpo).

Localmente:

```powershell
pip install -e ".[ui,ocr,build]"
python scripts/build_windows.py                       # dist\PADRONIZA\PADRONIZA.exe
dist\PADRONIZA\PADRONIZA.exe --smoke-test --smoke-output autoteste.txt
iscc /DAppVersion=0.10.1 installer\padroniza.iss      # Inno Setup 6 → dist\installer
```

O instalador é por usuário (não pede administrador). Os dados ficam em `%LOCALAPPDATA%\PADRONIZA` e são preservados ao desinstalar.

## Documentação

- **[Manual do usuário](docs/MANUAL_DO_USUARIO.md)** (também na Ajuda do programa, tecla F1)
- [Visão do Produto](docs/VISION.md)
- [Requisitos](docs/REQUIREMENTS.md)
- [Arquitetura](docs/ARCHITECTURE.md)
- [Integridade de Dados](docs/DATA_INTEGRITY.md)
- [Formatos de Importação](docs/IMPORT_FORMATS.md)
- [Formatos de Exportação](docs/EXPORT_FORMATS.md)
- [Banco de Dados](docs/DATABASE.md)
- [Diretrizes de UI](docs/UI_GUIDELINES.md)
- [Estratégia de Testes](docs/TEST_STRATEGY.md)
- [Roadmap](docs/ROADMAP.md)
