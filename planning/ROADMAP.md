# Roadmap do SFI

Roadmap orientado a entregáveis e critérios de saída, sem datas artificiais.

## Fase 0 — Descoberta e validação
Requisitos priorizados, jornadas, protótipos, provas de conceito Neon/Tauri/Expo, avaliação OCR/XML e estimativa de custos. **Saída:** riscos críticos identificados e arquitetura aprovada.

## Fase 1 — Fundação
Monorepo, padrões, CI, ambientes, autenticação, FastAPI, Neon, migrações, design system, logs, auditoria e OpenAPI. **Progresso:** fundação e CI operacionais; autorização por proprietário implementada no núcleo revisado. RLS está habilitado e forçado nas 13 tabelas multiusuário, com contexto transacional, papel runtime `sfi_runtime` e readiness fail-closed integrados na `main`. No Neon `sfi-development/development`, migrations até `0013_rate_limit_buckets`, políticas RLS e papel runtime foram provisionados e verificados. Testes PostgreSQL validam isolamento entre tenants e reutilização de sessão. **Pendências para saída:** comprovar a execução da API hospedada com o papel runtime, validar IP real atrás do proxy escolhido e configurar/testar SMTP real. **Saída:** usuário autenticado, dados isolados por API e banco, e build funcionando.

## Fase 2 — Núcleo financeiro
Contas, categorias, receitas/despesas, transferências, orçamento, fluxo de caixa, dashboard e importação CSV. **Progresso:** autenticação, contas, categorias, movimentações, saldos, resumo, orçamentos mensais, transferências, histórico, estornos individuais e pareados, recorrências e previsão de fluxo de caixa integrados. Resumos e orçamentos respeitam fuso IANA; relatórios oferecem visão histórica e ajustada; operações financeiras críticas têm retries idempotentes. CI da integração #59 e da importação CSV (#60) aprovada: testes da API, web, PostgreSQL, Browser Session E2E e CodeQL. A PR #60 foi integrada à `main`. **Progresso adicional:** dashboard recebeu cartões visuais para distribuição de despesas por categoria e saldos por conta (BRL), com estados vazios, barras acessíveis e layout responsivo; ver Fase 2.8. **Progresso adicional:** endpoint e interface de importação CSV genérica foram integrados à `main`, com validação de propriedade, parsing de decimal brasileiro, idempotência e commit atômico. **Pendências:** mapeamento automático de contas/colunas bancárias, conciliação bancária, importação de extratos com formatos específicos, séries históricas/comparação entre períodos, suporte visual a múltiplas moedas e auditoria visual completa. **Saída:** testes de domínio e integração aprovados e saldos reconciliáveis.

## Fase 3 — Educação e calculadoras
Cursos, aulas, glossário, progresso, motor financeiro, calculadoras e avaliações. **Saída:** fórmulas validadas e conteúdo revisado.

## Fase 4 — Dívidas, metas e patrimônio
Cartões, faturas, dívidas, parcelamentos, reservas, objetivos, ativos, passivos e relatórios básicos. **Progresso:** cartões, compras parceladas, faturas, pagamentos parciais, detalhamento, reversões compensatórias, migration 0014, RLS, API, interface Web e CI foram integrados à `main` pela PR #70. A fase 4.2 está em implementação na branch `feat/debts-goals-net-worth-v2`: dívidas e pagamentos idempotentes, metas com aportes informativos, ativos/passivos manuais, patrimônio líquido por moeda, migration 0015, RLS, API, interface Web e testes. **Pendências:** CI/revisão/merge da fase 4.2; juros/CET e cronogramas, histórico de avaliações, metas recorrentes, resgates e relatórios patrimoniais avançados. A migration 0015 não foi aplicada no Neon. **Saída:** valores reais, estimados e futuros claramente separados.

## Fase 5 — Compras e documentos fiscais
Listas, produtos/variantes, upload, parser XML, OCR, revisão humana, despesas e histórico de preços. **Saída:** importação idempotente e conciliação correta.

## Fase 6 — Estoque e inteligência de consumo
Despensa, validade, unidades, movimentos, comparação de preços e reposição estimada. **Saída:** equivalência de produtos validada e previsões identificadas como estimativas.

## Fase 7 — Economia e investimentos
Indicadores oficiais, fontes/datas, carteira informativa, rendimentos e rentabilidade real. **Saída:** dados rastreáveis; sem execução de ordens.

## Fase 8 — IA integrada
Gateway, RAG educacional, ferramentas tipadas, simulações, revisão e avaliação de segurança. **Saída:** testes de alucinação, privacidade e cálculo aprovados.

## Fase 9 — Multiplataforma e offline
Web PWA, Desktop Tauri, Mobile Expo, armazenamento local, fila, conflitos e notificações. **Saída:** sincronização idempotente sem perda silenciosa.

## Fase 10 — Beta e lançamento
Carga, revisão de segurança, backup/restauração, acessibilidade, documentação, instaladores assinados, publicação e suporte. **Bloqueios atuais:** API hospedada ainda não comprovada com `sfi_runtime`; CIDRs reais do proxy ainda não configurados; entrega SMTP real; exclusão/retenção de dados; CSP e headers da hospedagem; staging público; backup/restauração comprovados; clientes Desktop e Mobile; acessibilidade e desempenho de lançamento. **Saída:** critérios globais cumpridos.

## Prioridades
P0: autenticação, isolamento, transações, backup, cálculos e integridade. P1: orçamento, educação, dívidas, metas e relatórios. P2: documentos fiscais, listas, estoque e comparação. P3: investimentos, indicadores e IA ampla. P4: integrações bancárias e automações futuras.
