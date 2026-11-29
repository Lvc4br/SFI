# Provisionamento do papel de runtime

A API usa um papel de banco sem login próprio. A conexão autentica com a credencial de banco existente e executa `SET LOCAL ROLE sfi_runtime` em cada transação.

## Ordem de implantação

1. Em uma branch Neon isolada, aplique as migrations até `0012_password_reset_tokens` usando o papel de migrations/owner.
2. Execute `provision-runtime-role.sql` como `sfi_owner` ou administrador equivalente. O script cria/ajusta `sfi_runtime`, concede apenas DML e associa o papel de login ao papel de runtime.
3. Configure `SFI_DATABASE_RUNTIME_ROLE=sfi_runtime` no ambiente da API.
4. Reinicie a API e valide a conexão:
   ```sql
   SELECT current_user, session_user;
   SELECT rolname, rolsuper, rolcreaterole, rolbypassrls
   FROM pg_roles
   WHERE rolname = current_user;
   ```
   O resultado esperado é `current_user=sfi_runtime`, `session_user=sfi_owner` e `rolbypassrls=false`.
5. Execute os testes de isolamento entre dois usuários e as jornadas financeiras completas.

## Cuidados

- Não execute em produção sem ensaio completo em uma branch isolada e aprovação explícita do plano de implantação.
- Não use `sfi_runtime` para migrations.
- A role de login deve ser membro de `sfi_runtime` para poder executar `SET LOCAL ROLE`.
- A aplicação define `app.user_id` para operações autenticadas, `app.auth_email` somente durante a consulta de login e `app.refresh_token_hash` somente durante a validação/rotação do refresh token; todos com escopo local à transação. não remova o parâmetro `true` de `set_config`, pois isso poderia vazar contexto entre conexões reutilizadas.
- A role runtime não deve receber `BYPASSRLS`, `SUPERUSER`, `CREATEDB` ou `CREATEROLE`.