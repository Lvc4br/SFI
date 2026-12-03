# Fase 5.1 — Ingestão e revisão de NF-e/NFC-e

## Objetivo
Receber XML fiscal, extrair os dados do emitente, destinatário, valores e itens, e permitir que a pessoa revise o documento antes de criar uma movimentação financeira.

## Escopo
- NF-e modelo 55 e NFC-e modelo 65 em XML UTF-8, até 2 MiB.
- Parser XML endurecido com `defusedxml`; rejeita DTD e entidades.
- Chave de acesso de 44 dígitos, emitente, destinatário, número, série, data, total e itens.
- Até 500 itens por documento, com código, descrição, NCM, CFOP, unidade, quantidade, preço unitário e total.
- Protocolo de autorização, quando presente, aceita apenas cStat 100 ou 150.
- Deduplicação por usuário + chave de acesso e hash do XML.
- Estados `pending_review`, `confirmed` e `rejected`.
- Exportação de dados pessoais inclui XML original e itens extraídos.

## Fluxo humano
1. Enviar XML.
2. Revisar emitente, destinatário, data, total e itens.
3. Escolher conta BRL, tipo (receita/despesa) e categoria opcional.
4. Confirmar para criar uma única movimentação idempotente.
5. Ou rejeitar com motivo; documentos rejeitados não criam movimentação.

## Integridade e segurança
- O parser não executa conteúdo XML e limita tamanho/quantidade de itens.
- O XML original é mantido para auditoria e exportação pessoal.
- As tabelas usam FKs compostas, índices e RLS ENABLE + FORCE.
- Itens e documentos são sempre filtrados pelo usuário autenticado.
- Conta de crédito é bloqueada: compras no crédito continuam no fluxo de cartões/faturas.
- A direção receita/despesa é escolhida pela pessoa na revisão; não é inferida do XML.
- A importação nunca cria transação automaticamente.
- Migration `0017_fiscal_documents` segue `0016_bank_reconciliation`; não aplicar no Neon sem autorização.

## Limites
- Não há suporte a NFSe, CT-e, OFX, PDF, OCR, XLS/XLSX ou integração Open Finance.
- Não há catálogo global de produtos, normalização de variantes ou histórico de preços nesta etapa.
- XML sem protocolo é aceito para revisão, mas o estado de autorização aparece como não informado.
- XML com protocolo diferente de 100/150 é rejeitado.
- Valores monetários e dados fiscais são extraídos; cálculos tributários não são realizados.

## Critérios de saída
- XML malformado e payloads com DTD/entidades bloqueados.
- Deduplicação, confirmação idempotente e rejeição auditável cobertas por testes.
- Exportação de dados pessoais inclui XML e itens.
- PostgreSQL/RLS, CI API/Web, Browser Session E2E e CodeQL aprovados.
