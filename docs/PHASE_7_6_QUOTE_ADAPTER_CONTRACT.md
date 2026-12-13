# Fase 7.6 — Contrato técnico de adaptadores de cotação

## Objetivo

Definir uma fronteira independente de fornecedor para futuras cotações, preservando as avaliações manuais e impedindo que uma resposta externa altere o ledger ou o desempenho financeiro sem validação explícita.

Este documento especifica interfaces e invariantes. Não aprova um provedor, não define credenciais reais e não autoriza dados externos em produção.

## Limites de arquitetura

- Domínio da carteira não importa SDKs de provedores.
- Adaptadores vivem na camada de infraestrutura e convertem respostas externas para tipos internos.
- Serviço de aplicação orquestra resolução, elegibilidade, limites, consulta, validação e persistência.
- API expõe DTOs internos; nunca repassa payload bruto, token, URL arbitrária ou headers do fornecedor.
- Web nunca chama o provedor diretamente.
- Sandbox e produção têm configurações, credenciais, cache e persistência separados.
- Até aprovação de licença, nenhum dado de sandbox pode ser promovido a avaliação de produção.

## Contratos conceituais

### ProviderDescriptor

Deve declarar:
- identificador estável do provedor e versão do adaptador;
- estado: disabled, sandbox ou enabled;
- classes/mercados/moedas suportados;
- tipos de preço suportados (real-time, delayed, close, indicative);
- capacidades: resolução de instrumentos, cotação unitária, lote e histórico;
- limites operacionais e política de retry;
- referência à decisão de licença, plano, atribuição e validade da revisão.

Segredos não fazem parte desse objeto nem de respostas públicas.

### InstrumentReference

Identifica o ativo interno e seu mapeamento externo:
- posição/instrumento interno;
- provedor;
- identificador externo estável do instrumento;
- símbolo, bolsa/mercado, classe e moeda;
- estado do mapeamento: unresolved, pending_confirmation, confirmed, rejected;
- origem, instante de confirmação e ator responsável.

Símbolo digitado pelo usuário não é identificador suficiente. Ambiguidades exigem confirmação humana. Um mapeamento não pode ser reutilizado entre usuários sem regra explícita de catálogo compartilhado e autorização.

### QuoteObservation

Representa observação normalizada, ainda não necessariamente aceita:
- instrumento externo resolvido e provedor;
- preço Decimal positivo, moeda e unidade;
- timestamp de mercado com timezone e instante de coleta UTC separados;
- tipo de preço: real_time, delayed, close, indicative ou manual;
- mercado, referência/URL canônica do provedor e versão do adaptador;
- metadados de licença/atribuição exigidos;
- qualidade: valid, stale, missing, market_closed, unresolved, provider_error, outlier, review_required.

Payload externo é não confiável. Rejeitar valores não finitos/negativos, moeda divergente, unidade desconhecida, timestamp sem fuso quando obrigatório, timestamp futuro fora da tolerância, símbolo/mercado incompatível e payload acima do limite.

### QuoteRefreshResult

Resultado individual e independente:
- instrumento;
- estado: updated, unchanged, skipped_manual_only, unresolved, stale, rejected, rate_limited, provider_unavailable, license_blocked;
- avaliação registrada (se houver);
- idade da última avaliação válida;
- código de erro normalizado e correlation ID.

Uma falha por ativo não cancela o lote inteiro. Não expor stack trace ou mensagem bruta do fornecedor ao cliente.

## Interfaces conceituais

O adaptador deve oferecer operações tipadas equivalentes a:

- resolve_instrument(request) -> candidates
- fetch_quote(resolved_instrument) -> QuoteObservation
- fetch_quotes(resolved_instruments) -> per_instrument_results somente quando o provedor oferecer lote nativo e os limites permitirem.

A camada de aplicação deve oferecer:
- resolve_and_confirm_instrument(...);
- refresh_position_quote(...);
- refresh_portfolio_quotes(...);
- get_quote_freshness(...).

O contrato real de código deve seguir os padrões existentes do monorepo e ser definido na PR de implementação após inspeção dos módulos atuais. Não criar interfaces duplicadas se já houver abstração equivalente.

## Persistência e integridade

- Avaliações manuais existentes continuam imutáveis e visíveis.
- Cotação externa é uma nova avaliação com fonte/provedor e proveniência explícitos.
- Idempotência usa provedor + instrumento externo + timestamp de mercado + tipo de preço + moeda; payload duplicado não cria nova linha.
- Coleta mais recente não significa preço mais recente: elegibilidade compara timestamp de mercado e política aplicável.
- Uma observação inválida, atrasada fora da política, de moeda divergente, não resolvida ou em revisão nunca substitui a última avaliação válida.
- A persistência de observações externas não altera posição, avaliação manual ou item patrimonial. Uma promoção futura só poderá ocorrer por fluxo separado de confirmação explícita e auditável pelo usuário; quando implementada, deverá atualizar posição e item patrimonial na mesma transação atômica.
- Não criar evento de compra/venda, receita/despesa, transação, ordem, custódia ou alteração do ledger.
- Não recalcular histórico passado com cotação coletada depois da data consultada.
- Cache compartilhado somente quando licença permitir; caso contrário, escopo isolado por usuário/ambiente.

## Política de atualização

- Limites por provedor e por usuário/ambiente quando aplicável.
- Timeouts finitos, retries limitados com backoff e jitter, circuit breaker e cooldown.
- Lote com limite máximo configurável e resultados independentes.
- Nunca consultar mercado fechado como erro genérico; usar calendário/horário do mercado quando confiável.
- Falha externa preserva último preço válido e sua idade.
- Thresholds de obsolescência são versionados por classe/mercado/tipo de preço; não reutilizar universalmente o limite de 30 dias.
- Outliers ficam em review_required; não atualizar automaticamente.
- Atribuição obrigatória acompanha a cotação na API/UI.

## Segurança e observabilidade

- Credenciais apenas em secrets/env do backend; não em arquivos versionados, URLs, bundle Web, logs ou fixtures.
- Proibir URL arbitrária fornecida pelo usuário; hosts permitidos são configurados no adaptador para evitar SSRF.
- Validar TLS, tamanho da resposta, content type, schema e limites de parsing.
- Logs estruturados sem token, cookie, dados pessoais ou payload bruto.
- Métricas por provedor: latência, sucesso, falha, rate limit, quota conhecida, atraso e circuit breaker.
- CI usa fixtures determinísticas e mocks; não depende de API externa real.
- Testar isolamento RLS, concorrência, idempotência, falha parcial, mercado fechado, stale, outlier, moeda divergente e revogação de licença.

## Interface e compatibilidade

- Exibir preço, moeda, tipo, fonte, timestamp de mercado, instante de coleta, idade e estado.
- Exibir atribuição exigida.
- Diferenciar manual, fechamento, atrasado, tempo real e indicativo.
- Atualização individual e em lote exige ação explícita do usuário e mostra resumo por ativo. A consulta/atualização de observações não equivale à aprovação da avaliação e não promove preço automaticamente.
- Se provedor estiver desabilitado/licença expirada, oferecer estado manual-only sem apagar dados.
- Nenhum selo "tempo real" sem evidência contratual e técnica.

## Plano de entrega recomendado

1. **7.6.1 — Fundação sem provedor:** tipos, interfaces, configuração disabled/sandbox/enabled, política de elegibilidade, testes com fake adapter. Sem credenciais e sem chamadas externas.
2. **7.6.2 — Resolução de instrumentos:** candidatos, confirmação humana, mapeamento por usuário e auditoria.
3. **7.6.3 — Persistência e atualização:** avaliação externa imutável, idempotência, atualização individual e lote, mantendo manual-first.
4. **7.6.4 — Provedor piloto:** somente depois de aprovação formal de licença, cobertura, custos e limites.
5. **7.6.5 — Interface e operação:** proveniência, frescor, atribuição, métricas e procedimento de desligamento.

## Critérios de aceite desta especificação

- Nenhum SDK de provedor acoplado ao domínio.
- Sandbox não consegue atualizar avaliações de produção.
- Manual-only é estado suportado, não erro.
- Falhas externas não apagam nem substituem valores válidos.
- Nenhum fluxo externo cria evento financeiro.
- CI é determinístico e não depende de serviços de cotação.
- Nenhuma migration é aplicada ao Neon sem PR própria, testes PostgreSQL/RLS e autorização operacional.

## Fora do escopo

Execução de ordens, integração de custódia, conexão de corretora, recomendação de investimento, cálculo tributário, scraping, conversão cambial implícita e garantia de cotação em tempo real.
