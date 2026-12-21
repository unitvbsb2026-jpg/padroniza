# Diretrizes de Interface e UX — PADRONIZA

## 1. Direção Visual
Aparência de software comercial moderno, limpo e confiável — evitando o visual padrão datado de aplicativos desktop genéricos.

### Tokens de Tema (Centralizados em `src/padroniza/ui/themes/`)

| Token | Tema Claro (Padrão) | Tema Escuro (Proposta) | Uso |
|---|---|---|---|
| `brand.navy` | `#172C46` | `#0F1D2E` | Menu lateral e destaques institucionais |
| `brand.primary` | `#3985D6` | `#4C96E6` | Botões primários, item ativo, foco |
| `bg.app` | `#F4F6F9` | `#121821` | Fundo da área principal |
| `bg.surface` | `#FFFFFF` | `#1A222E` | Cards, painéis, barra superior |
| `border.subtle` | `#DCE2E9` | `#2B3646` | Bordas discretas e divisórias |
| `text.primary` | `#253247` | `#E6ECF2` | Títulos e texto principal |
| `text.muted` | `#64748B` | `#94A3B8` | Labels secundários e legendas |
| `status.success` | `#26966B` | `#34B281` | Integridade aprovada / salvo |
| `status.warning` | `#C78A1F` | `#E0A338` | Ressalvas / alertas de importação |
| `status.error` | `#D84A4A` | `#E56565` | Divergência crítica / reprovado |

## 2. Estrutura da Janela Principal
- **Menu lateral fixo/recolhível** (ícone + rótulo):
  1. Dashboard
  2. Projetos
  3. Importar arquivos
  4. Editor documental
  5. Modelos
  6. Histórico
  7. Auditoria
  8. Configurações
- **Barra superior:** nome do projeto atual, indicador de status de salvamento, notificações/alertas, ajuda e preferências rápidas (incluindo alternância de tema).
- **Área principal:** `QStackedWidget` com páginas modulares, cards informativos, tabelas/grades virtuais, painel de propriedades contextual e indicadores discretos de progresso em segundo plano.

## 3. Componentes Reutilizáveis (`src/padroniza/ui/widgets/`)
- `MetricCard` — indicador numérico com ícone e tendência/status.
- `StatusBadge` — selo colorido (`Aprovado`, `Com ressalvas`, `Reprovado`, `Editado`, `Duplicado`).
- `EmptyState` — tela vazia instrutiva com ação primária clara.
- `ProgressOverlay` / `JobStatusBar` — progresso de tarefas em segundo plano com botão de cancelamento seguro.
- `VirtualDataGrid` — baseado em `QTableView` + `QAbstractTableModel` paginado (nunca `QTableWidget` para grandes volumes).
- `PdfPreviewWidget` — renderização fiel via PyMuPDF com miniaturas, zoom, ajustar à largura/página, navegação e guias de margem/quebra.
- `PropertyPanel` — painel lateral contextual para edição visual de tabelas, colunas, células, cabeçalho e rodapé.

## 4. Diretrizes de Usabilidade e Integridade na UI
- Distinguir visualmente (ícone/borda/badge) dados **originais**, dados **editados manualmente**, células **vazias** e linhas **duplicadas**.
- Nenhuma ação destrutiva sem confirmação explícita explicando o impacto.
- A interface nunca deve congelar durante importação, paginação, exportação ou auditoria.
- Todos os botões e ações devem ter implementação real (ou não devem aparecer como prontos).
- Atalhos de teclado padrão (`Ctrl+N`, `Ctrl+O`, `Ctrl+S`, `Ctrl+Z` onde aplicável, `Ctrl+F` na grade, `Ctrl++`/`Ctrl+-` no preview).
- Tipografia limpa (ex.: `Segoe UI` no Windows com fallback seguro), espaçamento em grade de 8px e ícones SVG consistentes em linha.
