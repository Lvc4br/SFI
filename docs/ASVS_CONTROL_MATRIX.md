# Matriz de aplicabilidade OWASP ASVS — SFI

**Referência fixa:** OWASP ASVS **5.0.0** (IDs prefixados com `v5.0.0-`).  
**Alvo de engenharia:** nível 2 para requisitos aplicáveis; controles selecionados de maior rigor para operações financeiras, autenticação, autorização, dados sensíveis e administração.  
**Estado geral:** inventário inicial de requisitos candidatos. Nenhum requisito abaixo está declarado como verificado, atendido ou conforme.

## Regras de manutenção

- O identificador deve incluir a versão: `v5.0.0-Vx.y.z`. Não reutilizar IDs de ASVS 4.x.
- A aplicabilidade deve ser decidida por componente e fluxo. Requisitos de OAuth/OIDC, GraphQL, WebRTC e recursos que o SFI não utiliza podem ser classificados como não aplicáveis, com justificativa.
- Para cada requisito aplicável, registrar: responsável, componente/rota, controle implementado, teste automatizado/manual, evidência reproduzível, commit e data da última verificação.
- “Implementado” não significa “verificado”. Só marcar verificado após revisar evidência atual e resultado reproduzível.
- Requisito não aplicável exige justificativa e aprovação de revisão; não pode ser simplesmente omitido.
- A matriz é um instrumento de engenharia, não uma declaração de certificação, auditoria independente ou conformidade integral.
- Atualizar esta matriz junto com mudanças de autenticação, sessão, autorização, ledger, upload, criptografia, logs ou infraestrutura.

## Legenda de estado

| Estado | Significado |
|---|---|
| A verificar | ID candidato identificado; falta avaliar aplicabilidade e evidência atual. |
| Aplicável — pendente | Escopo confirmado; controle ou evidência ainda insuficiente. |
| Em implementação | Mudança em andamento, ainda sem verificação final. |
| Verificado | Evidência atual revisada e teste reproduzível aprovado. |
| Não aplicável | Fora do escopo técnico, com justificativa registrada e revisada. |

## Matriz de requisitos candidatos

Todos os itens começam como **A verificar**. Os níveis são os indicados na fonte ASVS 5.0.0; o alvo L2 inclui os requisitos L1 e L2 aplicáveis.

### V1 — Codificação, sanitização e injeção

| ID ASVS 5.0.0 | Tema de verificação | Componentes SFI | Evidência esperada | Estado |
|---|---|---|---|---|
| v5.0.0-V1.2.1 | Codificação contextual de saídas HTTP/HTML/XML | Web, API | testes de saída e revisão de templates | A verificar |
| v5.0.0-V1.2.3 | Codificação segura de conteúdo dinâmico JavaScript/JSON | Web, API | testes de serialização e XSS | A verificar |
| v5.0.0-V1.2.4 | Consultas parametrizadas e proteção contra injeção de banco | API, Worker | revisão SQL/ORM e testes de injeção | A verificar |
| v5.0.0-V1.2.5 | Proteção contra injeção de comandos do sistema | API, Worker, PDF Sandbox | revisão de subprocessos e testes negativos | A verificar |
| v5.0.0-V1.3.4–V1.3.8 | Sanitização de conteúdo ativo, SSRF e templates | upload, parser, integrações | allowlists, testes de payload e revisão de parsers | A verificar |

### V2 — Validação e lógica de negócio

| ID ASVS 5.0.0 | Tema de verificação | Componentes SFI | Evidência esperada | Estado |
|---|---|---|---|---|
| v5.0.0-V2.2.1–V2.2.2 | Validação positiva no servidor e limites de domínio | API, Worker | schemas, testes de limites e entradas inválidas | A verificar |
| v5.0.0-V2.3.1 | Fluxos sequenciais sem pular etapas | autenticação, importação, ledger | testes de transições e estados inválidos | A verificar |
| v5.0.0-V2.3.2 | Limites documentados da lógica de negócio | finanças, dívidas, metas, cartões | testes de regras e limites | A verificar |
| v5.0.0-V2.3.3 | Atomicidade das operações de negócio | ledger, pagamentos, estornos | testes transacionais e rollback | A verificar |
| v5.0.0-V2.3.4 | Bloqueio de concorrência em recursos limitados | pagamentos, aportes, estornos | testes PostgreSQL concorrentes e idempotência | A verificar |

### V3 — Segurança do frontend, cookies e navegador

| ID ASVS 5.0.0 | Tema de verificação | Componentes SFI | Evidência esperada | Estado |
|---|---|---|---|---|
| v5.0.0-V3.3.1–V3.3.4 | Secure, SameSite, prefixos e HttpOnly conforme finalidade | Web, sessão | inspeção Set-Cookie e testes de sessão/CSRF | A verificar |
| v5.0.0-V3.4.1–V3.4.6 | HSTS, CORS, CSP, nosniff, Referrer-Policy e frame-ancestors | API, Web, edge | testes de headers em ambiente implantado | A verificar |
| v5.0.0-V3.5.1–V3.5.3 | Defesa CSRF e uso correto de métodos HTTP | Web, API | testes cross-origin, CSRF e métodos | A verificar |
| v5.0.0-V3.5.4–V3.5.5 | Separação de origens e validação de postMessage | Web, Desktop | arquitetura de origens e testes de mensagens | A verificar |

### V4 — API e serviços Web

| ID ASVS 5.0.0 | Tema de verificação | Componentes SFI | Evidência esperada | Estado |
|---|---|---|---|---|
| v5.0.0-V4.1.1 | Content-Type compatível com o conteúdo real | API, Worker | testes de respostas e tipos de mídia | A verificar |
| v5.0.0-V4.1.2–V4.1.3 | HTTPS e confiança em cabeçalhos de proxy/intermediário | API, edge | configuração de proxy e testes de spoofing | A verificar |
| v5.0.0-V4.2.1 | Delimitação consistente de mensagens HTTP | edge, API | configuração do proxy e testes de protocolo | A verificar |

### V5 — Arquivos, uploads e downloads

| ID ASVS 5.0.0 | Tema de verificação | Componentes SFI | Evidência esperada | Estado |
|---|---|---|---|---|
| v5.0.0-V5.2.1–V5.2.3 | Limites de tamanho, validação de conteúdo e arquivos compactados | upload, PDF Parser, Sandbox | testes de tamanho, magic bytes e decompression bomb | A verificar |
| v5.0.0-V5.3.1–V5.3.2 | Armazenamento não executável e caminhos gerados pelo servidor | storage, API, Worker | testes de path traversal e ACL privada | A verificar |
| v5.0.0-V5.4.1–V5.4.3 | Nome de download, headers e verificação de arquivos | exportação e documentos | testes Content-Disposition e política antimalware | A verificar |

### V6 — Autenticação e fatores

| ID ASVS 5.0.0 | Tema de verificação | Componentes SFI | Evidência esperada | Estado |
|---|---|---|---|---|
| v5.0.0-V6.2.1–V6.2.8 | Política de senha, alteração, entrada e compatibilidade com gerenciadores | API, Web | testes de senha e revisão UX/segurança | A verificar |
| v5.0.0-V6.2.9–V6.2.12 | Senhas longas, rotação baseada em risco e senhas comprometidas | API | testes de comprimento e integração de verificação | A verificar |
| v5.0.0-V6.3.1–V6.3.3 | Proteção contra brute force e MFA | API, Web, Desktop | testes de rate limit, MFA e recuperação | A verificar |
| v5.0.0-V6.4.1–V6.4.4 | Ativação, recuperação e perda de fatores | API, Web | testes de expiração, uso único e recuperação | A verificar |
| v5.0.0-V6.5.1–V6.5.5 | Uso único, entropia, geração e validade de códigos MFA | API | testes de replay, CSPRNG e relógio | A verificar |

### V7 — Gerenciamento de sessão

| ID ASVS 5.0.0 | Tema de verificação | Componentes SFI | Evidência esperada | Estado |
|---|---|---|---|---|
| v5.0.0-V7.2.1–V7.2.4 | Validação server-side, tokens dinâmicos e rotação após autenticação | API, Web, Desktop | testes de sessão e rotação | A verificar |
| v5.0.0-V7.3.2 | Vida máxima absoluta da sessão | API, Web, Desktop | testes de expiração absoluta e reautenticação | A verificar |
| v5.0.0-V7.4.1–V7.4.5 | Logout, revogação e encerramento de sessões | API, Web, Desktop | testes de revogação e encerramento global | A verificar |

### V8 e V9 — Autorização e tokens

| ID ASVS 5.0.0 | Tema de verificação | Componentes SFI | Evidência esperada | Estado |
|---|---|---|---|---|
| v5.0.0-V8.2.2–V8.2.3 | Autorização por objeto e por campo (IDOR/BOLA/BOPLA) | API, RLS | testes negativos multiusuário e por campo | A verificar |
| v5.0.0-V8.3.1 | Autorização no serviço confiável, não no cliente | API, Worker | testes de bypass de UI e endpoints | A verificar |
| v5.0.0-V9.1.1–V9.1.3 | Integridade, allowlist de algoritmo e origem confiável de chaves | JWT/API | testes de assinatura, algoritmo e chave | A verificar |
| v5.0.0-V9.2.1–V9.2.4 | Validade, tipo e audiência do token | API, Worker | testes de expiração, finalidade e audience | A verificar |

### V11 e V12 — Criptografia e comunicação

| ID ASVS 5.0.0 | Tema de verificação | Componentes SFI | Evidência esperada | Estado |
|---|---|---|---|---|
| v5.0.0-V11.2.1–V11.2.3 | Bibliotecas validadas, agilidade criptográfica e força mínima | API, banco, storage | inventário criptográfico e revisão de configuração | A verificar |
| v5.0.0-V11.4.1–V11.4.4 | Hashes aprovados e derivação segura de senhas/chaves | autenticação, tokens | parâmetros Argon2/KDF e testes | A verificar |
| v5.0.0-V11.5.1 | Aleatoriedade criptográfica com entropia suficiente | sessões, MFA, tokens | revisão CSPRNG e testes de geração | A verificar |
| v5.0.0-V12.1.1 | TLS moderno e versão preferencial | edge, API, banco | varredura TLS em ambiente real | A verificar |
| v5.0.0-V12.3.1–V12.3.4 | TLS em conexões externas e internas e validação de certificados | API, Worker, banco, integrações | inventário de conexões e testes de certificado | A verificar |

### V13 e V14 — Configuração, segredos e proteção de dados

| ID ASVS 5.0.0 | Tema de verificação | Componentes SFI | Evidência esperada | Estado |
|---|---|---|---|---|
| v5.0.0-V13.3.1–V13.3.2 | Cofre/gestão de segredos e privilégio mínimo | CI/CD, Vercel, banco, API | inventário, ACL, rotação e ausência de secrets no código | A verificar |
| v5.0.0-V14.2.1 | Dados sensíveis fora de URLs e query strings | API, Web | testes de URLs, logs e telemetria | A verificar |
| v5.0.0-V14.2.3–V14.2.4 | Não divulgação a terceiros e proteção conforme classificação | exportação, logs, integrações | inventário de dados, retenção, redaction e acesso | A verificar |

### V15 — Arquitetura e codificação segura

| ID ASVS 5.0.0 | Tema de verificação | Componentes SFI | Evidência esperada | Estado |
|---|---|---|---|---|
| v5.0.0-V15.3.1 | Resposta limitada aos campos necessários | schemas API, exportação | testes de exposição excessiva | A verificar |
| v5.0.0-V15.3.4 | IP original confiável para logs e rate limiting | proxy, API | allowlist de proxies e testes de spoofing | A verificar |
| v5.0.0-V15.3.7 | Proteção contra HTTP parameter pollution | API, edge | testes de parâmetros duplicados | A verificar |

### V16 — Logs, eventos de segurança e erros

| ID ASVS 5.0.0 | Tema de verificação | Componentes SFI | Evidência esperada | Estado |
|---|---|---|---|---|
| v5.0.0-V16.2.1–V16.2.4 | Metadados, UTC, inventário e formato interoperável | API, Worker, Diagnostics | catálogo de eventos e testes de correlação | A verificar |
| v5.0.0-V16.2.5 | Redaction conforme classificação de dados | API, Worker, Diagnostics | testes automatizados sem dados sensíveis | A verificar |
| v5.0.0-V16.3.1–V16.3.4 | Eventos de autenticação, autorização, controles e falhas | API, segurança | testes de eventos e cobertura de incidentes | A verificar |
| v5.0.0-V16.4.1–V16.4.3 | Anti-injeção, integridade, acesso e separação de logs | API, infraestrutura, Diagnostics | testes de integridade, ACL e transporte | A verificar |
| v5.0.0-V16.5.1–V16.5.3 | Erros genéricos, degradação segura e fail-closed | API, Worker, integrações | testes de falhas e ausência de vazamento | A verificar |

## Itens que exigem decisão de aplicabilidade

- V10 (OAuth/OIDC): classificar conforme a arquitetura real de identidade e integrações; não presumir aplicabilidade.
- V17 (WebRTC): presumivelmente fora do escopo atual, sujeito à confirmação de arquitetura.
- Requisitos específicos de cliente nativo, proxy, antivírus, mTLS, HSM ou separação de hostnames precisam de análise por ambiente e risco, sem serem marcados como não aplicáveis apenas por custo ou ausência de infraestrutura atual.

## Fonte normativa e rastreabilidade

- OWASP ASVS 5.0.0 — release estável e downloads: https://asvs.owasp.org/downloads/
- Fonte estruturada oficial usada para os IDs: https://github.com/OWASP/ASVS/blob/v5.0.0/5.0/docs_en/OWASP_Application_Security_Verification_Standard_5.0.0_en.json
- Guia oficial sobre níveis, IDs e versionamento: https://github.com/OWASP/ASVS/blob/v5.0.0/5.0/en/0x03-What-is-the-ASVS.md

**Próxima etapa:** validar cada ID candidato contra os componentes e fluxos efetivamente implementados, anexar evidências existentes e abrir lacunas específicas. A existência desta matriz não constitui resultado de avaliação ASVS.
