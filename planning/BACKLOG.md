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
**Integrado:** ativos/passivos manuais e visão patrimonial por moeda (PR #71). **Integrado:** carteira informativa manual com posições, custo médio, preço de referência, histórico de avaliações e vínculo patrimonial sem dupla contagem (PR #101; migration 0032). **Integrado:** ledger de compras, vendas, dividendos e juros, custo médio ponderado, resultado realizado, posição encerrada e vínculo opcional a transação existente sem duplicidade (PR #104; migration 0033). **Integrado:** XIRR nominal/real por moeda, baseline de acompanhamento, IPCA mensal, reconstrução histórica e estados explícitos de indisponibilidade (PR #107; migration 0034). **Integrado:** desempenho detalhado por posição e consulta histórica por data (PR #110): custo-base reconstruído, valor terminal histórico, resultado realizado, rendimentos, resultado não realizado, XIRR nominal/real e estados explícitos para dados indisponíveis. Sem uso de eventos/avaliações futuros e sem mistura de moedas. **Próximo passo especificado:** governança de fontes de cotação e atualização (fase 7.6), incluindo proveniência, timestamps de mercado/coleta, políticas por classe/mercado, revisão de licenças, qualidade, rate limits e atualização em lote. Especificação: `docs/PHASE_7_6_PRICE_SOURCE_GOVERNANCE.md`. **Avaliação de provedores:** PR #114; nenhum provedor aprovado para produção. Atualização manual permanece como fonte de produção; brapi somente sandbox sem exibição/atualização de usuários, Twelve Data requer direitos comerciais para exibição externa, CoinGecko é opção específica para cripto e B3/licenciados são referência para dados de bolsa. Documento: `docs/PHASE_7_6_PROVIDER_EVALUATION.md`. **Contrato de adaptadores:** fronteira fornecedor-domínio, instrumentos resolvidos, observações normalizadas, estados de qualidade, idempotência, falha parcial, segurança e lote. Documento: `docs/PHASE_7_6_QUOTE_ADAPTER_CONTRACT.md`. **Próxima etapa:** 7.6.1 — fundação sem provedor, com fake adapter e política de elegibilidade. **Pendências:** resolução de instrumentos, persistência/atualização após aprovação de licença, alertas de obsolescência e relatórios por posição/carteira. Cotação automática e tributação permanecem em etapas posteriores. Especificação da carteira: `docs/PHASE_7_2_INVESTMENT_PORTFOLIO.md`; desempenho: `docs/PHASE_7_5_INVESTMENT_PERFORMANCE_DETAIL.md`.

## E11 — Economia
**Integrado:** indicadores oficiais Selic, IPCA e IGP-M via SGS/BCB, histórico, cache TTL, atualização manual, proveniência e painel Web com gráfico e fonte (PRs #97–#98). Pendentes: alertas de obsolescência, mais indicadores e fontes com políticas explícitas de atualização.

## E12 — IA
Gateway, políticas, RAG, ferramentas, consentimento, avaliação e logs redigidos.

## E13 — Clientes
Web responsiva, Desktop Tauri, Mobile Expo, acessibilidade, offline e sincronização.

## E14 — Operação
Backup, restauração, observabilidade, alertas, segurança, release e atualização.
