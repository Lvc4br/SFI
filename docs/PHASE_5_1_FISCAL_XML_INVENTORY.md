# Fase 5.1 — NF-e XML e estoque

## Importação
- Recebe XML de NF-e (NFe / nfeProc), limitado a 2 MiB e processado em streaming.
- Rejeita DTD e declarações ENTITY, valida chave de acesso de 44 dígitos e dígito verificador, e valida campos monetários/quantidades.
- Extrai emitente, número, série, emissão, total e itens.
- Registra uma única despesa contábil na conta bancária escolhida; não cria uma despesa por item.
- A chave de acesso é única por usuário; retry do mesmo XML é idempotente e conteúdo diferente com a mesma chave é conflito.
- O XML bruto não é armazenado. É guardado somente o hash SHA-256 e os dados estruturados extraídos.

## Estoque
- Produtos são identificados por código de barras quando disponível; sem GTIN, usa nome normalizado e unidade.
- A importação gera movimentos de entrada e atualiza quantidade e custo médio ponderado.
- Saídas de estoque são idempotentes e não criam nova despesa, pois a compra já foi reconhecida na importação da NF-e.
- Quantidade negativa é bloqueada.

## Limites
- Somente NF-e XML; PDF, NFC-e, OCR, captura de imagem e layouts proprietários ainda não são suportados.
- A classificação contábil/categoria ainda é manual; a despesa importada fica sem categoria.
- A importação presume BRL e exige conta bancária BRL.
- O cadastro de produto e o custo médio ainda não oferecem edição, ajuste manual, inventário físico ou transferência entre depósitos.
- O documento é importado como imported; fluxo de revisão/aprovação e conciliação ainda pendente.

## Segurança
- Migration 0016_fiscal_inventory.
- ENABLE + FORCE RLS e policy sfi_user_isolation nas quatro tabelas.
- Tabelas adicionadas à readiness e ao verificador RLS.
- Nenhuma migration aplicada no Neon.

## Precisão de estoque
- O custo unitário médio usa o valor efetivo do item dividido pela quantidade, ponderado pelo estoque anterior.
- O total da NF-e gera uma única despesa; os itens não geram despesas duplicadas.
