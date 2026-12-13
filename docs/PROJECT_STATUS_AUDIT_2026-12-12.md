# Auditoria de estado do projeto SFI

**Data:** 12/12/2026  
**Repositório:** [Lvc4br/SFI](https://github.com/Lvc4br/SFI)  
**Branch de referência:** `main`  
**Commit de referência:** `3657a805fc47d178fb8c0f1f82029d9d6948f66e`  
**PRs acompanhadas:** [#132 — fila PostgreSQL](https://github.com/Lvc4br/SFI/pull/132) · [#133 — runtime worker](https://github.com/Lvc4br/SFI/pull/133)

> Este documento distingue código integrado, trabalho em PR e pendências. Código na main ou CI verde não equivale a homologação operacional ou prontidão para produção.

## Restrição operacional temporária — GitHub Actions e tokens

**Informação confirmada pelo responsável pelo projeto em 12/12/2026:** os tokens/limites necessários para CI/CD e demais automações do GitHub estão esgotados ou indisponíveis e só devem voltar no próximo mês (**janeiro de 2027**).

Consequências para o desenvolvimento:
- Não tratar checks pendentes/enfileirados como falhas de código nem como validação concluída.
- Não depender de novas execuções de GitHub Actions, deploys automatizados ou automações que consumam esses tokens enquanto a restrição durar.
- Continuar desenvolvimento por branches e PRs, com revisão de diff, testes locais quando o ambiente permitir, Ruff/type checks/builds/testes unitários e testes PostgreSQL locais quando disponíveis.
- Registrar explicitamente quais verificações não puderam ser executadas por indisponibilidade de tokens; não marcar esses itens como aprovados.
- Evitar disparar workflows repetidamente ou gastar recursos limitados em tentativas sem chance de conclusão.
- Ao retorno dos recursos em janeiro de 2027, reexecutar os checks obrigatórios nos heads atuais, revisar resultados e só então integrar PRs/deploys.
- Não realizar deploy manual em produção como substituto da CI/CD.

Essa limitação afeta a validação automatizada e a implantação, não impede continuar implementando código, documentação, testes locais e revisão técnica.

## 1. Resumo executivo

O SFI possui um núcleo Web/API substancial, com autenticação por sessão, controles de autorização, PostgreSQL/RLS e módulos financeiros, bancários, fiscais, de compras/estoque e investimentos informativos.

**Avanço mais recente:** a PR #132 foi integrada à `main` no commit `3657a805`. Ela adicionou a fila persistente PostgreSQL, migration `0037_worker_jobs`, RLS e provisionamento do papel dedicado `sfi_worker`. A PR #133 implementa o runtime independente do worker, mas continua aberta e não integrada.

**Estado geral:** desenvolvimento ativo; ainda não pronto para beta público/produção e ainda não atingiu v1.0.0. A fila está integrada à main. O runtime worker está em PR #133 e a API de consulta de tarefas, o adaptador S3 privado e a migration `0038_private_objects` estão em PR #135; ambas permanecem abertas e não integradas. Ainda não existe fluxo ponta a ponta de submissão, processamento e revisão de PDF na main.

## 2. Estado da main

- Commit de referência: `3657a805fc47d178fb8c0f1f82029d9d6948f66e`.
- Migration mais recente integrada: `0037_worker_jobs`.
- PR #132: integrada por squash.
- PR #133: aberta, não integrada; head auditado `f668b02757cee7592c171e9029444ac7ed204a35`.

### Capacidades presentes
- Web React/TypeScript e API Python/FastAPI.
- Autenticação por sessão HttpOnly, proteção CSRF, renovação/revogação e controles de origem.
- Contas, categorias, movimentações, saldos, dashboard, histórico e filtros.
- Orçamentos, transferências, estornos, recorrências e projeção de fluxo de caixa.
- Cartões, compras parceladas, faturas e pagamentos.
- Importações bancárias CSV, OFX e XLSX e conciliação assistida, com idempotência e revisão humana.
- Ingestão de documentos fiscais XML e fluxos de compras, catálogo, preços e estoque conforme fases integradas.
- Indicadores SGS/BCB (Selic, IPCA e IGP-M).
- Carteira manual, eventos e análises de desempenho de investimentos com proveniência; sem execução de ordens.
- PostgreSQL como banco central, migrations versionadas, RLS e papel runtime dedicado da API.
- Estrutura de fila assíncrona PostgreSQL integrada pela PR #132.

### O que a fila #132 não significa
A tabela e as políticas de fila estão na main, mas não há worker integrado/operacional. A fila, por si só, não implementa endpoint de submissão, consulta de estado, storage de arquivos, parser PDF ou experiência de usuário.

## 3. PR #132 — fila PostgreSQL

**Estado:** integrada à main.  
**Commit de integração:** `3657a805fc47d178fb8c0f1f82029d9d6948f66e`.

Entregas: migration `0037_worker_jobs`; tabela de tarefas e estados; tentativas, disponibilidade e leases; `lease_token` para fencing; RLS e teste de isolamento; papel dedicado `sfi_worker` e script de provisionamento; verificações PostgreSQL/RLS na CI.

Nenhuma migration foi aplicada ao Neon ou à produção durante esta auditoria.

## 4. PR #133 — runtime worker independente

**Branch:** `feat/worker-runtime` · **Head auditado:** `f668b02757cee7592c171e9029444ac7ed204a35`.  
**Estado:** aberta, não integrada; `mergeable=true` na última consulta.

Implementações na branch:
- Pacote instalável `services/worker`, separado da API FastAPI.
- Configuração por ambiente e pool `asyncpg`.
- Claim atômico via `FOR UPDATE SKIP LOCKED` e recuperação de leases expirados.
- Heartbeat, conclusão e retry com backoff exponencial e jitter.
- Fencing token UUID exigido para heartbeat, conclusão e retry.
- Registro explícito de handlers versionados.
- Encerramento SIGINT/SIGTERM e logs sem payload/documentos.
- Testes para configuração, registry, retry, claim, heartbeat, fencing e conclusão.

### CI observada no head auditado
- CodeQL: **sucesso**.
- Browser Session E2E: **em andamento**.
- CI: **enfileirada** (jobs API, worker e Web).
- Reviews registrados: nenhum.
- Threads inline: nenhuma.

Esse é um snapshot da consulta; revalidar o SHA e todos os checks antes do merge. Não integrar enquanto qualquer check obrigatório estiver pendente ou falhando.

### Limites ainda existentes
- Nenhum handler PDF registrado.
- Nenhum endpoint de API de submissão/consulta integrado.
- A PR #135 aberta contém um adaptador S3 privado e a migration `0038_private_objects` com RLS FORCE, mas essa fundação ainda não está integrada à main nem conectada a endpoints de upload/download ou ao worker.
- Nenhum parser PDF implementado/homologado.
- Limites reais de CPU, memória, tempo e rede dependem de container/runner isolado.
- Não implantar antes de configurar e validar credenciais e privilégios do papel `sfi_worker`.

## 5. PR #135 — API de estado das tarefas e fundação de storage privado

**PR:** [#135 — feat(api): expose authenticated worker job status](https://github.com/Lvc4br/SFI/pull/135)  
**Branch:** `feat/worker-job-status-api`  
**Head:** `7d65342ed19b7f59c3131e2a76929826924ebac2`  
**Estado:** aberta, não integrada; CI não deve ser considerada disponível durante a pausa de tokens.

Implementação proposta:
- `GET /api/v1/jobs`: lista paginada de tarefas do usuário autenticado.
- `GET /api/v1/jobs/{job_id}`: consulta de uma tarefa.
- Filtro explícito por usuário e respeito ao RLS.
- Resposta sem payload, request hash, referência privada ou lease token.
- Testes para autenticação, lista vazia, limites de paginação e ID inexistente.

A PR também estabelece a fundação de storage privado: adaptador S3-compatible PDF-only, validação de assinatura/content type/tamanho, SHA-256, chave de objeto por usuário, SSE AES256, sem ACL pública, modelo `private_objects` e migration `0038_private_objects` com RLS FORCE e grants limitados. Ainda não implementa upload/download autenticados, vínculo transacional entre objeto e job, compensação se a gravação no banco falhar após o upload, lifecycle/expiração nem integração com o worker. Portanto, a submissão de jobs continua bloqueada até esses controles e testes estarem implementados. Revisão estática do diff realizada; testes locais e checks obrigatórios ainda precisam ser executados.

## 6. Importação PDF bancária

A especificação está em `docs/PHASE_2_10_PDF_STATEMENT_IMPORT.md`. A primeira versão deve aceitar apenas PDF não criptografado com texto incorporado. PDF escaneado/sem texto útil e PDF protegido por senha devem ser rejeitados; OCR está fora da primeira entrega.

Fluxo necessário:
1. API autentica e valida upload.
2. Arquivo é gravado em storage privado com referência opaca.
3. API cria tarefa idempotente e expõe estado consultável.
4. Worker isolado executa parser sem rede e com limites reais.
5. Resultado vira candidato pendente de revisão.
6. Usuário revisa e confirma; só então itens são persistidos na conciliação.

PDF não pode criar `Transaction` nem alterar saldo automaticamente. Importação PDF permanece **não disponível** até implementação e homologação ponta a ponta.

## 7. Lacunas funcionais e operacionais

### Plataforma
- Desktop real, instalador, atualização segura e autenticação WebView ainda precisam ser concluídos.
- Mobile real, armazenamento seguro, sincronização e conflitos/offline ainda precisam ser concluídos.
- Contratos arquiteturais e testes de compatibilidade não equivalem a clientes prontos.

### Domínios
- Relatórios históricos avançados e validação abrangente das jornadas entre módulos.
- PDF bancário pendente; OCR, NFSe e CTe não devem ser declarados concluídos sem implementação e testes próprios.
- Provedor externo de cotações não está aprovado/ativo para produção; sem execução de ordens.
- IA permanece condicionada a consentimento, validação determinística, proteção de dados e avaliação de segurança/qualidade.

### Operação
- Staging hospedado reproduzível.
- API comprovadamente operando com `sfi_runtime`; worker com papel próprio de privilégio mínimo.
- Proxy confiável, CSP, SMTP e notificações reais.
- Backup/restauração ponta a ponta comprovados.
- Retenção, exclusão e ciclo de vida de dados.
- Observabilidade, alertas, logs redigidos e resposta a incidentes.
- Testes de carga, acessibilidade, segurança e regressão.
- Release, assinatura, atualização, rollback e suporte.

## 8. Plano atualizado

### P0 — infraestrutura assíncrona
1. Concluir CI/revisão da PR #133 no SHA atual.
2. Integrar runtime somente após todos os checks obrigatórios passarem.
3. Testar concorrência real, recuperação de lease, fencing e retry em PostgreSQL.
4. Implementar endpoints autenticados de submissão/consulta com autorização por usuário e idempotência.

### P1 — fluxo de documentos
1. Completar e integrar a fundação de storage privado da PR #135: upload/download autenticados, autorização tenant-bound, vínculo transacional com jobs, compensação de falhas, lifecycle/expiração e exclusão resiliente.
2. Criar container/runner com limites efetivos e rede desabilitada para parser.
3. Implementar parser PDF textual, fixtures e testes adversariais.
4. Persistir apenas resultados pendentes; comprovar ausência de efeitos no ledger antes da confirmação.

### P2 — produto e clientes
1. Completar jornadas essenciais e relatórios.
2. Homologar Desktop/Mobile, autenticação, sincronização e conflitos.
3. Completar módulos fiscais e de investimentos dentro dos limites documentados.
4. Concluir acessibilidade, desempenho, segurança e testes ponta a ponta.

### P3 — operação e release
1. Staging, SMTP, proxy, CSP e observabilidade.
2. Backup/restauração e políticas de retenção/exclusão.
3. Testes de carga e auditorias.
4. Matriz de funcionalidades, limitações, privacidade e procedimentos de operação/rollback.
5. Marcar v1.0.0 somente após demonstrar os critérios abaixo.

## 9. Critérios de saída para v1.0.0

- [ ] Jornadas essenciais possuem critérios de aceite e testes automatizados.
- [ ] Nenhum bug crítico/alto conhecido em autenticação, isolamento, dinheiro, importação, sincronização ou recuperação.
- [ ] Migrations aplicadas no ambiente correto, com backup, rollback e RLS verificada com papel runtime.
- [ ] Staging reproduzível e smoke tests automatizados.
- [ ] Backup e restauração demonstrados ponta a ponta.
- [ ] Exclusão, retenção e exportação testadas.
- [ ] SMTP, proxy, CSP, logs e alertas validados.
- [ ] Web, Desktop e Mobile prometidos na release têm builds e testes reais; exclusões são explícitas.
- [ ] Acessibilidade, desempenho, segurança e documentação operacional revisados.
- [ ] Release, assinatura, atualização e rollback testados.

## 10. Regras de integridade

- Não executar migrations, seeds ou alterações em produção durante desenvolvimento.
- Não substituir PostgreSQL/RLS por SQLite.
- Não usar owner ou `sfi_runtime` no worker.
- Não processar PDF não confiável no processo HTTP.
- Não persistir lançamentos importados sem confirmação humana.
- Não confundir CI verde com homologação de produção.
- Não integrar PR empilhada/divergente sem revisar base, diff, checks e comentários.
- Sincronizar relatório e roadmap após mudanças estruturais.

## 11. Conclusão

O SFI avançou da especificação para uma fila PostgreSQL integrada à main. O runtime worker está implementado na PR #133 e a PR #135 já contém API de consulta de jobs e fundação de storage privado, mas ambas aguardam integração e validação. A próxima entrega é concluir a submissão segura e a integração API–fila–storage–worker; depois implementar e homologar extração PDF.

**Estado geral:** núcleo Web/API substancial; fila integrada; runtime worker pendente de integração; PDF indisponível; sem prontidão para beta público/produção; v1.0.0 não atingida.

## 12. Restrição temporária de CI/CD — 12/12/2026

O responsável pelo projeto informou que a franquia/tokens disponíveis para GitHub Actions, CI/CD e demais execuções do GitHub está esgotada e deverá retornar em janeiro de 2027. Até a reposição:

- Não iniciar novas execuções, reexecuções ou workflows manualmente.
- Continuar implementação, revisão de diff, análise estática e testes locais quando o ambiente permitir.
- Não habilitar cobranças, ampliar orçamento ou contratar recursos sem autorização explícita.
- Manter PRs abertas quando a validação obrigatória depender de CI; não integrar com base em checks ausentes ou antigos.
- Ao retorno dos créditos, executar a matriz completa de CI nos SHAs atuais antes de qualquer merge/release.

Esta restrição é operacional e temporária; não significa perda do repositório, dos commits ou do código existente.


---

## Atualização de continuidade — 13/12/2026

### PRs e trabalho em andamento

- **#133 — Worker runtime:** pacote independente, fila PostgreSQL com leases/fencing, retry e leitor S3 privado. Script de provisionamento corrigido; grants para storage e resultados. A associação do papel `sfi_worker` ao login dedicado ainda precisa ser feita no ambiente.
- **#137 — Parser PDF:** extração textual limitada, sem OCR, com imagem/container não privilegiado como base de execução.
- **#138 — Cliente do sandbox:** chamada HTTPS com autenticação separada, redirects bloqueados, limites de bytes e validação estrita de resposta.
- **#140 — Concorrência de estorno:** lock da transação original com `FOR UPDATE`; ainda requer teste PostgreSQL.
- **#141 — Resultados e retenção:** migrations `0039_pdf_extraction_results` e `0040_private_object_expiry_cleanup`, RLS, revisão humana, exportação e templates de bucket/IAM/lifecycle.
- **#142 — Serviço sandbox:** container temporário com rede desabilitada, filesystem read-only, limites de memória/CPU/PIDs e saída limitada.
- **#143 — Handler PDF:** integra storage, sandbox, persistência e lease fencing; inclui limpeza horária de objetos expirados, sem apagar objetos com jobs pendentes.
- **#144 — Upload privado:** limite de upload, assinatura PDF, SHA-256, idempotência, SSE-S3 e submissão de job.
- **#145 — Interface:** envio, acompanhamento, revisão e seleção de linhas para conciliação; feature flag do frontend desligada por padrão.
- **#146 — Candidatos PDF:** parser conservador de linhas com sinal ou D/C, seleção de conta e importação incremental para `bank_statement_entries`, sem criar transações ou alterar saldos.

As PRs continuam abertas e empilhadas; nenhuma foi integrada à `main` nesta atualização. #133, #137 e #142 aparecem sem conflito de merge no último estado consultado. Estados `unstable` em outras PRs não equivalem a validação bem-sucedida.

### Limites atuais do fluxo PDF

- API e interface permanecem desligadas por padrão: `SFI_PDF_IMPORT_ENABLED=false` e `VITE_PDF_IMPORT_ENABLED=false`.
- Upload atual limitado a 2 MiB.
- Apenas PDFs com texto extraível; sem OCR para documentos digitalizados.
- Parser de candidatos aceita formatos genéricos com data, descrição e direção explícita (+/− ou D/C), até 500 linhas; não há perfis homologados de bancos específicos.
- A moeda não é inferida nem convertida.
- Linhas selecionadas entram como extrato não conciliado. Matching, criação de transação e alteração de saldo continuam sob ação explícita em etapas existentes.
- Limpeza lógica de objetos expirados implementada no código; lifecycle real do bucket ainda precisa ser aplicado. Objetos órfãos sem registro no banco dependem do lifecycle.
- Exportação de privacidade inclui tarefas, objetos, resultados PDF e linhas de extrato, omitindo payloads, object keys e tokens internos. Fluxo integral de exclusão de conta/dados ainda não implementado.

### Validação e bloqueios

- Créditos/tokens de GitHub Actions continuam esgotados; não foram disparadas novas execuções.
- Testes unitários, testes SQLite e testes PostgreSQL foram adicionados em PRs, mas **não foram executados nesta continuidade**.
- Nenhuma migration foi aplicada em Neon/produção.
- Nenhum bucket real foi acessado ou configurado.
- Nenhum deploy ou ativação de feature flag foi realizado.
- A homologação ainda precisa validar PostgreSQL/RLS, concorrência, API, worker, sandbox, build Web, browser E2E, CodeQL, lifecycle, IAM e recuperação de backups.

### Critérios ainda necessários para V1.0.0

1. Integrar PRs na ordem de dependência e resolver eventuais conflitos.
2. Executar toda a suíte local e CI no SHA final, incluindo PostgreSQL real, RLS, worker, API, Web, E2E e CodeQL.
3. Homologar o pipeline PDF com fixtures sintéticas e extratos reais anonimizados, sem habilitar criação automática de transações.
4. Configurar storage privado, IAM mínimo, lifecycle e login dedicado do worker.
5. Validar staging, monitoramento, backup/restore, recuperação de falhas e procedimento de rollback.
6. Fechar retenção/exclusão de dados, SMTP e os fluxos de UX/mobile/desktop que ainda não estejam homologados.

**Conclusão:** o núcleo financeiro já é amplo e o fluxo PDF avançou de arquitetura para upload, extração, revisão e importação selecionada à conciliação. Ainda não é uma release v1.0.0 pronta para produção: integração, testes executados, infraestrutura real e homologação continuam bloqueando a declaração de conclusão.


### Privacidade — complemento

A exportação agora inclui tarefas PDF, metadados dos objetos privados, resultados extraídos, importações e linhas de extrato. Payloads internos, object keys, idempotency keys, lease tokens e dados de lock são omitidos. O JSON não inclui os bytes do PDF original. A exclusão integral de conta/dados e a remoção coordenada dos objetos continuam pendentes.
