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
- O comando nativo `configure_server` só aceita chamadas originadas da tela local `tauri://localhost`; páginas remotas não podem substituir o endpoint persistido.
- O comando de limpeza da configuração é acionado somente pelo menu nativo, não fica exposto como comando IPC à página remota.
- Não configure o aplicativo para produção antes da homologação de sessão, cookies, CORS e CSRF no WebView2.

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
cd src-tauri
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
