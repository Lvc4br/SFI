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
