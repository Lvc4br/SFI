# Roadmap do SFI

Roadmap orientado a entregáveis e critérios de saída, sem datas artificiais.

## Fase 0 — Descoberta e validação
Requisitos priorizados, jornadas, protótipos, provas de conceito Neon/Tauri/Expo, avaliação OCR/XML e estimativa de custos. **Saída:** riscos críticos identificados e arquitetura aprovada.

## Fase 1 — Fundação
Monorepo, padrões, CI, ambientes, autenticação, FastAPI, Neon, migrações, design system, logs, auditoria e OpenAPI. **Progresso:** fundação e CI operacionais; autorização por proprietário implementada no núcleo revisado. O código da `main` declara RLS habilitado e forçado nas tabelas multiusuário, com contexto transacional, papel runtime `sfi_runtime` e readiness fail-closed. A validação CI atual cobre as tabelas financeiras, fiscais, de despensa e catálogo, com 34 tabelas verificadas. As migrations 0014 em diante ainda não foram aplicadas no Neon. No Neon `sfi-development/development`, migrations até `0013_rate_limit_buckets`, políticas RLS e papel runtime foram provisionados e verificados. Testes PostgreSQL validam isolamento entre tenants e reutilização de sessão. **Pendências para saída:** comprovar a execução da API hospedada com o papel runtime, validar IP real atrás do proxy escolhido e configurar/testar SMTP real. **Saída:** usuário autenticado, dados isolados por API e banco, e build funcionando.

## Fase 2 — Núcleo financeiro
Contas, categorias, receitas/despesas, transferências, orçamento, fluxo de caixa, dashboard e importação CSV. **Progresso:** autenticação, contas, categorias, movimentações, saldos, resumo, orçamentos mensais, transferências, histórico, estornos individuais e pareados, recorrências e previsão de fluxo de caixa integrados. Resumos e orçamentos respeitam fuso IANA; relatórios oferecem visão histórica e ajustada; operações financeiras críticas têm retries idempotentes. CI da integração #59 e da importação CSV (#60) aprovada: testes da API, web, PostgreSQL, Browser Session E2E e CodeQL. A PR #60 foi integrada à `main`. **Progresso adicional:** dashboard recebeu cartões visuais para distribuição de despesas por categoria e saldos por conta (BRL), com estados vazios, barras acessíveis e layout responsivo; ver Fase 2.8. **Progresso adicional:** endpoint e interface de importação CSV genérica foram integrados à `main`, com validação de propriedade, parsing de decimal brasileiro, idempotência e commit atômico. **Progresso adicional:** conciliação bancária manual assistida por CSV padronizado integrada à `main` pela PR #72: importação idempotente de extratos, detecção de duplicidades, sugestões por conta/valor/tipo/data, confirmação humana, desfazer/ignorar e reabertura de pendências quando uma transação conciliada é estornada. Migration 0016 e RLS nas duas tabelas novas; 139 testes da API, PostgreSQL/RLS, Web, Browser Session E2E e CodeQL aprovados. **Pendências:** mapeamento automático de contas/colunas bancárias, importação de extratos com formatos específicos (OFX/PDF/XLS e parsers bancários), séries históricas/comparação entre períodos, suporte visual a múltiplas moedas e auditoria visual completa. **Saída:** testes de domínio e integração aprovados e saldos reconciliáveis.

## Fase 3 — Educação e calculadoras
Cursos, aulas, glossário, progresso, motor financeiro, calculadoras e avaliações. **Saída:** fórmulas validadas e conteúdo revisado.

## Fase 4 — Dívidas, metas e patrimônio
Cartões, faturas, dívidas, parcelamentos, reservas, objetivos, ativos, passivos e relatórios básicos. **Integrado à `main`:** PR #70 (cartões, compras parceladas, faturas, pagamentos parciais, detalhamento, reversões compensatórias e migration 0014) e PR #71 (dívidas e pagamentos idempotentes, metas com aportes informativos, ativos/passivos manuais, patrimônio líquido por moeda e migration 0015). Ambas passaram por CI, PostgreSQL/RLS e Browser Session E2E; CodeQL aprovado. **Pendências:** juros/CET e cronogramas, histórico de avaliações, metas recorrentes, resgates e relatórios patrimoniais avançados. As migrations 0014 e 0015 ainda não foram aplicadas no Neon. **Saída:** valores reais, estimados e futuros claramente separados.

## Fase 5 — Compras e documentos fiscais
Listas, produtos/variantes, upload, parser XML, OCR, revisão humana, despesas e histórico de preços. **Integrado à `main`:** listas de compras e conclusão com despesa já existentes; PR #73 adicionou ingestão segura de NF-e/NFC-e XML, extração de emitente/destinatário/itens, deduplicação, revisão humana, confirmação idempotente de receita/despesa, rejeição auditável e exportação de dados pessoais. Migration 0017 e RLS nas duas tabelas fiscais; 146 testes da API, PostgreSQL/RLS em 27 tabelas, Web, Browser Session E2E e CodeQL aprovados. **Pendências:** OCR/PDF, NFSe/CTe e integração das linhas fiscais ao catálogo de produtos e histórico de preços. A migration 0017 não foi aplicada no Neon. **Saída:** importação idempotente e conciliação correta.

## Fase 6 — Estoque e inteligência de consumo
**Integrado à `main`:** PR #74 (6.1) entrega produtos, lotes, validade, entradas/consumo FEFO, histórico, interface, migration 0018 e RLS; PR #75 (6.2) entrega descarte auditável de vencidos e migration 0019; PR #76 (6.3) entrega alertas de vencimento em janela configurável e fuso local; PR #77 (6.4) entrega ajustes auditáveis e alertas visuais de estoque mínimo, migration 0020; PR #78 (6.5) entrega conversão kg↔g e l↔ml, saldos na unidade base e histórico da quantidade/unidade original, migration 0021. **Integrado à `main`:** PR #79 (6.6) integra itens de NF-e/NFC-e confirmadas como despesa à despensa, com associação manual, idempotência e FK composta, migration 0022. **Integrado à `main`:** PR #84 (6.7) adiciona catálogo privado de produtos e variantes, busca, códigos de barras, painel web e migration 0023. **Em andamento:** PR #85 (6.8) registra histórico manual de preços e compara variantes por quantidade equivalente normalizada (g, ml ou un), com mediana em janela configurável e migration 0024. **Pendências:** integração fiscal ao histórico, reposição estimada, notificações configuráveis e saída de estoque por vendas/devoluções fiscais. **Saída:** equivalência de produtos validada e previsões identificadas como estimativas.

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
