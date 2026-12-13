# Arquitetura do worker assíncrono

**Status:** runtime e componentes de PDF implementados em PRs abertas; ainda não integrados, homologados ou operacionais.  
**Data:** 13/12/2026  
**Base:** `main` em `5cb1f38bb0e4e846a95420fe1e11ecf74af58e26`

## Objetivo

Executar tarefas demoradas e potencialmente hostis fora do processo HTTP da API. O primeiro consumidor será a extração de texto de PDF bancário. A mesma infraestrutura poderá atender OCR fiscal e outras tarefas sem bloquear requisições web.

## Decisões obrigatórias

1. **Fila persistente em PostgreSQL.** Não introduzir Redis/Celery como dependência operacional inicial. A fila usa leases e `FOR UPDATE SKIP LOCKED` para permitir múltiplos workers sem reivindicação duplicada.
2. **Separação de processo.** `services/worker` é executado como serviço independente, sem importar ou iniciar FastAPI.
3. **Identidade de serviço própria.** O worker não usa credenciais de proprietário do banco nem o papel `sfi_runtime` da API. Será provisionado um papel dedicado de privilégio mínimo, com acesso apenas às tarefas e ao armazenamento temporário estritamente necessários.
4. **Isolamento por usuário.** Cada tarefa carrega `user_id`; políticas RLS impedem leitura/escrita cruzada. A política de serviço do worker será explícita, limitada às tabelas de fila e auditada por testes PostgreSQL.
5. **Entrega pelo menos uma vez.** O processamento pode ser repetido após falha. Todo handler deve ser idempotente; efeitos de domínio só ocorrem após validação e confirmação humana.
6. **Lease e recuperação.** Tarefas reivindicadas têm `locked_until`; leases expirados podem ser recuperados. Um worker morto não deixa tarefas eternamente presas.
7. **Retentativas limitadas.** Backoff exponencial com jitter, `max_attempts`, classificação de erros transitórios/permanentes e estado terminal. Não repetir indefinidamente.
8. **Limites verificáveis.** Limites explícitos de bytes, tempo, memória, CPU, quantidade de páginas e arquivos extraídos. O parser não terá acesso de rede.
9. **Observabilidade sem vazamento.** Logs incluem job ID, tipo, duração, tentativa e código de erro; nunca incluem conteúdo de extratos, tokens, connection strings ou dados bancários.
10. **Retenção e exclusão.** Arquivos temporários privados têm prazo de expiração e rotina de remoção; metadados de auditoria não armazenam o documento bruto.

## Contrato de tarefa

Campos mínimos planejados:

- `id`: UUID.
- `user_id`: proprietário do recurso.
- `task_type`: identificador versionado, por exemplo `bank_statement.pdf.extract.v1`.
- `payload`: JSON validado com referência opaca ao objeto privado; nunca URL pública.
- `idempotency_key` e `request_hash`.
- `status`: `queued | processing | succeeded | failed | cancelled`.
- `attempts`, `max_attempts`, `available_at`.
- `locked_by`, `locked_until`, `last_error_code`.
- `created_at`, `started_at`, `finished_at`.

## Fluxo PDF bancário

1. API autentica o usuário, valida extensão/MIME/magic bytes e limite inicial de upload.
2. Arquivo é gravado em storage privado com chave aleatória e vínculo ao usuário.
3. API cria tarefa idempotente e retorna `202 Accepted` com identificador e estado consultável.
4. Worker reivindica a tarefa por lease, baixa o objeto por identidade de serviço e executa parser isolado sem rede.
5. Primeira versão aceita somente PDF com texto incorporado; PDF escaneado é rejeitado claramente, sem OCR implícito.
6. Parser normaliza candidatos de transação e retorna dados pendentes de revisão. Não cria movimentações nem altera saldos.
7. Usuário revisa e confirma; a API valida novamente titularidade e idempotência antes de persistir.

## Sequência de implementação e estado real

- [x] Migration de fila `0037_worker_jobs` e políticas RLS — já na `main`; testes de concorrência/RLS existentes.
- [x] Papel `sfi_worker`, provisionamento e grants mínimos — código na PR #133; precisa ser validado no PostgreSQL e associado explicitamente ao login dedicado do worker.
- [x] Pacote `services/worker`: pool, claim/heartbeat/ack/retry, leases e encerramento — PR #133.
- [x] Leitor de objeto privado com validação de titular, lease, tamanho, assinatura e SHA-256 — PR #133; PR #143 reforça a verificação do lease token exato.
- [x] Cliente HTTPS do sandbox — PR #138.
- [x] Parser PDF textual isolado e limites do parser — PR #137.
- [x] Serviço de execução isolada com Docker, sem rede no container parser — PR #142; exige host dedicado e revisão de segurança.
- [x] Persistência de resultado, RLS e API de revisão — PR #141.
- [x] Upload privado idempotente e submissão de tarefa — PR #144.
- [x] Handler worker que conecta storage, sandbox e persistência — PR #143.
- [x] Interface de upload e revisão, protegida por feature flag desabilitada — PR #145.
- [x] Extração conservadora de candidatos e importação selecionada para `bank_statement_entries` — PR #146; não cria transações nem altera saldos.
- [ ] Homologação ponta a ponta, build/testes, configuração do bucket/lifecycle, deploy e ativação controlada.

Os itens marcados como implementados estão em PRs abertas e empilhadas; não significam que o código já esteja na `main` ou validado em produção.

## Dependências e provisionamento

- #133 → #137/#138 → #142/#143.
- #135 → #141 → #144 → #146.
- #136 → #145.
- O handler #143 depende também da tabela/RLS de #141 e do serviço #142. A etapa de candidatos #146 depende do upload/revisão #144.
- O upload #144 define expiração lógica de 30 dias; a limpeza horária com RLS/DELETE restrito está em #141/#143. O lifecycle real do bucket continua como backstop obrigatório, inclusive para órfãos sem linha no banco.
- O script `provision-worker-role.sql` concede membership a `CURRENT_USER`. O ambiente deve também executar, como owner, `GRANT sfi_worker TO <login_dedicado_do_worker>` para o login real usado em `SFI_DATABASE_URL`; não presumir que o login da API ou o owner seja o worker.
- CI/CD está temporariamente suspenso por falta de créditos. Não disparar Actions até a franquia voltar. Nenhuma migration foi executada em Neon/produção; nenhum bucket real foi acessado; nenhum deploy foi feito.

## Critérios de aceite

- Dois workers concorrentes não processam simultaneamente a mesma lease.
- Worker interrompido permite recuperação após expiração.
- Tarefa repetida não duplica resultado.
- Um usuário não consulta tarefa de outro usuário.
- Erros permanentes não entram em loop de retry.
- Limites de recursos são aplicados pelo ambiente de execução, não apenas documentados.
- Nenhum arquivo/documento é acessível por URL pública.
- Nenhuma importação gera lançamentos ou altera saldo sem confirmação humana.

## Fora desta etapa

Este documento não implementa fila, worker, storage, endpoint nem parser PDF. Até que os critérios acima estejam testados e integrados, a importação PDF permanece **não disponível**.


### Permissões de storage para o fluxo PDF

- Credencial da API: `s3:PutObject` e `s3:DeleteObject` somente no prefixo `users/*` (o DELETE é usado apenas na compensação de conflito de banco).
- Credencial do worker: `s3:GetObject` e `s3:DeleteObject` somente em `users/*`; o DELETE é usado pelo cleanup de objetos expirados.
- Nenhum dos serviços precisa de `s3:ListBucket`, ACL pública, acesso a outros buckets ou permissão de administração do bucket.
- O bucket deve bloquear acesso público, exigir TLS e SSE-S3 AES256; lifecycle de 30 dias no prefixo `users/` é backstop para objetos órfãos.
- O worker nunca recebe as credenciais da API, e o parser container não recebe nenhuma credencial de storage.
