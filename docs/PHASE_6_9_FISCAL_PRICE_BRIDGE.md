# Fase 6.9 — Integração fiscal ao histórico de preços

## Objetivo
Permitir que uma linha de NF-e/NFC-e alimente o histórico de preço somente após a confirmação do documento como despesa e a associação explícita da linha a uma variante do catálogo.

## Fluxo
1. Importar XML e revisar a nota.
2. Confirmar a nota como despesa, criando a movimentação financeira única.
3. Selecionar manualmente o produto e a apresentação do catálogo para cada linha.
4. O backend valida proprietário, documento, linha, variante e unidade.
5. A observação é registrada com origem fiscal, data de emissão, quantidade/unidade originais e valor total da linha.
6. Repetir a mesma associação retorna a observação existente; tentar associar a outra variante gera conflito.

## Conversões
- Unidades de embalagem (UN, UND, PC, CX, PCT, FD etc.) usam a quantidade da apresentação cadastrada.
- Massa é normalizada em gramas; volume em mililitros; contagem em unidades.
- Unidades desconhecidas, dimensões incompatíveis e quantidades fora da precisão suportada são rejeitadas.
- Não há conversão massa↔volume, densidade presumida ou associação automática por código de barras.

## Segurança e integridade
- Apenas documentos confirmados como despesa podem gerar preço fiscal.
- A linha precisa pertencer ao documento e ao mesmo usuário.
- A variante precisa pertencer ao produto e ao usuário autenticado.
- Uma linha fiscal gera no máximo uma observação, protegida por unicidade e chave estrangeira composta.
- A origem e os dados originais são preservados para auditoria.

## Limites
Itens com total zero não entram na comparação. Notas confirmadas como receita, pendentes ou rejeitadas não alimentam o histórico. A confirmação financeira continua separada da associação de catálogo e não cria uma segunda movimentação.
