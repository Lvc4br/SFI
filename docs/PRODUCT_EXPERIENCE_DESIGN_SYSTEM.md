# SFI — Product Experience & Visual Design System

**Status:** baseline design and usability direction; Web implementation started.  
**Scope:** Web first; interaction and visual contracts should later be shared by Desktop and Mobile.

## Product ambition

The SFI should feel like a trustworthy financial command center, not a collection of disconnected CRUD screens. The target is to make common financial tasks faster and clearer than conventional banking dashboards while remaining transparent about what is calculated, imported, estimated, or manually confirmed.

This is a product-quality target, not a claim that the current release is already more reliable than a bank's internal systems.

## Experience principles

1. **Clarity before density.** Show the user's current position, upcoming obligations, unusual changes, and next useful action before secondary detail.
2. **Progressive disclosure.** Keep the default view approachable; expose filters, reconciliation evidence, accounting basis, and advanced controls when needed.
3. **One obvious next action.** Each empty state and major workspace should explain what is missing and offer a relevant next step.
4. **No silent financial mutation.** Imports, document extraction, suggestions, and AI output remain proposals until the user confirms them.
5. **Explain every important number.** Distinguish balance, period cash flow, historical vs adjusted reporting, estimates, stale quotes, and pending reconciliation.
6. **Fast repeated workflows.** Optimize add transaction, transfer, search/filter, reconcile, review import, and monthly budget checks.
7. **Privacy as a first-class interaction.** Mask balances on demand, avoid sensitive data in notifications/logs, and make account/session state legible.
8. **Accessible by default.** Keyboard support, visible focus, semantic labels, readable contrast, reduced motion, and touch targets around 44px.
9. **Responsive without feature loss.** Mobile navigation must expose every primary destination; dense tables become readable stacked rows, not clipped desktop layouts.
10. **Honest system state.** Loading, offline, stale data, partial failure, and successful sync must be distinct states.

## Navigation model

Primary destinations:
- Início: overview, alerts, cash position, upcoming activity, quick actions.
- Movimentações: searchable ledger, filters, detail, import and reconciliation status.
- Cartões: cards, invoices, due dates, registered credit limits, invoice balances and payment history. Show available credit only when the backend contract accounts for all pending authorizations and purchases.
- Patrimônio: assets, liabilities, net worth and investment information.
- Conciliação: imported statement lines, match suggestions, evidence and human confirmation.
- Economia: official indicators, source/date and context.
- Planejar: budgets, recurring entries, goals and cash-flow forecast.
- Perfil: accounts, categories, security, privacy and preferences.

Mobile must retain access to all eight destinations. If space is constrained, use a scrollable/tab-overflow pattern or a "Mais" destination; never silently omit a route.

## Dashboard hierarchy

Recommended order:
1. Period selector and last-updated/sync state.
2. Total available balance, with mask control and clear definition.
3. Cash-flow summary: income, expenses, net result.
4. Upcoming bills/recurrences and budget alerts (only when supported by real data).
5. Spending distribution and account balances.
6. Recent transactions with direct detail and "see all".
7. Contextual quick actions.

Avoid presenting a large decorative balance panel as the only focal point. A dashboard should answer: "How much do I have?", "What changed?", "What is coming?", and "What needs attention?"

## Core task flows and acceptance targets

| Flow | Expected experience | Acceptance evidence |
|---|---|---|
| Register a transaction | Open form, choose type, amount, description, date, account and optional category; clear confirmation | Keyboard-friendly flow, field validation, idempotency, no duplicate submission |
| Find a transaction | Search and filter by period, account, category, type and amount where supported | Query state is visible, filters can be cleared, pagination remains correct |
| Reconcile a statement | Import → inspect rows → review suggested matches → confirm or ignore | No automatic ledger mutation for uncertain matches; full provenance |
| Review a fiscal document | Upload → parse in isolation → show confidence and source fields → user confirms | No transaction or balance change before explicit confirmation |
| Plan a month | Set budget → compare actual and projected spending → see remaining amount | Explain period, currency and calculation basis |
| Understand investments | See manual position, events, source, date and quote freshness | No implied live quote where no approved provider exists |

## Visual language

- **Brand:** calm, precise, contemporary financial technology; deep forest green as the trust anchor, warm neutral surfaces, restrained semantic colors.
- **Typography:** Manrope for display/section headings; DM Sans for interface and data.
- **Data:** tabular numerals, aligned amounts, consistent BRL formatting, clear positive/negative/pending semantics.
- **Surfaces:** restrained borders, moderate radius, subtle elevation only for interactive layers.
- **Motion:** short and purposeful; honor reduced-motion preferences.
- **Charts:** label values and periods; do not rely on color alone; include text alternatives.
- **Dark mode:** preserve semantic contrast and distinguish muted text from disabled content.

## Design tokens

The Web stylesheet now defines a refined token layer for background, surfaces, text, muted text, borders, primary action, focus ring, shadows and radii. Component-specific styles should consume these tokens rather than introducing arbitrary hex values.

## Competitive benchmark dimensions

Compare SFI against consumer banking and personal-finance products on:
- Time to complete common tasks.
- Clarity of balances and cash-flow explanations.
- Search, filters and transaction history.
- Budgeting, recurring payments and forecast comprehension.
- Import/reconciliation transparency.
- Accessibility and mobile ergonomics.
- Privacy controls and session clarity.
- Reliability, recoverability and auditability.

Do not copy competitor branding or claim feature parity without evidence. Benchmark screenshots and task tests should be recorded with date, product/version, region and tested flow.

## Implementation sequence

### UX foundation — in progress
- Refine design tokens and core visual hierarchy.
- Improve responsive density and touch affordances.
- Ensure every navigation destination remains reachable on mobile.
- Add a documented design and interaction contract.

### Daily-use workflows
- Dashboard attention area: upcoming items, budget warnings and stale/failed sync indicators, only where supported by backend data.
- Transaction workflow: keyboard shortcuts only where discoverable, sensible defaults, draft preservation and duplicate-submit protection.
- Search and filtering: date range, amount range, saved filters and clear filter chips.
- Reconciliation workspace: confidence/evidence explanation and explicit confirm/reject actions.

### Product depth
- Guided onboarding with progressive setup and sample/demo data clearly separated from real financial records.
- Goals and budget progress with projections labeled as estimates.
- Data export, privacy controls and account lifecycle.
- Consistent design system packages for Web/Desktop/Mobile.

### Validation
- Usability tests with beginner and experienced users.
- Measure task completion time, error rate, abandonment and comprehension.
- Keyboard-only and screen-reader checks.
- Mobile viewport and zoom testing.
- Visual regression and browser E2E once GitHub Actions credits return.
- Do not call the experience competitive or release-ready until the above evidence is collected.

## Current implementation note

The initial Web visual refinement is appended as a token-driven layer in apps/web/src/styles.css. This changes the visual hierarchy and responsive presentation without changing financial calculations or API contracts. The implementation must still be built and tested locally/CI; GitHub Actions are temporarily unavailable due to exhausted credits until January 2027. No production migration, deployment, or paid resource was started.


## Competitive benchmark snapshot — Brazil (12/12/2026)

This is a product-feature benchmark from public descriptions, not a visual teardown or a claim of equivalent implementation quality.

### Observed patterns worth adopting

- **Mobills:** public product materials emphasize a customizable dashboard, combined accounts/cards, budgets, goals, dynamic reports, cash-flow monitoring and alerts. SFI should go beyond a static summary by allowing users to prioritize dashboard cards and by turning budget/forecast data into actionable attention items. Sources: [Mobills product page](https://www.mobills.com.br/sebraeconnect/?trk=article-ssr-frontend-pulse_little-text-block), [Mobills Google Play listing](https://play.google.com/store/apps/details/?hl=pt-BR&id=br.com.gerenciadorfinanceiro.controller).
- **Nubank:** the Payment Assistant organizes bills, due-date alerts and reminders; its subscription manager surfaces recurring charges, values and upcoming billing forecasts. SFI should make recurring commitments and upcoming cash impact visible without pretending to pay or connect to banks. Sources: [Nubank Payment Assistant](https://nubank.com.br/nu/conta/assistente-de-pagamentos), [Nubank subscription manager announcement](https://nu.com/pt/sala-de-imprensa/consumidores/nubank-lanca-gerenciador-de-assinaturas-para-auxiliar-no-controle-de-cobrancas-recorrentes).
- **Organizze:** its public app description highlights account/card consolidation, recurring entries, category budgets and future cash-balance projections. SFI already has recurring entries and a 30-day forecast; the next step is to improve forecast explanation, period navigation and the link between upcoming commitments and budgets. Source: [Organizze Google Play listing](https://play.google.com/store/apps/details?gl=pt&hl=pt&id=com.organizze.android).

### Product implications for SFI

1. **Personalizable command center:** let the user reorder or hide dashboard modules, with a sensible default and no loss of critical warnings.
2. **Upcoming commitments:** expand from a short list to a timeline with due date, account, recurrence, status and expected impact; distinguish scheduled estimates from confirmed transactions.
3. **Budget intelligence:** show category thresholds, remaining amount, projected overrun and a route to the underlying transactions. Never label a forecast as a real balance.
4. **Cash-flow navigation:** add selectable periods and comparisons (current vs previous period) while preserving the existing historical/adjusted treatment of reversals.
5. **Recurring-charge review:** identify repeated descriptions and recurring commitments only as suggestions until the user confirms; do not infer subscriptions as fact.
6. **Transparent data acquisition:** clearly show whether each item was entered manually, imported from a file, or obtained through a future consented bank connection.

### What this means for the current release

The current PR adds the first layer: upcoming recurring commitments and budget-threshold attention. It does **not** yet implement dashboard customization, Open Finance, bank alerts, automatic subscription detection, or push notifications. Those require separate scope, consent/security review and evidence. The SFI should compete on clarity, breadth and user control rather than claiming bank connectivity it does not have.

### Reporting-period semantics

The dashboard period selector filters the selected month's income, expenses, net flow, category spending and budget view. The available account balance remains the current balance returned by the account-balance service, independent of the historical report period, and is labeled as current. Upcoming recurring commitments remain a forward-looking 30-day forecast from today. These three time contexts must never be visually conflated.

### Period comparison behavior — implemented in PR #136

The dashboard now requests the immediately preceding calendar month using the same reporting basis as the selected period. It compares income, expenses and net flow, and shows a percentage only when the previous period has a non-zero comparison base. When no base exists, it labels the comparison rather than displaying an infinite or misleading percentage. The comparison is informational and does not change balances or financial records. The additional summary request increases dashboard read traffic and should be observed during performance validation.

### Transaction search — advanced filters implemented in PR #136

The transaction history now exposes date range and minimum/maximum amount filters in addition to text, type, account and category. The Web client sends these values to the existing server-side pagination endpoint (`start_at`, `end_at`, `min_amount`, `max_amount`), so filtering applies across the full result set rather than only the first page. Validation prevents reversed date ranges and invalid amount ranges; pagination retains the active query, and clearing filters resets all fields. Date boundaries are converted to timezone-aware ISO timestamps in the browser's local timezone. This behavior still requires timezone-specific automated tests and browser validation.

### Reconciliation review — implemented in PR #136

The reconciliation workspace now communicates the automatic-candidate rules before confirmation: same account, exact amount, same transaction type and a maximum three-day date window. Each candidate displays the date difference to make the evidence easier to inspect. Candidate lookup has a loading state and an explicit no-candidate state; matching remains a deliberate human confirmation and does not happen automatically. The workspace also displays a completion percentage and matched/total count, with ignored items explicitly excluded from the matched numerator. These are presentation improvements over existing API behavior; no matching rules or financial records were changed. Browser and accessibility validation remain pending.

The reconciliation import form also performs a client-side preflight for the supported CSV/OFX/XLSX extensions and the existing 2 MiB limit before reading or uploading the file. The server remains authoritative for content parsing and the 5,000-row limit.


## Visual redesign — 12/12/2026
A premium fintech visual pass was added to `apps/web/src/styles.css` on the PR branch:
- Refined forest-green navigation sidebar with clearer active/hover states.
- Rebalanced light/dark semantic tokens and focus treatment.
- Reworked balance hero, metric cards, comparison, upcoming commitments, budget attention, insights and transaction surfaces.
- Improved numeric typography, density, borders, elevation and interaction feedback.
- Responsive refinements preserve the existing mobile navigation and stack analytical cards on narrow screens.
This is a CSS-only presentation pass: it does not change API contracts, financial calculations, permissions or persisted data. It has not yet been browser-rendered or visually regression-tested; GitHub Actions remain paused until January 2027 due to exhausted credits.


### Dashboard — contexto operacional visível
O painel principal substitui a ilustração abstrata lateral do cartão de saldo por um resumo com dados reais já carregados:
- quantidade de contas cadastradas na sessão;
- período efetivamente selecionado para os relatórios;
- critério de estorno ativo (histórico ou ajustado).
O resumo não calcula nem apresenta um saldo novo; reforça o contexto dos indicadores existentes. Em telas estreitas, os dados passam para uma composição horizontal/empilhada sem esconder o saldo principal.


### Comparação visual de fluxo de caixa
A comparação mensal também apresenta barras proporcionais para entradas, saídas e resultado, usando exclusivamente os totais retornados pela API para o período selecionado e o mês anterior. Cada linha mostra os dois valores numéricos e as barras têm legenda explícita; a escala é relativa dentro de cada indicador, não entre indicadores. Valores negativos de resultado são dimensionados pela magnitude, enquanto o sinal permanece visível no valor monetário. O gráfico é complementar à tabela de comparação e não altera cálculos.


### Área patrimonial — hierarquia visual e controles
A área patrimonial recebeu refinamento visual de apresentação no mesmo sistema semântico da Web:
- cartões de patrimônio líquido destacam valor por moeda e mantêm ativos/passivos como contexto secundário;
- formulários de dívidas, metas e avaliações usam rótulos, campos, foco e espaçamento consistentes;
- listas de dívidas e metas têm separação visual mais clara, com controles de pagamento/aporte responsivos;
- barras de progresso das metas ficam mais legíveis e mantêm semântica de progresso acessível;
- a composição adapta os indicadores para duas colunas em telas pequenas e uma coluna em larguras muito estreitas.
Nenhuma fórmula patrimonial, taxa, cotação, movimentação ou contrato de API foi alterado. Valores de bens continuam avaliações manuais e aportes continuam registros de progresso, não transferências bancárias. A mudança é CSS e ainda depende de build, teste de acessibilidade e validação visual em navegador, indisponíveis nesta pausa de CI.


### Cartões e faturas — leitura de ciclo e estados
A área de cartões recebeu refinamento visual para separar cadastro, seleção de cartão, compra parcelada e revisão de faturas:
- cartão selecionado tem estado visual inequívoco e foco/hover consistentes;
- totais da fatura destacam total, pago e pendente sem esconder os valores;
- estados de fatura aberta, parcialmente paga, quitada e vencida ganham contraste sem depender apenas de texto;
- campos de compra e pagamento usam o mesmo padrão de foco e densidade dos demais formulários;
- layout de cartões, compras e faturas se adapta a telas menores.
A mudança é de apresentação: não altera cálculo de fatura, distribuição de parcelas, pagamento, transferências ou criação de despesas. A confirmação e o envio continuam usando os fluxos de API existentes. Build, testes e validação visual permanecem pendentes durante a pausa de CI.


### Histórico de movimentações — retorno dos filtros e leitura dos resultados
O histórico agora comunica melhor a relação entre filtros aplicados e registros carregados:
- resumo acessível informa quantos registros estão visíveis em relação ao total retornado pela consulta;
- estado de atualização e carregamento de páginas adicionais fica explícito;
- indicação de fim dos resultados evita confundir a lista carregada com uma lista ainda paginável;
- filtros, busca e ações têm hierarquia visual mais clara em desktop e mobile;
- linhas de movimentação reforçam leitura de descrição, conta/categoria/data e valor, com estados sutis de foco e hover.
O resumo usa os estados e contagens já existentes na tela; não realiza cálculos financeiros nem altera paginação, filtros ou persistência. A importação CSV mantém validações e limites existentes. Build, typecheck, testes e renderização em navegador continuam pendentes enquanto Actions estiver indisponível.


### Conciliação bancária — progresso correto e seleção de extrato
A revisão de extratos recebeu duas melhorias funcionais de apresentação:
- o percentual de conciliação agora usa como denominador apenas lançamentos conciliáveis, calculados por total_entries menos ignored, excluindo ignorados do universo de progresso;
- a barra expõe o mesmo universo por meio dos atributos acessíveis de progresso, inclusive quando todos os registros foram ignorados;
- o arquivo selecionado é identificado antes do envio, com nome e tamanho em KiB e aviso quando ultrapassa 2 MiB;
- escolher outro arquivo limpa mensagens antigas de sucesso/erro para não confundir o estado atual com uma tentativa anterior.
A alteração não concilia automaticamente, não cria transações e não muda os critérios de correspondência ou os valores do extrato. Build, testes e validação visual continuam pendentes.


A lista de lançamentos da conciliação também apresenta estado de carregamento ao trocar conta ou filtro, evitando mostrar temporariamente uma lista vazia como se fosse um resultado definitivo. O estado de carregamento é separado do estado vazio real; erros continuam apresentados como alerta.


### Importação de extratos — concorrência e feedback
A tela de conciliação agora protege o fluxo contra mudanças de estado durante operações assíncronas:
- cada atualização da lista recebe uma sequência; respostas antigas são descartadas quando uma consulta mais recente já começou, evitando que uma troca rápida de conta/filtro faça dados antigos sobrescreverem os atuais;
- o indicador de carregamento só é encerrado pela consulta mais recente;
- conta e seletor de arquivo ficam bloqueados durante o envio, e o envio usa uma captura estável da conta/arquivo escolhidos;
- o resultado informa total de linhas lidas, lançamentos novos e linhas ignoradas por duplicidade;
- a busca de correspondências fica desabilitada enquanto a mesma busca está em andamento, evitando requisições duplicadas por clique repetido.
Essas mudanças não alteram os parsers, a regra de idempotência, os limites do servidor ou a confirmação humana. Validação automatizada e visual ainda pendente.


O feedback de falha também distingue gravação de atualização da interface: se a importação, conciliação ou alteração de status foi confirmada pela API, mas a consulta subsequente falhar, a tela informa que a operação foi salva e orienta atualizar a lista. Isso evita comunicar incorretamente que a operação financeira falhou quando apenas a atualização visual não foi concluída.

### Dashboard — proteção contra respostas assíncronas obsoletas
A carga agregada do dashboard agora usa um contador monotônico de requisições. Quando o usuário troca o período ou o critério de estorno enquanto uma carga anterior ainda está em andamento, apenas a requisição mais recente pode publicar dados, erro ou encerrar o estado de sincronização. Isso impede que uma resposta antiga sobrescreva os indicadores do período recém-selecionado ou faça a interface aparentar estar sincronizada enquanto uma consulta mais nova ainda está ativa. A proteção cobre as cargas disparadas pelo seletor e pelas operações que recarregam o dashboard. A lógica ainda precisa de teste automatizado com respostas fora de ordem e validação no navegador.

### Cartões e patrimônio — confirmação de gravação independente da atualização visual
Os fluxos de cadastro de cartão, compra, pagamento de fatura e operações patrimoniais agora separam a confirmação da gravação na API da atualização posterior das listas/saldos. Se a API confirmar a operação e uma consulta de atualização falhar, a interface preserva a mensagem de sucesso e apresenta um aviso específico para atualizar os dados; não informa incorretamente que a operação financeira falhou. Se a própria gravação falhar, continua apresentando o erro original. Não há alteração dos cálculos, contratos ou registros financeiros. Testes automatizados de falha de refresh e validação de interface ainda pendentes.

### Cartões — proteção ao alternar entre cartões
A consulta de faturas agora usa sequência de requisição e só publica a resposta correspondente à seleção mais recente. Ao alternar rapidamente entre cartões, uma resposta atrasada do cartão anterior não pode substituir a lista do cartão atualmente selecionado; a lista também é limpa durante a nova consulta para não misturar ciclos. A validação com respostas fora de ordem ainda precisa ser automatizada e executada no navegador.

### Request concurrency — movement history

The movement-history Web flow uses a monotonically increasing request sequence to prevent stale filter, clear-filter, and pagination responses from replacing newer results. Dashboard reloads invalidate pending movement-history requests; invalid filter input is validated before a new request sequence is issued so an older request cannot leave the loading indicator stuck. This protects client state only and does not alter API or financial data. Automated component/browser coverage remains pending.


## Forecast totals — 30-day commitments

The dashboard now displays the API's authoritative 30-day forecast totals by currency, including expected income, expected expenses and projected net amount. It derives only the commitment count from the complete occurrence payload, while the adjacent list remains a short chronological preview (up to four items). The UI labels these figures as estimates and keeps them separate from confirmed account balances and ledger transactions. Empty forecasts show no aggregate card. This is a presentation of existing forecast data; it does not create transactions, change balances, or infer commitments beyond active recurrence records.

Validation note: this change has not yet been built or exercised in browser tests because GitHub Actions credits remain unavailable until January 2027. Verify mixed currencies, income-only/expense-only periods, empty forecasts, mobile layout and consistency against the raw forecast response when local validation is available.


## Selected-period budget health overview

The dashboard consolidates the budgets returned for the selected reporting period, grouped by currency. Each currency card shows the number of budget categories, total limit, spent amount, remaining amount, and aggregate utilization (sum of spent divided by sum of limits). Progress is visually capped at 100% while the displayed utilization and remaining amount retain the actual values, so overspending is not hidden. Categories at or above the warning thresholds receive distinct visual treatment; categories beyond their limit are also counted. The view links to the planning workspace and does not change budget calculations or ledger data.

The aggregate is meaningful only across budgets in the same currency; currencies are never combined. A period with no configured budgets shows no summary card. The budget API calculates spending from confirmed expense transactions while excluding reversed originals and transfer-related records; this budget basis is independent of the dashboard's historical/adjusted report toggle. The overview preserves that API-defined basis and does not recalculate it. Validation still required: zero-limit handling, multi-currency data, and responsive rendering. Automated CI/browser validation is deferred until GitHub Actions credits return in January 2027.


### Planejamento integrado — orçamento e compromissos (continuidade)

A área Planejar agora começa com dois painéis deliberadamente separados por horizonte e natureza dos dados:

- **Orçamento do período selecionado:** agrega por moeda os limites cadastrados, despesas confirmadas, valor restante e categorias acima do limite. Usa os totais já retornados pela API de orçamento; não recalcula transações nem mistura moedas.
- **Compromissos dos próximos 30 dias:** agrega por moeda entradas, saídas, resultado estimado e quantidade de ocorrências provenientes das recorrências ativas. Continua sendo previsão, não saldo disponível nem lançamento confirmado.

A tela de previsão também passou a apresentar todas as moedas retornadas pela API, em vez de exibir somente BRL. O mapeamento da interface foi alinhado aos nomes reais do contrato (income_total, expense_total, net_flow), com aliases explícitos para os componentes visuais. Isso corrige a divergência que fazia os cartões do dashboard lerem propriedades inexistentes (income, expense, net) no objeto original.

A apresentação é responsiva e mantém os contextos separados: orçamento segue o mês/período escolhido; previsão segue a janela móvel de 30 dias a partir da data atual; saldo atual continua vindo do serviço de saldos. Não há nova regra financeira, alteração de API, migration, gravação de transação, execução de pagamento ou integração bancária.

**Validação pendente:** build/typecheck, testes de unidade e browser, conferência de múltiplas moedas, ausência de recorrências e períodos sem orçamento. GitHub Actions continuam pausadas até o retorno dos créditos em janeiro de 2027; nenhum workflow foi iniciado nesta alteração.


## Implementation record — Fintech Experience iteration 1

- The Web shell now uses a consolidated forest-green fintech palette, clearer surface hierarchy, refined dashboard balance panel, consistent interaction states, and stronger responsive spacing.
- Desktop navigation receives clearer active states and more consistent sizing.
- Mobile navigation exposes four frequent destinations directly and groups the remaining four under an accessible **Mais** menu. The menu reports its expanded state, exposes its controlled region, closes after destination selection, and respects the device safe area.
- The change is presentation/navigation only: it does not alter financial calculations, API contracts, persistence, or account data.
- A focused contract test protects the mobile navigation split and safe-area styling.
- Validation still required: Web build, unit tests, browser E2E, visual review at narrow/mobile/tablet/desktop widths, keyboard-only operation, screen-reader announcement, dark theme contrast, and WebView2 rendering. No claim of visual parity or superiority over banking apps is made before those checks.


## Implementation record — Fintech Experience iteration 2

### Dashboard: action hierarchy and truthful states

- Added a compact quick-action layer for new expenses, new income and account-to-account transfers. Transfers remain disabled until at least two non-credit accounts exist; the action opens the existing confirmation form and does not execute silently.
- Dashboard balances and period metrics now render an em dash until the summary API has supplied data. This avoids presenting a transient loading state as a genuine zero balance or zero activity.
- Added a first-budget guidance panel only after the summary has loaded and the selected period has no budgets. The action routes to the existing budget form when categories exist, or to category creation otherwise.
- The new empty-state panel is responsive and has a dedicated dark-theme treatment. No new API, dependency, financial calculation, persistence rule or data mutation was introduced.

### Product/design audit — next gates

1. **Dashboard comprehension:** validate that users can distinguish current account balance, selected-period cash flow, and 30-day forecast without reading explanatory footnotes. These are different time horizons and must never be visually merged.
2. **Currency integrity:** the headline balance and spending breakdown currently emphasize BRL, while forecast and budget panels group by currency. The interface must make this scope explicit and provide a multi-currency account view before any global-total claim.
3. **Loading and failure:** verify first load, slow network, partial API failure, retry, empty accounts, empty categories, empty budgets, and no recurring commitments. Never substitute zero for unknown data.
4. **Responsive behavior:** inspect 320/360/390 px phones, tablet widths, desktop and Windows WebView2. Check overflow, sticky navigation, safe areas, dialogs and long currency values.
5. **Accessibility:** keyboard order, visible focus, menu dismissal, screen-reader labels, progress semantics, contrast in both themes, and reduced-motion behavior.
6. **Trust and financial safety:** keep forecast values labelled as estimates; keep transfers distinct from income/expense; require explicit confirmation for every write; never use fabricated sample figures in production views.
7. **Release readiness:** run web build/typecheck, all unit tests and browser E2E on the PR head; perform authenticated manual QA against isolated test data; separately validate API, desktop packaging/signing, backup/restore and operational monitoring.

The quick-action and empty-budget changes are implementation work, not a claim that the dashboard has passed visual QA or is ready for release.


### Dashboard — transparência do escopo monetário

O saldo em destaque é um total em BRL e exclui contas de crédito e contas de caixa em outras moedas. Quando houver contas não-credito em moedas diferentes de BRL, o dashboard informa explicitamente quantas ficaram fora do total. Isso evita sugerir conversão cambial ou consolidação de moedas que a aplicação ainda não oferece. Os saldos por moeda permanecem consultáveis nos dados de conta; não há taxa de câmbio inferida nem soma entre moedas. O aviso é contextual e desaparece quando não existem contas de caixa fora de BRL.

Validação pendente: conferir a contagem com carteiras multi-moeda e contas de crédito em moeda estrangeira, além de revisar a quebra de linha em telas de 320 px e tema escuro.


### Dashboard — próximos compromissos

A página inicial passa a apresentar até quatro ocorrências futuras retornadas pelo forecast existente, somente quando a resposta de previsão está disponível e há ocorrências. Cada item mantém descrição, data, conta, moeda e sinal conforme o tipo. A interface declara que os itens vêm de recorrências ativas e ainda não são lançamentos realizados; não estima saldo final nem duplica esses eventos no histórico. O acesso ao planejamento continua disponível para consultar a previsão completa. O bloco é responsivo e não aparece quando não há dados de forecast ou compromissos.


### Cartões — resumo financeiro sem inferir limite disponível

A área de cartões apresenta um resumo do cartão selecionado com três grandezas separadas: limite cadastrado, soma pendente nas faturas retornadas pela API e soma já paga nessas faturas. Os valores de fatura são agregados somente a partir dos registros recebidos; a interface não subtrai a dívida do limite nem chama o resultado de “limite disponível”, pois o contrato atual não confirma compras ainda não faturadas, autorizações pendentes ou a semântica de utilização total do limite. O resumo é ocultado durante a atualização das faturas e a tela comunica explicitamente o carregamento. A moeda vem da conta vinculada ao cartão. Nenhum cálculo de crédito, endpoint, dado persistido ou fluxo de pagamento foi alterado.

Validação pendente: build/typecheck, teste automatizado do agregado e renderização responsiva; conferir a semântica de completude da lista de faturas no contrato da API antes de qualquer indicador de limite disponível.


### Movimentações — atomicidade entre filtros e paginação

A aplicação dos filtros só atualiza os parâmetros usados pela paginação depois que a API retorna a primeira página com sucesso. Da mesma forma, “Limpar filtros” só limpa os controles e o estado de consulta ativa depois que a página sem filtros foi carregada. Se a requisição falhar ou uma resposta antiga chegar fora de ordem, a consulta anterior permanece coerente e a paginação não passa a buscar páginas com parâmetros que não correspondem aos itens exibidos. A alteração não muda o contrato da API nem os critérios financeiros; protege apenas a consistência do estado de interface.

Teste de contrato adicionado para assegurar a ordem das atualizações e o comportamento esperado em falhas. Execução real do conjunto de testes e validação E2E continuam pendentes.
