# Arquitetura do worker assíncrono

**Status:** decisão técnica aprovada para implementação; nenhum worker é considerado operacional ainda.  
**Data:** 12/12/2026  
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

## Sequência de implementação

- [ ] Migration de fila e políticas RLS; teste de isolamento e concorrência em PostgreSQL.
- [ ] Papel `sfi_worker` e grants mínimos no provisionamento de ambiente/CI.
- [ ] Pacote `services/worker`: configuração, pool, claim/heartbeat/ack/retry e encerramento gracioso.
- [ ] Registro versionado de handlers e testes de idempotência.
- [ ] Storage privado, expiração e exclusão de objetos.
- [ ] API de submissão e consulta de tarefas, com autorização por usuário.
- [ ] Container/runner com limites de recursos e sem rede para parsers.
- [ ] Parser PDF textual, fixtures sintéticas e testes de arquivos malformados.
- [ ] Homologação ponta a ponta antes de anunciar PDF como disponível.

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
