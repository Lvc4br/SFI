# Fase 7.6.3 — Persistência de observações externas

## Implementado nesta entrega

- Histórico externo imutável e separado de `investment_valuations`, preservando avaliações manuais.
- Proveniência persistida: provedor, instrumento resolvido, símbolo, mercado, classe, moeda, preço unitário, timestamp de mercado, instante de coleta, tipo de preço, versão do adaptador, referência da fonte e qualidade.
- Identidade idempotente baseada em provedor, instrumento, timestamp de mercado, tipo e moeda; conteúdo divergente para a mesma identidade é rejeitado.
- Integridade multi-tenant com chaves estrangeiras compostas, RLS habilitado/forçado e política por usuário.
- Serviço de aplicação exige mapeamento confirmado e valida correspondência do instrumento, moeda, timestamps, preço e metadados.
- Observações externas só atualizam posição/item patrimonial quando a data de mercado é posterior à avaliação vigente; a data local do mercado é preservada.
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
- Esta entrega estabelece persistência e serviço transacional. Endpoints explícitos de atualização individual/lote, política versionada de frescor/outliers, histórico unificado de leitura, métricas e interface de proveniência permanecem nas etapas seguintes da 7.6.3/7.6.5.
- A migration 0036 é entregue no repositório e não foi aplicada a nenhum banco, incluindo Neon.
- Testes CI usam fixtures; não dependem de serviço externo.
