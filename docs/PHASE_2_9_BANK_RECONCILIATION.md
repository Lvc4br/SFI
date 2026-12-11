# Fase 2.9 — Conciliação bancária por extratos

## Objetivo
Permitir que a pessoa confira um extrato bancário contra movimentações já registradas no SFI. A conciliação vincula registros existentes; ela **não cria despesas ou receitas automaticamente**, evitando duplicidade e lançamentos não revisados.

## Formatos disponíveis

- CSV UTF-8, até 2 MiB e 5.000 linhas.
- OFX SGML/XML, até 2 MiB e 5.000 lançamentos.
- XLSX, primeira aba, até 2 MiB, 5.000 linhas e limites de arquivos internos/descompactação.
- Todos os formatos usam hash do arquivo, fingerprints por linha, deduplicação e revisão humana.

## Regras CSV
- UTF-8, até 2 MiB e 5.000 linhas.
- Colunas obrigatórias: `date`, `description`, `amount`.
- Coluna opcional: `external_id`, preferida para identificar operações entre extratos sobrepostos.
- Separador vírgula ou ponto e vírgula.
- Valores positivos representam entradas; negativos representam saídas.
- Aceita decimal brasileiro (`1.234,56`) e decimal internacional (`1234.56`), com no máximo duas casas.
- Data pode ser ISO `YYYY-MM-DD` (interpretada ao meio-dia no fuso `X-Timezone`) ou timestamp ISO 8601 com fuso explícito.
- A conta é selecionada antes do envio; contas de crédito usam o módulo de cartões/faturas.

## Fluxo
1. Importar extrato para uma conta própria.
2. Sistema identifica duplicidade por hash do arquivo e impressão digital por linha.
3. Ver pendentes, conciliados e ignorados.
4. Consultar sugestões automáticas por conta, valor, tipo e janela de três dias.
5. Confirmar manualmente a correspondência; o vínculo exige mesma conta, moeda, tipo e valor.
6. Desfazer conciliação ou ignorar linhas sem correspondência.

## Integridade e segurança
- Nenhuma linha de extrato gera transação financeira.
- Uma transação só pode estar vinculada a uma linha de extrato.
- Transações de transferência, reversão ou já revertidas não podem ser conciliadas.
- Ao estornar uma transação conciliada, a linha do extrato volta automaticamente para pendente.
- Importações e linhas pertencem a uma conta e usuário; FKs compostas e RLS ENABLE + FORCE protegem o isolamento.
- Migration `0016_bank_reconciliation` segue `0015_debts_goals_patrimony`; não executar em Neon sem autorização.

## Limites da primeira versão
- Não há conexão Open Finance nem parser PDF habilitado. PDF está especificado na Fase 2.10 e depende de worker isolado e layouts bancários testados.
- CSV e XLSX precisam ser normalizados para as colunas `date`, `description`, `amount` e `external_id` opcional. OFX é interpretado pelo parser próprio.
- Sugestões não conciliam automaticamente; toda confirmação é humana.
- Não há tolerância de centavos, conversão cambial ou conciliação de transferências nesta etapa.
- Importações duplicadas por conteúdo retornam o lote existente; linhas repetidas entre arquivos são ignoradas.

## Critérios de saída
- Importação UTF-8, validação de linhas e idempotência cobertas por testes.
- Correspondências exatas e isolamento multiusuário validados.
- Estorno de movimentação reabre a linha conciliada.
- CI API/Web/PostgreSQL/RLS/Browser Session/CodeQL aprovados.
