# Fase 6.1 — Carteira de investimentos e indicadores

## Carteira
- Ativos cadastrados por símbolo, tipo e moeda.
- Compras e vendas são registradas no livro contábil como despesa/receita, com vínculo ao ativo e à conta de liquidação.
- Quantidade e preço médio são atualizados de forma transacional.
- Taxas integram o custo de aquisição e reduzem o resultado da venda.
- Vendas acima da posição disponível são recusadas.
- Operações são idempotentes e o resultado realizado é registrado na venda.

## Cotações e avaliação
- Cotações são informadas manualmente, com origem e data/hora.
- A carteira usa a cotação mais recente registrada e mostra a data da cotação.
- Valor de mercado, custo de aquisição e ganho/perda não realizado são exibidos por ativo e moeda.
- Sem cotação, o valor de mercado e o ganho não realizado ficam indisponíveis; não se inventa preço.

## Indicadores econômicos
- Registros manuais de indicadores por código, valor, unidade, data de referência e fonte.
- A chave código + data de referência impede duplicidade por usuário.

## Limites
- Não há integração automática com B3, corretoras, Banco Central ou provedores de mercado nesta etapa.
- Cotações e indicadores precisam ser informados pelo usuário; não são dados em tempo real.
- Sem conversão cambial, recomendações, cálculo tributário, dividendos, juros sobre capital, eventos corporativos ou importação de notas de corretagem.
- Operações não suportam estorno/reversão nesta etapa; correções exigem fluxo auditável futuro.

## Segurança
- Migration 0017_investments_indicators.
- ENABLE + FORCE RLS e policy sfi_user_isolation nas quatro tabelas.
- Tabelas adicionadas à readiness e ao verificador RLS.
- Nenhuma migration aplicada no Neon.

## Precisão do livro
- Fluxos financeiros de compra/venda são arredondados para centavos antes de gravar no livro contábil.
- Quantidade e preço médio mantêm precisão de até oito casas; taxas integram custo e resultado realizado.
