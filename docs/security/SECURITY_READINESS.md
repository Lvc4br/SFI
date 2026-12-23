# SFI — prontidão de segurança

**Snapshot atualizado:** 23/12/2026 — main `9525f4d671f88729b76d0aa22cc8377096baceb3`. Atualização documental; CI principal e CodeQL do commit concluíram com sucesso. PR #191 integrou validação fail-closed de configuração de staging (PostgreSQL/TLS, `sfi_runtime`, cookies Secure, JWT HS256 forte, CORS/frontend HTTPS explícitos e adaptadores de cotação desativados). PR #194 integrou o shell Windows Tauri 2; PR #195 restringiu o comando IPC de configuração à origem local e removeu o comando de limpeza do handler IPC. CI e CodeQL pós-merge da PR #195 passaram. PR #196 acrescentou validação mais estrita da autoridade local. PR #198 integrou allowlist de navegação fail-closed, bloqueio da origem de setup após configuração, bloqueio de popups e restrição ao host HTTPS configurado; CI (seis jobs, incluindo Desktop Windows/NSIS), Browser Session E2E e CodeQL passaram.

**Limite operacional:** não há staging homologado, validação final de proxy/edge, SMTP real ou restauração Windows comprovada. Nenhum controle descrito como pendente deve ser considerado implantado apenas por existir no código ou passar na CI. Produção, Neon e secrets não foram alterados nesta atualização.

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

## Desktop Tauri / WebView2 — atualização 14/12/2026

| Controle | Situação | Evidência / pendência |
|---|---|---|
| Endpoint configurado | Parcial | HTTPS obrigatório, host obrigatório, sem userinfo, porta personalizada, query ou fragmento; persistência local somente da URL. |
| IPC de configuração | Hardening integrado | PR #195 verifica a origem local de setup; `clear_server` não é registrado como comando IPC. PR #196 integrou rejeição de porta/userinfo na autoridade local. PR #198 restringe o comando à origem local somente antes de configurar um endpoint. |
| Ponte global Tauri | Hardening integrado; homologação pendente | PR #203 desabilitou `withGlobalTauri` e migrou a tela local para `invoke` da API oficial `@tauri-apps/api` empacotada localmente em `ui-dist/tauri-api`, sem CDN. CI e CodeQL passaram. Validar isolamento IPC no WebView2 instalado continua pendente na issue #22. |
| Navegação remota | Hardening integrado; homologação pendente | PR #198 permite somente o host HTTPS exato configurado, bloqueia a origem local após configuração, hosts externos, HTTP e novas janelas. Downloads, links externos/OAuth e esquemas externos ainda exigem solução e testes. |
| Sessão/cookies | Pendente de homologação | A autenticação continua na Web/API. Validar Secure/HttpOnly/SameSite, CORS e CSRF dentro do WebView2 em host real. |
| Instalação e atualização | Pendente | NSIS gerado em CI; falta instalação limpa/upgrade/uninstall em Windows 10/11, assinatura e política de atualização. |

O shell Desktop é online-first. Não há SQLite local canônico, operação financeira offline nem autonomia de backend no aplicativo. A issue #22 é o checklist operacional obrigatório.

## Bloqueios operacionais mantidos

- #22 — homologação Desktop em Windows real e WebView2.
- #47 — proxy/CIDRs/edge e rate limiting no staging final.
- #156 — ruleset/branch protection de `main`.
- #24/#27 — encerradas como obsoletas; PR #25 fechada sem merge. O runtime legado SQLite não existe na `main`; o Desktop atual não mantém banco financeiro local.
- Staging — provisionamento isolado e Git-linked, com API, Worker, PostgreSQL, storage privado, SMTP sandbox e domínio próprio.


## Atualização de navegação Desktop — PR #198 (14/12/2026)

- O host remoto permitido é o host HTTPS exato salvo pelo usuário; HTTP, host externo, portas não padrão e novas janelas são bloqueados.
- A origem local de configuração (`tauri://localhost` ou `http://tauri.localhost` no Windows WebView2) só é permitida quando não há servidor configurado. Após salvar o endpoint, a página remota não pode retornar à origem local para reutilizar o comando IPC privilegiado. O menu nativo limpa o endpoint/allowlist antes de retornar à tela local.
- A configuração rejeita userinfo e porta explicitamente informados, inclusive `:443`; a crate `url` normaliza a porta HTTPS padrão durante navegação, que permanece mesma origem.
- `withGlobalTauri: true` continua habilitado para a tela local. O comando registrado verifica a origem no processo nativo. Avaliar migração para API JS empacotada permanece recomendação, não requisito já concluído.
- A política automatizada não substitui homologação manual WebView2, sessão/cookies/CORS/CSRF, downloads, links externos, OAuth, assinatura do instalador e upgrade/uninstall.

As issues #24/#27 foram encerradas como obsoletas e a PR #25 fechada sem merge porque a arquitetura atual não possui banco SQLite financeiro local. Não tratar isso como evidência de backup/restore local.


## Snapshot pós-PR #199 e verificação do Neon — 14/12/2026

- Main: `978a274fa0a4d30a9f4b40841c1d24e4d96b8b16` (PR #199 integrada).
- CI e CodeQL pós-merge estavam em execução na última leitura; o status deve ser atualizado após o encerramento dos workflows.
- Projeto `sfi-development`: branch padrão `development` arquivada; revisão Alembic observada `0013_rate_limit_buckets`, inferior à revisão `0040` presente no repositório.
- Consultas read-only confirmaram RLS habilitado e forçado em 13 tabelas e `sfi_runtime` sem login, criação de objetos/roles ou bypass de RLS. Como a branch está arquivada, isso não demonstra prontidão de staging nem execução da API com esse papel.
- Projeto Neon `sfi`: branch `production` também listada como arquivada. Não foi reativada, alterada ou migrada.

Não foram executadas operações de escrita no Neon. A diferença de revisão e o estado arquivado são bloqueios explícitos; não executar migrations em produção.


## Atualização operacional — 22/12/2026

**Revisão de referência:** `d975f84799071eb59456e102e84ad91948f18fc4`.

### Estado confirmado nesta revisão

- PRs #250, #248, #247 e #249 integradas à `main` por squash.
- PR #251 (migração Vite 8 / Node 22) permanece aberta. Após as integrações, o GitHub reportou `mergeable=false`; a PR altera `apps/web/package.json` e `pnpm-lock.yaml`, que também receberam alterações na atualização de dependências. Não forçar merge nem substituir o lockfile sem reconciliação e CI.
- CI pós-merge iniciada no commit acima: análise Python/TypeScript concluiu com sucesso; jobs `api`, `web`, `worker`, `pdf-parser`, `pdf-sandbox` e `desktop-windows` estavam em fila na última consulta. Não declarar CI integralmente aprovada até conclusão.
- O runbook de staging está versionado em `docs/STAGING_HOMOLOGATION_RUNBOOK.md`. Ele exige frontend Preview separado, API/Worker/PDF isolados, PostgreSQL e storage privados exclusivos, SMTP sandbox, secrets segregados e RLS validado com tenants sintéticos. A existência do runbook não comprova ambiente implantado.
- O projeto Vercel `sfi-dashboard-preview` foi observado com deployment marcado como Production e proteção SSO; não foi aceito como staging. Projetos Neon `sfi` e `sfi-development` foram encontrados, mas branches default `production` e `development` estavam arquivadas. Nenhum recurso de produção foi alterado nem compute novo foi criado.
- O workflow NSIS produziu artefato `SFI-Desktop-NSIS-65250d58ea7a8bcc7b44c665af55604259d7be96` (2.070.494 bytes; run [51139162528](https://github.com/Lvc4br/SFI/actions/runs/51139162528)). Isso comprova build automatizado, não instalação ou execução em Windows 10/11 físicos.
- Leitura de rulesets retornou lista vazia; leitura de branch protection foi negada por permissão (403). Portanto, proteção de `main` não está comprovada como configurada.

### Evidências de teste existentes no código

A suíte inclui testes unitários de CSRF (`test_session_security.py`), autenticação obrigatória por rota (`test_route_security.py`), cabeçalhos HTTP (`test_security_headers.py`), cadeia de proxy e rejeição de CIDRs globais (`test_rate_limit_ip.py`), armazenamento privado (`test_private_storage.py`), isolamento RLS ao reutilizar sessão PostgreSQL (`test_postgres_rls_session_context.py`) e recuperação de senha com RLS (`test_postgres_password_reset.py`). A existência desses testes não equivale à execução/homologação do ambiente hospedado.

### Pendências para aceite operacional

1. Concluir todos os jobs da CI pós-merge e resolver/reconciliar a PR #251.
2. Provisionar staging isolado conforme o runbook e executar smoke tests e jornadas com dados sintéticos.
3. Validar sessão, cookies, CORS/CSRF, proxy/IP, IPC e reconexão no ambiente implantado.
4. Executar backup e restauração reais em ambiente não produtivo, verificando integridade e isolamento dos dados sintéticos.
5. Instalar e executar o NSIS em Windows 10 e 11 reais; registrar versão, hash, logs e resultado de instalação/upgrade/uninstall.
6. Configurar e verificar ruleset de `main` com permissão administrativa; bloquear force-push/deleção e exigir checks obrigatórios adequados ao fluxo de mantenedor.

**Conclusão:** o código contém controles e testes relevantes, mas staging, homologação operacional, restauração real, teste físico Windows e proteção administrativa de `main` continuam sem evidência de conclusão nesta revisão.


## Retificação de evidências — 22/12/2026, após CI

Esta seção atualiza os estados transitórios registrados acima; mantém-se o histórico para auditoria.

- A CI do commit `d975f84799071eb59456e102e84ad91948f18fc4` concluiu com sucesso em todos os seis jobs: `api`, `web`, `worker`, `pdf-parser`, `pdf-sandbox` e `desktop-windows`.
- A atualização documental #252 foi integrada por squash no commit `22368da30fd72e0f6525f80c0b15372d756512aa`. A CI pós-merge desse commit também concluiu com sucesso nos seis jobs acima.
- Os nove checks observados no head da PR #251 concluíram com sucesso (incluindo CodeQL e Browser Session E2E). Entretanto, a PR segue aberta e não mergeável: branch divergente, 3 commits à frente e 5 atrás de `main`; o merge-base permanece `bc1e75fd7ae09f185a049c27542842b38e05a6ef`. O diff envolve `apps/web/package.json`, `pnpm-lock.yaml` e `.github/workflows/ci.yml`. A sincronização e a regeneração do lockfile ainda são necessárias; não presumir que checks do head antigo validem a combinação com a main atual.
- A consulta atual de proteção da branch confirmou `protected=false` e `protection.enabled=false`; a consulta de rulesets continua vazia. A proteção de `main` está desativada/não configurada, e depende de ação administrativa no GitHub.
- O artefato NSIS da execução `51139162528` continua disponível e comprova somente build automatizado. Instalação, upgrade, desinstalação e execução em Windows 10/11 físicos permanecem pendentes.
- Staging continua não provisionado/não homologado. As branches Neon consultadas permanecem arquivadas; o projeto Vercel encontrado não foi aceito como staging. Nenhum recurso de produção foi alterado nem compute novo criado.

**Estado após a retificação:** CI principal aprovada; PR #251, staging, homologação real, backup/restore e proteção de `main` permanecem bloqueadores de release.


## Retificação de estado — 23/12/2026

- A `main` atual é `9525f4d671f88729b76d0aa22cc8377096baceb3`. A CI do commit documental concluiu com sucesso nos seis jobs e o CodeQL também passou.
- A referência antiga a `withGlobalTauri: true` nesta página foi corrigida: a PR #203 já desabilitou a ponte global e usa a API oficial `@tauri-apps/api` empacotada localmente. A documentação do Desktop confirma que não há scripts ou módulos carregados de CDN.
- A correção documental não altera o limite de homologação: ainda é necessário testar o IPC no WebView2 real, em Windows 10/11, com staging e endpoint HTTPS isolados.
- CI, build NSIS e CodeQL não comprovam instalação, assinatura, sessão/cookies/CORS/CSRF em hospedagem, backup/restore operacional ou proteção administrativa da `main`.
