# Fase 7.6 — Governança de cotações e atualização de preços

## Objetivo

Preparar a carteira para receber cotações externas de forma confiável, rastreável e compatível com os limites de uso de cada fonte. Uma cotação indicativa nunca deve ser apresentada como preço garantido, e nenhuma integração externa pode alterar eventos financeiros ou executar ordens.

## Estado atual confirmado

- Posições aceitam preço e data informados manualmente.
- Cada avaliação registra preço unitário, data de referência, fonte, URL, instante de registro e chave idempotente.
- O histórico de avaliações é imutável pela API; a avaliação mais recente por data atualiza a posição e o item patrimonial vinculado.
- O desempenho histórico usa a avaliação válida até a data consultada e sinaliza preço com mais de 30 dias como desatualizado.
- Ainda não existe catálogo de provedores, atualização automática, política por mercado/classe nem monitoramento de falha/atraso por fonte.

## Princípios obrigatórios

1. Proveniência completa: provedor, instrumento/símbolo resolvido, mercado, moeda, preço, unidade, timestamp de mercado, timestamp de coleta, tipo de preço (tempo real, atrasado, fechamento ou indicativo), referência da fonte e versão do adaptador.
2. Data de mercado não é data de coleta. Nunca usar o horário em que o SFI consultou a fonte como se fosse o horário em que o preço foi formado.
3. Sem falsa precisão: respeitar casas decimais e precisão da fonte; ausência de dado nunca vira zero.
4. Sem substituição silenciosa: atualização externa não apaga avaliação manual nem substitui cotação mais recente por outra antiga. Divergências relevantes exigem revisão.
5. Licença antes da integração: documentar termos de uso, atribuição, limites de requisição, retenção, cache, exibição e redistribuição. Não fazer scraping nem redistribuir dados quando os termos não permitirem.
6. Segredos no backend: chaves e tokens ficam em variáveis de ambiente/secret manager; nunca no bundle Web, logs, URLs públicas ou respostas da API.
7. Sem execução financeira: preço não cria compra/venda, receita/despesa, ordem, saldo em corretora ou evento no ledger.
8. Fallback explícito: falha de provedor preserva o último preço válido e sua idade; não inventa preço substituto.
9. Multi-tenant e cache: cotações compartilhadas só podem ser armazenadas/reutilizadas se a licença permitir. Configurações de provedores permanecem isoladas por usuário/ambiente quando aplicável.
10. Atualização auditável: toda tentativa registra início/fim, resultado, provedor, instrumento, erro normalizado, número de tentativas e correlação, sem registrar segredos.

## Contrato canônico de cotação

O adaptador deve normalizar para um contrato interno equivalente a:

- Identificador estável do instrumento resolvido pelo provedor, não apenas o texto digitado.
- Símbolo, mercado, classe do ativo e moeda.
- Preço unitário Decimal, sem valores não finitos ou negativos.
- Timestamp de mercado com fuso explícito e data de mercado.
- Instante de coleta em UTC.
- Tipo de preço: tempo real, atrasado, fechamento, indicativo ou manual.
- Identificador/nome do provedor, referência, URL da fonte e versão do adaptador.
- Estado de qualidade: válido, desatualizado, ausente, mercado fechado, símbolo não resolvido, erro do provedor ou revisão por outlier.
- Metadados de licença e atribuição exigidos pelo provedor.

A API valida moeda, mercado, classe, símbolo e limites numéricos antes de registrar avaliação. Respostas externas são dados não confiáveis: validar schema, tamanho, timestamps, valores e URLs.

## Políticas por classe de ativo

Não usar um único limite universal de 30 dias para todos os instrumentos. Definir política versionada por mercado/classe e tipo de cotação:

- Ações, ETFs e REITs: calendário do mercado, fuso do mercado, dias úteis, preço de fechamento/atrasado e janela de tolerância.
- Fundos: frequência e data de cota publicada pelo administrador/gestor; ausência em feriados ou fins de semana não deve ser tratada automaticamente como falha.
- Renda fixa: distinguir preço de mercado, valor indicativo, valor contratado e marcação do emissor/administrador. Não recalcular rentabilidade contratual nesta fase.
- Criptoativos: mercado/provedor específico, moeda de cotação, horário contínuo e divergência entre exchanges.
- Ativos sem fonte compatível: manter atualização manual e estado manual-only.

A definição exata de thresholds exige documentação do provedor e do mercado. Não assumir que preço de fechamento e cotação em tempo real são equivalentes.

## Fluxo de atualização

1. Resolver instrumento e provedor compatível antes de consultar preço.
2. Verificar licença, limites, credenciais e estado operacional.
3. Consultar somente o necessário, respeitando rate limit e cache permitido.
4. Validar resposta, moeda, unidade, timestamp, mercado e qualidade.
5. Comparar com a última avaliação e detectar valor antigo, divergência ou salto fora da faixa configurada.
6. Registrar nova avaliação idempotente, preservando histórico.
7. Atualizar posição/item patrimonial somente se a nova avaliação for elegível e mais recente.
8. Retornar estado por instrumento, sem falha global por erro isolado.
9. Permitir revisão manual e manter avaliação manual com fonte identificada.

## Segurança e confiabilidade

- Timeouts curtos, retries limitados com backoff e circuit breaker por provedor.
- Rate limit por provedor e por usuário/ambiente quando aplicável.
- Idempotência por provedor, instrumento, timestamp de mercado e tipo de preço.
- Bloquear timestamps futuros fora de tolerância e valores não finitos/negativos.
- Não aceitar URL arbitrária como destino de fetch do backend; evitar SSRF.
- Logs sem tokens, cookies ou dados pessoais.
- Métricas de sucesso, latência, atraso, falhas e quota.
- Testes com fixtures gravadas e simuladores; CI não depende de API externa real.
- Testes de isolamento, concorrência, idempotência, divergência, preço atrasado e provedor indisponível.

## Interface

- Mostrar fonte, tipo de preço, data/hora de mercado e instante da coleta.
- Mostrar estado de atualização e idade da cotação conforme a política aplicável.
- Permitir atualizar individualmente e em lote com confirmação e resumo de resultados.
- Diferenciar manual, fechamento, atrasado, tempo real e indicativo.
- Mostrar aviso de cotação ausente/desatualizada sem esconder o último valor conhecido.
- Exibir atribuição exigida pelo provedor.
- Não apresentar selo de tempo real sem garantia contratual/técnica da fonte.

## Entregas sugeridas

1. Catálogo interno de provedores e políticas de preço, sem credenciais no cliente.
2. Contrato e interface de adaptadores, com um provedor inicial aprovado após análise de licença.
3. Resolução explícita de símbolos e mercados, com confirmação humana para ambiguidades.
4. Registro imutável de tentativas e cotações, sem apagar avaliações manuais.
5. Atualização individual e em lote, com rate limiting e estados por ativo.
6. Interface com proveniência, idade e qualidade.
7. Documentação operacional, quotas, custos, limites e procedimento de desativação do provedor.

## Fora do escopo

- Envio de ordens, conexão de custódia/corretora, sincronização de posições e movimentação de dinheiro.
- Recomendação de compra/venda ou suitability.
- Cálculo tributário, preço médio fiscal, eventos corporativos automáticos e ajuste retroativo de séries.
- Garantia de preço em tempo real.
- Cotação automática de todo ativo sem fonte e licença compatíveis.

## Critérios de aceite

1. Nenhuma integração é ativada antes da revisão de licença, atribuição, quota, retenção e redistribuição.
2. Toda cotação registra fonte e timestamps de mercado/coleta separados.
3. Cotação antiga, ausente ou inválida nunca substitui avaliação mais recente válida.
4. Falha externa preserva o último valor e sinaliza o estado.
5. Atualização em lote isola falhas por ativo e respeita rate limits.
6. Segredos não chegam ao cliente ou logs.
7. API, testes com fixtures, PostgreSQL/RLS, lint, build Web, Browser Session E2E e CodeQL aprovados.
8. Sem ordens ou alterações automáticas no ledger.


## Avaliação preliminar de provedores (06/12/2026)

Esta avaliação é uma triagem técnica/comercial baseada em páginas oficiais consultadas em 06/12/2026. Não constitui aprovação jurídica, contratação ou autorização para exibir dados em produção. Preços promocionais, cobertura e termos podem mudar; confirmar diretamente antes de contratar.

| Provedor | Cobertura/condições observadas | Implicação para o SFI |
|---|---|---|
| brapi | API focada no mercado brasileiro, com ações, FIIs, fundos, Tesouro, derivativos, câmbio, cripto e macro. Plano Gratuito: 1.000 chamadas/mês. Startup: R$ 1.199,90/ano, 150 mil chamadas/mês e atraso aproximado de 15 min. Pro: R$ 1.399,90/ano, 500 mil chamadas/mês e atraso aproximado de 5 min. | Melhor candidato técnico para protótipo de ativos brasileiros e teste de cobertura. A FAQ informa que a empresa não é distribuidora/redistribuidora licenciada da B3 e que redistribuição pode exigir licenças adicionais. Não aprovar exibição pública/para usuários do SFI sem confirmação escrita dos direitos aplicáveis aos dados e instrumentos específicos. |
| Twelve Data | Plano Basic gratuito é para avaliação/uso interno não exibido externamente. Business Venture aparece a partir de US$ 149/mês (ou US$ 124/mês no anual), inclui external display data access; preços de regiões fora dos EUA exigem aprovação adicional e redistribuição requer acordo separado. | Cobertura global potencialmente útil, mas custo e aprovação adicional para Brasil impedem adoção sem cotação comercial específica. |
| CoinGecko | Planos pagos incluem direitos comerciais padrão para exibir dados em produtos/serviços com atribuição; redistribuição, revenda, sublicença ou feed de dados exigem licença customizada. | Candidato separado para criptoativos, não substitui fonte de ações/FIIs/fundos brasileiros. Confirmar plano e condições de cache/uso pretendido. |
| Alpha Vantage | Documentação diferencia dados históricos, cotações atrasadas em 15 min e realtime para ações dos EUA; para uso comercial orienta contato com vendas. | Não é candidato inicial para carteira brasileira; avaliar futuramente para ativos dos EUA após proposta comercial e verificação de cobertura. |

### Regras e bloqueios de distribuição B3

- A FAQ oficial da B3 informa que acesso a dados brutos de Market Data em tempo real ou com atraso de até 15 minutos, com distribuição interna ou externa, exige contrato de distribuição.
- A política de consumo B3 vigente desde 01/11/2026 prevê licenças distintas, inclusive distribuição, uso interno e desenvolvimento de produto; distribuição requer avaliação/aprovação prévia e formalização contratual.
- Dados EOD/históricos D-1 podem ter tratamento diferente, mas isso não deve ser generalizado para cotações intradiárias nem presumido para todos os campos/índices.
- Portanto, nenhuma cotação intradiária da B3 será exposta pelo SFI sem evidência documental da cadeia de licenças do provedor e do direito de exibição/distribuição para usuários finais.

### Decisão técnica provisória

1. **Não conectar nem contratar provedor nesta etapa.**
2. Usar brapi apenas em sandbox/testes técnicos com ativos permitidos, sem tornar a saída disponível a usuários de produção até receber esclarecimento escrito sobre a licença da fonte e redistribuição.
3. Manter avaliação manual como caminho oficial de produção até a revisão contratual.
4. Avaliar CoinGecko separadamente apenas se o escopo de cripto for priorizado e o plano pago/licença de exibição for aprovado.
5. Solicitar ao provedor candidato: contrato/termos aplicáveis, cobertura por símbolo e mercado, direitos de exibição em aplicação autenticada multiusuário, regras de cache/histórico, atribuição obrigatória, limites, SLA, retenção e custo total.
6. Não usar Twelve Data ou Alpha Vantage com plano pessoal/gratuito para alimentar uma aplicação que exibe dados a usuários externos.

### Fontes oficiais consultadas

- brapi — documentação: https://brapi.dev/docs
- brapi — preços: https://brapi.dev/pricing
- brapi — FAQ de uso comercial: https://brapi.dev/faq/posso-usar-a-brapi-para-construir-um-app-comercial-ou-para-minha-empresa
- brapi — FAQ de fontes de dados: https://brapi.dev/faq/fonte-de-dados
- brapi — FAQ de atraso: https://brapi.dev/faq/qual-a-diferenca-real-no-atraso-delay-dos-dados-entre-os-planos
- B3 — FAQ de Market Data: https://www.b3.com.br/pt_br/market-data-e-indices/servicos-de-dados/market-data/distribuidores/perguntas-frequentes/
- B3 — política de consumo: https://www.b3.com.br/data/files/75/95/28/D6/9D881A10F75B881AAC094EA8/Market%20Data%20B3%20Consumption%20Policy%20V1.2.1.pdf
- Twelve Data — preços comerciais: https://twelvedata.com/pricing-business
- CoinGecko — preços/licenças: https://www.coingecko.com/en/api/pricing
- Alpha Vantage — documentação: https://www.alphavantage.co/documentation/
