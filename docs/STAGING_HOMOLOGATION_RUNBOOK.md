# SFI — runbook de staging e homologação V1.0.0

Este documento prepara a homologação sem misturar staging com produção. Não contém valores de secrets, CIDRs presumidos ou credenciais. O ambiente só pode ser considerado staging depois de possuir recursos isolados e evidência dos testes abaixo.

## 1. Topologia mínima

- Frontend web em deployment Preview separado de Production.
- API FastAPI e Worker executados com imagens/artefatos da mesma revisão Git.
- PostgreSQL exclusivo de staging, com TLS e papel runtime de menor privilégio (`sfi_runtime`).
- Fila/worker e serviços PDF isolados; parser/sandbox sem credenciais do banco de produção.
- Bucket privado exclusivo de staging, com lifecycle e política de remoção documentados.
- SMTP de sandbox/teste com destinatários controlados.
- Domínios e cookies de staging separados dos de produção.

Não reutilizar URL, banco, bucket, credenciais, JWT secret ou SMTP de produção. Não carregar dados financeiros reais.

## 2. Variáveis de ambiente

Todas usam prefixo `SFI_` (ver `services/api/src/sfi_api/config.py`). Configurar nos ambientes protegidos do provedor, nunca em arquivos versionados.

| Variável | Requisito de staging |
|---|---|
| `SFI_ENVIRONMENT` | `staging` |
| `SFI_DATABASE_URL` | PostgreSQL de staging, TLS obrigatório |
| `SFI_DATABASE_RUNTIME_ROLE` | `sfi_runtime` |
| `SFI_JWT_SECRET_KEY` | Secret aleatório exclusivo, mínimo 32 bytes |
| `SFI_CORS_ORIGINS` | Apenas origem HTTPS exata do frontend staging |
| `SFI_SESSION_COOKIE_SECURE` | `true` |
| `SFI_SESSION_COOKIE_SAMESITE` | `lax` (ou política aprovada) |
| `SFI_FRONTEND_BASE_URL` | URL HTTPS do frontend staging |
| `SFI_SMTP_HOST/PORT/USERNAME/PASSWORD/FROM_EMAIL` | Conta sandbox, credenciais secretas e remetente de teste |
| `SFI_SMTP_STARTTLS` / `SFI_SMTP_USE_SSL` | Exatamente um transporte seguro habilitado |
| `SFI_TRUSTED_PROXY_IPS` | Somente CIDRs oficiais do proxy/edge confirmado pelo provedor; nunca `0.0.0.0/0` ou `::/0` |
| `SFI_STORAGE_ENDPOINT_URL/BUCKET/REGION/ACCESS_KEY_ID/SECRET_ACCESS_KEY` | Bucket privado exclusivo de staging; credenciais limitadas ao bucket |
| `SFI_PDF_IMPORT_ENABLED` | Manter `false` até aprovação do fluxo privado completo |
| `SFI_QUOTE_ADAPTER_MODE` | `disabled` até aprovação formal de provedor externo |

A API valida requisitos adicionais de produção. Staging deve manter as mesmas proteções relevantes (TLS, cookies seguros, CORS explícito, proxy confiável e secrets próprios), sem apontar para recursos de produção.

## 3. Ordem de implantação

1. Criar banco PostgreSQL vazio de staging e credenciais segregadas.
2. Aplicar migrations somente nesse banco; provisionar papéis runtime/worker e verificar RLS.
3. Configurar secrets, CORS, cookies, SMTP sandbox, storage privado e CIDRs documentados.
4. Implantar API, Worker, PDF Parser e PDF Sandbox na mesma revisão.
5. Implantar frontend Preview e confirmar que chama somente a API de staging.
6. Verificar health/readiness e logs redigidos antes de executar jornadas.
7. Manter importação PDF desabilitada até validar upload, isolamento, sandbox, extração, revisão humana, importação e limpeza.

## 4. Matriz de aceitação

- [ ] Revisão Git, artefatos e configurações do frontend/API/Worker identificados.
- [ ] API responde em `/api/v1/health/live` e `/api/v1/health/ready`.
- [ ] Migrations aplicadas; papel runtime sem privilégios de owner/BYPASSRLS.
- [ ] RLS validado com dois tenants sintéticos; SELECT/UPDATE/DELETE cruzados bloqueados.
- [ ] Login, refresh, reset de senha e SMTP sandbox testados; sem exposição de tokens.
- [ ] Rate limit testado em concorrência; headers `Retry-After` verificados.
- [ ] Proxy: peer não confiável não pode forjar `X-Forwarded-For`; testar IPv4, IPv6, cadeia e header malformado.
- [ ] Transações, transferências, estornos, recorrências e pagamentos de fatura testados com concorrência PostgreSQL.
- [ ] Orçamentos, timezone, moedas, exportação e exclusão de dados testados com dados sintéticos.
- [ ] Backup executado, restaurado em banco isolado e validado com `integrity_check`/contagens; procedimento e tempo registrados.
- [ ] Storage privado: acesso não público, tenant isolation, lifecycle, órfãos e deleção validados.
- [ ] PDF end-to-end validado sem gravar transações/saldos sem confirmação humana.
- [ ] Logs, alertas, métricas, retenção, runbook de incidentes e rollback aprovados.
- [ ] Evidências anexadas à issue #47 e auditoria de release atualizada.

## 5. Regra de promoção

Staging não promove automaticamente. Exigir revisão humana do checklist, CI verde para o mesmo commit, backup recente restaurável, aprovação de segurança e plano de rollback. Só então considerar release candidate. Nunca executar teste destrutivo, migration ou importação experimental em produção.


## 6. Proteção da branch principal

Antes da release, um administrador do repositório deve criar um ruleset para `main` em **Settings → Rules → Rulesets**:

- Aplicar a branch rule a `main`.
- Exigir Pull Request para qualquer alteração; não permitir push direto.
- Bloquear force-push e exclusão da branch.
- Exigir que os checks abaixo passem antes do merge:
  - `api`
  - `web`
  - `worker`
  - `pdf-parser`
  - `pdf-sandbox`
  - `CodeQL`
  - `Analyze Python and TypeScript`
  - `browser-session`
- Exigir resolução de conversas de revisão antes do merge, quando houver revisão.
- Não exigir aprovação de outro usuário se o repositório for operado individualmente e isso bloquear o próprio dono; manter PR obrigatório e checks obrigatórios.
- Validar o ruleset com uma PR de teste e confirmar que push direto/force-push estão bloqueados.

O estado atual foi verificado como `protected=false`. A conexão GitHub desta execução não expõe permissão administrativa para criar o ruleset; a alteração precisa ser feita por um administrador no GitHub.


## 7. Pré-requisito para Preview Git-linked no Vercel

A tentativa de provisionar staging do frontend falhou porque a integração GitHub do Vercel ainda não estava instalada/autorizada para o repositório SFI. Na última verificação, o repositório `Lvc4br/SFI` não aparecia entre os projetos Git-linked do time. Não criar projeto vazio nem fazer deploy manual como substituto: isso não produz um Preview reproduzível ligado ao commit da PR.

Antes de criar o Preview:

- [ ] Um administrador instala/autoriza a integração GitHub do Vercel no time.
- [ ] Concede acesso explícito ao repositório `Lvc4br/SFI`.
- [ ] Confirma que o Vercel reconhece o repositório e a branch `main`.
- [ ] Cria um projeto Preview Git-linked com root directory `apps/web`, sem apontar variáveis de ambiente para produção.
- [ ] Configura a URL da API de staging e as origens/cookies HTTPS correspondentes.
- [ ] Confirma que um push/PR de teste gera deployment Preview a partir do SHA esperado.
- [ ] Verifica que nenhum deployment Preview acessa Neon, storage, SMTP ou secrets de produção.

A integração GitHub e a autorização do repositório são pré-requisitos externos. Até serem concluídos, a issue #47 permanece aberta e não existe staging reproduzível do frontend.


---

## Snapshot de bloqueios — 14/12/2026

Este runbook continua sendo um procedimento, não evidência de que staging esteja provisionado.

- A PR #191 integrou as validações fail-closed de configuração: PostgreSQL com TLS, papel `sfi_runtime`, cookies Secure, JWT HS256 com segredo forte, CORS/frontend HTTPS explícitos e adaptadores de cotação desativados.
- Ainda não foi comprovado um ambiente staging Git-linked completo com API, Worker, PostgreSQL isolado, storage privado, SMTP sandbox, secrets e domínio próprios.
- O projeto Vercel anteriormente consultado não continha um projeto SFI Git-linked; não criar deployments improvisados para contornar essa ausência.
- O shell Desktop Tauri está integrado, mas exige os ensaios reais da issue #22. O artefato NSIS gerado pela CI não substitui instalação e sessão reais.
- PR #195 restringiu o IPC de configuração à origem local e PR #196 endureceu a autoridade local contra porta explícita/userinfo. Ambas foram integradas após checks automatizados; nenhuma substitui política de navegação e homologação WebView2.
- Não aplicar migrations em Neon de produção, não reutilizar secrets de desenvolvimento e não habilitar cotações externas nesta etapa.

**Critério para declarar staging homologado:** registrar URL/domínio, revisão Git implantada, versões de serviços, evidências de readiness/RLS com dois usuários sintéticos, login/refresh/reset, proxy/CIDRs, storage privado, SMTP sandbox, backup/restore e smoke tests. Sem esse conjunto, status permanece “não homologado”.


## Snapshot de infraestrutura — após PR #200 (14/12/2026)

Nova consulta ao contexto Git-linked do Vercel confirma que o time `Etec_estudantes` (plano Hobby) lista projetos conectados apenas para `LV_Portfolio` e `nexo-analytics`; `Lvc4br/SFI` não está entre os repositórios autorizados e `originConnections` permanece vazio. Portanto, o bloqueio não é uma falha do build do frontend: falta a autorização/instalação da integração GitHub para o repositório SFI.

O Neon `sfi-development/development` foi encontrado arquivado em `0013_rate_limit_buckets`, e o projeto Neon `sfi` apresenta a branch `production` arquivada. Não reativar nem executar migrations nessas branches por tentativa. O próximo passo seguro é obter autorização do administrador para GitHub↔Vercel e definir/provisionar explicitamente um ambiente de staging novo e isolado, com banco PostgreSQL, bucket, SMTP e secrets exclusivos.

A PR #200 foi integrada em `08b2519d70da58bb6756109279d2c83bb98c4b4d`; seus checks de CI, CodeQL e Browser Session E2E passaram. Os workflows CI e CodeQL pós-merge desse SHA estavam em execução na última consulta. Este runbook segue sendo procedimento, não evidência de staging provisionado.



---

## Snapshot de verificação de infraestrutura — 18/12/2026

Consulta somente leitura aos recursos conectados. Este registro atualiza as observações históricas de 14/12; não representa provisionamento nem homologação.

### Vercel — projeto de frontend

Foi localizado o projeto `sfi-dashboard-preview` (Vite), ID `prj_mL3NlcQA892h4p8DyvgPhkS8Gn31`, no time `Etec_estudantes`.

- Existe deployment `READY`, mas o alvo retornado pelo Vercel é **`production`**, não `preview`; portanto, não é evidência de Preview Git-linked reproduzível.
- A consulta do deployment não retornou metadados `gitSource` (repositório, branch e SHA). Não foi possível comprovar vínculo com `Lvc4br/SFI`.
- A listagem de variáveis de ambiente retornou zero variáveis; não há `VITE_API_URL` configurada nesse projeto.
- Não há custom environments configurados.
- SSO está habilitado para deployments, exceto domínios customizados; password protection está desabilitado. Não presumir que todos os aliases/domínios tenham a proteção desejada sem testar o acesso efetivo.
- O projeto possui aliases `sfi-dashboard-preview.vercel.app` e `sfi-dashboard-preview-etec-estudantes.vercel.app`. A existência desses aliases não comprova que a API esteja conectada ou que a aplicação esteja operacional.

**Conclusão Vercel:** o projeto existe, mas não atende aos critérios de staging. Não adicionar variáveis, alterar domínios/proteções nem publicar nova implantação até definir API de staging, recursos isolados e acesso pretendido.

### Neon — bancos encontrados

Consulta de projetos e branches confirmou:

| Projeto | Branch padrão | Estado | Observação |
|---|---|---|---|
| `sfi-development` | `development` | `archived` | Estrutura antiga; não representa schema atual da aplicação |
| `sfi` | `production` | `archived` | Não reativar nem aplicar migrations por tentativa |

A inspeção de catálogo das duas branches mostra somente um subconjunto antigo do schema atual. A branch `development` contém tabelas centrais e a revisão histórica reportada anteriormente era `0013_rate_limit_buckets`; a branch `production` também não corresponde ao head atual das migrations. Não conectar aplicação, não reativar e não executar migrations nessas branches.

### Decisão operacional e próximos passos

1. Definir explicitamente um ambiente Neon novo e isolado para staging (ou confirmar um recurso recém-provisionado); manter as duas branches arquivadas intocadas.
2. Confirmar autorização GitHub↔Vercel para `Lvc4br/SFI` e criar Preview Git-linked a partir de `apps/web`, ligado a SHA verificável.
3. Provisionar API/Worker e serviços auxiliares em staging, com PostgreSQL, storage, SMTP e secrets exclusivos.
4. Configurar `VITE_API_URL` para a origem HTTPS da API de staging; validar CORS, cookies e health checks.
5. Obter os CIDRs oficiais do proxy/edge do provedor e validar a confiança de `X-Forwarded-For` em staging.
6. Executar migrations e provisionamento de papéis somente no banco novo de staging; validar readiness e RLS com dois tenants sintéticos.
7. Só então executar rate limit, backup/restore e jornadas end-to-end.

**Estado após esta verificação:** nenhum recurso foi criado, reativado ou alterado; nenhuma variável, secret, migration ou deployment foi modificado. Staging continua **não provisionado/não homologado** e a issue #47 permanece aberta.


---

## Snapshot de validação automatizada — 23/12/2026

A PR #256 (fix/staging-requires-smtp-sandbox) endureceu a configuração fail-closed de staging e adicionou testes negativos para SMTP, storage privado, CIDRs de proxy e importação PDF. O HEAD validado é 8d3b990d7b998b8894cabb15cb37b3947cbaf405.

Workflows da PR concluídos com sucesso:

- CI [51375177820](https://github.com/Lvc4br/SFI/actions/runs/51375177820): seis jobs aprovados — API, Web, Worker, PDF Parser, PDF Sandbox e Desktop Windows. O job API executou testes, smoke test de migrations, provisionamento de roles de menor privilégio e verificação de RLS. O job Desktop Windows construiu e publicou o artefato NSIS.
- Browser Session E2E [51375177829](https://github.com/Lvc4br/SFI/actions/runs/51375177829): sucesso.
- CodeQL [51375177863](https://github.com/Lvc4br/SFI/actions/runs/51375177863): sucesso.

A PR permanece aberta e não foi integrada. Esses resultados comprovam somente validação automatizada no CI. Não comprovam SMTP sandbox real, CIDRs/proxy reais, staging isolado, instalação em Windows 10/11, assinatura do instalador ou backup/restore operacional.

### Estado de homologação externa

Os bloqueios descritos neste runbook permanecem: autorização GitHub↔Vercel para criar Preview Git-linked do SFI; provisionamento explícito de PostgreSQL, storage, SMTP e secrets isolados; obtenção dos CIDRs oficiais do proxy; testes operacionais em staging; instalação e ciclo de vida em Windows real; backup e restauração em ambiente isolado; e ruleset administrativo para main.

Nenhum recurso de infraestrutura foi criado ou reativado nesta validação. As branches Neon arquivadas permanecem intocadas. Não houve deployment, merge ou release.
