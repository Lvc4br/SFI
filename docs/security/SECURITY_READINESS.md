# SFI — prontidão de segurança

**Última verificação:** 29/11/2026 — PR #43, CI #2517 e Browser Session E2E #40 aprovadas (117 testes API + Chromium E2E)  
**Escopo:** branch `feat/http-only-cookie-sessions`; PostgreSQL descartável da CI. Neon e produção não foram alterados.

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
| Proteção RLS | Implementada na branch; ambiente ainda pendente | Migrations `0011_tenant_rls` e `0012_password_reset_tokens` ativam políticas em tabelas multiusuário, incluindo `users` (ID autenticado ou e-mail de login), `refresh_tokens` e `password_reset_tokens` (hash apresentado ou usuário autenticado); contexto de tenant, e-mail e hashes é limitado à transação. CI #2517 aprovada com 117 testes; migrations, provisionamento do papel e verificação RLS passaram no PostgreSQL descartável da CI. A migration ainda não foi aplicada ao Neon de desenvolvimento |
| Papel de runtime com menor privilégio | Implementado e validado na CI; Neon pendente | Script `services/api/scripts/provision-runtime-role.sql` executado com sucesso na CI, troca local de papel por transação, configuração obrigatória em produção e readiness que verifica o papel efetivo e as políticas RLS. No Neon de desenvolvimento, a conexão atual ainda usa `sfi_owner` com `rolbypassrls=true` |
| Rate limiting da API | Implementado na branch; CI e proxy pendentes | Buckets compartilhados no PostgreSQL, janelas fixas, chaves HMAC e limites por e-mail/token/IP para autenticação; teste concorrente confirma limite atômico no login. Falta validar o IP real recebido atrás do proxy de produção |
| Recuperação de senha | Parcial | Endpoints de solicitação e redefinição implementados; token aleatório armazenado como hash, uso único, validade de 30 minutos e revogação de sessões. Falta configurar e testar entrega SMTP no ambiente real |
| Exportação e exclusão de dados | Parcial | `GET /api/v1/privacy/export` entrega JSON autenticado e limitado ao usuário; exclusão de conta e retenção ainda pendentes |
| Armazenamento de tokens no navegador | Implementado na branch — PR #43 draft | Access/refresh migrados para cookies `HttpOnly`; frontend usa `credentials: include`, CSRF HMAC e validação de Origin. CI #2517 passou com 117 testes API, Ruff, migrations PostgreSQL, role runtime, RLS e build/testes web. Browser Session E2E #40 passou em Chromium: cookies HttpOnly, ausência de tokens em storage, refresh concorrente em duas abas e logout. Testes API adicionais cobrem mudança de senha e logout-all com cookies. Testes API adicionais cobrem mudança de senha e logout-all com cookies. Fallback sem Web Locks e configuração real de hospedagem ainda pendentes |
| Cabeçalhos de segurança | Parcial | API envia nosniff, frame protection, referrer e permissions policy; em produção também CSP restritiva e HSTS. CSP do frontend e headers do host ainda precisam ser verificados |
| Backup e restauração | Pendente de evidência | Não foi realizada simulação documentada de restauração |

## Bloqueios para beta público

### 1. Isolamento no banco

- Migrations `0011_tenant_rls` e `0012_password_reset_tokens`, contexto por transação e troca para `sfi_runtime` foram aprovados na CI #2300; o script de provisionamento e a verificação das 13 tabelas passaram no PostgreSQL descartável.
- Provisionar `sfi_runtime` no Neon de desenvolvimento com `services/api/scripts/provision-runtime-role.sql` e configurar `SFI_DATABASE_RUNTIME_ROLE=sfi_runtime` no ambiente da API.
- Confirmar que a aplicação passa a operar como `current_user=sfi_runtime` e que `rolbypassrls=false`.
- Aplicar e validar a migration em uma branch isolada antes de habilitar no ambiente compartilhado; produção permanece intocada.

**Critério de aceite:** uma consulta executada com o papel de runtime não pode ler ou alterar dados de outro usuário, mesmo quando uma condição de proprietário for esquecida em uma consulta da aplicação. Os testes PostgreSQL verificam leitura e escrita cruzadas; falta provisionar e validar o Neon de desenvolvimento.

### 2. Limitação de abuso

- Os limites de cadastro, login, refresh e recuperação estão implementados com buckets compartilhados no PostgreSQL; o teste concorrente de login passou na CI.
- Validar a identificação de IP atrás do proxy/edge e ajustar a configuração de proxies confiáveis.
- Confirmar a configuração de rate limiting no proxy/edge de produção.

**Critério de aceite:** rajadas de tentativas são limitadas e retornam respostas controladas sem bloquear indevidamente usuários legítimos.

### 3. Sessões e tokens

- A migração para cookies `HttpOnly` está implementada na PR #43. Produção exige `SFI_SESSION_COOKIE_SECURE=true`; `SameSite` é configurável e `SameSite=None` exige Secure.
- Browser Session E2E #40 confirmou renovação concorrente em duas abas com uma única chamada de refresh, sem revogação acidental da família.
- Falta validar o fallback em navegadores sem Web Locks e confirmar a topologia real de domínios, HTTPS, CORS e cookies no provedor de hospedagem.

**Critério de aceite:** testes multiaba e concorrentes não causam logout falso nem permitem reutilização de refresh token revogado.

### 4. Recuperação e direitos do titular

- Fluxo de recuperação com token de uso único, hash, validade curta, resposta genérica e revogação de sessões já implementado.
- Configurar o provedor SMTP transacional e validar entrega, reputação, SPF/DKIM/DMARC e monitoramento fora da CI.
- Exportação JSON autenticada já implementada, sem hashes de senha, tokens ou chaves internas.
- Implementar exclusão com regras de retenção, auditoria e tratamento de registros financeiros que precisem ser preservados.

### 5. Hospedagem e operação

- Confirmar na hospedagem web CSP, HSTS e headers; os headers básicos da API já são aplicados pelo middleware.
- Ativar varredura de dependências e segredos na CI.
- Definir backups, retenção, RPO/RTO e executar restauração em ambiente isolado.
- Definir logs redigidos, monitoramento, resposta a incidentes e alertas.

## Regra de liberação

O SFI não deve ser declarado pronto para beta público enquanto os bloqueios acima não tiverem evidências de implementação, testes e configuração de ambiente. A CI #2517 e o Browser Session E2E #40 passaram no HEAD atual da PR #43: 117 testes API, Ruff, migrations, role runtime, RLS, build web e sessão real em Chromium. Mesmo uma CI verde não substitui auditoria de segurança nem ensaio operacional.
