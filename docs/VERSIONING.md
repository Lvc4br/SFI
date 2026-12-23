# Política de versionamento e releases

O SFI usa **Semantic Versioning 2.0.0 (SemVer)** para a versão pública do produto. A versão do produto é única e sincronizada entre os artefatos distribuídos do monorepo.

## Formato

`MAJOR.MINOR.PATCH` — por exemplo, `1.0.0`.

- **MAJOR:** alteração incompatível em API pública, contratos, formatos persistidos ou comportamento suportado.
- **MINOR:** funcionalidade nova compatível com versões anteriores.
- **PATCH:** correção compatível, correção de segurança sem quebra contratual ou ajuste interno sem mudança de contrato.

Pré-lançamentos usam sufixos SemVer, como `1.0.0-rc.1`, `1.0.0-rc.2`. Um RC não é release estável e não deve ser anunciado como versão final. Metadados de build podem identificar artefatos de CI, mas não substituem a versão SemVer.

## Sincronização no monorepo

Na preparação de uma release do produto, manter a mesma versão pública em:

- raiz: `package.json`;
- Web: `apps/web/package.json`;
- Desktop: `apps/desktop/frontend/package.json` e `apps/desktop/src-tauri/tauri.conf.json`;
- API: `services/api/pyproject.toml`;
- Worker: `services/worker/pyproject.toml`.

Dependências de terceiros seguem suas próprias versões. Identificadores/revisões de migrations Alembic são históricos e **não** devem ser renomeados para acompanhar SemVer.

## Fluxo obrigatório de release

1. Manter mudanças sob `Unreleased` em `CHANGELOG.md`, agrupadas em Added, Changed, Fixed, Security e Removed.
2. Antes do RC, revisar escopo suportado, contratos, compatibilidade, migrations, dependências e notas de atualização.
3. Criar branch de preparação a partir de `main`; atualizar os manifestos de forma sincronizada para `X.Y.Z-rc.N`.
4. Executar a CI integral, Browser Session E2E, CodeQL, builds de distribuição e testes de integração aplicáveis. Registrar os SHAs e artefatos.
5. Homologar em staging isolado, incluindo jornadas funcionais, segurança, proxy/rate limit, storage, sessões, backup e restauração. Para Desktop, testar instalação limpa, upgrade, execução e desinstalação em cada Windows suportado.
6. Corrigir falhas, incrementar o número do RC e repetir todos os gates afetados. Não reutilizar o mesmo identificador de RC para conteúdo diferente.
7. Somente após todos os gates aprovados, sincronizar os manifestos para `X.Y.Z`, atualizar o changelog, integrar por PR e executar CI pós-merge.
8. Criar tag Git imutável `vX.Y.Z` apontando para o commit aprovado da `main`; publicar notas e checksums dos artefatos correspondentes.
9. Nunca mover/reutilizar uma tag publicada. Correções posteriores geram novo PATCH (por exemplo, `1.0.1`).

## Critérios de bloqueio

- CI verde isoladamente não comprova homologação operacional.
- Não publicar tag/release estável com staging, restore, segurança operacional ou testes de plataforma pendentes.
- Não executar migrations destrutivas, smoke tests com escrita ou testes financeiros em produção.
- Não reutilizar secrets, banco, storage ou SMTP de produção em staging.
- Não declarar artefato assinado se a assinatura e sua validação não foram comprovadas.

## Estado da versão inicial

A meta de primeira versão estável é `1.0.0`. Enquanto os gates do documento [Baseline de entrega executável](RELEASE_V1_EXECUTABLE_BASELINE.md) não forem aprovados, `1.0.0` permanece uma meta de release, não uma declaração de prontidão. Os números atualmente presentes nos manifestos são versões de desenvolvimento e serão sincronizados na branch de release candidate.
