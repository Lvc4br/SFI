# Fase 7.6 — Estado de implementação e gates restantes

**Referência:** branch main, commit f8f5411d142b1d4f323622b8d853954a36f3a066.

Este documento reconcilia a especificação original da fase 7.6 com o código efetivamente presente na linha principal. Não aprova provedores, não altera políticas de produção e não substitui a revisão de licença.

## Entregas já presentes na main

| Etapa | Estado verificável | Limites |
|---|---|---|
| 7.6 — governança e avaliação | Documentos de governança, avaliação preliminar e contrato de adaptadores (PRs #114 e #115). | Nenhum provedor aprovado para produção. |
| 7.6.1 — fundação | Adaptador tipado, modos disabled, sandbox e enabled, fake adapter determinístico e bloqueio fail-closed (PR #116). | Sem cliente HTTP, credenciais ou integração externa. |
| Resolução de instrumentos | Modelo, schema e migration 0035; confirmação humana e vínculo por usuário. | Não há resolução automática por provedor ativo. |
| 7.6.3 — observações | Modelo, migration 0036, serviço de persistência e endpoint autenticado de histórico somente leitura (PR #120). | Nenhum endpoint público de ingestão ou rotina automática de atualização. |

## Gates que permanecem fechados

1. **Licenciamento e provedor (7.6.4):** não conectar provedor real até documentar por escrito cobertura por instrumento/mercado, direito de exibição multiusuário, atribuição, cache, retenção, redistribuição, quotas, custo e condições de suporte. A triagem atual não é aprovação jurídica nem comercial.
2. **Política de qualidade:** os limites atuais por tipo de preço e o desvio de 30% são heurísticas conservadoras centralizadas no serviço. Não são regras de mercado certificadas. Antes de automatizar, criar política versionada por classe/mercado/tipo, com calendário e fuso quando aplicável, e testes de fronteira.
3. **Atualização operacional:** ainda não há orquestração segura de atualização individual/lote, limitação por provedor/usuário, circuit breaker, métricas de quota/latência/atraso ou alertas de obsolescência.
4. **Experiência (7.6.5):** a consulta autenticada de histórico existe na API, mas falta interface que apresente fonte, tipo, horário de mercado, instante de coleta, idade e qualidade, além de atribuição e estado manual-only.
5. **Desativação e recuperação:** definir e testar desligamento de provedor, preservação do último valor válido e retorno explícito ao fluxo manual.

## Invariantes que não podem regredir

- Avaliações manuais continuam sendo a referência de produção até aprovação formal de fonte.
- Sandbox nunca é persistido como observação de carteira nem promovido a valor patrimonial.
- Observação externa não cria ordem, compra/venda, receita/despesa ou evento de ledger.
- Cotação antiga, inválida, discrepante ou sem mapeamento confirmado não substitui a avaliação atual.
- Timestamp de mercado e instante de coleta permanecem separados e com fuso explícito.
- Falha de um ativo não deve derrubar a atualização dos demais quando o lote for implementado.
- Nenhuma migration deve ser aplicada ao Neon por esta etapa; qualquer mudança de schema exige PR própria, CI/PostgreSQL/RLS e autorização operacional.

## Próxima sequência segura

1. Implementar e testar a política versionada de elegibilidade sem habilitar provedores.
2. Implementar interface somente leitura para o histórico externo já autenticado, deixando estados vazios/manual-only claros.
3. Adicionar métricas e documentação operacional para atualização, ainda com adaptador desabilitado.
4. Somente então reavaliar o gate de licença e a eventual seleção de um provedor piloto.

## Fontes internas

- docs/PHASE_7_6_PRICE_SOURCE_GOVERNANCE.md
- docs/PHASE_7_6_PROVIDER_EVALUATION.md
- docs/PHASE_7_6_QUOTE_ADAPTER_CONTRACT.md
- docs/PHASE_7_6_3_IMPLEMENTATION.md
- services/api/src/sfi_api/quote_adapters.py
- services/api/src/sfi_api/services/investment_quotes.py
- services/api/src/sfi_api/models/investment_instrument_mapping.py
- services/api/src/sfi_api/models/investment_quote_observation.py
