# Fase 2.8 — indicadores visuais do dashboard

## Objetivo

Dar uma leitura rápida de como as despesas estão distribuídas e em quais contas o dinheiro está registrado, sem introduzir cálculos financeiros novos nem depender de uma biblioteca de gráficos.

## Entregue no frontend

- **Despesas por categoria:** apresenta até cinco categorias com maior despesa no período do resumo, em BRL.
- **Participação:** cada barra representa a participação daquela categoria no total de despesas em BRL retornado pelo resumo.
- **Saldos por conta:** apresenta até quatro contas não-cartão em BRL, ordenadas pela magnitude do saldo.
- **Escala por conta:** barras são normalizadas em relação à maior magnitude exibida; o valor monetário permanece explícito.
- **Estados vazios:** orientam o usuário quando ainda não há despesas ou contas.
- **Acessibilidade:** barras de categoria expõem `role=progressbar`, nome acessível e valores de 0 a 100; os saldos não dependem apenas de cor.
- **Responsividade:** duas colunas em telas maiores e cartões empilhados em telas estreitas.

## Fonte e regras

- Os dados vêm exclusivamente de `GET /api/v1/finance/summary`.
- O período acompanha o resumo mensal já selecionado pelo dashboard.
- O dashboard não converte moedas. Nesta versão, os cartões visuais exibem apenas BRL para evitar somar ou comparar moedas diferentes.
- A participação é calculada sobre o total de despesas por categoria retornado pela API; não é uma previsão nem uma recomendação de orçamento.
- A barra de saldo mostra magnitude relativa entre contas exibidas, não participação no patrimônio total.

## Limitações conhecidas

- Não há série histórica mensal nem comparação entre períodos; isso exige contrato de API específico.
- Contas em outras moedas e contas de cartão não aparecem nesses cartões.
- A ordenação considera apenas os dados já presentes no resumo; não faz novas chamadas nem altera o estado financeiro.

## Persistência

Nenhuma migration, endpoint ou alteração de modelo foi necessária nesta fase.
