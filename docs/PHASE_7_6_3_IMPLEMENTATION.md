# Fase 7.6.3 — Persistência de observações externas

## Implementado nesta entrega

- Histórico externo imutável e separado de `investment_valuations`, preservando avaliações manuais.
- Proveniência persistida: provedor, instrumento resolvido, símbolo, mercado, classe, moeda, preço unitário, timestamp de mercado, instante de coleta, tipo de preço, versão do adaptador, referência da fonte e qualidade.
- Identidade idempotente baseada em provedor, instrumento, timestamp de mercado, tipo e moeda; conteúdo divergente para a mesma identidade é rejeitado.
- Integridade multi-tenant com chaves estrangeiras compostas, RLS habilitado/forçado e política por usuário.
- Serviço de aplicação exige mapeamento confirmado e valida correspondência do instrumento, moeda, timestamps, preço e metadados.
- Observações externas são exclusivamente informativas: mesmo quando classificadas como `valid`, não alteram posição, item patrimonial ou avaliação manual. A classificação `valid` significa apenas que a observação passou pelos limites técnicos iniciais.
- A promoção de uma cotação externa exige fluxo separado de confirmação explícita e auditável pelo usuário; esse fluxo ainda não está implementado. Até lá, a avaliação manual permanece como fonte oficial.
- Classificação de frescor por tipo: `real_time` (30 min), `delayed` (48 h), `close` (7 dias) e `indicative` (24 h). Observações além do limite são armazenadas como `stale` e nunca promovidas à avaliação atual.
- Desvio absoluto superior a 30% em relação ao preço atual gera `review_required`; o snapshot é preservado para auditoria, mas não altera a posição nem o patrimônio. Observações dentro do limite também não promovem valores automaticamente.
- Os limites são conservadores e centralizados no serviço para futura configuração/versionamento; não são uma garantia de que o preço de mercado está correto.
- Sandbox é rejeitado pelo armazenamento da carteira e não pode alterar valores patrimoniais.
- Nenhum evento financeiro, ordem, compra, venda ou movimentação do ledger é criado.

## Consulta autenticada do histórico externo

- Endpoint somente leitura: `GET /api/v1/wealth/investments/{position_id}/quote-observations`.
- Filtros: `provider`, `price_kind`, `start_at` e `end_at`; intervalo temporal exige timestamps com fuso horário.
- Ordenação: timestamp de mercado decrescente e, em empate, instante de coleta decrescente.
- Limite de consulta entre 1 e 365 observações.
- O endpoint verifica a propriedade da posição e restringe cada consulta ao usuário autenticado.
- A resposta mantém a proveniência externa completa e não mistura observações com avaliações manuais.
- Não existe endpoint público de ingestão; somente adaptadores/serviços internos poderão persistir dados de provedores aprovados.

## Limites deliberados

- Nenhum provedor real está aprovado ou habilitado; não há chamadas de rede nem credenciais.
- Esta entrega estabelece persistência, classificação inicial de frescor/anomalias e serviço transacional. Endpoints explícitos de atualização individual/lote, política configurável/versionada, histórico unificado de leitura, métricas e interface de proveniência permanecem nas etapas seguintes da 7.6.3/7.6.5.
- A migration 0036 é entregue no repositório e não foi aplicada a nenhum banco, incluindo Neon.
- Testes CI usam fixtures; não dependem de serviço externo.
