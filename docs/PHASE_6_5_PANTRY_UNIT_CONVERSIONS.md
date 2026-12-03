# Fase 6.5 — Conversão de unidades compatíveis

## Objetivo

Permitir registrar compras e consumos em uma unidade diferente da unidade base do produto, mantendo o estoque internamente normalizado.

## Conversões suportadas

- Massa: kg ↔ g.
- Volume: l ↔ ml.
- Contagem: un somente com un.
- Não há conversão entre massa e volume, nem conversão automática por densidade.

## Regras de precisão

- Todo saldo de lote e movimento continua armazenado na unidade base do produto.
- A operação registra também a quantidade/unidade informada originalmente, para auditoria.
- A conversão precisa caber em três casas decimais da unidade base; quantidades menores que essa precisão retornam 422 em vez de arredondar silenciosamente.
- Quantidades convertidas acima do limite Numeric(14,3) são rejeitadas.
- Estoque mínimo, alertas, saldos e movimentos usam sempre a unidade base.
- Custo unitário é interpretado por unidade base.

## API e interface

Entradas, consumo, descarte e ajustes aceitam `unit` opcional. Se omitido, usa-se a unidade base do produto. O histórico expõe `input_quantity` e `input_unit`, enquanto `quantity` e os deltas dos movimentos permanecem normalizados.

A interface mostra somente unidades compatíveis com a unidade base de cada produto.

## Próximos incrementos

- Associar itens de NF-e/NFC-e a produtos da despensa e sugerir entrada de estoque após confirmação humana.
- Catálogo/variantes, histórico de preços, comparação normalizada e reposição estimada.
- Notificações configuráveis.
