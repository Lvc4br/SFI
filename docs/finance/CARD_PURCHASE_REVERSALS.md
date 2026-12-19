# Estorno de compras no cartão — contrato de domínio

Status: implementação candidata na PR #238. A revisão 0042 usa identificador Alembic compatível com o limite de 32 caracteres. O fixture PostgreSQL instala a migration real 0042 após criar o schema de teste, para exercitar os triggers. No head `32f030ed77684bcaca36847fba91a79909e0cba4`, CI `50429308258`, Browser Session E2E `50429308378` e CodeQL `50429308252` concluíram com sucesso; a PR continua Draft e sem integração em `main`. O CI validou API (pytest, smoke test Alembic, roles mínimas, RLS e revision), Web, Worker, PDF Parser e PDF Sandbox; Desktop Windows foi ignorado por não haver alteração nessa área. O E2E confirmou sessão por cookies/refresh entre abas e jornada de dashboard/estorno no navegador. Os checks automatizados não substituem revisão e homologação operacional.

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
- Compra de R$ 120,00 em três parcelas, primeira fatura paga e duas futuras abertas: o crédito é alocado às três parcelas originais. A fatura da parcela já paga passa a exibir `credit_amount`; as parcelas futuras deixam de compor o valor devido em suas faturas de origem.
- Compra de R$ 120,00 com fatura integralmente paga: o pagamento original permanece. A fatura passa a exibir `credit_amount` de R$ 120,00; não há compensação automática em ciclos posteriores nesta primeira entrega.
- Compra parcelada em que parte das parcelas já foi paga: o crédito de cada parcela paga aparece na `credit_amount` da respectiva fatura; parcelas ainda não pagas são compensadas na respectiva fatura. Nenhum pagamento bancário é apagado ou revertido.

## 3. Registros e invariantes necessários

A implementação introduz registros append-only, com ownership composto:
- cabeçalho de estorno: usuário, compra, chave idempotente, valor, moeda, data, motivo opcional e timestamp de criação;
- alocações de estorno: usuário, estorno, parcela, fatura e valor alocado; a FK composta garante que a fatura corresponde à parcela;
- triggers PostgreSQL rejeitam UPDATE/DELETE nos registros de estorno e alocação, tornando o histórico imutável também no banco;
- crédito remanescente de cartão derivado de alocações sobre parcelas já pagas ou saldo não absorvido por obrigações abertas.

Invariantes:
- soma de todas as alocações = valor integral do estorno; o PostgreSQL valida a completude no commit por constraint trigger diferido;
- cada alocação deve pertencer a uma parcela da mesma compra estornada e cobrir o valor integral da parcela; trigger BEFORE INSERT bloqueia alocações cruzadas ou parciais;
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

O endpoint implementa os seguintes controles:
- exigir chave idempotente de 16–100 caracteres;
- retornar o mesmo estorno para repetição com a mesma chave e mesma compra;
- rejeitar chave já usada com outra compra;
- rejeitar nova chave quando a compra já estiver estornada;
- serializar com pagamento e estorno de pagamento de fatura usando o mesmo bloqueio de fatura;
- validar ownership, moeda, integridade de parcelas e consistência da transação original antes de gravar.

A idempotência é reforçada por restrições únicas no PostgreSQL, além das verificações da aplicação.

## 5. API

`POST /api/v1/credit-cards/{card_id}/purchases/{purchase_id}/reverse?idempotency_key=...`

Corpo inicial:
```json
{ "reason": "Compra cancelada pelo estabelecimento", "reversed_at": "2026-12-15T12:00:00Z" }
```

A data pode ser omitida e assumir o instante atual. Não aceitar valor/moeda no payload: o estorno V1 é integral e usa o valor/moeda imutáveis da compra. Resposta contém IDs da compra/estorno, valor/moeda, timestamp, alocações por fatura e valores `credit_amount` resultantes. Repetição idempotente retorna HTTP 200; criação retorna HTTP 201; compra inexistente/fora do usuário retorna 404; conflito de chave, compra já estornada ou histórico inconsistente retorna 409.

O endpoint genérico `/finance/transactions/{id}/reverse` continua recusando transações `card-purchase:` e aponta para o fluxo específico.

## 6. Implementação e validação

- [x] Migration aditiva 0041, FKs compostas, unicidade, RLS forçado e triggers de imutabilidade.
- [x] Migration `0042_card_purchase_rev_integrity` reforça invariantes no banco: rejeita parcela de outra compra, alocação parcial e estorno sem cobertura integral das parcelas.
- [x] Modelos de estorno e alocação; cálculo de total líquido, pagamento efetivo, pendência e crédito excedente.
- [x] Endpoint transacional com bloqueios estáveis e idempotência PostgreSQL.
- [x] Interface Web com confirmação, histórico e indicadores de crédito.
- [x] Atualização da exportação de dados, verificadores RLS e documentação.
- [x] Testes API para compra paga parcialmente, histórico, idempotência, ownership, valores de fatura e saldo bancário.
- [x] Testes PostgreSQL para retry concorrente e corrida entre pagamento e estorno.
- [x] Teste PostgreSQL adicional garante que o banco rejeita alocações de outra compra, alocações parciais e estornos sem alocação completa; o fixture instala a migration real 0042 antes do cenário.
- [x] CI `50429308258`, Browser Session E2E `50429308378` e CodeQL `50429308252` passaram no head documental `32f030ed77684bcaca36847fba91a79909e0cba4`.
- [ ] Revisão final, homologação operacional e merge por PR.

## 7. Fora do escopo

- Estorno parcial ou múltiplos reembolsos por compra.
- Estorno de pagamento de fatura como parte do estorno da compra.
- Reembolso em conta bancária.
- Alteração retroativa de parcelas/faturas ou exclusão de lançamentos históricos.
- Integração com adquirente/bandeira ou confirmação automática de reembolso do estabelecimento.

A aprovação dos gates automatizados não equivale à homologação operacional nem declara o release concluído. A issue só deve ser encerrada após revisão final e validação dos gates de release aplicáveis.
