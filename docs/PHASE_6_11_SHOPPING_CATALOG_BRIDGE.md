# Fase 6.11 — Integração de listas de compras com catálogo e preços

## Objetivo
Conectar itens de listas de compras a produtos e apresentações já cadastrados no catálogo, aproveitando o histórico de preços sem substituir a revisão do usuário.

## Vínculo de catálogo
- Um item pode permanecer livre (sem vínculo) ou apontar para um produto e uma variante do catálogo.
- Produto e variante precisam ser selecionados juntos e pertencer ao usuário autenticado.
- FK composta e constraints impedem vínculos entre tenants ou variantes de outro produto.
- O vínculo preserva o nome e a quantidade digitados na lista; a quantidade representa embalagens da variante escolhida.
- Itens já concluídos continuam imutáveis e mantêm seu vínculo histórico.

## Sugestão de preço
- O endpoint de sugestão usa observações dos últimos 90 dias por padrão, com janela configurável até 365 dias.
- Preços são comparados na unidade normalizada da variante (g, ml ou un) e convertidos de volta para o preço por embalagem.
- A mediana normalizada é a sugestão principal; o último preço normalizado também é retornado como referência.
- Sem observações, o endpoint retorna ausência de sugestão; o usuário informa o valor manualmente.
- A lista continua usando preço estimado por embalagem e total planejado = quantidade de embalagens × preço por embalagem.

## Fluxo e limites
- A interface permite selecionar produto e apresentação, preencher a estimativa pela mediana e editar o valor antes de salvar.
- Concluir uma compra continua exigindo valor efetivamente pago e confirmação humana, criando uma única despesa idempotente.
- A associação não gera compra, movimentação financeira nem estoque automaticamente.
- Migration 0027 adiciona os vínculos com FK composta; não aplicar ao Neon sem validação e autorização.
