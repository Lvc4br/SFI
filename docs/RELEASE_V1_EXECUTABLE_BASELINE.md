# Baseline de entrega executável — SFI V1.0.0

**Data da auditoria:** 14/12/2026  
**Main auditada nesta atualização:** `8c15b6a0ad3e2e51c44d754b466f14ccf99fe659`  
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
- A PR #25 contém alterações experimentais de backup sobre cadeia antiga baseada em SQLite local e divergente da arquitetura online-first. Não é instalador oficial e não deve ser integrada em bloco.
- A PR #195 integrou restrição de IPC do Desktop. A PR #196 propõe endurecimento adicional da autoridade local; no snapshot desta auditoria, ainda está aberta e com CI parcial em execução.
- Não há staging hospedado Git-linked e homologado.
- Não há comprovação de API hospedada usando `sfi_runtime`, proxy/CIDRs reais, SMTP sandbox, storage privado e domínios/cookies reais.
- Não há ensaio operacional de backup e restauração isolada.

A execução Web local documentada no README é ambiente de desenvolvimento: exige API ativa e PostgreSQL configurado. Não deve ser apresentada como instalador ou produto hospedado.

## 3. Caminho de entrega V1.0.0

### Gate A — escopo e cliente distribuível
- Fixar formalmente quais plataformas fazem parte da V1.0.0.
- Para Desktop Windows, o shell Tauri já está na árvore principal e integrado à Web UI remota/API online-first. Falta concluir hardening de navegação/IPC e homologação WebView2; não importar SQLite como banco central.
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
| Desktop Windows (#22) | Não existe cliente Desktop integrado à main; instalação/upgrade/backup/restore não homologados. |
| Backup pré-migration SQLite (#24/#27) | Experimento da PR #25 isolado; não é a arquitetura central e não está homologado. |
| SMTP/storage/Neon hospedado | Não há evidência de configuração/homologação em staging. |

## 5. Regras de segurança da entrega

- Não executar migrations, testes destrutivos ou operações financeiras em produção.
- Não reutilizar secrets, banco, bucket ou SMTP de produção em staging.
- Não declarar check verde como evidência de homologação manual.
- Não integrar a PR #25 sem revisão arquitetural e portabilidade seletiva.
- Não lançar dados de extratos/documentos automaticamente; manter confirmação humana.
- Não publicar release ou marcar V1.0.0 concluída antes de todos os gates.

## 6. Próxima sequência de engenharia

1. Concluir baseline documental e CI pós-merge.
2. Resolver o escopo e iniciar o cliente distribuível na arquitetura canônica.
3. Preparar staging reproduzível assim que a integração/provisionamento externo for autorizado.
4. Executar homologação funcional e operacional, corrigindo cada falha encontrada.
5. Gerar e validar o instalador/release candidate e só então publicar V1.0.0.


## Atualização de estado — 14/12/2026

- Main: `8c15b6a0ad3e2e51c44d754b466f14ccf99fe659`.
- Desktop: shell Tauri 2 integrado pela PR #194; restrição de IPC integrada pela PR #195. O artefato NSIS da CI não é release nem evidência de instalação real.
- PR #196: endurece a origem `tauri://localhost`; CodeQL e análise Python/TypeScript passaram, enquanto API, Desktop Windows e Browser Session E2E ainda estavam em execução no instante do snapshot. Não integrada.
- Homologação real segue issue #22; staging segue bloqueado pela configuração de hospedagem e integração GitHub.
- A release só poderá avançar após evidências para todos os gates A–E. Não existe data garantida de lançamento.
