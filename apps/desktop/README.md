# SFI Desktop (Windows)

Cliente Windows conectado do SFI, construído com Tauri 2 e WebView2.

## Estado

Esta pasta contém o shell inicial de desktop. Ele permite configurar um endpoint HTTPS do SFI, salva somente esse endereço na configuração local do aplicativo e abre o site remoto dentro da janela nativa.

Ainda não é um cliente financeiro autônomo e não deve ser considerado release. A disponibilidade depende de um ambiente Web/API HTTPS implantado e homologado.

## Arquitetura e segurança

- PostgreSQL continua sendo a fonte central de dados; o Desktop não cria banco SQLite.
- Autenticação, sessão, CSRF e autorização continuam sob responsabilidade do Web/API.
- O Desktop não armazena senha, JWT, refresh token ou segredo de servidor.
- O endpoint é validado no processo Rust: HTTPS, host obrigatório, porta padrão, sem credenciais, query ou fragmento.
- O endereço configurado é salvo em `app_config_dir/server.json`.
- A tela de configuração local não recebe dados financeiros.
- O comando nativo `configure_server` verifica a origem da janela e só aceita a tela local de configuração (`tauri://localhost` ou `http://tauri.localhost` no Windows WebView2), enquanto nenhum servidor estiver configurado; a PR #195 está integrada. A PR #196 integrou validação da autoridade local sem porta explícita/userinfo após CI, Browser Session E2E e CodeQL aprovados.
- O comando de limpeza da configuração é acionado somente pelo menu nativo, não fica exposto como comando IPC à página remota.
- A tela local importa `invoke` do pacote oficial `@tauri-apps/api`, empacotado localmente em `ui-dist/tauri-api`; `withGlobalTauri` permanece desabilitado. Nenhum script ou módulo é carregado de CDN.
- A janela é criada com política de navegação fail-closed: permite a origem local Tauri (`tauri://localhost` nas plataformas com esquema customizado; `http://tauri.localhost` no Windows WebView2 padrão) somente enquanto nenhum servidor estiver configurado; depois disso, permite apenas o host HTTPS exato salvo pelo usuário. Redirects para outro host, HTTP, porta personalizada e popups/janelas novas são bloqueados. Links externos e fluxos OAuth que dependam de popup exigem integração explícita com navegador do sistema antes de serem suportados.
- A allowlist dinâmica não substitui homologação WebView2, cookies, CORS, CSRF, downloads, esquemas externos ou revisão das capabilities Tauri.

A validação HTTPS do cliente não substitui TLS corretamente configurado, CORS estrito, cookies seguros, autenticação ou controles no servidor. A origem oficial do SFI ainda precisa ser definida para que a política de navegação possa ser restringida a hosts de staging/produção conhecidos.

## Requisitos Windows

- Windows 10/11 x64.
- Microsoft C++ Build Tools (MSVC).
- Rust stable com target MSVC.
- WebView2 Runtime.
- NSIS para gerar o instalador.

## Compilar e testar

A partir desta pasta:

```powershell
cd frontend
npm ci
npm run build
cd ../src-tauri
cargo check
cargo test
cargo install tauri-cli --version "^2" --locked
cargo tauri build --bundles nsis
```

O instalador NSIS é produzido em:

```text
src-tauri/target/release/bundle/nsis/
```

O build script gera um ícone ICO determinístico para o recurso Windows se ele ainda não existir. O artefato é gerado no ambiente de build e não contém credenciais.

## Homologação obrigatória antes da distribuição

1. Configurar endpoint de staging HTTPS.
2. Validar login, logout, expiração e renovação de sessão no WebView2.
3. Confirmar cookies `Secure`, `HttpOnly` e `SameSite` conforme o fluxo real.
4. Confirmar CORS e CSRF sem relaxar as regras do servidor.
5. Testar operações financeiras sintéticas, idempotência e isolamento de usuário.
6. Testar instalação limpa, upgrade, reparo e desinstalação preservando os dados que devem permanecer.
7. Testar em Windows 10 e 11 e verificar assinatura/identidade do instalador.
8. Validar backup e restauração separadamente.

Nenhuma dessas etapas pode ser marcada como concluída apenas porque o executável compila.


## Estado de integração — 14/12/2026

- PR #194 integrou o shell Tauri 2 à `main`.
- PR #195 integrou restrição do IPC de configuração à origem local e remoção de `clear_server` do handler IPC.
- PR #196 integrou rejeição de autoridades locais com porta explícita ou userinfo após CI, Browser Session E2E e CodeQL aprovados.
- PR #203 integrou a API oficial Tauri empacotada localmente e desabilitou `withGlobalTauri`; os nove checks da PR passaram. A CI pós-merge deve ser acompanhada separadamente.
- O instalador NSIS de CI é artefato de build, não release homologada. A instalação real e o teste WebView2 continuam pendentes na issue #22.
- A origem oficial de staging/produção ainda não foi definida. Não inventar allowlist nem liberar navegação remota irrestrita.


## Hardening de navegação — integrado

A política de navegação fail-closed foi integrada à `main` pela PR #198. A criação da janela ocorre no processo Rust, o host HTTPS configurado é associado à política `on_navigation` do Tauri e solicitações de novas janelas são negadas. A origem local de configuração é bloqueada enquanto um host remoto estiver ativo. Testes automatizados cobrem host permitido, host externo, HTTP, porta personalizada, credenciais e ausência de endpoint configurado.

A PR #203 também foi integrada: `withGlobalTauri` está desabilitado; a tela local importa `invoke` da API oficial `@tauri-apps/api` 2.13.0, empacotada localmente. A CI da PR passou em Desktop Windows/NSIS, Browser Session E2E e CodeQL. Isso comprova o fluxo automatizado, mas não substitui testes manuais no WebView2 real.

Downloads, abertura de links externos, OAuth com popup, esquemas externos, assinatura e instalação em Windows 10/11 continuam sem homologação operacional. Consulte a issue #22.

## API JavaScript local do Tauri

A tela de configuração usa a API oficial `@tauri-apps/api` como dependência npm fixada em versão e lockfile. O build dos assets é uma etapa explícita e reproduzível: em `apps/desktop/frontend`, execute `npm ci` e `npm run build` antes de chamar o Tauri. O workflow Windows executa as mesmas etapas antes de `cargo tauri build`. Isso evita depender do diretório de trabalho interno escolhido pelo Tauri para `beforeBuildCommand`. O bundle não usa CDN, não expõe `window.__TAURI__` e mantém `withGlobalTauri` desabilitado.


## Persistência recuperável da configuração — PR #205

A PR #205 foi integrada à `main` por squash no commit `0bd40969c162ba76fcb39cbdb3b8778cb1093c57`. A gravação de `server.json` passa por um arquivo temporário e preserva a configuração anterior em backup antes da promoção do novo arquivo. Se a promoção falhar, o código tenta restaurar o backup; na inicialização, uma interrupção entre etapas é recuperada antes da leitura da configuração. Temporários órfãos são descartados. Os testes automatizados cobrem criação/substituição, substituição de conteúdo corrompido e recuperação após interrupção.

Os nove checks da PR #205 passaram, incluindo `cargo test`/build Windows, Browser Session E2E e CodeQL. A CI e o CodeQL pós-merge foram iniciados, mas seus resultados não devem ser considerados aprovados até o encerramento dos workflows. A mudança reduz risco de perda da configuração, mas não substitui homologação real em Windows 10/11 e WebView2.


### CI pós-merge da persistência recuperável — PR #205

A execução [49345416673](https://github.com/Lvc4br/SFI/actions/runs/49345416673) concluiu com sucesso em API, Web, Worker, PDF Parser, PDF Sandbox e Desktop Windows; CodeQL [49345416610](https://github.com/Lvc4br/SFI/actions/runs/49345416610) também passou. O Desktop executou `cargo check`, testes Rust de validação do endpoint e build NSIS. O artefato `SFI-Desktop-NSIS-0bd40969c162ba76fcb39cbdb3b8778cb1093c57` tem SHA-256 `e463900192c71db0999eef4b0721ed2bbb6d70a762fd9d39f3cc5ea7fa155f5f`. É artefato de CI, não instalador assinado nem evidência de homologação manual.


## Limpeza dos artefatos de recuperação — PR #207

A ação nativa de limpar o servidor agora remove `.json.bak` e `.json.tmp` antes de remover `server.json`. Isso impede que um backup residual seja restaurado na inicialização depois que o usuário escolheu limpar a configuração. Se a remoção de backup ou temporário falhar, a função retorna erro e mantém o arquivo principal. A operação trata arquivos ausentes como sucesso. Testes cobrem remoção dos três arquivos e limpeza quando nenhum arquivo existe.

A PR #207 passou nos nove checks: API (`ruff`, `pytest -q`, smoke de migrações PostgreSQL, provisionamento de papéis com menor privilégio, RLS e revisão de migration), Web, Worker, PDF Parser, PDF Sandbox, Desktop Windows (`cargo check`, testes Rust e NSIS), Browser Session E2E, CodeQL e análise Python/TypeScript. CI pós-merge [49347052533](https://github.com/Lvc4br/SFI/actions/runs/49347052533) e CodeQL [49347052579](https://github.com/Lvc4br/SFI/actions/runs/49347052579) concluíram com sucesso; homologação manual permanece pendente.


## CSP e canal IPC do Tauri 2

A PR #211 corrigiu `connect-src` para incluir `ipc:` e `http://ipc.localhost`, conforme a [documentação oficial de CSP do Tauri](https://v2.tauri.app/security/csp/). O build guard tokeniza a CSP e exige correspondência exata das duas fontes com `Set.has`, além de continuar rejeitando permissões inline para scripts e estilos. Os nove checks da PR #211 passaram (CI Windows/NSIS, Browser Session E2E, CodeQL e demais serviços). CI pós-merge [49350251223](https://github.com/Lvc4br/SFI/actions/runs/49350251223) e CodeQL [49350251310](https://github.com/Lvc4br/SFI/actions/runs/49350251310) também concluíram com sucesso. A ponte IPC ainda requer homologação funcional no WebView2 instalado; checks automatizados não comprovam comportamento de instalação e uso real.


## Hardening do build guard CSP — PR #213

A PR #213 reforçou a validação estática da CSP durante o build: diretivas repetidas são rejeitadas (comparação case-insensitive do nome), `script-src` e `style-src` precisam estar declaradas explicitamente, e `'unsafe-inline'` é bloqueado nas diretivas de script e estilo, incluindo variantes `-elem` e `-attr`. A checagem das fontes Tauri IPC permanece por tokens exatos em `connect-src`; a política runtime não foi ampliada por essa PR. Os nove checks passaram, incluindo `desktop-windows`/NSIS, Browser Session E2E e CodeQL. Isso não substitui homologação em Windows/WebView2 instalado.


## Testes automatizados do build guard CSP

A validação estática da CSP vive em `frontend/csp-guard.mjs` e é chamada pelo `build.mjs`. Os testes nativos (`npm test --prefix apps/desktop/frontend`) cobrem política válida, diretivas duplicadas sem distinção de caixa, exigência de `script-src`/`style-src`, bloqueio de `'unsafe-inline'` nas seis diretivas relevantes, lookalikes das origens IPC e entradas inválidas. O workflow Windows executa esses testes antes de compilar o frontend e o instalador NSIS. A PR #215 passou nos nove checks, incluindo Desktop Windows/NSIS, Browser Session E2E, API e CodeQL. CI pós-merge deve ser registrada após conclusão.

Testes automatizados não comprovam isolamento IPC ou comportamento de sessão no WebView2 instalado; a homologação manual continua obrigatória.
