# Fase 7.5 — Desempenho detalhado e consulta histórica

## Objetivo

Tornar os resultados da fase 7.4 auditáveis na interface: consultar uma data de referência, ver o desempenho por posição e separar resultado realizado, rendimentos e resultado não realizado.

## Consulta histórica

- Usar o parâmetro `as_of_date` da API.
- Quantidade e custo médio históricos são reconstruídos a partir do baseline inicial e dos eventos até a data consultada.
- Valor terminal usa a última avaliação registrada cuja data não seja posterior à data consultada.
- Nunca usar posição atual, evento futuro ou avaliação posterior para calcular uma data passada.
- Preço com mais de 30 dias continua marcado como desatualizado; XIRR fica indisponível quando não há valor terminal válido para posição aberta.
- Posição encerrada tem valor terminal zero e pode ter XIRR calculado a partir dos fluxos de compra/venda.

## Métricas por posição

A API deve expor, quando os dados permitirem:
- XIRR nominal e real e seus estados;
- quantidade reconstruída na data;
- valor de mercado terminal e data da avaliação;
- custo-base remanescente;
- resultado não realizado (valor terminal menos custo-base remanescente);
- resultado realizado acumulado (soma dos resultados das vendas);
- rendimentos líquidos acumulados (dividendos + juros);
- contagem de eventos incluídos no período.

O resultado realizado e os rendimentos podem ser mostrados mesmo quando a cotação terminal está desatualizada. O valor não realizado e o XIRR dependem de avaliação válida.

## Interface

- Seletor de data de referência e ação explícita para recalcular.
- Mostrar XIRR nominal/real por posição e por moeda.
- Exibir separadamente resultado realizado, rendimentos e não realizado.
- Mostrar data do preço usado e idade do preço.
- Indicar posições excluídas de agregados e motivo.
- Exibir início do acompanhamento e data final consultada.
- Não misturar moedas.

## Integridade

- Cálculos no backend; frontend apenas formata valores.
- Histórico usa apenas eventos e avaliações com datas até `as_of_date`.
- Valores financeiros permanecem Decimal e arredondados a centavos.
- Não somar transações financeiras vinculadas novamente.
- Não alterar eventos nem posições ao consultar histórico.
- Não inventar cotação para preencher lacunas.

## Fora do escopo

- Exportação fiscal, relatórios contábeis, benchmarks, câmbio e recomendações.
- TWR/Modified Dietz.
- Cálculo de impostos ou rentabilidade líquida tributária.

## Critérios de aceite

1. Consulta histórica reproduz quantidade, custo e fluxos até a data selecionada.
2. Avaliações posteriores à data consultada nunca são utilizadas.
3. Resultado realizado e rendimentos são independentes da disponibilidade de cotação terminal.
4. Resultado não realizado e XIRR são indisponíveis quando a cotação está ausente/desatualizada.
5. XIRR e agregados permanecem separados por moeda.
6. API, UI, lint, testes de regressão, PostgreSQL/RLS, Browser Session E2E e CodeQL aprovados.
