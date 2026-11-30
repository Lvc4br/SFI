# Migração para sessões HTTP-only

## Objetivo

Remover access e refresh tokens do JavaScript e do `sessionStorage` no navegador. O navegador deve enviar cookies `HttpOnly` automaticamente; a API continua aceitando Bearer tokens para clientes não-browser durante a migração.

## Status da implementação — 29/11/2026

A migração foi implementada na branch `feat/http-only-cookie-sessions` (PR #43, ainda em Draft). A execução CI #2505 passou no HEAD atual com 115 testes de API, Ruff, migrations PostgreSQL, provisionamento da role de runtime, verificação RLS e testes/build web. O Browser Session E2E #34 também passou em Chromium com PostgreSQL descartável, validando cookies HttpOnly, ausência de tokens no storage, refresh concorrente entre duas abas e logout.

A validação multiaba em Chromium foi concluída. Ainda falta validar o fallback sem Web Locks e a configuração real de hospedagem/domínios, HTTPS, CORS e políticas de cookies. A PR não deve ser liberada para produção até essas etapas serem concluídas. Nenhuma alteração foi feita no Neon ou em produção.

## Contrato de sessão para o navegador

Rotas específicas, sem alterar o contrato legado:
- `GET /api/v1/auth/session/csrf`: emite token CSRF assinado, grava cookie CSRF legível pelo JavaScript e devolve o valor no corpo.
- `POST /api/v1/auth/session/register` e `POST /api/v1/auth/session/login`: validam CSRF e origem, criam a sessão e gravam cookies de acesso e refresh; devolvem somente os dados do usuário e expiração, nunca os tokens.
- `POST /api/v1/auth/session/refresh`: lê o refresh token do cookie, aplica a rotação já existente e substitui os cookies.
- `POST /api/v1/auth/session/logout`: revoga a família de refresh e o access token atual; remove os cookies de autenticação. O cookie CSRF permanece, pois não autentica a sessão e permite novo login sem novo bootstrap.
- `GET /api/v1/auth/me` continua sendo o endpoint de perfil, aceitando cookie ou Bearer.

## Cookies

- Access: `sfi_access`, `HttpOnly`, `Path=/api/v1`, validade igual à expiração do access token.
- Refresh: `sfi_refresh`, `HttpOnly`, `Path=/api/v1/auth/session`, validade igual à expiração persistida no banco.
- CSRF: `sfi_csrf`, não-HttpOnly, `Path=/api/v1`; seu valor é um nonce com assinatura HMAC derivada de `SFI_JWT_SECRET_KEY`.
- `Secure` obrigatório em produção (`SFI_SESSION_COOKIE_SECURE=true`); `SameSite` configurável por `SFI_SESSION_COOKIE_SAMESITE` (`lax` por padrão, `none` exige Secure e só deve ser usado com HTTPS quando frontend/API forem cross-site). `SFI_SESSION_COOKIE_DOMAIN` é opcional; sem valor, o cookie é host-only.

## Proteção CSRF e CORS

- Em autenticação por cookie, toda requisição mutável exige `X-CSRF-Token` igual ao cookie CSRF e assinatura válida, comparada em tempo constante.
- Requisições mutáveis também validam `Origin` contra as origens explícitas de `SFI_CORS_ORIGINS`.
- Bearer tokens não dependem de CSRF, pois não são enviados automaticamente pelo navegador.
- Adicionar `X-CSRF-Token` à allowlist de headers CORS.
- A rota de bootstrap CSRF valida `Origin` quando presente e nunca emite tokens para origens não permitidas. Se já existir um token válido, devolve o mesmo valor para evitar invalidar outras abas.

## Compatibilidade e migração do frontend

- Atualizar `api.ts` para usar `credentials: "include"` e buscar o token CSRF antes de login/cadastro e nas operações mutáveis.
- Remover leitura/gravação de tokens no `sessionStorage`; não persistir access/refresh tokens em localStorage, sessionStorage ou IndexedDB.
- Inicializar a sessão consultando `/auth/me` com cookies; em 401, executar refresh cookie-based e repetir a requisição uma única vez.
- Coordenar refresh entre abas com Web Locks API quando disponível, evitando que duas abas reutilizem simultaneamente o mesmo refresh token rotativo. Não tratar falha de coordenação como logout silencioso sem antes reconsultar `/auth/me`.
- Manter rotas Bearer legadas para integrações não-browser e clientes antigos durante período de compatibilidade.

## Testes obrigatórios

- Cookies de login/cadastro: HttpOnly, Secure conforme ambiente, SameSite, Path e Max-Age.
- Respostas de sessão não contêm access/refresh token no JSON.
- CSRF ausente, divergente, adulterado ou origem não permitida: rejeição.
- GET autenticado por cookie sem CSRF funciona; POST/PATCH/DELETE sem CSRF falha.
- Bearer legado continua funcionando sem CSRF.
- Refresh rotaciona cookie e revoga família quando há reutilização real.
- Logout revoga a família e remove cookies com atributos idênticos aos usados na criação.
- Duas requisições simultâneas de refresh não podem causar revogação acidental da sessão.
- Testes de navegador verificam que tokens não aparecem no armazenamento acessível ao JavaScript.

## Ordem segura de implementação

1. Adicionar configuração e helpers de cookie/CSRF, sem mudar o fluxo existente.
2. Adicionar endpoints de sessão cookie-based e testes backend.
3. Ensinar `get_current_user` a aceitar cookie, preservando Bearer.
4. Adicionar CSRF às rotas autenticadas mutáveis e à política CORS.
5. Migrar o cliente React para cookies e coordenação de refresh multi-aba.
6. Rodar CI completa; só depois considerar descontinuar o fluxo Bearer no navegador.

## Limites de implantação

A configuração final de `SameSite`, Secure e domínio depende dos domínios reais do frontend e da API. Não presumir que hospedagem futura será same-site. Não aplicar alterações ao banco Neon ou produção durante esta migração.
