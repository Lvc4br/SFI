# SFI — Sistema Financeiro Inteligente

**Plano Mestre de Engenharia de Software — v2.0**

Plataforma de educação financeira, gestão financeira pessoal, planejamento de consumo e construção patrimonial. Web/API estão integrados; um shell Desktop Windows Tauri 2 está integrado, ainda em homologação; Mobile permanece no roadmap.

## Visão do produto

O SFI ajuda pessoas — inclusive iniciantes absolutos — a aprender sobre dinheiro, registrar e compreender sua vida financeira, planejar compras, controlar dívidas, acompanhar investimentos e construir patrimônio.

## Plataformas e tecnologias

- **Web:** React + TypeScript.
- **Desktop:** shell Windows Tauri 2 + WebView2 integrado à `main`; cliente online-first inicial, ainda não homologado nem release.
- **Mobile:** planejado — React Native + Expo (não existe cliente Mobile integrado na `main`).
- **Backend:** Python + FastAPI.
- **Banco central:** Neon PostgreSQL.
- **Arquivos:** armazenamento privado compatível com S3.
- **IA:** gateway para provedores intercambiáveis.
- **Estilização:** Tailwind CSS + CSS.

Docker não é requisito para desenvolvimento local. PostgreSQL/Neon é a fonte central; o Desktop atual não usa SQLite como banco financeiro local nem oferece operação offline. Qualquer sincronização offline futura exige projeto, política de conflitos e homologação próprios.

## Escopo funcional — 19 módulos

1. Dashboard financeiro.
2. Contas e movimentações.
3. Orçamento e fluxo de caixa.
4. Educação financeira.
5. Dívidas e crédito.
6. Reservas e objetivos.
7. Investimentos informativos.
8. Calculadoras financeiras.
9. Economia brasileira e indicadores.
10. Compras e projetos.
11. Patrimônio.
12. Segurança financeira.
13. Relatórios.
14. Assistente de IA.
15. Configurações e administração.
16. Documentos fiscais (XML, PDF, imagem/OCR).
17. Listas de desejos, compras e mercado.
18. Despensa e estoque doméstico.
19. Inteligência de consumo e comparação de preços.

## Princípios não negociáveis

- PostgreSQL no Neon é o banco central; clientes nunca acessam o banco diretamente.
- Regras financeiras ficam no backend e são determinísticas e testáveis.
- Valores monetários usam Decimal/Numeric, nunca float.
- IA não é fonte de verdade para cálculos, saldos, impostos ou transações.
- Dados extraídos de documentos fiscais exigem revisão e confirmação humana antes de gerar lançamentos.
- Sincronização offline é idempotente e auditável; conflitos financeiros não usam sobrescrita silenciosa.
- Isolamento entre usuários, autorização no backend, privacidade e LGPD.
- Exportação e portabilidade dos dados são requisitos.
- A primeira versão não movimenta dinheiro nem executa ordens de investimento.

## Estrutura planejada

```text
sfi/
├── apps/{web,desktop,mobile}/
├── services/{api,worker,ai-gateway}/
├── packages/{contracts,design-system,domain-types,validation}/
├── database/{migrations,seeds,diagrams}/
├── docs/
├── architecture/
├── planning/
├── scripts/
└── .github/workflows/
```

## Banco de dados Neon — primeiro setup

1. Entre em `services/api` e copie `.env.example` para `.env`.
2. Preencha `SFI_DATABASE_URL` com a connection string PostgreSQL do Neon.
3. Instale as dependências da API e ative o ambiente virtual.
4. No PowerShell, execute:

```powershell
cd services/api
.\scripts\init-db.ps1
```

O script confirma o host de destino e pede que você digite `APLICAR`; depois executa as migrations Alembic pendentes para criar/atualizar as tabelas. Ele não imprime a senha, não apaga tabelas existentes e pode ser executado novamente. Não coloque a URL no frontend nem no Git. Consulte [o guia da API](services/api/README.md) para os detalhes.

## Estado de entrega

- Snapshot de entrega atualizado em 23/12/2026: main `669fdf9324874d8650e5afb7b7f2d8a538e1db2e` (após reconciliação da prontidão de segurança e do estado de CI). A última revisão validada integralmente antes deste commit documental foi `9525f4d671f88729b76d0aa22cc8377096baceb3`; a CI/CodeQL do snapshot mais recente deve ser consultada antes de declarar validação pós-merge.
- PR #203 integrada por squash: a tela local de configuração usa a API oficial `@tauri-apps/api` 2.13.0 empacotada localmente; `withGlobalTauri` está desabilitado e não há dependência de CDN.
- PR #205 integrada por squash (`0bd40969`): a persistência de `server.json` no Desktop usa arquivo temporário e backup, com rollback e recuperação na inicialização; testes cobrem criação, substituição, arquivo corrompido e interrupção.
- PR #207 integrada por squash (`9cf8a09a`): a ação nativa de limpar servidor remove também os artefatos `.json.bak` e `.json.tmp` antes de apagar a configuração principal, impedindo a restauração acidental de endpoint antigo. Foram adicionados testes para limpeza completa e idempotência.
- CI da PR #203 passou em 9 checks, incluindo Desktop Windows/NSIS, Browser Session E2E e CodeQL. O artefato NSIS é evidência de build, não de instalação manual, assinatura ou homologação.
- CI pós-merge da PR #203 concluída com sucesso: API, Web, Worker, PDF Parser, PDF Sandbox, Desktop Windows e análise Python/TypeScript passaram. O Desktop concluiu `cargo check`, testes de validação de endpoint e build NSIS. Artefato: SHA-256 `4096cfb6e716bf3e3d52335c39035b570bf7f13703423e02b99934e63b0dd634`. Isso não substitui homologação manual.
- Desktop continua online-first, sem banco financeiro SQLite local e sem operação offline. Instalação real Windows 10/11, WebView2, sessão/cookies, downloads, links externos/OAuth, upgrade/uninstall e assinatura permanecem pendentes na issue #22.
- `main` permanece sem proteção/ruleset confirmado; issue #156 aberta. Staging, Neon hospedado atualizado, proxy/rate limit operacional e backup/restore continuam bloqueios; issues #47 e #156 e runbook de staging registram as dependências.
- Não há release V1.0.0 nem autorização para beta público/produção. Nenhuma alteração foi feita em produção, Neon, secrets ou contas externas nesta atualização.

## Governança, qualidade e segurança

- [Governança de Engenharia de Software](docs/ENGINEERING_GOVERNANCE.md)
- [Política de Qualidade e Segurança](docs/QUALITY_SECURITY_GATES.md)
- [Matriz de controles OWASP ASVS 5.0.0](docs/ASVS_CONTROL_MATRIX.md)
- [Integração opcional com Diagnostics](docs/DIAGNOSTICS_INTEGRATION.md)

## Documentação

- [Auditoria atual do estado e prontidão de release — 14/12/2026](docs/PROJECT_STATUS_AUDIT_2026-12-14.md)
- [Auditoria histórica — 11/12/2026](docs/PROJECT_STATUS_AUDIT_2026-12-11.md)
- [Especificação do produto](docs/PRODUCT_SPEC.md)
- [Experiência do produto e sistema visual](docs/PRODUCT_EXPERIENCE_DESIGN_SYSTEM.md)
- [Arquitetura](architecture/ARCHITECTURE.md)
- [Modelo de dados](architecture/DATA_MODEL.md)
- [Contratos de API](architecture/API_CONTRACTS.md)
- [Sincronização offline](architecture/OFFLINE_SYNC.md)
- [Arquitetura do worker assíncrono](docs/architecture/ASYNC_WORKER.md)
- [Arquitetura de IA](architecture/AI_DESIGN.md)
- [Pipeline fiscal](architecture/FISCAL_PIPELINE.md)
- [Segurança e privacidade](architecture/SECURITY_PRIVACY.md)
- [Prontidão de segurança](docs/security/SECURITY_READINESS.md)
- [Política de idempotência](docs/architecture/IDEMPOTENCY_POLICY.md)
- [Política de fuso e relatórios](docs/architecture/FINANCIAL_TIMEZONE_POLICY.md)
- [Roadmap](planning/ROADMAP.md)
- [Backlog](planning/BACKLOG.md)
- [Estratégia de testes](planning/TEST_STRATEGY.md)
- [Implantação e operação](planning/DEPLOYMENT_OPERATIONS.md)
- [Decisões arquiteturais](planning/ADRs.md)
- [Fase 2.0 — núcleo financeiro](docs/PHASE_2_FINANCIAL_CORE.md)
- [Fase 2.1 — saldos e resumo](docs/PHASE_2_1_BALANCES_SUMMARY.md)
- [Fase 2.2 — orçamentos mensais](docs/PHASE_2_2_MONTHLY_BUDGETS.md)
- [Fase 2.3 — transferências e estornos auditáveis](docs/PHASE_2_3_TRANSFERS_REVERSALS.md)
- [Fase 2.4 — histórico de transferências](docs/PHASE_2_4_TRANSFER_HISTORY.md)
- [Fase 2.5 — recorrências e projeção de fluxo de caixa](docs/PHASE_2_5_RECURRENCES_FORECAST.md)
- [Fase 2.6 — estorno pareado de transferências](docs/PHASE_2_6_PAIRED_TRANSFER_REVERSALS.md)
- [Fase 2.7 — filtros do histórico de movimentações](docs/PHASE_2_7_TRANSACTION_FILTERS.md)
- [Fase 2.8 — indicadores visuais do dashboard](docs/PHASE_2_8_DASHBOARD_INSIGHTS.md)
- [Fase 2.9 — importação CSV de movimentações](docs/PHASE_2_9_CSV_IMPORT.md)

## Executar localmente (ambiente de desenvolvimento)

O SFI ainda não possui uma instância pública de homologação. Para utilizar a versão atual localmente, execute a API e o frontend em dois terminais. O banco PostgreSQL/Neon é acessado exclusivamente pela API.

### 1. Preparar a API

No PowerShell:

```powershell
cd services/api
py -3.12 -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
Copy-Item .env.example .env
```

Edite `services/api/.env` e preencha `SFI_DATABASE_URL` com a connection string PostgreSQL do Neon e `SFI_JWT_SECRET_KEY` com um segredo aleatório de pelo menos 32 caracteres. Mantenha esses valores somente no backend. Depois, aplique as migrations conscientemente:

```powershell
.\\scripts\\init-db.ps1
uvicorn sfi_api.main:app --reload
```

O script de migration mostra o host e exige digitar `APLICAR`. Confira se o host exibido é o banco de desenvolvimento correto antes de confirmar. Não use o banco de produção para testes.

### 2. Preparar o frontend

Em outro terminal, na raiz do repositório:

```powershell
Copy-Item apps/web/.env.example apps/web/.env.local
pnpm install
pnpm dev:web
```

Abra [http://localhost:5173](http://localhost:5173). Com `VITE_API_URL` vazio, o Vite encaminha `/api` para a API local em `127.0.0.1:8000`; isso também permite abrir a interface pelo IP da rede local sem apontar o navegador para o próprio `localhost`. Se já existir `apps/web/.env.local` de uma configuração anterior, deixe `VITE_API_URL=` vazio e reinicie o Vite. Em hospedagem separada, configure `VITE_API_URL` com a origem HTTPS da API. Não coloque segredos, tokens ou a URL do banco no arquivo do frontend.

### 3. Verificar a API

- API: [http://localhost:8000/](http://localhost:8000/)
- Documentação interativa (somente desenvolvimento): [http://localhost:8000/docs](http://localhost:8000/docs)
- Prontidão e conexão com o banco: [http://localhost:8000/api/v1/health/ready](http://localhost:8000/api/v1/health/ready)

Se o health check retornar `503` ou `ready: false`, revise a connection string e a disponibilidade do banco antes de tentar cadastrar usuário. Para validar apenas a qualidade do código sem banco pessoal, execute os testes da CI descritos abaixo.

### 4. Testes locais

```powershell
# Na raiz: testes e build do frontend
pnpm --filter @sfi/web test
pnpm --filter @sfi/web build

# Em services/api, com o ambiente virtual ativo:
ruff check src tests
pytest -q
```

As migrations PostgreSQL são verificadas na CI com um banco efêmero; não execute migrations contra produção para reproduzir esse teste.

## Status

**Snapshot de engenharia — 14/12/2026 (main `4dc60aa23d64f022daa1f56614dcde01dd54f6fd`):** consulte [auditoria atual](docs/PROJECT_STATUS_AUDIT_2026-12-14.md), [baseline V1.0.0](docs/RELEASE_V1_EXECUTABLE_BASELINE.md) e [runbook de staging](docs/STAGING_HOMOLOGATION_RUNBOOK.md). A `main` contém Web React, API FastAPI, Worker, parser/sandbox PDF e shell Desktop Windows Tauri 2. O shell Desktop é online-first e ainda depende de homologação Windows/WebView2 e ambiente HTTPS. Mobile não está integrado. A PR #25 continua experimental e não define o cliente oficial. Não há staging homologado nem release V1.0.0.

**Fase 2 — núcleo financeiro integrado; preparação operacional ainda pendente.** A `main` contém o núcleo Web/API, autenticação com sessões HttpOnly, proteção de IP atrás de proxies configurados, contas, categorias, movimentações, saldos, resumo, orçamentos, transferências, estornos, recorrências, previsão de fluxo de caixa, listas de compras e filtros do histórico. O dashboard inclui indicadores visuais de gastos e contas. A fundação de segurança inclui RLS, papel de runtime `sfi_runtime`, rate limiting compartilhado, recuperação de senha, exportação de dados e testes de isolamento entre tenants/sessões. A CI valida a cadeia de migrations PostgreSQL até `0040_private_object_expiry_cleanup` e a cobertura RLS ampliada; o estado do Neon de desenvolvimento deve ser lido separadamente.

No último estado documentado do Neon de desenvolvimento isolado `sfi-development/development`, as migrations estavam aplicadas até `0013_rate_limit_buckets`, com RLS nas 13 tabelas e papel `sfi_runtime` provisionado. Revalidar o ambiente antes de qualquer migração ou homologação. A `main` contém migrations até `0040_private_object_expiry_cleanup`; as migrations `0014` a `0040` são validadas em CI/bancos descartáveis, mas ainda não foram aplicadas ao Neon de desenvolvimento. Não inferir que a revisão do banco hospedado acompanha a revisão do código. CI, testes PostgreSQL, Browser Session E2E e CodeQL passaram nos commits de integração. Isso ainda não comprova a operação de uma API hospedada com o papel runtime.

A `main` já contém cartões de crédito, compras parceladas, faturas e pagamentos (migration 0014, API, RLS, interface e testes), além de conciliação bancária assistida por CSV, OFX e XLSX. OFX (PR #126) e XLSX (PR #128) foram integrados com revisão humana, idempotência e isolamento por usuário; nenhum desses formatos cria movimentações ou altera saldos automaticamente. A infraestrutura de upload privado, jobs, resultados de extração, parser e sandbox PDF está presente na `main`; porém a submissão permanece protegida por feature flag desabilitada por padrão e o fluxo ainda depende de homologação operacional do storage privado, worker/sandbox, limites e layouts bancários. Não anunciar importação PDF como recurso liberado. A ingestão de NF-e/NFC-e em XML, com revisão humana e confirmação idempotente, também está integrada. Permanecem pendentes liberação/homologação de PDF bancário, OCR/PDF fiscal, NFSe/CTe, evolução temporal avançada dos relatórios, exclusão e retenção de dados, SMTP real, CIDRs do provedor, staging hospedado e teste operacional de backup/restauração. O shell Desktop Tauri está integrado, mas não homologado; Mobile continua planejado. O produto ainda não está pronto para beta público ou produção.

### Preservação funcional e estado do desenvolvimento

A interface atual mantém autenticação, contas, categorias, movimentações, filtros/paginação, transferências com reversão compensatória, orçamentos, recorrências, previsão de fluxo de caixa e listas de compras. Consulte o [plano de redesign e matriz de preservação](docs/design/SFI-REDESIGN-PLAN.md) antes de alterar telas ou contratos. Melhorias visuais devem preservar essas operações e seus testes.

O dashboard já recebe totais por moeda e despesas por categoria; gráficos de evolução temporal avançada exigem agregação histórica real na API. A importação CSV/OFX/XLSX e a ingestão de NF-e/NFC-e XML com revisão humana estão disponíveis na `main`. A importação PDF bancária permanece especificada, mas não implementada; OCR/PDF fiscal e parsers NFSe/CTe também não estão concluídos. Não apresentar essas capacidades como disponíveis até que o fluxo completo, com validação e revisão humana, esteja concluído.


## Atualização de infraestrutura — 14/12/2026

O contexto Vercel consultado continua sem integração GitHub para `Lvc4br/SFI`: os projetos conectados pertencem a `LV_Portfolio` e `nexo-analytics`, e não há `originConnections`. O Neon de desenvolvimento foi encontrado arquivado em `0013_rate_limit_buckets`, enquanto a main contém migrations até `0040`; a branch Neon de produção também aparece arquivada. Não foram criados deployments, reativadas branches ou executadas migrations. A autorização GitHub↔Vercel e o provisionamento de staging isolado permanecem dependências externas.


### Atualização pós-PR #205 — 14/12/2026

A PR #205 integrou a gravação recuperável da configuração do Desktop. Os nove checks da PR passaram (API, Web, Worker, PDF Parser, PDF Sandbox, Desktop Windows, CodeQL, análise Python/TypeScript e Browser Session E2E). A CI pós-merge [49345416673](https://github.com/Lvc4br/SFI/actions/runs/49345416673) e o CodeQL [49345416610](https://github.com/Lvc4br/SFI/actions/runs/49345416610) concluíram com sucesso. O Desktop passou em `cargo check`, testes Rust de validação do endpoint e build NSIS. Artefato NSIS de CI (não release assinada): SHA-256 `e463900192c71db0999eef4b0721ed2bbb6d70a762fd9d39f3cc5ea7fa155f5f`. A correção não equivale à homologação manual do instalador/WebView2, que continua pendente na issue #22. Nenhum staging, banco, secret ou deployment foi alterado.


### Atualização pós-PR #207 — 14/12/2026

A PR #207 integrou a limpeza dos artefatos de recuperação junto à ação nativa de limpar o servidor. O fluxo remove backup e temporário antes do arquivo principal; se a remoção de um artefato falhar, preserva o arquivo principal e retorna erro. Arquivos ausentes são tratados de forma idempotente. A PR passou nos nove checks, incluindo `pytest -q`, migrações PostgreSQL, papéis de menor privilégio, RLS, Desktop Windows/NSIS, Browser Session E2E e CodeQL. A CI pós-merge [49347052533](https://github.com/Lvc4br/SFI/actions/runs/49347052533) e o CodeQL [49347052579](https://github.com/Lvc4br/SFI/actions/runs/49347052579) concluíram com sucesso. A issue #22 permanece aberta para homologação manual Windows/WebView2.


**Compatibilidade Tauri IPC:** a PR #211 integrou `ipc:` e `http://ipc.localhost` em `connect-src` e adicionou validação por tokens exatos no build. A CI da PR passou em todos os nove checks, incluindo CodeQL, Browser Session E2E, testes Rust e instalador NSIS. Isso não substitui a homologação em WebView2/Windows real.


**Hardening adicional do build guard CSP — PR #213:** rejeita diretivas duplicadas (inclusive diferenças de caixa no nome), exige `script-src` e `style-src` explícitas e bloqueia `'unsafe-inline'` nas diretivas de script/estilo, mantendo as fontes IPC verificadas por correspondência exata. Os nove checks da PR passaram, incluindo Desktop Windows/NSIS e CodeQL. CI pós-merge [49350251223](https://github.com/Lvc4br/SFI/actions/runs/49350251223) passou nos sete jobs: API, Web, Worker, PDF Parser, PDF Sandbox, Desktop Windows/NSIS e análise Python/TypeScript. Homologação real Windows/WebView2 continua pendente.


**Testes de regressão CSP no Desktop — PR #215:** a validação da política foi extraída para `apps/desktop/frontend/csp-guard.mjs`, com testes Node nativos para diretivas duplicadas, diretivas obrigatórias, `unsafe-inline`, fontes IPC aproximadas e entradas inválidas. O workflow Windows executa `npm test` antes do build. Os nove checks da PR passaram; CI pós-merge está em validação. Isso não substitui homologação manual Windows/WebView2.
