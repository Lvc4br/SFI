# Fase 6.2 — Descarte auditável de estoque vencido

## Objetivo

Permitir remover do estoque físico produtos vencidos sem apagar o histórico e sem registrar uma despesa financeira artificial.

## Entregue nesta etapa

- Nova operação `discard` vinculada ao produto, ao lote e à chave idempotente.
- Descarte somente de lotes cuja validade seja anterior à data local informada pelo navegador.
- Seleção FEFO entre os lotes vencidos e distribuição da quantidade entre lotes quando necessário.
- Bloqueio transacional do produto e dos lotes; descarte maior que o saldo vencido retorna conflito e não altera o estoque.
- Histórico preservado em `pantry_operations` e `pantry_movements`, com deltas negativos.
- Interface permite escolher Entrada, Consumo ou Descarte e desabilita descarte quando não há saldo vencido.
- Migration 0019 amplia o tipo de operação e mantém downgrade protegido: não permite voltar enquanto houver descartes registrados.

## API

- `POST /api/v1/pantry/products/{product_id}/discard-expired`

O endpoint reutiliza o contrato de saída de estoque, exige quantidade, data/hora, chave idempotente e aceita observação. A operação não cria receita/despesa financeira.

## Integridade

- Lotes não vencidos nunca podem ser usados pelo endpoint de descarte.
- O descarte é atômico: a operação, os movimentos e as quantidades restantes são gravados na mesma transação.
- Repetição com a mesma chave e payload não duplica descarte; payload diferente retorna 409.
- Testes cobrem quantidade excessiva, descarte parcial, idempotência e manutenção dos saldos.

## Próximos incrementos

- Ajustes positivos/negativos de inventário com motivo obrigatório.
- Alertas e visão agregada de itens vencidos/próximos do vencimento.
- Conversão entre unidades compatíveis.
- Entrada de estoque a partir de itens de NF-e/NFC-e após associação humana produto fiscal ↔ produto da despensa.
- Catálogo, variantes, histórico de preços e comparação normalizada.
