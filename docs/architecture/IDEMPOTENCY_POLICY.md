# Política de idempotência do SFI

## Regra geral

Cada ação financeira lógica deve receber uma chave de idempotência única, gerada pelo cliente antes do primeiro envio. Se houver timeout ou falha de rede, o cliente deve reutilizar a mesma chave ao repetir exatamente a mesma ação.

- Primeira gravação: HTTP 201 quando o endpoint cria um novo recurso.
- Repetição com a mesma chave e os mesmos dados: HTTP 200 com o recurso já criado.
- Reutilização da chave com dados diferentes: HTTP 409.
- Restrições únicas do PostgreSQL continuam sendo a proteção final contra gravações concorrentes.

## Operações cobertas

- Criação de movimentações.
- Criação de transferências.
- Criação de recorrências.
- Estorno de movimentações.
- Estorno de transferências.
- Conclusão de item de compra, que gera uma despesa financeira.

## Responsabilidade do cliente

A chave identifica uma ação, não uma tentativa HTTP. Portanto, não gere uma chave nova em cada retry. Uma nova ação do usuário deve receber uma nova chave.

## Garantias e limites

As chaves são verificadas no escopo do usuário e do recurso correspondente, usando as constraints únicas do banco. A aplicação recupera o registro original em caso de repetição e trata conflitos de concorrência. A suíte PostgreSQL exercita as operações concorrentes mais sensíveis; SQLite permanece como ambiente rápido para os demais testes.
