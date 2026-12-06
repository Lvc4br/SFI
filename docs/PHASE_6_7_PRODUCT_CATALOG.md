# Fase 6.7 — Catálogo de produtos e variantes

## Objetivo
Manter um catálogo privado por usuário para identificar produtos comprados, relacionar códigos de barras e representar tamanhos/apresentações sem misturar itens diferentes.

## Modelo
- Produto: nome, marca, categoria textual opcional, código de barras opcional, observações e estado ativo.
- Variante: apresentação, código de barras opcional, quantidade da embalagem e unidade (un, kg, g, l, ml).
- Códigos de barras são únicos dentro do catálogo do usuário; o mesmo código pode existir em contas distintas.
- Variantes pertencem ao produto e ao mesmo usuário por chave estrangeira composta.
- RLS habilitado e forçado nas duas tabelas.

## API
POST /catalog/products
GET /catalog/products?q=&include_inactive=&limit=&offset=
GET /catalog/products/{product_id}
PATCH /catalog/products/{product_id}
POST /catalog/products/{product_id}/variants

## Segurança e limites
O catálogo é privado por usuário. Nenhum código de barras será considerado prova de autenticidade fiscal. A correspondência automática com linhas fiscais será implementada em fase própria e sempre sujeita a confirmação humana. A unidade da embalagem é registrada literalmente; não há conversão automática entre massa e volume.

## Próximos passos
Histórico de preços com quantidade/unidade normalizadas, comparação por unidade base e integração explícita com linhas fiscais e produtos da despensa.
