# Fase 4.1 — Cartões de crédito, faturas e parcelamentos

## Objetivo

Adicionar um domínio de cartão de crédito integrado ao livro financeiro existente, preservando isolamento multiusuário, idempotência, histórico imutável e consistência de saldos. Esta especificação precede as migrations para evitar que compras, faturas e pagamentos sejam contabilizados duas vezes.

## Decisões de domínio

### Cartão

- Um cartão é uma configuração vinculada a exatamente uma `Account` cujo `account_type` seja `credit`.
- A conta continua sendo a fonte do saldo utilizado. Não criar um segundo saldo independente para o mesmo cartão.
- Configurações: limite total, dia de fechamento (1–31), dia de vencimento (1–31), nome/apelido e estado ativo.
- O dia 31 significa último dia do mês quando o mês não possui esse dia.
- Fechamento e vencimento são calculados no fuso IANA do usuário. Datas persistidas como instantes UTC e períodos como datas locais.
- Um cartão pertence ao usuário proprietário da conta; constraints compostas impedem referências cross-tenant.

### Compra e parcelas

- Uma compra representa o evento comercial original e mantém valor total, data da compra, descrição, categoria e número de parcelas.
- As parcelas são registros individuais com número, valor, vencimento e referência à compra.
- O total das parcelas deve ser exatamente igual ao valor original em centavos. Diferenças de divisão são distribuídas nas primeiras parcelas, sem perda ou criação de centavos.
- Uma compra à vista gera uma parcela.
- A data de competência da despesa é a data da compra; a parcela determina em qual fatura o valor será cobrado.
- As parcelas não criam novas despesas no livro contábil. Cada compra gera exatamente uma movimentação de despesa na conta de crédito; as parcelas apenas distribuem a obrigação entre faturas. O valor utilizado do cartão vem dessa movimentação única.
- Cancelamentos/estornos são eventos compensatórios vinculados à compra/parcela, nunca edição destrutiva de histórico.
- Não permitir excluir compra que já tenha fatura fechada ou pagamento associado.

### Faturas

- A fatura representa o ciclo de cobrança de um cartão e tem período de competência, fechamento, vencimento e estado derivado/gerenciado.
- Estados: `open`, `closed`, `partially_paid`, `paid`, `credited`, `overdue`. `paid` indica quitação do valor líquido devido; `credited` indica obrigação zerada ou crédito excedente causado por estorno. `overdue` é derivado da data local de vencimento do cartão e da existência de saldo pendente; não é uma transição manual.
- Uma parcela pertence a uma única fatura. Parcela comprada até o fechamento entra no ciclo atual; após o fechamento entra no próximo.
- Faturas abertas podem receber novas parcelas. Faturas fechadas preservam seu conjunto de parcelas; correções posteriores entram como ajustes/estornos explícitos.
- O total da fatura é a soma de parcelas e ajustes, não uma nova despesa no resultado financeiro.
- O saldo pendente é total da fatura menos pagamentos e créditos/estornos aplicados, nunca menor que zero.

### Pagamento e conciliação

- Pagar uma fatura é uma transferência entre uma conta de pagamento (checking/savings/cash) e a conta de crédito do cartão, com vínculo único à fatura.
- Pagamento não cria uma segunda despesa: a despesa foi reconhecida na compra. O pagamento reduz o passivo/limite utilizado e movimenta o caixa.
- Pagamento parcial é permitido; impedir pagamento maior que o saldo pendente, salvo crédito excedente explicitamente modelado.
- Pagamentos têm chave de idempotência e unicidade por origem, evitando duplicação por retry.
- Reversão de pagamento é compensatória, vinculada ao pagamento original, e restaura o saldo da fatura sem apagar auditoria.
- A conta de origem deve pertencer ao usuário, não pode ser a própria conta de crédito e deve usar a mesma moeda do cartão.

## Modelo persistente proposto

1. `credit_cards`: `id`, `user_id`, `account_id`, `name`, `credit_limit`, `closing_day`, `due_day`, `timezone` e `created_at`; unique por conta e FKs compostas de propriedade.
2. `credit_card_purchases`: `id`, `user_id`, `credit_card_id`, `category_id`, `description`, `amount`, `installments_count`, `currency`, `purchased_at`, `idempotency_key`; uma movimentação de despesa é criada no livro financeiro.
3. `credit_card_installments`: `id`, `user_id`, `purchase_id`, `invoice_id`, `installment_number`, `amount`; unique por compra e número.
4. `credit_card_invoices`: `id`, `user_id`, `credit_card_id`, `period_start`, `period_end`, `due_date`, `closed_at`; unique por cartão e ciclo.
5. `credit_card_invoice_payments`: `id`, `user_id`, `invoice_id`, `transfer_id`, `amount`, `paid_at`; vínculo único com transferência e FKs compostas. A chave de idempotência é armazenada na transferência associada.

Nomes e detalhes finais podem mudar na implementação após verificar o esquema real das reversões e transferências. Todas as tabelas de propriedade do usuário devem receber RLS ENABLE + FORCE e policy `sfi_user_isolation` na mesma migration, além de entrar no verificador de readiness (`RLS_REQUIRED_TABLES`) e nos testes PostgreSQL.

## Invariantes obrigatórios

- Não permitir cartão associado a conta não-credit ou de outro usuário.
- Não permitir valores nulos, zero ou negativos para limite, compra, parcela ou pagamento.
- Dias de fechamento/vencimento entre 1 e 31; quantidade de parcelas limitada e documentada.
- Soma das parcelas = total da compra, exata em centavos.
- Cada compra tem uma única transação contábil; fatura e pagamento não duplicam despesa.
- Não permitir alterar parcela de fatura fechada sem ajuste auditável.
- Não permitir pagamento acima do saldo em aberto nem moeda divergente.
- Idempotência concorrente protegida por constraint única no banco.
- RLS testada com dois usuários e com reutilização de sessão (A→B→A).
- Todas as datas de corte testadas em fevereiro, meses de 30/31 dias, ano bissexto e fuso com mudança de offset.

## API planejada

- Implementados na PR #70: `POST/GET /api/v1/credit-cards`.
- Implementado: `POST /api/v1/credit-cards/{card_id}/purchases`.
- Implementado: `GET /api/v1/credit-cards/{card_id}/invoices`.
- Implementado: `POST /api/v1/credit-cards/{card_id}/invoices/{invoice_id}/payments`.
- Pendentes: edição/arquivamento de cartões, estorno auditável de compra e ajustes de fatura fechada. Pagamentos de fatura usam a reversão compensatória de transferência existente; a reversão atual também retira o pagamento do saldo quitado da fatura.

## Plano de implementação e saída

1. Criar migration Alembic encadeada após `0013_rate_limit_buckets`, constraints, índices e RLS.
2. Criar modelos SQLAlchemy e registrar todos em `models/__init__.py`.
3. Criar schemas Pydantic com validação de datas, moeda e precisão Decimal.
4. Implementar serviços de calendário de fatura e rateio de parcelas como funções puras testáveis.
5. Implementar operações transacionais e idempotentes; reutilizar transferências/reversões existentes sem duplicar eventos contábeis.
6. Criar testes unitários de calendário/rateio, testes API, isolamento multiusuário, retries concorrentes e PostgreSQL migrations.
7. Criar interface web responsiva para cartão, ciclo atual, limite usado/disponível, faturas, parcelas e pagamento parcial/total.
8. Atualizar documentação, OpenAPI e roadmap.

A implementação inicial está em andamento na PR #70. Ela inclui migration 0014, modelos SQLAlchemy, RLS, endpoints de cartão/compra/fatura/itens/pagamento e testes API. A reversão compensatória de uma transferência de pagamento restaura o saldo pendente da fatura; o estorno genérico de uma compra de cartão é bloqueado até existir um fluxo de ajuste auditável. Permanecem fora deste primeiro corte: interface Web, estornos de compra/pagamento, ajustes auditáveis de fatura fechada e integração automática de extratos. A fase só será considerada concluída quando as invariantes acima estiverem cobertas por testes, a interface estiver integrada e os fluxos completos forem aprovados no CI.


## Estorno integral de compra (implementação em revisão na PR #238)

O endpoint específico `POST /api/v1/credit-cards/{card_id}/purchases/{purchase_id}/reverse?idempotency_key=...` registra um crédito integral no cartão. Ele preserva a compra, parcelas e pagamentos originais, grava cabeçalho e alocações append-only e cria uma transação de entrada na conta de crédito para reduzir o passivo.

A fatura calcula:
- `total_amount`: parcelas originais menos créditos alocados;
- `paid_amount`: pagamentos efetivos não revertidos, preservados como histórico;
- `outstanding_amount`: máximo entre total líquido menos pagamentos e zero;
- `credit_amount`: máximo entre pagamentos históricos menos total líquido e zero.\n- `status`: `credited` quando estornos zeram a obrigação ou geram crédito excedente; `paid` somente quando o total líquido positivo foi quitado sem excedente. Faturas mistas com outras parcelas ainda pendentes mantêm o estado normal de cobrança.\n- Atraso só começa no dia seguinte à data de vencimento no fuso IANA configurado no cartão; o próprio dia do vencimento permanece dentro do prazo.

O excedente permanece vinculado à fatura original e é informativo nesta primeira versão. Não há transporte automático de crédito entre ciclos. Estornos parciais, múltiplos reembolsos por compra e devolução em conta bancária não fazem parte deste fluxo.

A migration `0041_card_purchase_reversals` cria as tabelas com FKs compostas de ownership, restrições de unicidade e RLS forçado. A PR #238 permanece em revisão; a funcionalidade não deve ser considerada homologada até que CI, testes PostgreSQL concorrentes, Browser E2E e CodeQL estejam aprovados.
