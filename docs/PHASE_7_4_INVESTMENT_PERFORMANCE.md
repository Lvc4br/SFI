# Fase 7.4 — Metodologia de desempenho nominal e real

**Status:** integrada à `main` pela PR #107. Migration 0034 validada em PostgreSQL descartável; 211 testes API, Ruff, PostgreSQL/RLS, Web, Browser Session E2E e CodeQL aprovados. Nenhuma migration aplicada ao Neon.

## Objetivo

Definir uma metodologia reproduzível para desempenho da carteira por posição e por moeda, usando os eventos manuais e as avaliações registradas. Não implementar indicadores de rentabilidade antes de cumprir os requisitos de dados desta especificação.

## Métrica principal: retorno ponderado pelo dinheiro (XIRR)

Usar XIRR (money-weighted return) porque o produto registra aportes, retiradas e rendimentos nas datas informadas pelo usuário. Não chamar o resultado de TWR nem misturar as metodologias.

### Fluxos de caixa

Para cada posição:
- Data inicial de acompanhamento: fluxo negativo equivalente ao custo-base inicial (quantidade inicial × custo médio unitário), arredondado para centavos.
- Compra: fluxo negativo pelo valor líquido de aquisição (bruto + taxas + impostos/custos).
- Venda: fluxo positivo pelo valor líquido de venda (bruto − taxas − impostos/custos).
- Dividendo e juros: fluxo positivo pelo valor líquido recebido.
- Data final: fluxo positivo pelo valor de mercado da quantidade remanescente (quantidade × preço de referência válido na data final).
- Posição encerrada: valor terminal zero; vendas já registradas permanecem nos fluxos.

Eventos são a fonte dos fluxos. Uma transação financeira vinculada é apenas uma referência de auditoria e nunca é somada novamente.

### Data inicial de acompanhamento

A posição criada manualmente é uma fotografia inicial, não um histórico completo de compras. Adicionar `tracking_start_date` explícita à posição:
- Para posições novas, o usuário escolhe a data em que começa o acompanhamento.
- Posições já existentes recebem backfill para a data da migration 0034, com a quantidade e o custo médio vigentes nesse instante como fotografia-base. Eventos anteriores à ativação não são recontados, evitando dupla contagem; isso deve ser apresentado como início do acompanhamento, não como data de aquisição.
- Eventos anteriores à data inicial são rejeitados. Para posições existentes, o histórico anterior à ativação não é reconstruído; posições novas permitem escolher uma data-base explícita.
- O custo-base inicial é tratado como fluxo negativo nessa data.

## Rentabilidade real pelo IPCA

A rentabilidade real será uma segunda XIRR, calculada após deflacionar os fluxos nominais pelo índice acumulado do IPCA:
1. Usar exclusivamente a série mensal oficial do IPCA já registrada pelo SGS/BCB, com código, origem e datas preservados.
2. Construir um índice acumulado mensal a partir das variações percentuais observadas.
3. Converter cada fluxo e o valor terminal para o poder de compra do mês-base de acompanhamento.
4. Calcular XIRR sobre os fluxos deflacionados.
5. Exigir cobertura mensal contínua desde o mês inicial até o mês final. Se houver lacunas, dados insuficientes ou defasagem incompatível, mostrar “indisponível”; nunca interpolar ou inventar inflação.
6. Como o IPCA é mensal, o ajuste é uma aproximação por mês-calendário, não uma correção diária. A interface deve deixar isso explícito e mostrar o mês-base e a última competência IPCA usada.

O cálculo real deve usar avaliações históricas com data não posterior à competência IPCA final. Não usar um preço de referência posterior à data-base real.

## Precisão e algoritmo

- Valores monetários e fluxos permanecem Decimal, com arredondamento monetário a duas casas.
- Quantidades e preços unitários mantêm até oito casas.
- O solucionador de taxa pode usar ponto flutuante somente na iteração numérica; não deve alterar os fluxos monetários.
- A taxa é anualizada usando base de 365 dias.
- Exigir ao menos um fluxo negativo e um positivo.
- Se não houver raiz no domínio válido, se houver raízes múltiplas ou se a convergência falhar, retornar estado explicativo sem número.
- Não substituir uma taxa indefinida por zero.
- Resultados devem incluir moeda, período, data final de avaliação, data da cotação utilizada, quantidade de fluxos e estado da fonte de inflação.

## Agregação da carteira

- Calcular por moeda; não somar BRL, USD e outras moedas sem taxa de câmbio oficial e metodologia separada.
- O resultado total por moeda agrega os fluxos de todas as posições naquela moeda e os valores terminais correspondentes.
- Não calcular uma única taxa global misturando moedas.
- Não duplicar transações financeiras vinculadas.
- Posições sem preço de referência válido na data final devem ser excluídas do resultado agregado e sinalizadas; não assumir preço zero.
- Dividendos e juros entram como fluxos positivos e não como valorização de preço.

## Dados e experiência de usuário

- A posição precisa guardar `tracking_start_date`.
- Histórico de avaliações precisa ter cobertura para a data final selecionada.
- A API deve informar estado: calculado, sem fluxos suficientes, preço desatualizado, IPCA incompleto, múltiplas raízes ou não convergiu.
- A interface deve separar resultado não realizado, resultado realizado, rendimentos e XIRR nominal/real.
- Mostrar metodologia, período, moeda, fontes, datas e avisos de qualidade dos dados.
- Não usar rótulos como “rentabilidade garantida”, “previsão” ou “recomendação”.

## Fora do escopo

- TWR, Modified Dietz ou comparação de benchmark nesta fase.
- Câmbio/consolidação multimoeda.
- Tributação, DARF, IR e preço médio fiscal.
- Projeções, metas de preço ou recomendação de ativos.
- Dados automáticos de corretoras ou execução de ordens.

## Critérios de aceite

1. Fluxo inicial e eventos são mapeados para sinais e datas definidos acima.
2. XIRR nominal usa cashflows do ledger e valor terminal, sem duplicar transações vinculadas.
3. XIRR real usa IPCA mensal acumulado com cobertura contínua e divulga a aproximação mensal.
4. Resultados por moeda não misturam unidades monetárias.
5. Preço desatualizado, lacunas IPCA, ausência de fluxos e múltiplas raízes produzem estados indisponíveis explícitos.
6. Testes de referência cobrem fluxos simples, múltiplas compras/vendas, posição encerrada, dividendos, lacunas IPCA, múltiplas raízes, precisão e arredondamento.
7. Nenhum número é exibido quando a metodologia não tem dados suficientes.
