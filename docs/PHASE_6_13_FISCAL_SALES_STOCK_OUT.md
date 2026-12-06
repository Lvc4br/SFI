# Fase 6.13 — Saídas de estoque por documentos fiscais de receita

## Objetivo
Registrar a baixa de estoque de itens vendidos por meio de documentos fiscais confirmados como receita, com associação manual e rastreabilidade por item fiscal.

## Fluxo
- O documento precisa estar confirmado como receita.
- O usuário associa explicitamente cada item a um produto da Despensa e confirma a unidade compatível.
- A API converte para a unidade-base e valida saldo disponível.
- A baixa consome lotes válidos em FEFO e registra movimentos negativos vinculados a uma operação fiscal.
- Cada item fiscal pode originar no máximo uma operação de estoque (entrada ou saída), com idempotência e FK composta.
- O detalhe do documento distingue itens recebidos (entrada) e itens consumidos (saída).

## Segurança e limites
- Documentos pendentes, rejeitados e confirmados como despesa não podem gerar saída fiscal.
- Não há associação automática por descrição, CFOP ou código de produto.
- Estoque insuficiente ou unidade desconhecida bloqueia a operação.
- A baixa não cria nem altera a receita financeira já confirmada.
- A operação não representa por si só uma devolução de cliente; devoluções fiscais exigem regra própria e revisão.
- Nenhuma migration nova nesta fase; a estrutura existente já suporta operação fiscal de saída.
