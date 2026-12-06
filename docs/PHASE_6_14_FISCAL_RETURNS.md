# Fase 6.14 — Devoluções fiscais e retorno controlado ao estoque

## Objetivo

Registrar devoluções vinculadas a uma venda fiscal já confirmada e cuja baixa de estoque foi efetivamente concluída. A devolução não pode criar estoque ou estornar receita apenas por existir um XML: exige revisão humana, vínculo explícito e confirmação.

## Regras de domínio

- Aceitar somente documento de devolução reconhecido pelo parser e confirmado após revisão; não inferir devolução apenas pelo CFOP ou texto da descrição.
- Exigir vínculo ao documento fiscal original, ao item vendido e à operação de saída de estoque correspondente.
- Permitir devolução parcial. A soma das quantidades devolvidas e aceitas não pode exceder a quantidade efetivamente baixada na venda.
- Impedir devolução de item sem saída fiscal de estoque correspondente.
- Exigir associação manual do item devolvido ao mesmo produto e unidade compatível usados na saída original; não fazer correspondência automática por descrição.
- Registrar condição de cada quantidade recebida: retornável ao estoque ou imprópria para revenda/uso. Quantidades impróprias não aumentam o saldo disponível.
- Retornar ao lote de origem somente quando a rastreabilidade da saída identificar inequivocamente o lote, o lote ainda for válido e a condição permitir. Caso contrário, criar lote de retorno separado com origem, data de recebimento, validade informada/verificada e referência à devolução; nunca inventar validade.
- Quantidades sem condição/validade suficiente ficam em quarentena lógica e não entram no saldo disponível até revisão explícita.
- Operação transacional, idempotente por usuário e item de devolução, com bloqueio concorrente e trilha de auditoria.
- Repetições idênticas retornam o resultado anterior; reutilização da chave com payload diferente retorna conflito.
- Não criar receita, despesa, crédito financeiro ou estorno de transação automaticamente. Eventual ajuste financeiro é um fluxo separado, explícito e auditável.
- Isolamento por usuário na API, FKs compostas e RLS no PostgreSQL.

## Casos que devem ser cobertos

1. Devolução total e parcial.
2. Devolução em múltiplas remessas, sem ultrapassar a quantidade vendida.
3. Item recebido em condição de retorno e item impróprio.
4. Lote original expirado, inexistente ou não rastreável.
5. Devolução sem baixa original, documento pendente/rejeitado ou item de outro usuário.
6. Unidade incompatível e quantidade com precisão excedente.
7. Retry idempotente, chave reutilizada com payload diferente e duas devoluções concorrentes.
8. Falha durante confirmação: nenhuma movimentação parcial deve permanecer.
9. Exportação e consulta do histórico com vínculo entre venda, saída, devolução e destino do produto.

## Critérios de aceite

- Nenhuma devolução cria estoque sem confirmação humana e validação da saída original.
- Nenhuma quantidade pode ser devolvida acima do saldo ainda elegível da venda.
- Estoque retornável e impróprio são contabilizados separadamente.
- Saldo disponível exclui itens em quarentena e itens vencidos.
- A operação é idempotente, atômica, isolada por usuário e auditável.
- Testes de API, PostgreSQL/RLS, migração descartável, lint, Web, Browser Session E2E e CodeQL aprovados.
- Nenhuma migration é aplicada ao Neon de produção nesta fase.

## Decisões explicitamente fora do escopo

- Determinar automaticamente direito legal à devolução, prazo de arrependimento ou validade jurídica do XML.
- Emitir nota de crédito, cancelar documento fiscal ou alterar a receita original.
- Integrar transportadoras, pagamentos, adquirentes ou sistemas contábeis.
- Reintroduzir automaticamente produtos sem avaliação de condição.


## Implementação integrada

- PR #93: o parser persiste `finNFe` e a chave da NF-e original; devoluções exigem exatamente uma chave `refNFe` válida. A confirmação financeira comum é bloqueada para `finNFe=4`.
- PR #94: ledger de revisão por item, FKs compostas, RLS, idempotência, lock da saída original, limite cumulativo de devoluções, quarentena, reintegração e descarte; candidatos elegíveis, histórico e exportação de dados pessoais.
- PR #95: interface para associação manual ao item original, unidade, condição, destino do lote, validade verificada e resolução da quarentena.
- Migrations 0030 e 0031 são executadas nos bancos descartáveis do CI. Não foram aplicadas ao Neon de produção.

### Limite funcional atual

Cada documento de devolução deve referenciar exatamente uma NF-e original. Documentos com múltiplas referências são rejeitados até que o fluxo suporte alocações entre várias notas originais.

### Evidências de validação

A suíte cobre identificação da devolução, bloqueio financeiro, referência ausente/ambígua, associação à saída original, devolução parcial cumulativa, quarentena, resolução idempotente, novo lote quando a venda consumiu múltiplos lotes, descarte sem entrada e isolamento RLS. O teste PostgreSQL de concorrência verifica que duas devoluções simultâneas não ultrapassam a quantidade efetivamente baixada.
