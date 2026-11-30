# Fase 2.9 — importação de movimentações por CSV

## Objetivo

Permitir importar um extrato CSV para o histórico financeiro sem inserir dados parcialmente ou duplicar o mesmo arquivo quando a operação for repetida.

## Endpoint

`POST /api/v1/finance/transactions/import-csv`

O endpoint exige autenticação e recebe o conteúdo CSV diretamente no corpo da requisição.

### Formato

Colunas obrigatórias:

- `account_id`: UUID de uma conta do usuário.
- `transaction_type`: `income` ou `expense`.
- `amount`: valor positivo, com ponto decimal ou formato brasileiro (ex.: `1.234,56`).
- `description`: descrição da movimentação.
- `occurred_at`: data/hora ISO 8601 com fuso horário.

Coluna opcional:

- `category_id`: UUID de categoria do usuário, compatível com o tipo da movimentação.

Aceita UTF-8 com ou sem BOM e delimitadores vírgula ou ponto e vírgula.

### Limites e garantias

- Arquivo limitado a 1 MiB e 500 linhas de dados.
- Valida conta, categoria, tipo, valor, data e regra de conta de crédito.
- Todas as linhas são validadas antes do commit.
- A gravação é feita em uma única transação; uma linha inválida impede a importação inteira.
- Chave de idempotência determinística por usuário, número da linha e conteúdo normalizado.
- Reenviar o mesmo arquivo não duplica as linhas já importadas.
- A resposta informa `rows_processed`, `created` e `skipped`.

## Limitações atuais

- A interface Web permite selecionar o arquivo e enviar a importação; o CSV ainda precisa trazer UUIDs das contas e categorias, sem mapeamento automático de colunas/contas de arquivos bancários.
- Não há detecção semântica de duplicatas entre arquivos diferentes ou com ordenação diferente.
- O endpoint não altera saldo manualmente; saldos são derivados das movimentações.

## Critérios de aceite cobertos

- CSV com ponto e vírgula e decimal brasileiro.
- Reenvio idempotente.
- Rejeição de importação parcial quando uma linha aponta para conta inválida.
- Rejeição de payload acima do limite.
