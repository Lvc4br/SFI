# Fase 4.2 — Dívidas, metas e patrimônio

## Dívidas
- O saldo inicial é igual ao valor original.
- Pagamentos são lançamentos de despesa vinculados à conta de pagamento e à dívida.
- O saldo é reduzido atomicamente; pagamento acima do saldo é recusado.
- A chave de idempotência impede débito duplicado em retries.
- A dívida passa a paid quando o saldo chega a zero.
- Taxa APR e vencimento são metadados informativos nesta etapa; não há apropriação automática de juros, cálculo de CET ou cronograma de amortização.

## Metas
- A meta tem valor-alvo, moeda, data desejada e conta opcional vinculada.
- Aportes são registros de alocação/compromisso para acompanhar o progresso.
- **Aporte não movimenta dinheiro entre contas e não altera o saldo contábil.** Uma transferência bancária real continua sendo uma operação separada.
- Aportes idempotentes atualizam o progresso uma única vez; a meta é concluída ao atingir o alvo.

## Patrimônio
- Itens podem ser ativos ou passivos, com valor, moeda e data de avaliação.
- O patrimônio líquido é calculado por moeda: ativos menos passivos manuais menos saldos das dívidas cadastradas.
- Dívidas ativas e pagas são incluídas com o saldo atual; dívidas arquivadas são omitidas.
- Não some novamente como passivo manual uma dívida já cadastrada no módulo de dívidas.
- Avaliações são informadas pelo usuário; não há cotação automática nesta etapa.

## Segurança
- Migration 0015_debts_goals_patrimony.
- ENABLE + FORCE RLS e policy sfi_user_isolation nas cinco tabelas.
- Tabelas adicionadas à readiness e ao verificador de RLS.
- Nenhuma migration foi aplicada no Neon; exige CI e autorização de implantação no ambiente de desenvolvimento.

## Ainda pendente
- Juros compostos, CET, cronogramas e renegociação.
- Histórico de avaliações e gráficos de evolução patrimonial.
- Metas recorrentes, contribuições automáticas e resgates.
- Edição/arquivamento de itens patrimoniais e relatórios exportáveis.

## Regras contábeis e validação
- Pagamentos de dívidas são despesas vinculadas à conta escolhida e reduzem o saldo da dívida na mesma transação.
- Aportes em metas são apenas acompanhamento de progresso e não movimentam contas.
- Bens e passivos são avaliações informadas pelo usuário; histórico de avaliações e juros compostos ainda não são calculados.
