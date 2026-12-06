# Fase 6.8 — Histórico e comparação normalizada de preços

## Objetivo
Registrar preços observados de apresentações de um mesmo produto e comparar custo por quantidade equivalente, sem confundir preço da embalagem com preço unitário.

## Registro manual
Cada observação registra variante, quantidade de embalagens compradas, valor total pago, data com fuso horário e anotação opcional. O backend calcula a quantidade equivalente e o preço unitário normalizado; o cliente não envia nem controla o resultado calculado.

## Unidades canônicas
- Massa: gramas (g), convertendo kg para g.
- Volume: mililitros (ml), convertendo litros para ml.
- Contagem: unidades (un).
- Massa e volume nunca são comparados entre si.
- Não há conversão automática entre densidades, itens compostos ou unidades desconhecidas.

## Comparação
O endpoint agrupa variantes por unidade canônica, apresenta última observação, mediana do preço normalizado e quantidade de observações na janela selecionada. A indicação de melhor custo só ocorre entre variantes com a mesma unidade canônica e dados dentro da janela.

## Limites
As observações desta fase são manuais. Linhas fiscais só entrarão no histórico após confirmação como despesa e associação explícita do item à variante; essa integração será entregue separadamente. Valores são informativos e não recomendam marcas ou compras.
