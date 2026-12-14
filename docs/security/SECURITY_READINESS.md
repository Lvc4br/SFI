# SFI — prontidão de segurança

**Última atualização de código/CI:** 14/12/2026 — main `5eadc0a4a205f84cfe8cabdae17da9a3a30d096d`. Desde a revisão anterior, PR #178 manteve observações externas de cotação manual-first; PR #180 ampliou a exportação de dados; PR #181 reforçou privacidade dos metadados; PRs #182/#184 cobriram limpeza de buckets expirados em SQLite/PostgreSQL; PR #185 documentou o bloqueio de integração GitHub no Vercel; PR #186 atualizou a auditoria de rate limit/infraestrutura; PR #188 preservou a referência relacional entre resultados de extração PDF e objetos privados sem expor chaves internas; PR #187 ampliou testes de limites por IP e identidade para cadastro, login, refresh e recuperação/reset de senha. CI, Browser Session E2E e CodeQL passaram antes dos merges. As execuções pós-merge da PR #187 foram confirmadas como sucesso: CI (todos os cinco jobs, incluindo API/PostgreSQL/RLS) e CodeQL. A PR #189 também foi integrada após CI, Browser Session E2E e CodeQL aprovados. A PR #191 reforçou a validação de configuração de staging: PostgreSQL com TLS, `sfi_runtime`, cookies Secure, JWT com segredo de pelo menos 32 bytes e HS256, CORS/frontend HTTPS explícitos e adaptadores de cotação desativados. CI (cinco jobs), Browser Session E2E e CodeQL da PR #191 passaram antes do merge; as verificações pós-merge desse commit ainda estavam em execução na atualização deste documento. A validação automatizada não equivale à implantação/homologação de um staging real. **Nenhuma validação operacional de hospedagem/Neon, SMTP, proxy/edge ou restauração Windows foi presumida concluída; os bloqueios abaixo permanecem.**  
**Escopo:** desenvolvimento exclusivamente; produção não foi alterada.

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
| Proteção RLS | Aplicada e verificada no Neon de desenvolvimento | Alembic `0013_rate_limit_buckets`; 13/13 tabelas com RLS habilitado e forçado e 13 políticas `sfi_user_isolation`. `password_reset_tokens` também está protegida. |
| Papel de runtime com menor privilégio | Provisionado no Neon de desenvolvimento | `sfi_runtime` existe com NOLOGIN, NOSUPERUSER, NOCREATEDB, NOCREATEROLE, NOINHERIT e NOBYPASSRLS. DML concedido; role membership para `sfi_owner` permite SET ROLE. A CI executa os testes PostgreSQL com `sfi_runtime`; falta comprovar a execução da API hospedada usando esse role no Neon. |
| Rate limiting da API | Implementado e testado em CI; configuração de hospedagem pendente | `rate_limit_buckets` existe no Neon de desenvolvimento; testes PostgreSQL concorrentes aprovados (12 tentativas: 10 respostas 401 e 2 respostas 429 com `Retry-After`); PR #182/#184 cobrem remoção de buckets expirados em SQLite/PostgreSQL; PR #187 amplia a regressão para limites por IP agregado e por identidade em cadastro, login, refresh e recuperação/reset. CI, Browser Session E2E e CodeQL passaram antes do merge; CI pós-merge confirmou os cinco jobs e CodeQL pós-merge também passou. Falta validar IP real, proxy/edge e métricas no provedor final. |
| IP atrás de proxy | Implementado na `main` | PR #59 integrou IP/CIDR confiável e ignora `X-Forwarded-For` quando o peer não é confiável. Falta configurar e testar os CIDRs reais da hospedagem. |
| Recuperação de senha | Parcial | Token aleatório armazenado como hash, uso único, validade de 30 minutos e revogação de sessões. Falta configurar e testar entrega SMTP real. |
| Exportação e exclusão de dados | Parcial | `GET /api/v1/privacy/export` entrega JSON versionado 1.1 com coleções dos módulos financeiros, investimentos, catálogo, despensa, documentos fiscais e conciliação, filtradas por usuário; preserva referências relacionais de extração PDF para objetos privados, sem exportar chaves internas de storage, tokens de lease ou hashes internos; exclusão de conta e retenção ainda pendentes. |
| Armazenamento de tokens no navegador | Implementado na `main` | PR #59 integrou access/refresh em cookies `HttpOnly`; frontend usa `credentials: include`, CSRF HMAC e validação de Origin. CI, Browser Session E2E e CodeQL passaram; o E2E confirma cookies HttpOnly, ausência de tokens em storage, refresh concorrente em duas abas, fallback sem Web Locks e logout. A topologia real de hospedagem ainda precisa ser validada. |
| Dashboard visual | Implementado na `main` | PR #59 integrou indicadores de despesas por categoria e saldos por conta, usando o resumo da API, sem conversão de moedas ou alteração financeira. |
| Cabeçalhos de segurança | Parcial | API envia nosniff, frame protection, referrer e permissions policy; em produção também CSP restritiva e HSTS. CSP do frontend e headers do host ainda precisam ser verificados. |
| Backup e restauração | Pendente de evidência | Não foi realizada simulação documentada de restauração. |

## Bloqueios para beta público

### 1. Isolamento no banco

- Neon development foi avançado até `0013_rate_limit_buckets` após revisão dos scripts de migrations.
- RLS verificado nas 13 tabelas multiusuário: habilitado, forçado e com policy presente.
- `sfi_runtime` provisionado, não-login e sem BYPASSRLS; privilégios DML verificados.
- Tabela rate-limit existe e acessível.
- **Ainda pendente:** executar a API hospedada com runtime role e comprovar readiness, isolamento e fluxos de login/refresh/reset no Neon. A CI PostgreSQL descartável já valida `sfi_runtime`, dois tenants e negação por padrão; o teste de isolamento com a mesma `AsyncSession` alternando A → B → A após commit/rollback também foi integrado na PR #59; CI, E2E e CodeQL passaram.

**Critério de aceite:** uma consulta executada com o papel de runtime não pode ler ou alterar dados de outro usuário, mesmo quando uma condição de proprietário for esquecida em uma consulta da aplicação. A CI verifica esse comportamento em PostgreSQL descartável; a validação de runtime e isolamento de usuários no Neon ainda continua pendente.

### 2. Limitação de abuso

- Os limites de cadastro, login, refresh e recuperação estão implementados com buckets compartilhados no PostgreSQL; os testes concorrentes passaram na CI.
- Tabela de buckets criada no Neon de desenvolvimento; testes concorrentes PostgreSQL aprovados na CI. Falta validar a identificação do IP real atrás do proxy/edge.
- Confirmar a configuração de rate limiting no proxy/edge da hospedagem.

**Critério de aceite:** rajadas de tentativas são limitadas e retornam respostas controladas sem bloquear indevidamente usuários legítimos.

### 3. Sessões e tokens

- A migração para cookies `HttpOnly` está implementada na PR #43. Produção exige `SFI_SESSION_COOKIE_SECURE=true`; `SameSite` é configurável e `SameSite=None` exige Secure.
- Browser Session E2E #41 confirmou renovação concorrente em duas abas com uma única chamada de refresh, sem revogação acidental da família.
- O Browser Session E2E cobre o fallback sem Web Locks. Ainda falta confirmar a topologia real de domínios, HTTPS, CORS e cookies no provedor de hospedagem.

**Critério de aceite:** testes multiaba e concorrentes não causam logout falso nem permitem reutilização de refresh token revogado.

### 4. Recuperação e direitos do titular

- Fluxo de recuperação com token de uso único, hash, validade curta, resposta genérica e revogação de sessões já implementado.
- Configurar o provedor SMTP transacional e validar entrega, reputação, SPF/DKIM/DMARC e monitoramento fora da CI.
- Exportação JSON autenticada versão 1.1 integrada pela PR #180, com cobertura ampliada dos módulos e exclusão de campos operacionais internos; hashes de senha e tokens não são exportados.
- Implementar exclusão com regras de retenção, auditoria e tratamento de registros financeiros que precisem ser preservados.

### 5. Hospedagem e operação

- Confirmar na hospedagem web CSP, HSTS e headers; os headers básicos da API já são aplicados pelo middleware.
- Revisar alertas CodeQL e Dependabot e confirmar secret scanning no GitHub.
- Definir backups, retenção, RPO/RTO e executar restauração em ambiente isolado.
- Definir logs redigidos, monitoramento, resposta a incidentes e alertas.

## Regra de liberação

O SFI não deve ser declarado pronto para beta público enquanto os bloqueios acima não tiverem evidências de implementação, testes e configuração de ambiente. As PRs #41–#45 e #48 têm execuções automatizadas aprovadas, mas a CI verde não substitui implantação controlada da API com `sfi_runtime`, validação do proxy real, auditoria de segurança nem ensaio operacional.