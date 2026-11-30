# SFI — prontidão de segurança

**Última verificação:** 29/11/2026 — PR #43, CI #2519 e Browser Session E2E #41 aprovadas (117 testes API + Chromium E2E). PR #44 também passou na CI #2526 e Browser Session E2E #42.  
**Escopo:** branches `feat/http-only-cookie-sessions` e `feat/dashboard-visual-insights`; PostgreSQL descartável da CI e inspeção somente de leitura do Neon `sfi-development/development`. Nenhuma migration, role ou dado foi alterado; produção permaneceu intocada.

Este documento separa controles encontrados no código de controles apenas planejados. A existência de uma diretriz arquitetural não significa que ela esteja implantada.

## Controles verificados

| Controle | Situação | Evidência / observação |
|---|---|---|
| Hash de senha | Implementado | `pwdlib` com algoritmo recomendado (Argon2) |
| Comprimento de senha | Implementado | 8 a 128 caracteres; testes e frontend atualizados |
| JWT | Implementado | Validação de issuer, audience, expiração e versão do token |
| Rotação de refresh token | Implementado | Tokens persistidos por hash, família e detecção de reutilização |
| Revogação de sessões | Implementado | Logout, logout global e mudança de senha |
| Autorização por proprietário | Implementada no núcleo revisado | Consultas de contas, categorias, movimentações, transferências, orçamentos, recorrências e listas filtram pelo usuário |
| Integridade financeira concorrente | Testada em PostgreSQL | Criação e estornos concorrentes cobertos pela CI |
| Proteção RLS | Implementada na branch; não implantada no Neon | Migrations `0011_tenant_rls` e `0012_password_reset_tokens` definem políticas para 13 tabelas. CI #2519 aprovou migrations, role e verificação RLS em PostgreSQL descartável. Na inspeção somente de leitura do Neon de desenvolvimento: Alembic permanece em `0010_shopping_lists`, 0/13 tabelas com RLS forçado e `password_reset_tokens` ainda não existe. |
| Papel de runtime com menor privilégio | Implementado e validado na CI; Neon pendente | Script de provisionamento e troca local de papel passaram na CI. No Neon de desenvolvimento, `sfi_runtime` ainda não existe; a conexão observada usa `sfi_owner` (`rolbypassrls=true`). |
| Rate limiting da API | Implementado na branch; implantação pendente | Buckets compartilhados no PostgreSQL, janelas fixas, chaves HMAC e limites por e-mail/token/IP; CI passou. A tabela `rate_limit_buckets` ainda não existe no Neon de desenvolvimento. |
| IP atrás de proxy | Implementado na branch; provedor pendente | PR #42 valida IP/CIDR confiável e ignora `X-Forwarded-For` quando o peer não é confiável. Falta configurar e testar os CIDRs reais da hospedagem. |
| Recuperação de senha | Parcial | Token aleatório armazenado como hash, uso único, validade de 30 minutos e revogação de sessões. Falta configurar e testar entrega SMTP real. |
| Exportação e exclusão de dados | Parcial | `GET /api/v1/privacy/export` entrega JSON autenticado e limitado ao usuário; exclusão de conta e retenção ainda pendentes. |
| Armazenamento de tokens no navegador | Implementado na branch — PR #43 draft | Access/refresh em cookies `HttpOnly`; frontend usa `credentials: include`, CSRF HMAC e validação de Origin. CI #2519 e Browser Session E2E #41 passaram; o E2E confirma cookies HttpOnly, ausência de tokens em storage, refresh concorrente em duas abas e logout. Fallback sem Web Locks e configuração real de hospedagem ainda pendentes. |
| Dashboard visual | Implementado na branch — PR #44 draft | CI #2526 e Browser Session E2E #42 aprovadas. Indicadores de despesas por categoria e saldos por conta usam o resumo da API, sem conversão de moedas ou alteração financeira. |
| Cabeçalhos de segurança | Parcial | API envia nosniff, frame protection, referrer e permissions policy; em produção também CSP restritiva e HSTS. CSP do frontend e headers do host ainda precisam ser verificados. |
| Backup e restauração | Pendente de evidência | Não foi realizada simulação documentada de restauração. |

## Bloqueios para beta público

### 1. Isolamento no banco

- Migrations `0011_tenant_rls` e `0012_password_reset_tokens`, contexto por transação e papel `sfi_runtime` passaram na CI com PostgreSQL descartável.
- Evidência atual do Neon de desenvolvimento (consulta somente de leitura em 29/11/2026): Alembic `0010_shopping_lists`; papel `sfi_runtime` ausente; conexão observada como `sfi_owner` com `rolbypassrls=true`; nenhuma das 13 tabelas está com RLS forçado.
- `password_reset_tokens` e `rate_limit_buckets` não existem nessa branch do banco.
- Próximo passo: preparar uma branch isolada de banco, aplicar as migrations aditivas, provisionar o papel de runtime e executar testes de isolamento entre dois usuários. Não aplicar em produção.

**Critério de aceite:** uma consulta executada com o papel de runtime não pode ler ou alterar dados de outro usuário, mesmo quando uma condição de proprietário for esquecida em uma consulta da aplicação. A CI verifica esse comportamento em PostgreSQL descartável; a validação no Neon de desenvolvimento continua pendente.

### 2. Limitação de abuso

- Os limites de cadastro, login, refresh e recuperação estão implementados com buckets compartilhados no PostgreSQL; os testes concorrentes passaram na CI.
- Aplicar a migration da tabela de buckets no ambiente isolado e validar a identificação de IP atrás do proxy/edge.
- Confirmar a configuração de rate limiting no proxy/edge da hospedagem.

**Critério de aceite:** rajadas de tentativas são limitadas e retornam respostas controladas sem bloquear indevidamente usuários legítimos.

### 3. Sessões e tokens

- A migração para cookies `HttpOnly` está implementada na PR #43. Produção exige `SFI_SESSION_COOKIE_SECURE=true`; `SameSite` é configurável e `SameSite=None` exige Secure.
- Browser Session E2E #41 confirmou renovação concorrente em duas abas com uma única chamada de refresh, sem revogação acidental da família.
- Falta validar o fallback em navegadores sem Web Locks e confirmar a topologia real de domínios, HTTPS, CORS e cookies no provedor de hospedagem.

**Critério de aceite:** testes multiaba e concorrentes não causam logout falso nem permitem reutilização de refresh token revogado.

### 4. Recuperação e direitos do titular

- Fluxo de recuperação com token de uso único, hash, validade curta, resposta genérica e revogação de sessões já implementado.
- Configurar o provedor SMTP transacional e validar entrega, reputação, SPF/DKIM/DMARC e monitoramento fora da CI.
- Exportação JSON autenticada já implementada, sem hashes de senha, tokens ou chaves internas.
- Implementar exclusão com regras de retenção, auditoria e tratamento de registros financeiros que precisem ser preservados.

### 5. Hospedagem e operação

- Confirmar na hospedagem web CSP, HSTS e headers; os headers básicos da API já são aplicados pelo middleware.
- Revisar alertas CodeQL e Dependabot e confirmar secret scanning no GitHub.
- Definir backups, retenção, RPO/RTO e executar restauração em ambiente isolado.
- Definir logs redigidos, monitoramento, resposta a incidentes e alertas.

## Regra de liberação

O SFI não deve ser declarado pronto para beta público enquanto os bloqueios acima não tiverem evidências de implementação, testes e configuração de ambiente. As PRs #41–#44 têm execuções automatizadas aprovadas, mas a CI verde não substitui implantação controlada no Neon de desenvolvimento, auditoria de segurança nem ensaio operacional.