# Fase 7.6 — Avaliação preliminar de provedores de cotação

## Objetivo e decisão

Avaliar fontes possíveis para o primeiro adaptador de cotações do SFI, considerando cobertura brasileira, atualização, custo, licença de exibição/cache, rastreabilidade e continuidade operacional.

**Decisão atual: nenhum provedor está aprovado para produção.** A documentação pública permite reduzir a lista, mas não substitui a revisão do caso de uso concreto, dos termos contratuais aplicáveis e da cobertura real dos ativos da carteira. A arquitetura deve continuar compatível com atualização manual até essa aprovação.

## Comparação preliminar

### brapi

- Cobertura declarada de ações, FIIs, fundos, ETFs, BDRs, Tesouro e outros dados brasileiros, com API REST e autenticação por token.
- A página de planos consultada apresenta Startup por R$ 99,99/mês equivalente, cobrado anualmente por R$ 1.199,90, com 150 mil requisições/mês e atualização aproximada a cada 15 minutos. O plano Pro aparece por R$ 116,66/mês equivalente, cobrado anualmente por R$ 1.399,90, com 500 mil requisições/mês e atualização aproximada a cada 5 minutos.
- A FAQ específica permite exibir, armazenar em cache e persistir dados dentro do próprio produto, montar séries históricas e publicar indicadores derivados, mas proíbe entregar os dados brutos a terceiros como feed/API/base ou criar proxy/espelho concorrente.
- A própria brapi declara não ser distribuidora/redistribuidora licenciada da B3, não utilizar feed licenciado da B3 e não oferecer contrato individual nem SLA. Portanto, não atende a uma exigência de cadeia licenciada B3 ou SLA formal.
- **Avaliação:** melhor candidato inicial para um piloto de integração informativa de ativos brasileiros, condicionado a confirmar por escrito o escopo de uso do SFI, as fontes efetivas de cada endpoint, retenção/cache, atribuição e limitações de cada classe. Não apresentar como cotação B3 licenciada, tempo real ou garantia de continuidade.

### Twelve Data

- A página de preços separa claramente uso pessoal/interno de uso comercial. Planos individuais não permitem mostrar dados a usuários externos do app/site; para isso é necessário plano Business.
- Os planos pessoais publicados variam de gratuito a centenas de dólares por mês, mas esses preços não representam autorização para exibição pública/comercial.
- Os termos limitam redistribuição e exibição externa, salvo autorização explícita por plano/add-on ou acordo escrito; provedores de terceiros podem exigir acordos e taxas adicionais.
- **Avaliação:** não usar plano individual para um SFI com usuários externos. Manter como alternativa somente após cotação comercial, confirmação da cobertura dos mercados necessários e autorização de exibição/redistribuição.

### B3 / distribuidores licenciados

- A B3 informa que acesso a dados em tempo real ou com atraso de até 15 minutos e distribuição interna/externa exige contrato de Market Data conforme o perfil de uso.
- A B3 também informa que dados de fim de dia e históricos a partir de D-1 obtidos por suas plataformas podem ser distribuídos por distribuidores/redistribuidores sem custo e sem autorização prévia, e cita o produto UP2DATA para dados de fim de dia.
- **Avaliação:** caminho de referência quando for necessária cadeia oficial/licenciada; investigar acesso e custos do UP2DATA ou de distribuidor autorizado. A dispensa de taxa citada para D-1 não significa que qualquer consumidor tenha acesso direto gratuito ao feed ou que qualquer redistribuição esteja automaticamente autorizada.

## Recomendação técnica

1. Manter avaliações manuais e o último preço válido como fonte de continuidade.
2. Implementar primeiro o contrato canônico e o framework de adaptadores, sem acoplar o domínio a um fornecedor.
3. Para prova de conceito, testar a brapi somente com ativos de teste e sem persistir ou exibir dados fora do escopo permitido.
4. Antes de ativar um provedor em produção, registrar a decisão de licença por endpoint/classe de ativo, plano, custo, quota, frequência, atraso, retenção, cache, atribuição, redistribuição e suporte.
5. Se a cobertura ou licença da fonte não atender a um instrumento, manter esse instrumento como manual-only; não usar scraping nem substituir silenciosamente por outra fonte.
6. Não adicionar credenciais ao repositório, bundle Web, fixtures ou logs.

## Critérios para aprovar o primeiro provedor

- Cobertura comprovada para os instrumentos e mercados suportados na primeira entrega.
- Autorização explícita para o modo de exibição do SFI e para o cache/histórico pretendido.
- Fonte, moeda, unidade, tipo de preço, timestamp de mercado e timestamp de coleta disponíveis ou documentadamente indisponíveis.
- Limites, frequência de atualização, quotas, custos e política de falha conhecidos.
- Processo de revogação/desativação e comportamento manual-only testados.
- Revisão dos termos e, quando necessário, confirmação escrita do fornecedor.

## Fontes consultadas

- brapi — [documentação](https://brapi.dev/docs), [planos](https://brapi.dev/pricing), [uso em app comercial](https://brapi.dev/faq/posso-usar-a-brapi-para-construir-um-app-comercial-ou-para-minha-empresa), [licenciamento B3 e limites](https://brapi.dev/faq/a-brapi-e-distribuidora-licenciada-da-b3).
- Twelve Data — [preços individuais e comerciais](https://twelvedata.com/pricing), [termos de uso](https://twelvedata.com/terms).
- B3 — [perguntas frequentes de Market Data](https://www.b3.com.br/pt_br/market-data-e-indices/servicos-de-dados/market-data/distribuidores/perguntas-frequentes/).

## Fora do escopo

Nenhuma chave foi criada, nenhum plano foi contratado, nenhum provedor foi conectado e nenhuma cotação externa foi gravada. Esta avaliação não constitui parecer jurídico nem recomendação de investimento.
