# Fase 7.2 — Carteira informativa de investimentos

**Status:** integrada à `main` pela PR #101. Migration 0032 validada em PostgreSQL descartável; 194 testes API, Ruff, PostgreSQL/RLS, Web, Browser Session E2E e CodeQL aprovados. Nenhuma migration aplicada ao Neon.

## Objetivo

Permitir que cada usuário registre posições de investimento e acompanhe quantidade, custo médio informado, preço de referência informado e evolução de avaliações, sem executar ordens, enviar instruções a corretoras ou prometer cotações em tempo real.

A primeira entrega é manual e rastreável. Integrações com provedores de cotação e eventos de renda variável ficam para etapas posteriores.

## Diagnóstico da base existente

- A fase 4 já possui `PatrimonyItem`, usado no cálculo do patrimônio líquido por moeda.
- A interface atual permite registrar um bem na categoria `investment`, mas guarda apenas valor total e data da avaliação.
- A fase 7.1 já fornece Selic, IPCA e IGP-M via SGS/BCB, com origem, código, data, cache e atualização.
- Uma posição de carteira não pode ser somada novamente como outro ativo patrimonial: isso duplicaria o patrimônio líquido.

## Modelo proposto

### Posição de investimento

Registro por usuário com:
- nome do ativo;
- símbolo/ticker opcional;
- classe (ação, ETF, FII, renda fixa, fundo, criptoativo ou outro);
- mercado/emissor opcional;
- moeda ISO 4217;
- quantidade com precisão adequada a frações;
- custo médio unitário informado;
- preço unitário de referência informado;
- data do preço e origem da avaliação;
- observações.

Os valores monetários e quantidades devem usar Decimal/Numeric, nunca float para cálculos financeiros. A API calcula custo total, valor atual estimado e resultado não realizado nominal.

### Histórico de avaliações

Cada atualização de preço cria um registro imutável com preço unitário, moeda, data de referência, fonte, URL opcional e instante de registro. A posição mantém o valor mais recente para consulta rápida; o histórico preserva a trilha de auditoria.

A atualização manual deve exigir preço não negativo, data explícita e fonte identificada. Não usar data/hora atual como data de mercado sem escolha explícita do usuário.

### Integração patrimonial sem duplicidade

Cada posição deve corresponder a exatamente um item patrimonial do tipo ativo e categoria `investment`. A criação/atualização da posição e do item patrimonial deve ocorrer na mesma transação. O valor do item patrimonial será quantidade × preço unitário mais recente, na mesma moeda.

Ao vincular posição a item de investimento legado, validar proprietário, tipo, categoria e moeda. Uma posição não pode vincular o mesmo item já utilizado por outra posição. Não criar item patrimonial adicional quando houver vínculo válido.

A carteira não deve somar posições novamente no endpoint de patrimônio líquido: o item patrimonial vinculado já é contabilizado ali.

### Segurança e integridade

- Todas as tabelas são multi-tenant, com `user_id`, RLS habilitado/forçado e política de isolamento.
- FKs compostas devem garantir que posição, avaliação e item patrimonial pertençam ao mesmo usuário.
- Chaves de idempotência e hash de payload para criação/atualização repetida.
- Locks ao atualizar posição e valor patrimonial, prevenindo corridas.
- Sem conversão cambial implícita; posições em moedas diferentes permanecem separadas.
- Não inserir movimentações financeiras, receitas, despesas, ordens ou operações em contas automaticamente.
- Não fazer scraping ou simular integração com corretora.
- Fonte manual deve aparecer explicitamente como informada pelo usuário.

## Cálculos e limites

- Custo estimado = quantidade × custo médio unitário.
- Valor de referência = quantidade × preço unitário mais recente.
- Resultado não realizado nominal = valor de referência − custo estimado.
- Percentual nominal = resultado ÷ custo estimado, apenas quando custo for maior que zero.
- Não calcular rentabilidade real nesta fase; isso exige definir metodologia, período, fluxos e tratamento de eventos.
- Não inferir preço, ticker, cotação, dividendos ou rendimento.
- Valores são estimativas informativas, não recomendação de compra/venda.

## Escopo inicial da interface

- Seção de carteira dentro da área Patrimônio.
- Formulário para registrar posição manual.
- Lista de posições com quantidade, custo médio, preço de referência, valor atual e resultado nominal.
- Atualização manual do preço com data e fonte.
- Histórico de avaliações por posição.
- Estados vazios, erros, acessibilidade e layout responsivo.
- Aviso visível de que preço e data foram informados manualmente.

## Fora do escopo desta fase

- Execução, roteamento ou recomendação de ordens.
- Integração com corretoras, custodiantes ou bancos.
- Cotação automática/tempo real.
- Compra/venda, liquidação, proventos, juros, amortização, taxas, splits e grupamentos como eventos.
- Rentabilidade realizada, TWR, MWR/XIRR e rentabilidade real.
- Conversão cambial.
- Tributação, DARF, IR e informes.
- Alertas de preço e rebalanceamento.

## Critérios de aceite

1. Usuário cria, lista e atualiza somente as próprias posições.
2. Posição e item patrimonial são criados/atualizados atomicamente, sem duplicidade no patrimônio líquido.
3. Atualização de preço registra histórico imutável e origem/data explícitas.
4. Cálculos usam Decimal e respeitam precisão e moeda.
5. Idempotência, concorrência e isolamento por usuário são testados em PostgreSQL/RLS.
6. API, Web, lint, Browser Session E2E e CodeQL aprovados.
7. Migrations são validadas em banco descartável; nenhuma migration é aplicada ao Neon sem autorização específica.
