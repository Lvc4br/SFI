# Baseline de entrega executável — SFI V1.0.0

**Data da auditoria:** 15/12/2026  
**Main auditada nesta atualização:** `8c9a9550c9811c806b77e19ea270f2f677257a73`  
**Decisão:** não liberar V1.0.0 enquanto os gates abaixo não tiverem evidência reproduzível.

Este documento é o ponto de controle para transformar o repositório em um produto instalável, inicializável e utilizável. CI verde é necessária, mas não equivale a instalação, staging ou operação homologados.

## 1. O que existe na main hoje

- Cliente Web React 19 + TypeScript + Vite em `apps/web`.
- API FastAPI em `services/api`, com PostgreSQL como banco central.
- Worker assíncrono em `services/worker`.
- Parser PDF e sandbox em serviços separados.
- Migrations Alembic até `0040`; CI aplica a cadeia completa em PostgreSQL efêmero, provisiona papéis de privilégio mínimo e verifica RLS.
- CI, Browser Session E2E e CodeQL executam nas PRs.

## 2. O que ainda não é uma entrega executável oficial

- O shell Windows Tauri 2 + WebView2 está na `main` (PR #194), mas ainda não é cliente autônomo nem está homologado em Windows real.
- Não há aplicativo React Native/Expo na árvore da `main`.
- A PR #25 foi fechada sem merge por pertencer à cadeia antiga baseada em SQLite local, ausente da arquitetura online-first atual. O Desktop oficial não mantém banco financeiro SQLite local.
- As PRs #195, #196 e #198 integraram restrições progressivas do IPC/navegação Desktop; passaram por CI, Browser Session E2E e CodeQL.
- Não há staging hospedado Git-linked e homologado.
- Não há comprovação de API hospedada usando `sfi_runtime`, proxy/CIDRs reais, SMTP sandbox, storage privado e domínios/cookies reais.
- Não há ensaio operacional de backup e restauração isolada.

A execução Web local documentada no README é ambiente de desenvolvimento: exige API ativa e PostgreSQL configurado. Não deve ser apresentada como instalador ou produto hospedado.

## 3. Caminho de entrega V1.0.0

### Gate A — escopo e cliente distribuível
- Fixar formalmente quais plataformas fazem parte da V1.0.0.
- Para Desktop Windows, o shell Tauri já está na árvore principal e integrado à Web UI remota/API online-first. O hardening de navegação/IPC foi integrado pela PR #198; falta homologação manual WebView2 e dos fluxos externos. Não importar SQLite como banco central.
- Definir configuração segura de endpoint, atualização, logs redigidos, encerramento e recuperação de falha.
- Gerar artefato reproduzível, com versão, hash, assinatura e instruções de instalação/desinstalação.
- Se Web for parte da V1, entregar deployment Git-linked reproduzível e HTTPS.

### Gate B — backend de staging
- Provisionar PostgreSQL, storage privado e SMTP sandbox exclusivos de staging.
- Aplicar migrations até a revisão da release e provisionar `sfi_runtime` e papel do worker.
- Usar secrets exclusivos, cookies Secure, CORS explícito HTTPS, JWT forte e adaptadores de cotação desativados.
- Configurar CIDRs oficiais do proxy/edge e validar a cadeia real de IP.
- Implantar API, worker, parser e sandbox da mesma revisão Git.
- Validar health/readiness, RLS com dois usuários sintéticos, sessões, recuperação e rate limiting.

### Gate C — integridade funcional
- Homologar jornadas de cadastro/login/recuperação, contas, movimentações, transferências, estornos, cartões/faturas, orçamento, recorrências, conciliação e exportação.
- Testar concorrência, idempotência, Decimal, fuso horário, moedas e permissões.
- Manter revisão humana obrigatória para importações e documentos fiscais; nenhum lançamento ou saldo pode ser alterado por extração automática sem confirmação.
- Documentar limitações e módulos que não façam parte do escopo da V1.

### Gate D — resiliência e segurança operacional
- Executar backup e restore em ambiente isolado; registrar integridade, RPO/RTO e evidências.
- Validar storage privado, lifecycle, exclusão/retention e logs redigidos.
- Configurar alertas, métricas, incident response e rollback.
- Habilitar ruleset de `main` exigindo PR e checks, com force-push/deleção bloqueados.

### Gate E — release candidate
- Instalação limpa e upgrade em Windows suportado, se Desktop estiver no escopo.
- E2E ponta a ponta contra staging com dados sintéticos.
- Acessibilidade, responsividade, desempenho e segurança revisados.
- Aprovação de checklist, documentação, notas de versão, hashes e rollback.
- Somente então criar tag/release V1.0.0.

## 4. Bloqueios externos conhecidos

| Bloqueio | Situação |
|---|---|
| Ruleset de `main` (#156) | Requer administrador; conexão atual não tem permissão de escrita administrativa. |
| Staging/proxy/rate limit (#47) | Integração GitHub do Vercel e recursos exclusivos de staging ainda não autorizados/configurados. |
| Desktop Windows (#22) | Shell Tauri 2 e hardening de navegação integrados; instalação/upgrade/uninstall, login/sessão, WebView2, downloads, links externos e assinatura ainda não homologados em Windows real. Backup/restore do PostgreSQL central é Gate D separado. |
| Backup pré-migration SQLite (#24/#27) | Issues encerradas como obsoletas; PR #25 fechada sem merge. Não há banco financeiro SQLite local na arquitetura atual. |
| SMTP/storage/Neon hospedado | Não há evidência de configuração/homologação em staging. |

## 5. Regras de segurança da entrega

- Não executar migrations, testes destrutivos ou operações financeiras em produção.
- Não reutilizar secrets, banco, bucket ou SMTP de produção em staging.
- Não declarar check verde como evidência de homologação manual.
- Não reabrir a PR #25 nem introduzir SQLite local sem novo ADR, threat model e plano de backup/restore.
- Não lançar dados de extratos/documentos automaticamente; manter confirmação humana.
- Não publicar release ou marcar V1.0.0 concluída antes de todos os gates.

## 6. Próxima sequência de engenharia

1. Concluir baseline documental e CI pós-merge.
2. Resolver o escopo e iniciar o cliente distribuível na arquitetura canônica.
3. Preparar staging reproduzível assim que a integração/provisionamento externo for autorizado.
4. Executar homologação funcional e operacional, corrigindo cada falha encontrada.
5. Gerar e validar o instalador/release candidate e só então publicar V1.0.0.


## Atualização de estado — 14/12/2026

- Main após hardening Desktop: `978a274fa0a4d30a9f4b40841c1d24e4d96b8b16`.
- Desktop: shell Tauri 2 integrado pela PR #194; restrição de IPC integrada pela PR #195. O artefato NSIS da CI não é release nem evidência de instalação real.
- PR #196: endureceu a autoridade local contra porta explícita e userinfo.
- PR #198: adicionou allowlist de navegação fail-closed, lockout da origem local após configuração, bloqueio de hosts externos e novas janelas; CI (seis jobs), Desktop Windows/NSIS, Browser Session E2E e CodeQL passaram.
- PR #25 e issues #24/#27 foram encerradas como obsoletas, pois a arquitetura oficial não mantém banco financeiro SQLite local.
- Homologação real segue issue #22; staging segue bloqueado pela configuração de hospedagem e integração GitHub.
- A release só poderá avançar após evidências para todos os gates A–E. Não existe data garantida de lançamento.


## Atualização — arquitetura Desktop e SQLite (14/12/2026)

O Desktop oficial continua online-first: o shell Tauri armazena somente a URL do servidor e usa Web/API remota com PostgreSQL central. A implementação antiga `services/api/src/sfi_api/desktop_runtime.py` não está na `main`. As issues #24/#27 foram encerradas como obsoletas e a PR #25 foi fechada sem merge. A mudança não equivale a homologar backup local; ela remove esse requisito do escopo arquitetural atual.

A PR #198 integrou a política de navegação restrita. A homologação manual Windows/WebView2 continua no Gate A/#22, incluindo login, sessão, cookies, downloads, links externos, upgrade e uninstall.


## Atualização pós-PR #199 e Neon (14/12/2026)

- Main atualizada após a integração da PR #199: `978a274fa0a4d30a9f4b40841c1d24e4d96b8b16`.
- A CI e o CodeQL pós-merge foram iniciados para essa revisão; aguardar sucesso antes de considerar o snapshot pós-merge totalmente validado.
- A consulta somente leitura ao Neon `sfi-development` encontrou a branch padrão `development` arquivada, com Alembic `0013_rate_limit_buckets`, enquanto a árvore do repositório contém migrations até `0040`. Foram observados 13 objetos de tabela com RLS habilitado/forçado e `sfi_runtime` sem login e sem `BYPASSRLS`, mas o branch arquivado não constitui staging ativo nem valida API hospedada.
- O projeto Neon `sfi` também apresenta a branch padrão `production` como arquivada. Nenhuma alteração foi feita no Neon.

**Bloqueio atualizado:** provisionar/autorizar ambiente de staging isolado, decidir formalmente o destino das branches Neon arquivadas e aplicar/testar migrations até a revisão de release em ambiente não produtivo antes de qualquer homologação.


## Addendum — baseline após PR #200 (14/12/2026)

- Main: `08b2519d70da58bb6756109279d2c83bb98c4b4d` (PR #200 integrada).
- Checks da PR #200: CI, CodeQL e Browser Session E2E passaram. Os workflows pós-merge deste SHA estavam em execução na última consulta.
- O Vercel continua sem projeto Git-linked para `Lvc4br/SFI`; somente projetos de outros repositórios aparecem conectados no time consultado. Sem autorização da integração GitHub, não há Preview reprodutível do SFI.
- O Neon de desenvolvimento encontrado está arquivado na revisão `0013_rate_limit_buckets`; o repositório contém migrations até `0040`. Não atualizar banco arquivado ou produção sem decisão e ambiente isolado novos.
- Nenhuma alteração de infraestrutura foi executada nesta rodada. Gates A–E continuam abertos; V1.0.0 não liberada.


## Atualização de entrega — 15/12/2026

- Main: `563825f6a83cca236eaba368d46c961963c9fd11`, após integração das PRs #218 (renovação de sessão fail-closed sem Web Locks), #219 (experiência Web fintech e navegação mobile) e #220 (mensagem de validação do endpoint Desktop alinhada ao contrato real).
- Checks pós-merge da PR #218 concluídos com sucesso em API, Web, Worker, PDF Parser, PDF Sandbox, Desktop Windows e análise Python/TypeScript.
- A PR #219 foi integrada após CI, Browser Session E2E e CodeQL aprovados no HEAD; os checks pós-merge da main também concluíram com sucesso em CI e CodeQL.
- A antiga PR #217 foi fechada como supersedida. A PR #220 foi integrada por squash após CI, Browser Session E2E e CodeQL aprovados no HEAD. O ajuste remove a alegação incorreta de que o cliente comprova roteabilidade pública do endpoint; homologação Windows/WebView2 continua pendente na issue #22.
- A experiência Web recebeu a atualização visual, menu mobile acessível, ações rápidas, estados de carregamento mais honestos, compromissos previstos e resumo de cartões sem inferir limite disponível. Isso não representa homologação visual ou aprovação de usabilidade em dispositivos reais.
- A branch `main` continua sem proteção (`protected=false`). Issues #156, #47 e #22 permanecem abertas.
- Não existe staging homologado, backup/restore operacional comprovado, assinatura de instalador validada nem release V1.0.0. Não utilizar dados financeiros reais como teste.


## Atualização pós-PR #229 e #230 — 15/12/2026

- Main: `8c9a9550c9811c806b77e19ea270f2f677257a73`.
- PR #229 estabilizou a ordenação paginada de movimentações e transferências com desempate único por ID; testes verificam ausência de duplicidade/perda entre páginas com mesma data de ocorrência.
- PR #230 integrou teste Playwright/Chromium da aplicação React real para falhas/retry de dados auxiliares, filtros, refresh, aviso de dados desatualizados e encerramento de sessão em HTTP 401.
- Issue #225 foi encerrada após a integração da #230 e validação pós-merge: CI [49575415665](https://github.com/Lvc4br/SFI/actions/runs/49575415665) passou em API/PostgreSQL, Web, Worker, PDF Parser, PDF Sandbox e Desktop Windows/NSIS; CodeQL [49575415575](https://github.com/Lvc4br/SFI/actions/runs/49575415575) também passou.
- O job Desktop gerou o instalador NSIS como artefato de CI. Isso não é assinatura, release, instalação real nem homologação Windows/WebView2.
- Issues #22 (homologação Desktop), #47 (proxy/rate limit operacional) e #156 (proteção da main) continuam abertas. Não há staging homologado, backup/restore operacional comprovado ou release V1.0.0.


---

## Atualização de engenharia — 23/12/2026

- Main após integração da PR #254: `b8c138b7870dab7d480d9360187a1afacdb14f2d`; a PR #254 reaplicou Vite 8.4.4 e o lockfile correspondente sobre a main atual. CI, Browser Session E2E e CodeQL da PR passaram antes do merge.
- Main após integração da PR #255: `616871f6d958846c1b870ecd9a624cdda030740e`; a PR adicionou `docs/VERSIONING.md` e `CHANGELOG.md`, com SemVer, política de RC e gates de release.
- PR #251 foi fechada como substituída pela #254; seu histórico foi preservado sem merge.
- Checks da PR #255 (CI com seis jobs, Browser Session E2E e CodeQL) passaram no HEAD antes da integração. A CI pós-merge disparada após a sequência de merges ainda estava em execução na última consulta: Web, PDF Parser e Worker concluídos com sucesso; API, PDF Sandbox, Desktop Windows e CodeQL ainda em andamento. Não declarar CI pós-merge concluída até nova verificação.
- O job Desktop da PR #254 compilou e publicou artefato NSIS no runner Windows. Instalação limpa, upgrade, execução WebView2, sessão, uninstall, assinatura e validação em Windows 10/11 reais continuam pendentes na issue #22.
- A versão pública permanece em desenvolvimento (manifesto raiz ainda em `0.1.0`). A política SemVer está integrada; não iniciar tag `v1.0.0` nem declarar release estável antes dos gates A–E. A preparação de `1.0.0-rc.1` também deve aguardar CI pós-merge verde e a revisão do escopo de release.
- Staging continua não provisionado/não homologado: o projeto Vercel localizado não comprova vínculo Git nem ambiente Preview; os projetos Neon listados têm branches históricas arquivadas e não devem ser reativadas por tentativa. Não foram criados recursos faturáveis nem alterados bancos.
- Permanecem bloqueios externos: autorização GitHub↔Vercel e provisionamento de recursos isolados de staging (#47); homologação Desktop física (#22); ruleset de proteção da main por administrador (#156); backup/restore operacional em ambiente isolado.
- Decisão: **SFI ainda não está finalizado para release estável**. O código e a governança documental avançaram, mas os gates operacionais não têm evidência suficiente. Não usar produção para suprir staging nem executar testes financeiros reais.


## Fechamento da CI pós-merge e tentativa de provisionamento — 23/12/2026

- A CI pós-merge da main `3928448eae02d9754a9e81e20db2af2325ac2cc9` concluiu com sucesso nos seis jobs: API, Web, Worker, PDF Parser, PDF Sandbox e Desktop Windows. Execução: https://github.com/Lvc4br/SFI/actions/runs/51228676361.
- CodeQL pós-merge também concluiu com sucesso: https://github.com/Lvc4br/SFI/actions/runs/51228676555.
- A tentativa de criar um projeto Vercel separado `sfi-staging-web`, vinculado ao GitHub e sem deploy automático, foi recusada pela API: a integração GitHub não está instalada no time Vercel. O contexto do time mostra plano Hobby e nenhum projeto SFI vinculado ao GitHub. Nenhum deployment foi criado.
- Portanto, staging não foi provisionado. O banco/storage/SMTP de staging, proxy/CIDRs reais e backup/restore hospedado continuam sem evidência. Nenhum compute Neon foi criado e branches históricas não foram reativadas.
- Issues #22 e #47 receberam comentários com os resultados atuais. A issue #156 continua dependente de permissão administrativa para configurar ruleset; a branch main permanece sem proteção e rulesets seguem vazios.
- A CI Desktop em `windows-latest` passou, mas não equivale a instalação em Windows 10/11 físico, nem valida WebView2 real, upgrade, uninstall ou assinatura. Os itens manuais da issue #22 permanecem abertos.
- **Status final deste ciclo:** validação automatizada de main concluída; release estável bloqueada por ambiente staging/integrações, testes físicos Windows, assinatura, backup/restore e governança administrativa. Não criar `v1.0.0` até que essas evidências sejam anexadas.


## Atualização final de CI e artefato — 23/12/2026

- Main auditada: `8f741dc1607f78d0ba9743979d8ddd87bed330d3`.
- CI pós-merge [51343090090](https://github.com/Lvc4br/SFI/actions/runs/51343090090): os seis jobs concluíram com sucesso — API/PostgreSQL, Web, Worker, PDF Parser, PDF Sandbox e Desktop Windows/NSIS.
- CodeQL [51343090236](https://github.com/Lvc4br/SFI/actions/runs/51343090236): análise Python/TypeScript concluída com sucesso.
- Artefato NSIS de CI: `SFI-Desktop-NSIS-8f741dc1607f78d0ba9743979d8ddd87bed330d3`, 2.068.476 bytes, SHA-256 `43a4d804477359beb629d1f17b79899ea8b7890e7080d0cd8c5ff62df19670bb`. [Workflow e artefato](https://github.com/Lvc4br/SFI/actions/runs/51343090090). Expiração informada pelo GitHub: 06/01/2027.
- A revalidação confirmou nenhuma PR aberta e nenhum ruleset configurado (`GET /repos/Lvc4br/SFI/rulesets` retornou `[]`). A leitura de branch protection foi negada à integração conectada (HTTP 403); a configuração segue exigindo owner/admin.
- O contexto Vercel do time `Etec_estudantes` (plano Hobby) continua sem projeto Git-linked para `Lvc4br/SFI`; a listagem de integrações instaladas no time não retornou configurações. Nenhum projeto, deployment, banco ou compute foi criado nesta rodada.
- As issues #22, #47 e #156 receberam comentários com evidências e limitações desta revalidação.

**Limite de validação:** CI e artefato não equivalem a staging, teste de proxy real, backup/restore operacional, instalação física Windows 10/11, WebView2 real, upgrade/uninstall ou assinatura. Nenhuma dessas etapas foi marcada como concluída. A V1.0.0 permanece bloqueada até os gates A–E terem evidências operacionais.
