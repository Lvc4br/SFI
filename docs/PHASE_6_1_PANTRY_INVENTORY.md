# Fase 6.1 — Despensa e controle de estoque

## Objetivo

Criar uma base auditável para controlar produtos domésticos, quantidades, lotes, vencimentos e movimentações, sem misturar estoque com movimentações financeiras automaticamente.

## Entregue nesta etapa

- Cadastro de produto com unidade base (un, kg, g, l, ml), estoque mínimo e local de armazenamento.
- Entradas com quantidade, custo unitário opcional, código de lote e data de validade.
- Consumo com baixa automática pelo critério FEFO (vence primeiro, sai primeiro).
- Lotes vencidos continuam visíveis no estoque total, mas não entram no saldo disponível e não podem ser consumidos pelo fluxo normal.
- Histórico imutável de operações e movimentos vinculados a cada lote.
- Idempotência por chave e hash do payload: repetição igual não duplica estoque; reutilização com dados diferentes retorna conflito.
- Isolamento por usuário com RLS habilitado e forçado nas quatro tabelas novas.
- Interface responsiva integrada à área Planejar.

## API

- POST /api/v1/pantry/products
- GET /api/v1/pantry/products
- POST /api/v1/pantry/products/{product_id}/stock-in
- POST /api/v1/pantry/products/{product_id}/stock-out
- GET /api/v1/pantry/products/{product_id}/operations

As respostas de produto distinguem current_quantity, available_quantity e expired_quantity. O indicador de estoque baixo compara a quantidade disponível com o mínimo configurado.

## Integridade e segurança

- Chaves estrangeiras compostas impedem vincular lote, operação ou movimento ao produto de outro usuário.
- Cada alteração de estoque ocorre em transação; o produto é bloqueado durante recebimento/consumo para serializar operações concorrentes no PostgreSQL.
- A saída distribui a quantidade entre lotes válidos em ordem de vencimento e falha integralmente quando não há saldo disponível.
- Operações e movimentos permanecem como histórico; o saldo dos lotes é atualizado na mesma transação.
- Não há exclusão física de operações/movimentos pela API.
- Testes cobrem FEFO, lotes vencidos, insuficiência, repetição idempotente e isolamento; teste PostgreSQL verifica RLS das quatro tabelas.

## Limites conhecidos / próximos incrementos

- A unidade base é escolhida no cadastro; conversões compatíveis kg/g e l/ml foram adicionadas na fase 6.5, mantendo os saldos normalizados.
- O descarte de lotes vencidos foi adicionado na fase 6.2; ajustes manuais ainda exigem movimento compensatório auditável.
- A entrada ainda não é criada automaticamente a partir dos itens de NF-e/NFC-e.
- Não há catálogo de produtos/variantes nem comparação de preços entre estabelecimentos.
- Não há alertas/notificações de vencimento; a interface exibe a validade e o status.
- O custo unitário é informativo e ainda não alimenta valuation de estoque nem despesas.

## Banco e deploy

Migration 0018_pantry_inventory adiciona quatro tabelas multiusuário e políticas RLS. A migration deve ser validada em banco de teste isolado pelo CI. Não aplicar em Neon de desenvolvimento ou produção sem autorização explícita e checklist de backup/migração.
