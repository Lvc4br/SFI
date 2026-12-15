# Estorno de compras no cartão — contrato de domínio

Status: proposta técnica para a issue #237. Este documento define o comportamento contábil antes da implementação; não altera dados nem habilita o endpoint.

## 1. Modelo financeiro existente

Uma compra no cartão cria:
- um registro `CreditCardPurchase` imutável como origem;
- uma `Transaction` de despesa na conta de crédito, com chave `card-purchase:{purchase_id}`;
- uma ou mais `CreditCardInstallment` positivas, cada uma vinculada à fatura correspondente.

O pagamento de fatura cria uma `Transfer` entre conta bancária e conta de crédito, duas transações e um `CreditCardInvoicePayment`. Estornar essa transferência reverte o pagamento inteiro e marca `reversed_at`; não é equivalente a devolver uma compra.

O estorno genérico de transação bloqueia corretamente `card-purchase:`.

## 2. Política contábil adotada

O estorno de compra é um **crédito do estabelecimento no cartão**, não um estorno automático do pagamento bancário.

1. A compra original e suas parcelas nunca são apagadas ou reescritas.
2. O estorno integral é registrado uma única vez, ligado à compra original e com motivo/data/chave de idempotência.
3. Cada parcela recebe um ajuste de crédito separado, vinculado à parcela e à fatura originais. O ajuste tem valor positivo e reduz o total líquido devido daquela fatura.
4. Pagamentos já realizados permanecem como fatos históricos. O estorno não reverte transferências de pagamento, pois isso retiraria dinheiro da conta bancária e duplicaria a compensação.
5. Se uma fatura tiver sido paga antes do crédito, a diferença entre pagamentos efetivos e total líquido devido aparece como `credit_amount` naquela fatura. Nesta primeira entrega, esse crédito é informativo e permanece vinculado à fatura original; não é automaticamente transferido para faturas futuras nem tratado como saldo bancário. Um mecanismo de crédito transportável entre ciclos exige um ledger próprio e ficará fora deste primeiro endpoint.
6. Se houver parcelas futuras não pagas, o crédito reduz essas obrigações nas faturas originais. Se o crédito reduzir o total líquido abaixo dos pagamentos já realizados, o excedente é exibido em `credit_amount` na fatura afetada.
7. O estorno é integral na V1 deste fluxo. Estorno parcial/reembolso parcial fica fora do contrato inicial e exige alocação explícita por valor.

### Exemplos

- Compra de R$ 120,00, fatura ainda aberta e sem pagamento: crédito de R$ 120,00 reduz o total líquido da fatura a zero.
- Compra de R$ 120,00 em três parcelas, primeira fatura paga e duas futuras abertas: o crédito é alocado às três parcelas originais. A parcela já paga gera crédito do cartão; as futuras deixam de compor o valor devido.
- Compra de R$ 120,00 com fatura integralmente paga: o pagamento original permanece. A fatura passa a exibir `credit_amount` de R$ 120,00; não há compensação automática em ciclos posteriores nesta primeira entrega.
- Compra parcelada em que parte das parcelas já foi paga: o crédito de cada parcela paga compõe crédito disponível; parcelas ainda não pagas são compensadas na respectiva fatura. Nenhum pagamento bancário é apagado ou revertido.

## 3. Registros e invariantes necessários

A implementação deverá introduzir registros append-only, com ownership composto:
- cabeçalho de estorno: usuário, compra, chave idempotente, valor, moeda, data, motivo opcional e timestamp de criação;
- alocações de estorno: usuário, estorno, parcela, fatura e valor alocado; a FK composta garante que a fatura corresponde à parcela;
- triggers PostgreSQL rejeitam UPDATE/DELETE nos registros de estorno e alocação, tornando o histórico imutável também no banco;
- crédito remanescente de cartão derivado de alocações sobre parcelas já pagas ou saldo não absorvido por obrigações abertas.

Invariantes:
- soma das alocações por parcela = valor do estorno; o crédito remanescente é uma parcela dessas alocações cuja obrigação já foi paga ou não pode mais ser absorvida por faturas abertas, portanto não deve ser somado novamente ao total alocado;
- soma dos estornos de uma compra nunca excede o valor original; no contrato integral, no máximo um estorno por compra;
- uma parcela não pode receber alocação superior ao valor original ainda não estornado;
- total líquido de fatura = soma das parcelas - créditos alocados às parcelas;
- pagamentos efetivos continuam sendo a soma dos pagamentos não revertidos;
- crédito da fatura = max(pagamentos efetivos - total líquido, 0);
- pendência = max(total líquido - pagamentos efetivos, 0);
- crédito disponível do cartão não pode ser tratado como saldo bancário nem como receita;
- nenhuma operação altera/apaga a compra, parcela, transferência ou pagamento original.

A resposta de fatura precisa distinguir `total_amount` (líquido), `paid_amount` (pagamento efetivo histórico), `outstanding_amount` (pendência) e `credit_amount` (crédito excedente). Não limitar artificialmente `paid_amount` ao total líquido, pois isso esconderia pagamento histórico.

## 4. Concorrência e idempotência

Ordem de bloqueio transacional:
1. compra original com `FOR UPDATE`;
2. parcelas da compra em ordem estável de ID;
3. faturas afetadas em ordem estável de ID;
4. recalcular pagamentos não revertidos e alocações já existentes;
5. inserir estorno e alocações atomicamente.

O endpoint deve:
- exigir chave idempotente de 16–100 caracteres;
- retornar o mesmo estorno para repetição com a mesma chave e mesma compra;
- rejeitar chave já usada com outra compra;
- rejeitar nova chave quando a compra já estiver estornada;
- serializar com pagamento e estorno de pagamento de fatura usando o mesmo bloqueio de fatura;
- validar ownership, moeda, integridade de parcelas e consistência da transação original antes de gravar.

A idempotência deve ser garantida por restrições únicas no PostgreSQL, não apenas por consulta prévia.

## 5. API proposta

`POST /api/v1/credit-cards/{card_id}/purchases/{purchase_id}/reverse?idempotency_key=...`

Corpo inicial:
```json
{ "reason": "Compra cancelada pelo estabelecimento", "reversed_at": "2026-12-15T12:00:00Z" }
```

A data pode ser omitida e assumir o instante atual. Não aceitar valor/moeda no payload: o estorno V1 é integral e usa o valor/moeda imutáveis da compra. Resposta deve conter IDs da compra/estorno, valor/moeda, timestamp, alocações por fatura e crédito remanescente. Repetição idempotente retorna HTTP 200; criação retorna HTTP 201; compra inexistente/fora do usuário retorna 404; conflito de chave, compra já estornada ou histórico inconsistente retorna 409.

O endpoint genérico `/finance/transactions/{id}/reverse` continuará recusando transações `card-purchase:` e apontará para o fluxo específico.

## 6. Plano de implementação e testes obrigatórios

1. Migração aditiva para cabeçalho/alocações de estorno e índices/restrições compostas de ownership.
2. Cálculo centralizado de total líquido, pago, pendente e crédito da fatura; atualizar respostas e linhas da fatura sem quebrar clientes atuais.
3. Endpoint transacional com bloqueios estáveis e idempotência PostgreSQL.
4. Testes PostgreSQL: compra à vista e parcelada; faturas aberta/fechada/parcial/paga; parcelas em múltiplas faturas; crédito excedente por fatura; retry igual e chave divergente; dois estornos concorrentes; estorno concorrente com pagamento; estorno concorrente com reversão de pagamento; ownership e histórico inconsistente.
5. Verificar que saldo da conta de crédito é reduzido pelo crédito do estorno uma única vez e que conta bancária não recebe crédito artificial.
6. Atualizar documentação/API e depois integrar UX Web para ação de estorno, confirmação e histórico.

## 7. Fora do escopo

- Estorno parcial ou múltiplos reembolsos por compra.
- Estorno de pagamento de fatura como parte do estorno da compra.
- Reembolso em conta bancária.
- Alteração retroativa de parcelas/faturas ou exclusão de lançamentos históricos.
- Integração com adquirente/bandeira ou confirmação automática de reembolso do estabelecimento.

Este contrato não declara a funcionalidade implementada. A issue só deve ser encerrada após migração, endpoint, testes PostgreSQL concorrentes, segurança e documentação estarem concluídos.
