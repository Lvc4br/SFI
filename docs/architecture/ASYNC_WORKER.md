# Arquitetura do worker assíncrono

**Status:** fila PostgreSQL integrada à `main`; runtime independente implementado em PR aberta, ainda não integrado nem homologado.  
**Data da atualização:** 12/12/2026  
**Base main:** `3657a805fc47d178fb8c0f1f82029d9d6948f66e`  
**Runtime:** [PR #133](https://github.com/Lvc4br/SFI/pull/133), head atualizado `c1c072a466063d1a935462a0b1b98d6dbbec6656`. **API de status:** [PR #135](https://github.com/Lvc4br/SFI/pull/135), ainda não integrada.

## Estado de implementação

- [x] Migration de fila `0037_worker_jobs` e políticas RLS integradas pela PR #132.
- [x] Papel dedicado `sfi_worker` e script de provisionamento integrados.
- [x] Teste de isolamento PostgreSQL/RLS da fila integrado.
- [x] Pacote `services/worker` com configuração, pool asyncpg e processo independente implementado na PR #133.
- [x] Claim com `FOR UPDATE SKIP LOCKED`, recuperação de lease, heartbeat, retry e encerramento gracioso implementados na PR #133.
- [x] Fencing token UUID exigido para heartbeat, conclusão e retry implementado na PR #133.
- [x] Registro explícito de handlers versionados implementado na PR #133.
- [ ] CI completa e revisão final da PR #133; não integrar antes de todos os checks obrigatórios verdes no SHA atual.
- [ ] Testes PostgreSQL de concorrência real, recuperação e fencing.
- [ ] Storage privado: PR #135 contém adaptador S3 privado, metadados `private_objects` e migration `0038_private_objects` com RLS FORCE. Ainda faltam endpoints autenticados de upload/download, vínculo transacional objeto-job, compensação se o banco falhar após o upload, lifecycle/expiração, exclusão resiliente e integração com submissão do worker.
- [x] Endpoints autenticados de consulta/listagem de tarefas implementados na PR #135 (ainda não integrados).
- [ ] Endpoint de submissão idempotente permanece deliberadamente fechado/não implementado nesta etapa. Antes de abrir o fluxo, concluir handler PDF registrado no worker, parser isolado sem rede com limites de CPU/memória/tempo, persistência segura do resultado e revisão humana. Depois integrar upload autenticado, vínculo transacional objeto-job e compensação de falhas.
- [ ] Container/runner com limites efetivos de CPU, memória, tempo e rede desabilitada para parser.
- [ ] Handler PDF textual, fixtures e testes adversariais.
- [ ] Homologação ponta a ponta antes de anunciar importação PDF como disponível.

## Objetivo

Executar tarefas demoradas e potencialmente hostis fora do processo HTTP da API. O primeiro consumidor será a extração de texto de PDF bancário. A mesma infraestrutura poderá atender OCR fiscal e outras tarefas sem bloquear requisições web.

## Decisões obrigatórias

1. **Fila persistente em PostgreSQL.** Não introduzir Redis/Celery como dependência operacional inicial. A fila usa leases e `FOR UPDATE SKIP LOCKED` para permitir múltiplos workers sem reivindicação duplicada.
2. **Separação de processo.** `services/worker` é executado como serviço independente, sem importar ou iniciar FastAPI.
3. **Identidade de serviço própria.** O worker não usa credenciais de proprietário do banco nem o papel `sfi_runtime` da API. Usa papel dedicado de privilégio mínimo.
4. **Isolamento por usuário.** Cada tarefa carrega `user_id`; políticas RLS impedem leitura/escrita cruzada. A política de serviço do worker é explícita e limitada às tarefas estritamente necessárias.
5. **Entrega pelo menos uma vez.** O processamento pode ser repetido após falha. Todo handler deve ser idempotente; efeitos de domínio só ocorrem após validação e confirmação humana.
6. **Lease e recuperação.** Tarefas reivindicadas têm `locked_until`; leases expirados podem ser recuperados. O fencing token impede que execução antiga altere estado após perder o lease.
7. **Retentativas limitadas.** Backoff exponencial com jitter, `max_attempts`, classificação de erros transitórios/permanentes e estado terminal.
8. **Limites verificáveis.** Limites explícitos de bytes, tempo, memória, CPU, quantidade de páginas e arquivos extraídos. O parser não terá acesso de rede.
9. **Observabilidade sem vazamento.** Logs incluem job ID, tipo, duração, tentativa e código de erro; nunca conteúdo de extratos, tokens, connection strings ou dados bancários.
10. **Retenção e exclusão.** Arquivos temporários privados têm prazo de expiração e rotina de remoção; metadados não armazenam documento bruto.

## Contrato de tarefa

- `id`: UUID.
- `user_id`: proprietário do recurso.
- `task_type`: identificador versionado, por exemplo `bank_statement.pdf.extract.v1`.
- `payload`: JSON validado com referência opaca ao objeto privado; nunca URL pública.
- `idempotency_key` e `request_hash`.
- `status`: `queued | processing | succeeded | failed | cancelled`.
- `attempts`, `max_attempts`, `available_at`.
- `locked_by`, `locked_until`, `lease_token`, `last_error_code`.
- `created_at`, `started_at`, `finished_at`.

## Fluxo PDF bancário planejado (ainda não implementado)

1. API autentica o usuário, valida extensão/MIME/magic bytes e limite inicial.
2. Arquivo é gravado em storage privado com chave aleatória e vínculo ao usuário.
3. API cria tarefa idempotente e retorna `202 Accepted` com identificador e estado consultável.
4. Worker reivindica a tarefa por lease, acessa o objeto por identidade de serviço e executa parser isolado sem rede.
5. Primeira versão aceita somente PDF com texto incorporado; PDF escaneado é rejeitado claramente, sem OCR implícito.
6. Parser normaliza candidatos e retorna dados pendentes de revisão. Não cria movimentações nem altera saldos.
7. Usuário revisa e confirma; a API valida titularidade e idempotência antes de persistir.

## Critérios de aceite

- Dois workers concorrentes não processam simultaneamente a mesma lease.
- Worker interrompido permite recuperação após expiração, sem conclusão por lease antigo.
- Tarefa repetida não duplica resultado.
- Um usuário não consulta tarefa de outro usuário.
- Erros permanentes não entram em loop de retry.
- Limites de recursos são aplicados pelo ambiente, não apenas documentados.
- Nenhum arquivo/documento é acessível por URL pública.
- Nenhuma importação gera lançamentos ou altera saldo sem confirmação humana.

## Fora desta etapa

A fila integrada e o runtime em PR ainda não constituem um fluxo PDF disponível. Até storage, API, handler, isolamento operacional e testes ponta a ponta estarem integrados e homologados, a importação PDF permanece **não disponível**.


**Gate de segurança da submissão:** a API ainda não deve aceitar PDFs para a fila. A PR #133 fornece runtime e registry, mas não registra handler para `bank_statement.pdf.extract.v1`; sem handler, `process_job` marca o tipo como `unsupported_task_type` e encerra a tarefa permanentemente. O contrato do identificador foi alinhado no teste do worker, mas isso não equivale a implementar o handler. A submissão só pode ser aberta quando processamento, isolamento, persistência de resultado e revisão estiverem prontos e testados.


### Acesso do worker aos metadados privados — gate de menor privilégio

A migration `0038_private_objects` concede ao papel `sfi_worker` somente `SELECT` em `private_objects`, condicionado por uma política RLS adicional. A política libera apenas metadados cujo `private_object_id` aparece no payload de uma tarefa `processing` com lease ainda válido. O worker não recebe `INSERT`, `UPDATE` ou `DELETE` nessa tabela, nem acesso ao ledger. O verificador `scripts/verify_rls.py` valida o privilégio de leitura, a ausência de escrita, a política específica e a ausência de leitura de `transactions`. A fixture PostgreSQL espelha a política, e um teste exercita o caso de objeto ativo versus objeto não referenciado.

Essa política é apenas a autorização para consultar metadados de um objeto ativo; não implementa leitura do conteúdo S3, parser PDF, isolamento de processo ou persistência de resultados. A migration ainda aguarda validação em PostgreSQL CI e não deve ser executada em produção sem autorização.

### Leitura de objeto privado pelo worker (implementada; sem parser PDF)

O pacote services/worker/src/sfi_worker/private_objects.py implementa PrivateObjectReader. Para cada leitura, o worker consulta private_objects usando simultaneamente object_id, user_id e job_id; a consulta exige job em processing, lease não expirado, payload com a referência exata, objeto não excluído e não expirado. A política RLS de private_objects continua sendo uma segunda barreira independente.

Depois da autorização no PostgreSQL, o leitor busca o objeto no bucket privado por chave opaca, valida o prefixo de titularidade, limite de bytes, tipo PDF, assinatura %PDF-, tamanho real e SHA-256 contra os metadados confiáveis. O corpo S3 é fechado após leitura limitada a max_bytes + 1. O worker usa credenciais próprias via variáveis de ambiente; o endpoint deve ser HTTPS em produção. A dependência S3 é carregada sob demanda.

Testes unitários cobrem autorização por job, checksum incorreto, tamanho divergente, conteúdo que não é PDF, limite de tamanho e configuração de storage. Eles usam cliente S3 falso e não substituem teste de integração PostgreSQL/S3 real.

Ainda não implementado: handler registrado bank_statement.pdf.extract.v1, parser isolado em processo/container com limites efetivos de CPU/memória/tempo, persistência de extrações/candidatos, revisão humana e endpoint de submissão. O worker ainda não processa PDFs de ponta a ponta; não abrir upload/job submission até esses gates estarem concluídos.