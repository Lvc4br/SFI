# Fase 6.12 — Orçamento de compras e preços-alvo

## Objetivo
Permitir que o usuário defina um teto para a lista e metas de preço por embalagem, comparando o planejamento com as estimativas e com o valor efetivamente pago.

## Regras
- O orçamento da lista é opcional e não pode ser negativo.
- O preço-alvo por embalagem é opcional e não pode ser negativo.
- Total planejado = soma da quantidade de embalagens × preço estimado por embalagem.
- Previsão de gasto = valor efetivamente pago nos itens concluídos + estimativa por embalagem nos itens pendentes com preço estimado.
- Saldo do orçamento = limite definido − previsão de gasto; saldo negativo sinaliza previsão acima do teto.
- A comparação do preço estimado com o preço-alvo é informativa e não bloqueia a compra.
- O valor efetivamente pago continua sendo informado e confirmado pelo usuário no fechamento do item.
- Itens sem preço estimado não entram no total planejado; a interface mostra que ainda não há comparação com a meta.

## Persistência e limites
- Migration 0028 adiciona budget_limit em shopping_lists e target_unit_price em shopping_list_items, com constraints não negativas.
- Não há autorização para pagamentos automáticos nem alteração de transações concluídas.
- A lista não altera estoque automaticamente.
- A migration não foi aplicada ao Neon.
