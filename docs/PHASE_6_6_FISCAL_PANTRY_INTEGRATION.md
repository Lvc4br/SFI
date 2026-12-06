# Fase 6.6 — Integração fiscal com a despensa

## Objetivo

Permitir que itens de NF-e/NFC-e confirmadas como despesa alimentem o estoque após associação explícita a um produto da despensa.

## Fluxo

1. O usuário importa o XML e revisa o documento fiscal.
2. Confirma a NF-e como despesa, criando a movimentação financeira uma única vez.
3. Associa cada item fiscal a um produto da despensa e confirma a unidade compatível; pode informar validade.
4. O sistema registra entrada, lote e movimento, vinculados ao item fiscal.

## Regras de integridade

- Somente documentos confirmados como despesa podem gerar entrada de estoque; pendentes, rejeitados e documentos confirmados como receita são bloqueados.
- A associação item fiscal ↔ operação de estoque é única por usuário; a mesma linha não pode ser importada para dois produtos.
- A operação guarda `fiscal_document_item_id`, quantidade/unidade originais e quantidade normalizada na unidade base.
- O custo por unidade base é calculado pelo total da linha dividido pela quantidade convertida.
- Unidades fiscais conhecidas são sugeridas; unidades desconhecidas exigem seleção manual de unidade compatível.
- Repetição idempotente não duplica lote nem movimento. Uma tentativa de associar o mesmo item a outro produto retorna conflito.
- O status `stock_imported` permite identificar itens já enviados à despensa.

## API e banco

- `POST /api/v1/pantry/fiscal-items/{item_id}/receive`
- Migration 0022 adiciona a referência opcional e única do item fiscal em `pantry_operations`, com FK composta que valida o mesmo usuário.

## Limites

- O vínculo é feito manualmente; não há catálogo automático por código EAN/NCM.
- Só entradas de compras são suportadas. Saída por venda/nota de devolução exige fluxo específico posterior.
- XML não confirmado nunca altera estoque.
