# Fase 7.6 — Avaliação preliminar de provedores de cotação

## Decisão

**Nenhum provedor está aprovado para alimentar a carteira de produção do SFI.** A atualização manual permanece como caminho de produção. Esta triagem identifica alternativas para testes isolados e futuras negociações; não constitui aprovação jurídica, contratação ou direito de exibição a usuários finais.

## Comparação

### brapi — sandbox brasileiro, não produção

- API focada no mercado brasileiro e cobertura declarada de ações, FIIs, fundos, ETFs, BDRs, Tesouro e outros dados.
- Os planos publicados incluem limites mensais e atrasos distintos; preço, frequência e cobertura devem ser confirmados no momento da contratação.
- A brapi informa que não é distribuidora/redistribuidora licenciada da B3 e que não utiliza feed licenciado da B3. Também não oferece SLA contratual.
- **Decisão:** pode ser avaliada em sandbox com instrumentos de teste, sem tornar os dados disponíveis a usuários de produção. Não tratar como feed oficial/licenciado da B3 nem como cotação em tempo real. Qualquer uso futuro depende de confirmação escrita sobre direitos de exibição no SFI, fontes por endpoint, retenção/cache, atribuição e limitações de redistribuição.

### Twelve Data — alternativa comercial global

- A documentação separa uso pessoal/interno de uso comercial. Exibição externa requer plano/direitos comerciais apropriados; redistribuição pode exigir acordo separado.
- A cobertura do mercado brasileiro, direitos por classe/bolsa, preço regional e taxas adicionais precisam de proposta formal.
- **Decisão:** não usar plano pessoal/gratuito para usuários externos. Manter em avaliação somente após cotação comercial e confirmação escrita de cobertura e direitos necessários.

### CoinGecko — candidato separado para criptoativos

- Os planos comerciais incluem direitos de exibição conforme o plano e atribuição; redistribuição, revenda, sublicenciamento ou oferta de feed exigem licença específica.
- Não substitui fonte de ações, FIIs, fundos ou renda fixa brasileira.
- **Decisão:** avaliar apenas se criptoativos fizerem parte do escopo priorizado, com revisão de plano, atribuição, cache e direitos de uso.

### B3 / distribuidores licenciados — referência para dados de bolsa

- A B3 diferencia licenças de uso interno, desenvolvimento de produto e distribuição. Dados intradiários em tempo real ou atrasados podem exigir contrato e aprovação conforme o uso.
- Dados EOD/históricos D-1 têm tratamento distinto, que não deve ser generalizado para dados intradiários, índices ou outros campos.
- **Decisão:** caminho preferencial para requisitos que demandem cadeia oficial/licenciada. Investigar acesso EOD/D-1 e distribuidores autorizados, sem presumir acesso direto gratuito ou direito irrestrito de redistribuição.

### Alpha Vantage — baixa prioridade para o primeiro recorte

- A documentação distingue dados históricos, atrasados e realtime para ações dos EUA; uso comercial deve ser confirmado com vendas.
- **Decisão:** não é candidato inicial para a carteira brasileira. Reavaliar apenas se ativos dos EUA entrarem no escopo e houver proposta comercial compatível.

## Política operacional enquanto não houver aprovação

1. Avaliações manuais continuam sendo a fonte de produção.
2. Dados de sandbox não atualizam posições, patrimônio, XIRR nem relatórios de usuários.
3. Nenhum plano é contratado e nenhuma chave é armazenada no repositório.
4. Nenhuma cotação é exibida externamente até documentar licença, atribuição, cobertura, atraso, cache, retenção, quotas, custo e suporte.
5. Instrumentos sem fonte elegível permanecem manual-only.
6. Não usar scraping, proxies de feeds nem substituição silenciosa de fonte.

## Critérios para aprovação futura

- Cobertura validada por instrumento, classe, mercado e moeda.
- Direito de exibição para aplicação autenticada multiusuário e histórico/cache pretendidos.
- Atribuição, retenção, redistribuição e limites documentados.
- Tipo de preço, timestamp de mercado, timestamp de coleta e origem identificáveis.
- Custo total, quotas, frequência, atraso, suporte e SLA (se houver) conhecidos.
- Desativação segura e retorno a manual-only testados.
- Revisão dos termos e confirmação escrita quando necessária.

## Fontes oficiais consultadas

- brapi: [documentação](https://brapi.dev/docs), [preços](https://brapi.dev/pricing), [uso comercial](https://brapi.dev/faq/posso-usar-a-brapi-para-construir-um-app-comercial-ou-para-minha-empresa), [fontes de dados](https://brapi.dev/faq/fonte-de-dados), [licenciamento B3](https://brapi.dev/faq/a-brapi-e-distribuidora-licenciada-da-b3).
- Twelve Data: [preços comerciais](https://twelvedata.com/pricing-business), [termos](https://twelvedata.com/terms).
- CoinGecko: [planos e licenças](https://www.coingecko.com/en/api/pricing).
- Alpha Vantage: [documentação](https://www.alphavantage.co/documentation/).
- B3: [FAQ Market Data](https://www.b3.com.br/pt_br/market-data-e-indices/servicos-de-dados/market-data/distribuidores/perguntas-frequentes/), [política de consumo](https://www.b3.com.br/data/files/75/95/28/D6/9D881A10F75B881AAC094EA8/Market%20Data%20B3%20Consumption%20Policy%20V1.2.1.pdf).

## Fora do escopo

Nenhum provedor foi conectado, contratado ou aprovado para produção. Nenhuma chave, cotação, migration ou dado Neon foi alterado. Esta avaliação não é recomendação de investimento nem parecer jurídico.
