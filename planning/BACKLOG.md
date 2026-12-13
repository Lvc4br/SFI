# Backlog Inicial — SFI

## E01 — Identidade e perfil
Cadastro/login, recuperação, perfil, moeda/fuso, sessões, dispositivos, consentimentos, exportação e exclusão.

## E02 — Núcleo financeiro
Contas, categorias, receitas/despesas, transferências, estornos, recorrências, conciliação e auditoria.

## E03 — Orçamento
Períodos, limites, planejado versus realizado, projeções e alertas.

## E04 — Educação
Cursos, aulas versionadas, glossário, avaliações e progresso.

## E05 — Cálculos
Decimal, juros simples/compostos, taxas equivalentes, valor presente/futuro, SAC/Price, inflação e rentabilidade real.

## E06 — Dívidas e metas
Dívidas, cronogramas, cartões, faturas, estratégias de quitação, objetivos e reserva de emergência.

## E07 — Documentos fiscais
Upload, antimalware, hash, parser XML, OCR, confiança por campo, revisão, confirmação e integração financeira.

## E08 — Compras
**Integrado:** catálogo, variantes e códigos (PR #84); histórico manual e comparação normalizada de preços (PR #85); integração fiscal de itens confirmados ao histórico com associação explícita e proveniência (PR #86). **Integrado:** conexão das listas de compras ao catálogo e sugestão de preço por embalagem pela mediana normalizada (PR #88). **Integrado:** orçamento por lista e preços-alvo por embalagem (PR #89). **Pendências:** OCR/PDF, NFSe/CTe e notificações externas.

## E09 — Estoque e comparação
**Integrado:** despensa/lotes/FEFO/RLS (PR #74); descarte de vencidos (PR #75); alertas de validade (PR #76); ajustes auditáveis e estoque mínimo (PR #77); conversão de unidades compatíveis (PR #78); associação de itens fiscais confirmados à despensa (PR #79); catálogo privado de produtos e variantes (PR #84); histórico manual e comparação normalizada de preços (PR #85); associação fiscal explícita ao histórico (PR #86). **Em andamento:** estimativas de reposição baseadas no consumo e preferências de alertas por usuário. **Integrado:** estimativa de reposição e preferências de alertas por usuário (PR #87). **Integrado:** vínculo entre listas de compras e catálogo, com sugestão de preço baseada no histórico (PR #88). **Integrado:** orçamento por lista e preços-alvo por embalagem (PR #89). **Integrado:** saídas de estoque por documentos fiscais de receita (PR #90). **Integrado:** devoluções fiscais (fase 6.14, PRs #93–#95): reconhecimento de `finNFe=4`, vínculo à venda e saída original, limite cumulativo, quarentena, reintegração rastreável, novo lote com validade verificada, descarte, idempotência e RLS. **Limite:** uma única NF-e original por documento de devolução; múltiplas referências são rejeitadas. **Pendências:** notificações externas e automação de reposição.

## E10 — Patrimônio e investimentos
**Integrado:** ativos/passivos manuais e visão patrimonial por moeda (PR #71). **Integrado:** carteira informativa manual com posições, custo médio, preço de referência, histórico de avaliações e vínculo patrimonial sem dupla contagem (PR #101; migration 0032). **Integrado:** ledger de compras, vendas, dividendos e juros, custo médio ponderado, resultado realizado, posição encerrada e vínculo opcional a transação existente sem duplicidade (PR #104; migration 0033). **Integrado:** XIRR nominal/real por moeda, baseline de acompanhamento, IPCA mensal, reconstrução histórica e estados explícitos de indisponibilidade (PR #107; migration 0034). **Integrado:** desempenho detalhado por posição e consulta histórica por data (PR #110; migration 0034). Sem uso de eventos/avaliações futuros e sem mistura de moedas.

**Fase 7.6 — governança de cotações:** avaliação de provedores e bloqueios de licença documentados (PR #114; docs/PHASE_7_6_PROVIDER_EVALUATION.md); contrato fornecedor-domínio e critérios de segurança/licença (PR #115; docs/PHASE_7_6_QUOTE_ADAPTER_CONTRACT.md); fundação sem provedor, modos disabled/sandbox/enabled e fake adapter determinístico (PR #116); resolução/mapeamento de instrumento com confirmação humana e isolamento por usuário (migration 0035 e implementação na main); persistência de observações externas imutáveis, proveniência, idempotência, classificação de qualidade, RLS e consulta autenticada somente leitura (PR #120; migration 0036; docs/PHASE_7_6_3_IMPLEMENTATION.md). Nenhum provedor está aprovado para produção; avaliação manual permanece como fonte oficial. Sandbox não pode alterar carteira/patrimônio.

**Próximas etapas reais:** 7.6.4 — somente após aprovação formal de licença, cobertura, atribuição, cache, retenção, quotas e custos; não iniciar integração externa antes disso. 7.6.5 — interface de proveniência/frescor, métricas operacionais e procedimento de desligamento, sem habilitar provedor. **Pendências adicionais:** política de elegibilidade configurável e versionada por classe/mercado (os limites atuais são conservadores e centralizados, não regras oficiais de mercado); atualização individual/lote e monitoramento; alertas de obsolescência e relatórios por posição/carteira. Tributação e execução de ordens permanecem fora do escopo. Especificações: docs/PHASE_7_2_INVESTMENT_PORTFOLIO.md, docs/PHASE_7_5_INVESTMENT_PERFORMANCE_DETAIL.md e documentos da fase 7.6.
## E11 — Economia
**Integrado:** indicadores oficiais Selic, IPCA e IGP-M via SGS/BCB, histórico, cache TTL, atualização manual, proveniência e painel Web com gráfico e fonte (PRs #97–#98). Pendentes: alertas de obsolescência, mais indicadores e fontes com políticas explícitas de atualização.

## E12 — IA
Gateway, políticas, RAG, ferramentas, consentimento, avaliação e logs redigidos.

## E13 — Clientes
Web responsiva, Desktop Tauri, Mobile Expo, acessibilidade, offline e sincronização.

## E14 — Operação
Backup, restauração, observabilidade, alertas, segurança, release e atualização.
