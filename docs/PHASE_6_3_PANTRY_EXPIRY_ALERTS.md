# Fase 6.3 — Alertas de validade

## Objetivo

Dar visibilidade operacional aos lotes vencidos e aos que vencem em uma janela configurável, sem criar notificações externas prematuras.

## Entregue nesta etapa

- Endpoint autenticado `GET /api/v1/pantry/alerts?days=30` com janela de 1 a 365 dias.
- Retorna lotes vencidos e lotes que vencem até o fim da janela, com produto, unidade, quantidade, código, validade e dias até o vencimento.
- Datas calculadas no fuso informado pelo navegador (`X-Timezone`).
- Isolamento por usuário: somente produtos e lotes ativos do tenant autenticado.
- Painel da despensa exibe alerta agregado e cada lote que precisa de atenção, com estado distinto para vencido e próximo do vencimento.
- Não cria tabela nem migration; os alertas são derivados dos lotes existentes.

## Critérios

- Lotes sem validade ou sem saldo não aparecem.
- Lotes vencidos aparecem com dias negativos.
- Lotes que vencem hoje aparecem como vencimento hoje.
- Lotes além da janela não aparecem.
- A API valida a janela e retorna 422 para valores fora de 1–365 dias.

## Próximos incrementos

- Notificações configuráveis e alertas de estoque mínimo.
- Ajustes positivos/negativos auditáveis.
- Conversão de unidades compatíveis.
- Entrada de estoque a partir de itens fiscais após associação humana.
- Catálogo, variantes, histórico de preços e comparação normalizada.
