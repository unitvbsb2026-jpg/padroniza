# Visão do Produto — PADRONIZA

## Propósito
O **PADRONIZA — Sistema de Editoração e Padronização Documental** é um software profissional para importação, organização, padronização visual, editoração, auditoria de integridade e publicação de documentos oficiais, com foco inicial em tabelas, planilhas e resultados de concursos públicos.

## Problema que Resolve
Bancas organizadoras, departamentos administrativos e equipes de publicação frequentemente gastam horas formatando manualmente planilhas de resultados em Word/Excel/PDF, correndo alto risco de erros humanos graves (perda de zeros à esquerda em inscrições, arredondamento de notas, exclusão acidental de linhas, desalinhamento de cabeçalhos e rodapés, divergências de paginação).

## Proposta de Valor
- **Fluxo padronizado e seguro** do arquivo bruto ao documento final publicado.
- **Integridade auditável de ponta a ponta** com hash SHA-256, preservação bruta e conferência real do arquivo exportado.
- **Editoração documental completa** (não apenas formatação de planilha): cabeçalhos institucionais, rodapés dinâmicos, múltiplas tabelas, anexos, legendas, paginação profissional e pré-visualização fiel ao PDF final.
- **Modelos reutilizáveis agnósticos a schema** — começando por `CRUZETA_IDIB_RESULTADOS_V1`, adaptável a qualquer conjunto de colunas.
- **100% offline no desktop Windows**, com núcleo preparado para futura versão web via FastAPI.

## Público-Alvo
- Bancas organizadoras de concursos públicos e processos seletivos.
- Setores de publicação e homologação de resultados.
- Departamentos administrativos e jurídicos que publicam listagens oficiais.
- Profissionais de editoração que padronizam grandes volumes de tabelas e relatórios.

## Fluxo Principal do Usuário
1. Criar um projeto.
2. Importar um ou mais arquivos.
3. Identificar e interpretar a estrutura de dados.
4. Conferir os dados importados e eventuais alertas.
5. Selecionar um modelo visual (ou personalizar).
6. Configurar cabeçalho institucional.
7. Configurar rodapé com variáveis dinâmicas.
8. Configurar aparência e layout das tabelas.
9. Configurar página, margens e paginação.
10. Visualizar o documento em tempo real (fiel ao motor PDF).
11. Executar auditoria de integridade.
12. Exportar (PDF, DOCX e/ou XLSX) com conferência pós-exportação.

## Princípios Não Negociáveis
1. Integridade acima de conveniência ou velocidade.
2. Nenhuma alteração silenciosa em dados.
3. Funcionamento local/offline sem envio de dados externos.
4. Fidelidade visual entre pré-visualização e PDF exportado.
5. Separação clara entre domínio, persistência, renderização e interface.
