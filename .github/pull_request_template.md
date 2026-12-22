## Objetivo
<!-- Qual problema resolve? -->

## Requisito / Issue
<!-- Link para issue, requisito ou ADR. -->

## Alterações
<!-- Resumo objetivo do comportamento alterado. -->

## Risco e segurança
- [ ] Avaliei autenticação, autorização e isolamento entre usuários.
- [ ] Avaliei privacidade, classificação e minimização de dados.
- [ ] Não introduzi segredos, tokens ou dados pessoais em código, logs ou artefatos.
- [ ] Avaliei dependências, permissões, superfície de ataque e impacto operacional.
- [ ] Registrei riscos residuais ou exceções, quando aplicável.

## Dados e banco
- [ ] Não há mudança de schema.
- [ ] Migrations foram revisadas e testadas.
- [ ] Compatibilidade, upgrade e rollback foram considerados.

## Testes e evidências
- [ ] Testes unitários.
- [ ] Testes de integração/contrato.
- [ ] E2E ou justificativa para não aplicabilidade.
- [ ] Testes negativos, concorrência, retry ou falha parcial quando aplicável.
- [ ] Lint, build e análise estática.
- [ ] Informei os resultados e limitações reais; não usei mocks como evidência de homologação real.

## Operação e release
- [ ] Logs e observabilidade não expõem dados sensíveis.
- [ ] Timeout, retry, limites e comportamento degradado foram avaliados.
- [ ] Documentação, changelog e runbooks foram atualizados.
- [ ] Estratégia de rollout e rollback está descrita quando aplicável.

## Evidências
<!-- Links para runs, relatórios, screenshots ou comandos e resultados. -->

## Limitações conhecidas
<!-- O que não foi testado ou ainda não está pronto? -->
