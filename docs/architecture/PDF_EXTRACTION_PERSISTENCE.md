# Persistência de resultados de extração PDF

**Status:** esquema e isolamento implementados em PR; ainda não aplicados em banco e sem integração de handler.
**Migration:** `0039_pdf_extraction_results` (depende de `0038_private_objects`).
**Tarefa esperada:** `bank_statement.pdf.extract.v1`.

## Modelo

A tabela `pdf_extraction_results` armazena um resultado por tarefa, com:
- tenant `user_id`, `job_id` e `private_object_id` vinculados por FKs;
- versão do schema do parser;
- JSON de saída limitado a 2 MB, texto extraído limitado a 400.000 caracteres;
- estado inicial `pending`;
- timestamps de criação, revisão e expiração;
- retenção obrigatória entre a criação e no máximo 365 dias depois.

O banco aceita somente saída com `status=review_required`. Não existe estado de importação bem-sucedida. A unicidade por `job_id` impede duplicar o resultado de uma tarefa. O parser atual só extrai texto: não cria linhas estruturadas de transações.

## Privilégios e RLS

- `sfi_runtime`: SELECT apenas; não pode inserir, editar ou excluir resultados.
- `sfi_worker`: INSERT apenas; sem SELECT, UPDATE ou DELETE na tabela.
- Política de INSERT exige tarefa `processing`, lease ainda válido, vínculo entre tenant/tarefa/objeto e referência do objeto no payload da tarefa.
- Política de SELECT limita usuários ao próprio tenant.
- RLS habilitado e FORCE RLS; health check e `scripts/verify_rls.py` incluem a tabela.

O worker não recebe acesso ao ledger financeiro. A persistência é um artefato de revisão, não uma transação.

## Próximos passos antes do uso

1. Implementar chamada de persistência no worker, usando o resultado estritamente validado do sandbox e mantendo a lease.
2. Endpoint autenticado `GET /api/v1/jobs/{job_id}/pdf-result` para leitura do resultado pelo proprietário já foi adicionado nesta PR; ainda falta a interface de revisão.
3. Implementar revisão/aceitação explícita, com validação de campos, idempotência e criação transacional de lançamentos somente após confirmação.
4. Implementar rotina comprovada de expiração e exclusão coordenada do resultado e do objeto privado.
5. Testar no PostgreSQL real descartável: grants, RLS, lease vencida, tenant cruzado, duplicidade, saída inválida, tamanho máximo, retenção e corrida entre lease e persistência.

## Segurança e limites atuais

- Nenhuma migration foi aplicada no Neon/produção.
- Nenhum endpoint de upload/submissão PDF foi criado ou habilitado.
- A leitura do resultado é autenticada e tenant-scoped; não existe endpoint de edição ou confirmação.
- Nenhum handler PDF foi registrado.
- A API permite leitura autenticada do resultado pelo proprietário; não há interface de revisão, edição ou confirmação financeira.
- A rotina de retenção não está implementada; `retention_until` é apenas o prazo persistido para futura limpeza.
- Os testes foram adicionados, mas não executados nesta sessão. Actions permanecem suspensas enquanto os créditos de CI não retornarem.
