# SFI API

API FastAPI do Sistema Financeiro Inteligente.

## Ambiente

Python 3.12+. A partir desta pasta:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
Copy-Item .env.example .env
```

Preencha `SFI_DATABASE_URL` com a connection string PostgreSQL do Neon e `SFI_JWT_SECRET_KEY` com um segredo aleatório de pelo menos 32 bytes. Não compartilhe nem versione o arquivo `.env`. Em produção, `SFI_DATABASE_RUNTIME_ROLE=sfi_runtime` é obrigatório.

Exemplo de configuração (substitua pelos dados fornecidos pelo Neon):

```dotenv
SFI_DATABASE_URL=postgresql://USUARIO:SENHA@HOST/NEON_DB?sslmode=require
```

A URL deve permanecer somente no backend. Não a coloque no React, no aplicativo mobile, em arquivos públicos ou no Git.

## Criar/atualizar as tabelas do Neon

Depois de configurar `services/api/.env` e instalar as dependências, execute a partir desta pasta:

```powershell
.\scripts\init-db.ps1
```

O script:
- valida se `SFI_DATABASE_URL` está configurada e aparenta ser uma URL PostgreSQL;
- mostra somente o host de destino, sem revelar usuário, senha ou parâmetros;
- pede a confirmação literal `APLICAR` antes de alterar o banco;
- executa `python -m alembic upgrade head`, aplicando todas as migrations pendentes;
- retorna erro se a conexão ou alguma migration falhar.

Se quiser executar diretamente, o comando equivalente é:

```powershell
python -m alembic upgrade head
```

O comando é seguro para executar novamente: o Alembic registra as revisões aplicadas na tabela `alembic_version` e executa somente as que estiverem pendentes. Ele não apaga nem recria tabelas existentes. Faça backup antes de aplicar migrations em um banco que já contenha dados importantes.

Para criar uma nova revisão após alterar os modelos:

```powershell
python -m alembic revision --autogenerate -m "descricao"
```

Revise toda migration gerada antes de aplicá-la em qualquer banco compartilhado ou de produção.

## Papel de runtime e RLS

As migrations `0011_tenant_rls` e `0012_password_reset_tokens` aplicam políticas RLS às 13 tabelas multiusuário, incluindo `users`, `refresh_tokens` e `password_reset_tokens`. A migration `0013_rate_limit_buckets` cria buckets compartilhados para limitação de tentativas. A API define o usuário autenticado por transação, usa o e-mail apenas durante a consulta de login e os hashes apresentados apenas durante validação de refresh/recuperação. Quando `SFI_DATABASE_RUNTIME_ROLE=sfi_runtime`, executa `SET LOCAL ROLE sfi_runtime` em cada transação para que o papel `BYPASSRLS` do login de migrations não seja usado nas consultas da aplicação. O health check de prontidão verifica o papel efetivo, as 13 políticas obrigatórias e a presença da tabela de rate limiting. A CI também executa `scripts/verify_rls.py` com o papel de runtime.

Em uma branch Neon isolada, aplique as migrations como owner, execute `scripts/provision-runtime-role.sql` e configure `SFI_DATABASE_RUNTIME_ROLE=sfi_runtime`. Consulte `scripts/README.md` para a sequência e os testes. Não habilite em produção sem ensaio de isolamento e plano de rollback.

## Recuperação de senha

A API oferece `POST /api/v1/auth/password/forgot` e `POST /api/v1/auth/password/reset`. O fluxo usa token aleatório de uso único, persiste somente o hash, expira em 30 minutos e revoga as sessões existentes ao concluir a redefinição. O endpoint de solicitação responde de forma genérica para não confirmar se um e-mail está cadastrado. Em produção, configure um provedor SMTP transacional e `SFI_FRONTEND_BASE_URL` HTTPS; veja `services/api/.env.example`.

## Portabilidade de dados

O endpoint autenticado `GET /api/v1/privacy/export` gera um JSON versionado (`schema_version=1.1`) com os registros dos módulos financeiros, cartões/faturas, dívidas/metas/patrimônio, investimentos, catálogo, despensa, compras, documentos fiscais e conciliação pertencentes ao usuário autenticado. Cada coleção é filtrada por `user_id`; os campos internos de idempotência, hashes internos de requisição/arquivos, tokens, leases, payloads de fila e chaves opacas de storage não são exportados. IDs de referência entre resultados de extração e metadados de objetos privados são mantidos para preservar os relacionamentos do arquivo. O arquivo usa `Content-Disposition: attachment` e a API aplica `Cache-Control: no-store`.

Tokens de autenticação/recuperação e buckets de rate limit são metadados operacionais e não fazem parte da exportação. A exclusão de conta continua pendente de política de retenção e validação jurídica/operacional.

## Executar

```powershell
uvicorn sfi_api.main:app --reload
```

## Autenticação

- `POST /api/v1/auth/register`: cria conta.
- `POST /api/v1/auth/login`: autentica e emite tokens.
- `POST /api/v1/auth/refresh`: renova a sessão com rotação de refresh token.
- `POST /api/v1/auth/logout`: encerra a sessão atual.
- `POST /api/v1/auth/change-password`: altera a senha e invalida sessões anteriores.
- `POST /api/v1/auth/logout-all`: encerra todas as sessões da conta.
- `GET /api/v1/auth/me`: retorna o perfil autenticado.

Senhas são armazenadas somente como hash Argon2id. Refresh tokens são armazenados como hash. O segredo JWT e a conexão Neon ficam exclusivamente no backend.

## Isolamento de dados

A dependência `get_current_user` valida o token e carrega o usuário ativo no banco. Rotas que manipularem dados pessoais devem receber esse usuário como dependência e filtrar cada consulta pelo identificador do usuário no backend. As políticas RLS são uma camada adicional de defesa. Nunca aceite `user_id` enviado pelo cliente como autoridade.

## Health checks

- `GET /api/v1/health/live`: processo ativo.
- `GET /api/v1/health/ready`: verifica a conexão com PostgreSQL/Neon quando configurada.

## Observação sobre o estado do banco

As migrations são versionadas no repositório. Criar o arquivo `.env` e preencher `SFI_DATABASE_URL` não executa alterações automaticamente: rode explicitamente `./scripts/init-db.ps1` (PowerShell) para aplicar o schema. Nenhuma migration é aplicada remotamente pelo CI.
