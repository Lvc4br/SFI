# Auditoria de estado e prontidão de release — SFI

**Data:** 14/12/2026  
**Branch:** `main`  
**Commit:** `978a274fa0a4d30a9f4b40841c1d24e4d96b8b16`

> Esta auditoria distingue código integrado, checks automatizados e homologação operacional. CI verde não comprova, por si só, operação em staging, isolamento no provedor hospedado ou restauração de backup.

## 1. Resumo executivo

**Estado: desenvolvimento avançado; não liberado como V1.0.0, beta público ou produção.**

Desde a auditoria anterior, foram integradas as PRs #178–#188. Destaques:
- #178: observações externas de cotação não sobrescrevem avaliações manuais.
- #180/#181/#188: exportação JSON 1.1 ampliada, filtrada por usuário e com referências relacionais de extração PDF preservadas sem expor chaves internas de storage, tokens de lease ou hashes internos.
- #182/#184: testes de limpeza de buckets expirados em SQLite/PostgreSQL.
- #185/#186: runbook de staging/Vercel e auditoria de infraestrutura atualizados.
- #187: cobertura de rate limiting por IP agregado e identidade para cadastro, login, refresh e recuperação/reset de senha.

A PR #187 foi integrada em 14/12. CI, Browser Session E2E e CodeQL passaram antes do merge. As execuções pós-merge de CI (cinco jobs, incluindo API/PostgreSQL/RLS) e CodeQL da PR #187 foram confirmadas como sucesso. Para a PR #188, CI/E2E/CodeQL pré-merge e CI/CodeQL pós-merge foram confirmados como sucesso.

A PR #189 atualizou a documentação de prontidão e a auditoria do projeto; foi integrada após CI, Browser Session E2E e CodeQL aprovados. A PR #191 corrigiu a validação de configuração para staging, exigindo PostgreSQL com TLS, papel `sfi_runtime`, cookies Secure, JWT forte com HS256, origens CORS/frontend HTTPS e adaptadores de cotação desativados. CI (cinco jobs), Browser Session E2E e CodeQL passaram antes do merge; os checks pós-merge estavam em execução no momento desta auditoria.

## 2. Controles e limites

| Área | Estado comprovado | Pendência |
|---|---|---|
| Autenticação/sessões | Cookies HttpOnly, CSRF, refresh/revogação e E2E integrados | Validar domínios, HTTPS, CORS e cookies no host final |
| Rate limiting | Buckets PostgreSQL e testes por IP/identidade | Proxy/edge, IP real e métricas em staging |
| RLS | Testes PostgreSQL e papel runtime em CI; Neon de desenvolvimento previamente auditado | API hospedada usando `sfi_runtime` e isolamento em staging |
| Exportação | JSON 1.1 filtrado por usuário e referências relacionais PDF | Testar exportação, exclusão e retenção em staging |
| Cotações | Avaliações manuais oficiais; observações externas não sobrescrevem valores | Provedor/licença/cobertura/cache e confirmação explícita |
| Recuperação de senha | Token hash, uso único e expiração | SMTP sandbox/real, SPF/DKIM/DMARC e monitoramento |
| Backup/restore | Runbook e testes parciais | Restauração isolada documentada e medida |
| Proteção da main | Procedimento documentado | Ruleset ainda não ativo; issue #156 aberta |

## 3. Bloqueios ativos

### #156 — proteção da main
Última verificação: `protected=false`. A conexão GitHub disponível não tem permissão administrativa para configurar ruleset. Administrador precisa exigir PR, bloquear force-push/exclusão e configurar checks obrigatórios.

### #47 — proxy, rate limit e staging
A implementação e testes avançaram, inclusive pela PR #187. Ainda falta autorização da integração GitHub no Vercel, Preview Git-linked, API/Neon/storage/SMTP exclusivos de staging, CIDRs oficiais e validação real da cadeia de proxy. O projeto Vercel encontrado anteriormente não constituía staging homologável. Não foram criados deployments manuais para contornar o bloqueio.

### #22 — Desktop Windows
Falta homologação real de instalação, WebView2, login/sessão/cookies/CORS/CSRF, IPC, downloads, links externos/OAuth, operações sintéticas, upgrade/uninstall e assinatura. Operação offline e SQLite financeiro local não fazem parte da arquitetura atual; backup/restore do backend permanece Gate D.

### #24 e #27 — encerradas como obsoletas
As issues #24 e #27 foram encerradas como não planejadas em 14/12: o runtime legado `services/api/src/sfi_api/desktop_runtime.py` não existe na `main`, e o Desktop oficial é Tauri online-first sem banco SQLite financeiro local. A PR #25 foi fechada sem merge por pertencer à arquitetura antiga. Se armazenamento local/offline voltar ao escopo, será necessário novo desenho e novos critérios de backup/restore.

## 4. Outras pendências para V1.0.0

- Definir escopo por plataforma e homologar Desktop/Mobile se anunciados.
- Confirmar concorrência/idempotência financeira, inclusive pagamentos de fatura com sessões PostgreSQL distintas.
- Validar relatórios, estornos, timezone, moedas e precisão Decimal.
- Implementar/testar exclusão de conta, retenção e auditoria.
- Configurar observabilidade, alertas, logs redigidos, incidentes e rollback.
- Executar backup e restauração isolada com integridade e tempos registrados.
- Validar CSP/HSTS, CORS, cookies, storage privado e lifecycle no host final.

## 5. PRs revisadas em 14/12

- **#197:** atualização documental integrada após CI, Browser Session E2E e CodeQL aprovados.
- **#198:** hardening de navegação Desktop integrado em `978a274fa0a4d30a9f4b40841c1d24e4d96b8b16`; CI, Desktop Windows/NSIS, Browser Session E2E e CodeQL passaram.
- **#25:** fechada sem merge por pertencer à arquitetura antiga baseada em SQLite local.

## 6. Decisão

**Não liberar V1.0.0 ainda.** Permanecem bloqueios de staging/hospedagem, proteção administrativa da branch, validação do runtime no Neon hospedado, SMTP, proxy/edge e homologação Windows/backup/restore.

Nenhum deploy de produção, migration em banco real, alteração de secrets, operação financeira real ou release pública foi executado nesta auditoria.


---

## Addendum de atualização — 14/12/2026 (após PRs #193–#196)

Este addendum prevalece sobre qualquer afirmação conflitante nas seções históricas acima. A auditoria original foi escrita antes da integração do shell Desktop e precisa ser lida com esta correção.

### Main e entrega Desktop

- PR #193 estabeleceu o baseline executável e corrigiu a documentação de plataformas.
- PR #194 integrou o shell Windows Tauri 2 + WebView2. O shell recebe endpoint HTTPS, persiste somente a URL e carrega a aplicação Web remota. Não é cliente autônomo, não possui banco financeiro local e não oferece operação financeira offline.
- CI pós-merge da PR #194 (run [49313820894](https://github.com/Lvc4br/SFI/actions/runs/49313820894)) gerou NSIS para o commit `999bfe42876d33ff56f2c80354774d0f5786a35d`, SHA-256 `4f861f5380cf69ad48fa6cfd1717bdad53b502d6a682bf9cd92fead3e0187a11`. É artefato de build; não há evidência de instalação/homologação em Windows real.
- PR #195 restringiu `configure_server` à origem local `tauri://localhost`, removeu `clear_server` do handler IPC e atualizou o checklist Desktop. Foi integrada por squash em `2eadeca08fae9f8225f623b5c21340cfe748ffc7`.
- CI da PR #195: seis jobs consultados — Web, API, Worker, PDF Parser, PDF Sandbox e Desktop Windows — concluíram com sucesso. CI e CodeQL pós-merge da PR #195 também concluíram com sucesso (runs [49318985720](https://github.com/Lvc4br/SFI/actions/runs/49318985720) e [49318985685](https://github.com/Lvc4br/SFI/actions/runs/49318985685)).
- PR #196 (`fix/desktop-strict-setup-origin`) acrescentou rejeição de autoridade local com porta explícita ou userinfo. Foi integrada por squash em `2eadeca08fae9f8225f623b5c21340cfe748ffc7`; CI (API, Web, Worker, PDF Parser, PDF Sandbox e Desktop Windows), Browser Session E2E e CodeQL concluíram com sucesso.

### Bloqueios atuais confirmados

- **#22 Desktop:** instalação limpa Win10/11, WebView2, sessão/cookies/CORS/CSRF, IPC real, downloads, links externos/OAuth, operações sintéticas, upgrade/uninstall e assinatura ainda exigem evidência em ambiente real. Backup/restore do banco central é validado separadamente no Gate D.
- **#47 proxy/rate limit:** implementação/testes existem, mas CIDRs oficiais, edge/proxy, custo e impacto em staging dependem do provedor final.
- **#156 proteção da main:** a branch foi anteriormente observada como `protected=false`; não há confirmação de ruleset ativo.
- **#24/#27:** encerradas como obsoletas; PR #25 fechada sem merge. O Desktop oficial permanece online-first/PostgreSQL central, sem SQLite financeiro local.
- **Staging:** não há ambiente Git-linked homologado comprovado. Não confundir Vercel Preview genérico ou CI efêmera com staging operacional.

### Segurança Desktop ainda não encerrada

As PRs #195, #196 e #198 reduziram o acesso IPC e restringiram a navegação ao host HTTPS configurado; a origem local de setup é bloqueada após a configuração e novas janelas são negadas. `withGlobalTauri: true` ainda está habilitado e a janela carrega conteúdo remoto. Permanecem pendentes homologação WebView2, downloads, links externos/OAuth, esquemas externos, assinatura e revisão da ponte Tauri no ambiente real.

**Conclusão:** desenvolvimento avançado, shell Desktop integrado, mas não liberado como beta público, produção ou V1.0.0. Os gates de staging, homologação operacional, recuperação, segurança e release permanecem abertos.


---

## Addendum — estado após PR #198 (14/12/2026)

- Main: `978a274fa0a4d30a9f4b40841c1d24e4d96b8b16`.
- PR #197 integrada: auditoria documental e baseline reconciliados.
- PR #198 integrada: navegação Desktop fail-closed. A origem local Tauri só é aceita sem endpoint configurado; após configurar, apenas o host HTTPS exato é permitido. O Windows WebView2 usa `http://tauri.localhost`; outras plataformas usam `tauri://localhost`. Portas não padrão, userinfo, HTTP, hosts externos e novas janelas são bloqueados.
- CI da PR #198: API, Web, Worker, PDF Parser, PDF Sandbox, Desktop Windows (`cargo check`, testes Rust e NSIS), Browser Session E2E e CodeQL passaram. O instalador de CI não é release nem prova de instalação manual.
- #24/#27 encerradas como obsoletas e PR #25 fechada sem merge: a implementação de SQLite local não pertence à arquitetura atual.
- Permanecem bloqueios: #22 (homologação real Windows/WebView2), #47 (proxy/edge e staging), #156 (ruleset administrativo), além de SMTP, Neon hospedado, restore operacional, retenção e exclusão de conta.
- `withGlobalTauri: true` permanece habilitado; links externos/OAuth com popup, downloads, assinatura e homologação manual continuam pendentes.

**Decisão mantida:** não liberar beta público, produção ou V1.0.0 antes de staging e homologação operacional.


## Addendum — pós-PR #199 e verificação Neon (14/12/2026)

- PR #199 foi integrada por squash em `978a274fa0a4d30a9f4b40841c1d24e4d96b8b16`; seus checks próprios de API, Web, Worker, PDF Parser, PDF Sandbox, Desktop Windows/NSIS, Browser Session E2E e CodeQL passaram.
- A CI e o CodeQL pós-merge desta revisão estavam em execução na última consulta; não considerar a validação pós-merge concluída até os dois workflows encerrarem com sucesso.
- A leitura do Neon encontrou o projeto `sfi-development` (`green-river-86855647`) com branch `development` (`br-noisy-sky-b6dls6yv`) em estado `archived`. A revisão Alembic observada nessa branch é `0013_rate_limit_buckets`, não a revisão `0040` presente na árvore atual do repositório.
- Na mesma branch arquivada, consultas somente leitura confirmaram 13 tabelas públicas com RLS habilitado e forçado e o papel `sfi_runtime` sem login, sem privilégios de criação e sem `BYPASSRLS`. Esses resultados são evidência histórica/estrutural da branch consultada, não prova de staging ativo, API hospedada usando esse papel, nem isolamento operacional atualizado.
- O projeto Neon chamado `sfi` também consta com branch `production` arquivada. Nenhuma branch foi reativada, criada ou modificada; nenhuma migration, secret ou dado foi alterado.

**Decisão:** manter staging, atualização/migração do Neon e homologação hospedada como bloqueios. Não executar migrations em branches de produção nem reativar ambientes sem definição e autorização explícitas.


## Addendum — estado após PR #200 (14/12/2026)

- Main atual: `08b2519d70da58bb6756109279d2c83bb98c4b4d` (PR #200 integrada por squash).
- A PR #200 atualizou os snapshots documentais e registrou o estado do Neon arquivado; CI, CodeQL e Browser Session E2E da PR passaram.
- CI e CodeQL pós-merge da PR #200 foram iniciados para o SHA acima e estavam em execução na última consulta. Não marcar a revisão pós-merge como totalmente validada até ambos terminarem com sucesso.
- A PR #199 também passou em CI, CodeQL e Browser Session E2E; CI e CodeQL pós-merge do SHA `978a274...` foram confirmados como sucesso.
- A consulta atual ao contexto Vercel continua mostrando somente projetos Git-linked `LV_Portfolio` e `nexo-analytics`; `Lvc4br/SFI` não está conectado, e `originConnections` está vazio. Não existe autorização para Preview Git-linked do SFI no time consultado.
- O Neon `sfi-development/development` continua documentado como arquivado em `0013_rate_limit_buckets`, enquanto a árvore da main contém migrations até `0040`. A branch `production` do projeto Neon `sfi` também foi encontrada arquivada.
- Nenhuma alteração foi feita em Vercel, Neon, secrets, banco ou deployments. Nenhuma migration foi executada.

**Próxima dependência externa:** administrador deve instalar/autorizar a integração GitHub do Vercel para o repositório `Lvc4br/SFI` e provisionar os recursos segregados de staging. A equipe deve então criar uma branch Neon nova/isolada a partir de uma decisão explícita, aplicar migrations e homologar; não reativar nem migrar as branches arquivadas por suposição.


## Addendum — pós-PR #203 e CI pós-merge (14/12/2026)

- Main: `1e1986fe34c08d2f8d0d293f3c104bffd9e6af73`; PR #203 integrada por squash.
- A PR #203 desabilitou `withGlobalTauri`, fixou `@tauri-apps/api` em 2.13.0 no frontend isolado, empacotou localmente os módulos oficiais em `ui-dist/tauri-api` e substituiu o acesso a `window.__TAURI__.core.invoke` por import de `invoke`. Nenhum CDN é usado.
- A CI da PR #203 concluiu os nove checks com sucesso: API, Web, Worker, PDF Parser, PDF Sandbox, Desktop Windows, CodeQL, análise Python/TypeScript e Browser Session E2E. O job Desktop gerou o artefato NSIS. Isso é evidência de build automatizado, não de instalação manual ou assinatura.
- A execução pós-merge [49336854663](https://github.com/Lvc4br/SFI/actions/runs/49336854663) concluiu com sucesso nos sete checks: API, Web, Worker, PDF Parser, PDF Sandbox, Desktop Windows e análise Python/TypeScript. No Desktop, `cargo check`, testes de validação do endpoint, build NSIS e upload do instalador passaram. Artefato NSIS: SHA-256 `4096cfb6e716bf3e3d52335c39035b570bf7f13703423e02b99934e63b0dd634`. O resultado comprova build e testes automatizados, não instalação manual, assinatura ou homologação operacional.
- O README e o guia Desktop foram reconciliados para não descrever a ponte global como habilitada nem o hardening de navegação como branch pendente.
- Permanecem bloqueios operacionais: homologação Windows/WebView2 (#22), proxy/rate limit e staging (#47), proteção/ruleset da main (#156), backup/restore operacional e provisionamento seguro do ambiente hospedado. Nenhum staging foi criado, nenhuma branch Neon arquivada foi reativada e nenhuma migration foi aplicada.
- A versão continua sem release V1.0.0 e não está liberada para beta público ou produção.

**Conclusão:** a redução da superfície IPC e o bundle local da API Tauri estão integrados e cobertos por CI da PR. A validação automatizada pós-merge está concluída; homologação manual e prontidão operacional permanecem gates separados.


---

## Addendum — PR #205: persistência recuperável do endpoint Desktop (14/12/2026)

- PR #205 (`fix/desktop-config-atomic-replacement`) integrada por squash em `0bd40969c162ba76fcb39cbdb3b8778cb1093c57`.
- A implementação grava o novo `server.json` em arquivo temporário, renomeia a configuração anterior para backup antes da promoção, tenta rollback se a promoção falhar e recupera o backup na inicialização se o processo tiver sido interrompido. Temporários órfãos são removidos. A rotina é usada tanto na configuração quanto antes da leitura da configuração salva.
- Testes Rust adicionados: criação e substituição de configuração, substituição de arquivo corrompido e recuperação de backup após interrupção.
- Os nove checks da PR passaram: API, Web, Worker, PDF Parser, PDF Sandbox, Desktop Windows, CodeQL, análise Python/TypeScript e Browser Session E2E. A reexecução da API concluiu `pytest -q`, migrações PostgreSQL e verificações RLS com sucesso; o Browser Session E2E concluiu o teste de cookies e atualização de sessão entre abas.
- CI pós-merge [49345416673](https://github.com/Lvc4br/SFI/actions/runs/49345416673) e CodeQL pós-merge [49345416610](https://github.com/Lvc4br/SFI/actions/runs/49345416610) foram iniciados para o commit acima e estavam em execução na última consulta. A validação pós-merge permanece pendente até ambos encerrarem com sucesso.
- A mudança não altera endpoint permitido, autenticação, banco, staging, secrets ou deployments. Não comprova instalação manual nem WebView2 real.

**Decisão mantida:** Desktop continua online-first e não homologado; issue #22 e gates de staging, proxy/rate limit, proteção administrativa da `main` e backup/restore operacional permanecem abertos. Não liberar V1.0.0, beta público ou produção.


---

## Addendum — PR #207: limpeza segura dos artefatos de recuperação (14/12/2026)

- PR #207 (`fix/desktop-clear-config-transaction-artifacts`) integrada por squash em `9cf8a09af75bc851ce49c4a3ef26d3c2ba54dd3e`.
- A rotina nativa de limpar servidor remove `.json.bak` e `.json.tmp` antes de remover `server.json`. Se a remoção de um artefato de recuperação falhar, o arquivo principal permanece e a operação retorna erro; arquivos ausentes são tratados de forma idempotente.
- Testes Rust cobrem limpeza do arquivo principal, backup e temporário, além de execução quando nenhum arquivo existe.
- Os nove checks da PR passaram: API (`ruff`, `pytest -q`, smoke de migrações PostgreSQL, papéis PostgreSQL/worker de menor privilégio, RLS e revisão da migration), Web, Worker, PDF Parser, PDF Sandbox, Desktop Windows (`cargo check`, testes Rust e NSIS), Browser Session E2E, CodeQL e análise Python/TypeScript.
- CI pós-merge e CodeQL para o commit `9cf8a09af75bc851ce49c4a3ef26d3c2ba54dd3e` estão em execução e ainda não devem ser declarados aprovados.
- **Decisão mantida:** Desktop online-first e não homologado. Issue #22, staging, validação operacional de proxy/rate limit, proteção administrativa da `main`, backup/restore operacional e release continuam pendentes. Não liberar V1.0.0, beta público ou produção.


## Addendum — Tauri IPC CSP (14/12/2026)

- PR #211 integrada por squash em `d5dfa96a9a1e33917fc5b93314dce80982023b51`.
- `connect-src` agora contém `'self'`, `ipc:` e `http://ipc.localhost`, sem relaxar `script-src`/`style-src` e sem reintroduzir `'unsafe-inline'`.
- Build guard faz tokenização de diretivas e correspondência exata das fontes IPC. A primeira revisão do CodeQL identificou comparação parcial; foi corrigida para `Set.has` antes da aprovação final.
- Os nove checks da PR #211 passaram: API, Web, Worker, PDF Parser, PDF Sandbox, Desktop Windows/NSIS, Browser Session E2E, análise Python/TypeScript e CodeQL.
- CI pós-merge [49350251223](https://github.com/Lvc4br/SFI/actions/runs/49350251223) e CodeQL [49350251310](https://github.com/Lvc4br/SFI/actions/runs/49350251310) concluíram com sucesso. Continua pendente a homologação manual Windows 10/11, WebView2, instalação, sessão, navegação, downloads, OAuth/links externos e upgrade/uninstall.
- PR #210 de documentação foi fechada por ter ficado baseada no snapshot anterior; a atualização documental está na PR #212.


---

## Addendum — hardening do build guard CSP (PR #213, 14/12/2026)

- PR #213 integrada por squash em `2bcca5e472727faa782f95b5181bf680467a6384`.
- O build guard agora rejeita diretivas CSP duplicadas, exige `script-src` e `style-src` explícitas e bloqueia `'unsafe-inline'` em diretivas de script/estilo, incluindo variantes `-elem` e `-attr`.
- As fontes IPC continuam verificadas por correspondência exata; a PR não altera a CSP runtime nem amplia origens permitidas.
- Os nove checks da PR passaram: CodeQL, Browser Session E2E, Web, análise Python/TypeScript, PDF Parser, API, Desktop Windows/NSIS, Worker e PDF Sandbox.
- CI pós-merge foi iniciada para o SHA `2bcca5e472727faa782f95b5181bf680467a6384`; resultados finais devem ser confirmados antes de registrar sucesso.
- A PR #212 atualizou README, guia Desktop e esta auditoria para registrar a correção IPC/CSP da #211 e evidências históricas. A atualização específica da #213 está nesta revisão documental.

**Limites mantidos:** homologação manual Windows 10/11 e WebView2, instalação limpa, sessão/cookies, CORS/CSRF, IPC, redirects, downloads, OAuth/links externos, upgrade/uninstall e assinatura continuam pendentes na issue #22. Staging, Neon hospedado/migrations, proxy/rate limit operacional, backup/restore e proteção administrativa da `main` continuam gates separados. Não liberar V1.0.0, beta público ou produção.


---

## Addendum — regressões automatizadas do build guard CSP (PR #215)

- PR #215 integrada por squash em `4dc60aa23d64f022daa1f56614dcde01dd54f6fd`.
- A função `validateDesktopCsp` foi extraída para `apps/desktop/frontend/csp-guard.mjs` e é reutilizada pelo build.
- Testes Node nativos cobrem: política válida; diretivas duplicadas com comparação case-insensitive; `script-src` e `style-src` obrigatórias; bloqueio de `'unsafe-inline'` em `script-src`, `script-src-elem`, `script-src-attr`, `style-src`, `style-src-elem` e `style-src-attr`; lookalikes IPC; nomes malformados e tipos inválidos.
- O workflow `desktop-windows` executa `npm test --prefix apps/desktop/frontend` antes do build e do NSIS.
- Os nove checks pré-merge passaram, incluindo CodeQL, Browser Session E2E, API e Desktop Windows/NSIS.
- CI pós-merge para `4dc60aa23d64f022daa1f56614dcde01dd54f6fd` concluiu com sucesso nos sete jobs: API, Web, Worker, PDF Parser, PDF Sandbox, Desktop Windows/NSIS e análise Python/TypeScript.

**Limite:** nenhuma dessas evidências substitui a homologação manual em Windows 10/11 e WebView2, incluindo instalação, sessão/cookies, CORS/CSRF, IPC real, navegação, downloads, OAuth, upgrade/uninstall e assinatura. A issue #22 permanece aberta; não liberar V1.0.0.
