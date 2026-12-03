# Fase 6.4 — Ajustes auditáveis e estoque mínimo

## Objetivo

Permitir corrigir divergências de inventário com justificativa, sem editar ou apagar movimentos anteriores, e destacar produtos cuja quantidade disponível ficou abaixo do mínimo configurado.

## Entregue nesta etapa

- Ajustes positivos e negativos com motivo obrigatório, chave idempotente e data/hora com fuso.
- Ajuste positivo cria um lote de correção sem validade informada, identificado como AJUSTE.
- Ajuste negativo pode apontar um lote específico ou distribuir a baixa em ordem FEFO por todos os lotes existentes, inclusive vencidos.
- Bloqueio transacional e rejeição quando a baixa supera o saldo registrado.
- Operação `adjustment` e movimentos com deltas positivos/negativos preservam o histórico.
- Painel destaca produtos com quantidade disponível menor ou igual ao estoque mínimo configurado.
- Migration 0020 amplia o tipo de operação e impede downgrade enquanto existirem ajustes gravados.

## API

- `POST /api/v1/pantry/products/{product_id}/adjustments`

O payload contém `quantity_delta` diferente de zero, `reason`, `idempotency_key` e `occurred_at`. Delta positivo adiciona; delta negativo remove. `lot_id` opcional restringe a baixa a um lote.

## Regras

- A quantidade da operação é armazenada como valor absoluto; cada movimento registra o sinal real.
- Repetição com a mesma chave e payload não duplica a correção; payload divergente retorna 409.
- O motivo é obrigatório e armazenado no histórico da operação.
- O indicador de estoque baixo compara o saldo disponível (não inclui lotes vencidos) com o mínimo definido no produto.
- A tela não envia ajuste como despesa ou receita financeira.

## Próximos incrementos

- Conversão de unidades compatíveis (kg/g e l/ml).
- Entrada de estoque a partir de itens fiscais após associação humana produto fiscal ↔ produto da despensa.
- Catálogo/variantes, histórico de preços, comparação normalizada e reposição estimada.
- Notificações configuráveis para vencimento e estoque mínimo.
