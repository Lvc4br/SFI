# Checklist de lançamento — SFI

Este documento é um gate de lançamento, não uma declaração de que o produto já está pronto para produção.

## 1. Código e qualidade
- [ ] Todas as PRs de módulos integradas em ordem, sem branches empilhadas pendentes.
- [ ] CI verde na ponta final da main: API, web, PostgreSQL/migrations, E2E de sessão e CodeQL.
- [ ] Testes de regressão e cobertura mínima acordada.
- [ ] Revisão de dependências, licenças e vulnerabilidades.
- [ ] Build de produção reproduzível e artefatos versionados.

## 2. Banco e segurança
- [ ] Aplicar migrations somente em desenvolvimento após revisão: 0014 a 0018.
- [ ] Validar upgrade e downgrade em banco descartável.
- [ ] Validar ENABLE + FORCE RLS em todas as tabelas tenant e role sfi_runtime sem BYPASSRLS.
- [ ] Executar testes de isolamento entre usuários e ausência de contexto RLS.
- [ ] Aplicar migrations em staging; executar smoke tests e plano de rollback.
- [ ] Produção só após backup verificado, janela de mudança e aprovação explícita.
- [ ] Confirmar TLS, rotação de secrets, JWT, cookies Secure/HttpOnly/SameSite e CORS restrito.
- [ ] Confirmar política de retenção, exportação e exclusão de dados pessoais.
- [ ] Testar recuperação de backup em ambiente isolado; backup sem teste de restore não é evidência suficiente.

## 3. Operação
- [ ] Configurar alertas para indisponibilidade, latência, erros 5xx, pool de conexões e falhas de e-mail.
- [ ] Definir SLO, horários de suporte, responsável por incidentes e comunicação ao usuário.
- [ ] Configurar logs sem tokens, senhas, chaves, descrições financeiras ou payloads sensíveis.
- [ ] Configurar limites de custo e monitoramento do provedor de IA.
- [ ] Validar rate limits, proteção contra abuso e limites de upload.
- [ ] Documentar runbook de incidentes, restore, rollback e rotação de credenciais.

## 4. Produto e conformidade
- [ ] Revisar textos legais com profissional habilitado: Política de Privacidade e Termos de Uso.
- [ ] Preencher controlador, contato de privacidade, finalidade, bases legais, retenção e operadores.
- [ ] Documentar direitos LGPD, canal de solicitação e processo de atendimento.
- [ ] Testar acessibilidade, teclado, leitores de tela, contraste e formulários.
- [ ] Testar Android, iOS Safari, Chrome/Edge desktop e tamanhos de tela.
- [ ] Validar instalação PWA; decidir se Capacitor/Tauri e lojas nativas fazem parte do primeiro lançamento.
- [ ] Explicar claramente limites de cotações manuais, importação XML e análises por IA.
- [ ] Fazer beta fechado com dados sintéticos e depois usuários voluntários com consentimento.

## 5. Configuração obrigatória
- Backend: SFI_DATABASE_URL, SFI_DATABASE_RUNTIME_ROLE=sfi_runtime, SFI_JWT_SECRET_KEY, SFI_SESSION_COOKIE_SECURE=true, SFI_CORS_ORIGINS, SMTP e FRONTEND_BASE_URL HTTPS.
- IA opcional: SFI_AI_ENABLED=true, SFI_AI_API_KEY e SFI_AI_MODEL. Se não configurada, manter o recurso desligado.
- Frontend: URL HTTPS definitiva, API URL correta, manifest/service worker testados.
- Secrets devem existir apenas em secret manager/ambiente de deploy, nunca em Git, frontend ou documentação.

## Estado atual
- O produto ainda está em desenvolvimento e as entregas estão empilhadas em PRs.
- As migrations 0014–0018 ainda não foram aplicadas no Neon.
- Não há autorização para alterar produção.
- Integrações automáticas de mercado/BCB, OCR, aplicativos nativos e vários recursos avançados permanecem fora do escopo implementado até agora.

- [ ] Confirmar preflight CORS para GET, POST, PUT, PATCH e DELETE a partir da origem final do frontend.
