# Fase 7.3 — Eventos e rendimentos da carteira

**Status:** integrada à `main` pela PR #104. Migration 0033 validada em PostgreSQL descartável; 203 testes API, Ruff, PostgreSQL/RLS, Web, Browser Session E2E e CodeQL aprovados. Nenhuma migration aplicada ao Neon.

## Objetivo

Adicionar um ledger auditável de eventos manuais de compra, venda e rendimentos, mantendo quantidades e custo médio das posições. O sistema não executa ordens nem cria movimentações financeiras automaticamente.

## Eventos suportados

### Compra
- Exige quantidade positiva e preço unitário.
- Valor bruto = quantidade × preço unitário.
- Custo de aquisição = valor bruto + taxas + impostos/custos informados.
- Atualiza quantidade e custo médio ponderado da posição.
- Não altera o preço de referência atual da posição.

### Venda
- Exige quantidade positiva e preço unitário.
- Não permite vender mais unidades que a quantidade disponível, inclusive sob concorrência.
- Valor líquido = valor bruto − taxas − impostos/custos.
- Resultado realizado = valor líquido − custo médio unitário × quantidade vendida.
- Reduz quantidade; custo médio das unidades remanescentes não muda.
- Ao zerar a posição, mantém o registro histórico e o item patrimonial vinculado com valor zero.

### Dividendo e juros/rendimentos
- Exigem valor bruto e data.
- Valor líquido = valor bruto − taxas − impostos/custos.
- Não alteram quantidade ou custo médio da posição.
- Não presumem reinvestimento automático.

## Ledger e integridade

- Eventos são imutáveis; correções são feitas por evento compensatório, não edição destrutiva.
- Idempotência por usuário/chave com hash do payload.
- Lock da posição durante aplicação de compra/venda para evitar saldo negativo e custo médio incorreto.
- Valores monetários usam Decimal e arredondamento para duas casas; quantidades e preço unitário preservam precisão de até oito casas.
- A posição mantém quantidade e custo médio consolidados, mas os eventos preservam o histórico de como chegaram ao estado atual.
- FKs compostas e RLS garantem isolamento de posição, evento, usuário e transação financeira.
- Evento pode ter vínculo opcional a uma transação financeira existente; a API valida proprietário, moeda, tipo e valor líquido esperado.
- Um lançamento financeiro pode ser vinculado a no máximo um evento.
- A API não cria receita/despesa, não debita conta e não cria ordem automaticamente. Sem vínculo, o evento é apenas informativo.
- Não alterar preço atual da posição com base no preço de compra/venda; preço de negociação não é necessariamente cotação de referência.

## Campos propostos

Cada evento contém:
- posição e usuário;
- tipo: purchase, sale, dividend ou interest;
- quantidade e preço unitário quando aplicável;
- valor bruto, taxas, impostos/custos e valor líquido;
- resultado realizado quando for venda;
- data/hora com fuso;
- origem/observação;
- transação financeira vinculada opcional;
- chave de idempotência, hash e instante de registro.

## Vínculo com transações financeiras

- Compra aceita somente transação de despesa na mesma moeda, cujo valor corresponda ao bruto + taxas + impostos.
- Venda, dividendo e juros aceitam somente transação de receita na mesma moeda, cujo valor corresponda ao líquido.
- Não criar, alterar, estornar ou excluir a transação vinculada a partir do evento.
- Vínculo é opcional para não bloquear o registro informativo quando o usuário ainda não lançou a movimentação.
- A mesma transação não pode ser vinculada a dois eventos.

## Patrimônio e cálculos

- Compra atualiza quantidade e custo médio ponderado.
- Venda atualiza quantidade e resultado realizado; o valor patrimonial continua quantidade remanescente × preço de referência atual.
- Dividendo/juros ficam separados de valorização de preço.
- Patrimônio líquido continua contabilizando apenas o item patrimonial vinculado à posição.
- Não somar o valor líquido de eventos ao patrimônio automaticamente, evitando duplicar saldo de contas.
- Não calcular rentabilidade total, TWR, MWR/XIRR ou rentabilidade real até especificar metodologia, fluxos, datas, taxas, impostos e tratamento de eventos compensatórios.

## Interface

- Registrar compra, venda, dividendo e juros.
- Mostrar quantidade e custo médio consolidados após cada evento.
- Mostrar resultado realizado por venda e rendimentos recebidos em separado.
- Histórico cronológico, com origem, data, valor bruto/líquido e transação vinculada quando houver.
- Avisos claros quando evento não possui transação financeira vinculada.
- Venda com quantidade superior ao saldo deve ser bloqueada antes de confirmar e validada novamente no servidor.

## Fora do escopo

- Envio de ordens ou integração com corretoras.
- Cotação automática/tempo real.
- Reinvestimento automático de proventos.
- Cálculo fiscal, DARF, IR, preço médio fiscal ou informes.
- Conversão cambial automática.
- Recomendação de ativos, compra, venda ou alocação.
- Rentabilidade total/real antes da metodologia própria ser aprovada.

## Critérios de aceite

1. Compras atualizam quantidade e custo médio ponderado corretamente.
2. Vendas parciais/totais respeitam saldo, concorrência e custo médio.
3. Dividendo/juros não alteram quantidade ou preço de referência.
4. Resultado realizado de venda usa custo médio e valor líquido.
5. Vínculo financeiro é opcional, validado e nunca cria segunda movimentação.
6. Idempotência, atomicidade, locks, FKs compostas e RLS são testados em PostgreSQL.
7. API, Web, lint, migrations, Browser Session E2E e CodeQL aprovados.
8. Migration 0033 validada em banco descartável; não aplicar ao Neon sem autorização.
