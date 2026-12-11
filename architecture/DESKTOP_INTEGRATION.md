# Integração Desktop — contrato de compatibilidade

Status: decisão arquitetural provisória para integrar o Tauri sem regredir a plataforma atual.

## Decisão

A integração do Desktop deve preservar o backend PostgreSQL atual como fonte oficial de dados e reutilizar os contratos de autenticação, autorização, auditoria e API da aplicação Web. O runtime local da PR #17 não pode ser incorporado diretamente à linha principal.

O Desktop terá duas capacidades separadas:

1. **Modo conectado:** Tauri/WebView consome a API remota HTTPS existente. Não contém credenciais do PostgreSQL/Neon e usa a mesma identidade, cookies/sessão, CSRF, renovação e autorização por usuário da Web.
2. **Modo offline:** armazenamento local transacional e protegido para cache, consultas previamente sincronizadas e operações explicitamente permitidas. Uma fila de saída só poderá confirmar operações após o servidor validar identidade, idempotência, versão/base_version e autorização.

Até a conclusão do protocolo de sincronização, o modo offline não pode apresentar uma operação pendente como uma transação confirmada no servidor.

## Por que não reutilizar o SQLite da PR #17 como banco principal

A PR #17 inicia um FastAPI local sobre SQLite e executa `alembic upgrade head`. A linha principal atual possui uma cadeia de migrações PostgreSQL que inclui:

- RLS com ENABLE/FORCE e políticas dependentes de `current_setting()`;
- UUIDs e tipos específicos de PostgreSQL;
- funções e triggers em PL/pgSQL;
- grants e verificações de roles do PostgreSQL.

A camada atual de banco aplica o contexto de tenant por sessão e valida as garantias RLS no PostgreSQL. O fallback SQLite da PR #17 não reproduz essas garantias. Não é aceitável resolver a incompatibilidade removendo RLS, pulando migrações ou tratando SQLite como equivalente.

## Autenticação e origem do WebView

A aplicação Web atual usa cookies de sessão HttpOnly, CSRF, renovação coordenada e `credentials: include`. A PR #17 foi desenvolvida com outro contrato de autenticação/configuração.

A integração deve manter um único contrato de sessão. A origem Tauri, cookies, SameSite/Secure, CORS e CSRF precisam ser testados em WebView2 real e contra ambiente remoto de homologação. Não armazenar refresh token em localStorage/sessionStorage e não inserir segredo de servidor no bundle.

## Contratos obrigatórios para sincronização offline

- Identidade estável por dispositivo e revogação no servidor.
- UUID de operação e chave de idempotência persistente.
- Cursor de sincronização por dispositivo.
- Lotes ordenados com versão/base_version.
- Confirmação explícita do servidor por operação.
- Conflitos financeiros apresentados para resolução; nunca aplicar last-write-wins.
- Estornos/compensações para corrigir lançamentos confirmados.
- Reprocessamento seguro após encerramento inesperado, perda de rede e retry.
- Criptografia em repouso e remoção/revogação dos dados locais conforme política de sessão.
- Migração local versionada e restauração testada sem executar a cadeia PostgreSQL no SQLite.

## Sequência de integração

1. **Fundação Desktop conectada:** adaptar Tauri ao cliente de API atual, sessão/CSRF e configuração de origem; validar login, renovação, logout e revogação.
2. **Persistência offline isolada:** definir schema local próprio, criptografia, migrações locais e política de cache; não executar Alembic PostgreSQL no SQLite.
3. **Outbox e sincronização:** implementar idempotência, cursores, versões, retries e conflitos no servidor e cliente.
4. **Homologação multiplataforma:** testes de WebView2, Windows 10/11, instalação, atualização, desinstalação, perda de rede, restauração e sincronização PC–celular.
5. **Integração gradual dos módulos:** reaproveitar os módulos financeiros da PR #17 após reconciliar contratos e testes, sem substituir funcionalidades da main.

## Critérios para desbloquear a integração

- [ ] Matriz de endpoints Web/Desktop e contratos de autenticação aprovada.
- [ ] Testes automatizados de sessão/CSRF no ambiente Tauri.
- [ ] Runtime Desktop não executa migrações PostgreSQL sobre SQLite.
- [ ] Schema e migrações locais versionados e testados independentemente.
- [ ] Testes de isolamento entre usuários e dispositivos.
- [ ] Outbox idempotente e recuperação após crash.
- [ ] Testes de conflito concorrente sem perda/duplicação financeira.
- [ ] Testes reais de instalação e atualização em Windows 10/11.
- [ ] Sincronização bidirecional e cliente Mobile homologados antes de declarar o ecossistema completo.

## Limites desta decisão

Este documento não declara o Desktop integrado ou funcional. Não autoriza deploy, seed, migrações ou escrita no Neon de produção. A PR #17 permanece uma fonte de implementação a ser reconciliada, não uma base a ser mesclada cegamente.
