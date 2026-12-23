# Backup e restore PostgreSQL — staging isolado

Este utilitário prepara um ensaio reproduzível sem provisionar infraestrutura e sem tocar em produção.

## Pré-requisitos

- Python 3.12+ e clientes PostgreSQL compatíveis: pg_dump, pg_restore e psql.
- Arquivo PGPASSFILE separado; em POSIX, permissões 0600. Nunca passe senha ou URI na linha de comando.
- Banco de origem exclusivamente de staging, com TLS obrigatório.
- Para restore, banco recém-criado, isolado e vazio, com nome iniciado por sfi_restore_.

## Variáveis de ambiente

Backup: SFI_BACKUP_ENVIRONMENT=staging, PGHOST, PGDATABASE, PGUSER, PGPASSFILE e PGSSLMODE=require.

Restore: SFI_RESTORE_TARGET_ENVIRONMENT=isolated, PGHOST, PGDATABASE=sfi_restore_<identificador>, PGUSER, PGPASSFILE e PGSSLMODE=require. Use credenciais de destino separadas.

O script bloqueia marcadores óbvios de produção nos nomes de host/banco, valida TLS e arquivo de senha e não imprime valores de conexão. Esses guardrails não descobrem a topologia: o operador deve confirmar host, conta, banco, rede e credenciais isolados.

## Operações

Executar a partir de services/api:

    python scripts/backup_restore.py backup --archive /caminho-seguro/sfi-staging.dump
    python scripts/backup_restore.py verify --archive /caminho-seguro/sfi-staging.dump
    python scripts/backup_restore.py restore --archive /caminho-seguro/sfi-staging.dump --confirm-isolated-target\n    python scripts/backup_restore.py validate

O backup usa formato custom do pg_dump, sem owner/ACL, gera manifesto com tamanho, timestamp e SHA-256 e não sobrescreve arquivos. verify compara hash/tamanho e executa pg_restore --list sem conexão com banco.

O restore valida manifesto e arquivo, exige confirmação explícita, verifica que o banco não contém objetos de usuário e executa pg_restore sem --clean, --create ou DROP. Destino não vazio é recusado; crie outro banco isolado em vez de limpá-lo automaticamente.

## Limites e homologação

- SHA-256 prova integridade do arquivo em relação ao manifesto, não autenticidade contra adulteração conjunta dos dois arquivos.
- O utilitário não configura retenção, criptografia em repouso, cópia off-site, monitoramento nem PITR gerenciado.
- Após restore, execute `validate` com as mesmas credenciais isoladas: verifica a revisão Alembic 0042, RLS/force/policy nas 12 tabelas tenant e funções/triggers de integridade dos estornos de cartão. A validação não substitui contagens, roles, constraints, índices e jornadas sintéticas.
- Registrar revisão Git, versões PostgreSQL, início/fim, tamanho, hash, RPO/RTO medidos e responsável.
- Nunca apontar estas operações para produção. Um ensaio em staging não autoriza restore em produção.

Testes: python -m pytest tests/test_backup_restore.py -q
