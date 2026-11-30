# Roadmap do SFI

Roadmap orientado a entregáveis e critérios de saída, sem datas artificiais.

## Fase 0 — Descoberta e validação
Requisitos priorizados, jornadas, protótipos, provas de conceito Neon/Tauri/Expo, avaliação OCR/XML e estimativa de custos. **Saída:** riscos críticos identificados e arquitetura aprovada.

## Fase 1 — Fundação
Monorepo, padrões, CI, ambientes, autenticação, FastAPI, Neon, migrações, design system, logs, auditoria e OpenAPI. **Progresso:** fundação e CI operacionais; autorização por proprietário implementada no núcleo revisado. **Progresso adicional:** migration RLS para tabelas multiusuário, contexto transacional, papel runtime `sfi_runtime`, readiness fail-closed e teste PostgreSQL de isolamento estão implementados na branch. **Pendências para saída:** aplicar e provisionar o papel no Neon de desenvolvimento, validar health/readiness nesse ambiente, validar IP real atrás do proxy e configuração/teste operacional do provedor SMTP. **Saída:** usuário autenticado, dados isolados por API e banco, e build funcionando.

## Fase 2 — Núcleo financeiro
Contas, categorias, receitas/despesas, transferências, orçamento, fluxo de caixa, dashboard e importação CSV. **Progresso:** autenticação, contas, categorias, movimentações, saldos, resumo, orçamentos mensais, transferências, histórico, estornos individuais e pareados, recorrências e previsão de fluxo de caixa integrados. Resumos e orçamentos respeitam fuso IANA; relatórios oferecem visão histórica e ajustada; operações financeiras críticas têm retries idempotentes. CI #2320 aprovada, com 96 testes incluindo concorrência e isolamento RLS em PostgreSQL 16. **Progresso adicional:** dashboard recebeu cartões visuais para distribuição de despesas por categoria e saldos por conta (BRL), com estados vazios, barras acessíveis e layout responsivo; ver Fase 2.8. **Pendências:** conciliação, cartões/faturas, importação de extratos, séries históricas/comparação entre períodos, suporte visual a múltiplas moedas e auditoria visual completa. **Saída:** testes de domínio e integração aprovados e saldos reconciliáveis.

## Fase 3 — Educação e calculadoras
Cursos, aulas, glossário, progresso, motor financeiro, calculadoras e avaliações. **Saída:** fórmulas validadas e conteúdo revisado.

## Fase 4 — Dívidas, metas e patrimônio
Cartões, faturas, dívidas, parcelamentos, reservas, objetivos, ativos, passivos e relatórios básicos. **Saída:** valores reais, estimados e futuros claramente separados.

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
Carga, revisão de segurança, backup/restauração, acessibilidade, documentação, instaladores assinados, publicação e suporte. **Bloqueios atuais:** provisionamento/ativação do papel runtime e RLS no Neon de desenvolvimento, validação do IP atrás do proxy, entrega SMTP real, exclusão/retenção de dados (exportação JSON já implementada), endurecimento de sessões, CSP do frontend e restauração de backup comprovada. **Saída:** critérios globais cumpridos.

## Prioridades
P0: autenticação, isolamento, transações, backup, cálculos e integridade. P1: orçamento, educação, dívidas, metas e relatórios. P2: documentos fiscais, listas, estoque e comparação. P3: investimentos, indicadores e IA ampla. P4: integrações bancárias e automações futuras.
