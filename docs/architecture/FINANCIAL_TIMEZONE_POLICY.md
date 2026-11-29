# Política de fuso horário financeiro

## Armazenamento

- Instantes de movimentações e eventos são armazenados como timestamps com fuso e normalizados para UTC no banco.
- Datas de calendário (dia, mês e ano) são interpretadas no fuso IANA do cliente que consulta o relatório.

## Contrato da API

- Clientes podem enviar o cabeçalho `X-Timezone` com um identificador IANA, por exemplo `America/Sao_Paulo`.
- O frontend web envia o fuso detectado pelo navegador via `Intl.DateTimeFormat().resolvedOptions().timeZone`.
- Clientes que não enviam o cabeçalho usam UTC como padrão.
- Identificadores desconhecidos ou inválidos retornam HTTP 422.
- Períodos são inclusivos nas datas solicitadas: o início corresponde à meia-noite local da data inicial e o fim é exclusivo na meia-noite local do dia seguinte à data final.
- Os limites locais são convertidos para UTC com as regras históricas de fuso e horário de verão da base IANA.

## Aplicação

A política é aplicada ao resumo financeiro e aos valores realizados dos orçamentos mensais. Os filtros por timestamp continuam aceitando instantes com offset explícito.

## Evolução

A preferência de fuso deverá futuramente ser persistida no perfil do usuário para manter consistência entre dispositivos. Até lá, a consulta usa o fuso do navegador/cliente, sem alterar o timestamp original das movimentações.
