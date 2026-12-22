# Integração opcional com Diagnostics

**Estado:** desenho de integração; não implementado no SFI.  
**Repositório de referência:** https://github.com/Lvc4br/Diagnostics  
**Princípio:** Diagnostics observa e preserva evidência técnica; não controla o SFI, não decide regras de negócio e não pode se tornar dependência de disponibilidade.

## 1. Objetivo

Criar um caminho controlado para o SFI emitir eventos técnicos allowlisted ao Diagnostics, permitindo investigar falhas e reconstruir operações técnicas sem registrar conteúdo financeiro, dados pessoais, documentos ou credenciais.

A integração será opcional, desacoplada, configurável por ambiente e desativada por padrão até que dependências, licença, compatibilidade e homologação estejam resolvidas.

## 2. Descobertas no Diagnostics (21/12/2026)

A inspeção do repositório `Lvc4br/Diagnostics` confirmou:
- Runtime nativo com ABI C experimental v0.1;
- `diag_get_abi_version`, `diag_initialize`, `diag_emit_event`, `diag_flush`, `diag_get_status` e `diag_shutdown`;
- eventos com código, severidade, operation_code, result_code, duração e correlation ID opaco;
- sem campo de mensagem livre no evento público;
- fila limitada e distinção entre Accepted e Persisted;
- Runtime Linux x64 e Windows x64 com validações em CI descritas pelo próprio repositório;
- Supervisor Windows x64 com Named Pipe local, ainda sujeito às limitações documentadas;
- ABI e produto continuam experimentais; o handshake IPC autenticado v3 não está integrado;
- o repositório não possui arquivo LICENSE, conforme seu README de estado.

**Bloqueio obrigatório:** não incorporar binários, copiar código, distribuir SDK ou vincular o SFI ao Diagnostics como dependência até que a licença/estratégia de distribuição seja definida e a ABI seja congelada ou formalmente versionada para o uso pretendido. A ausência de licença explícita não concede autorização de reutilização.

Fontes técnicas:
- https://github.com/Lvc4br/Diagnostics
- https://github.com/Lvc4br/Diagnostics/blob/main/docs/INTEGRATION_CONTRACT.md
- https://github.com/Lvc4br/Diagnostics/blob/main/docs/ABI_C.md
- https://github.com/Lvc4br/Diagnostics/blob/main/include/diagnostics/diagnostics.h
- https://github.com/Lvc4br/Diagnostics/blob/main/SECURITY.md

## 3. Arquitetura proposta

### 3.1 Camada de abstração no SFI

Criar uma interface interna independente do SDK:

```text
Application / Domain
        |
        v
SfiDiagnosticsPort
        |
        +---- NullDiagnostics (default / disabled)
        |
        +---- DiagnosticsRuntimeAdapter (optional, native)
                    |
                    v
             Diagnostics Runtime
                    |
                    v
             local journal
                    |
                    v
             Supervisor (Windows only, optional)
```

A aplicação chama somente a abstração do SFI. Nenhum módulo de domínio deve importar header C, carregar DLL ou conhecer o Supervisor.

### 3.2 Primeira fronteira de integração

**Fase inicial recomendada: API/Worker como produtores de eventos técnicos.**
- API e Worker executam em processos separados; cada processo deve ter sua própria instância Runtime e diretório de persistência.
- Não compartilhar handle, journal ou diretório entre processos.
- No Linux, usar somente Runtime compatível com o binário e a plataforma efetivamente testados. O Supervisor descrito no projeto é Windows-only.
- No Desktop Tauri, avaliar integração nativa separada em fase posterior, depois de confirmar ABI, empacotamento, arquitetura x64, assinatura e política de atualização.
- O frontend Web não deve carregar DLL, acessar journal local nem falar diretamente com Supervisor. Se eventos de UI forem necessários, enviar apenas códigos allowlisted por contrato autenticado à API, com rate limit e sem texto livre; a API decide se emite evento.
- Nunca enviar eventos por um endpoint público genérico de logging.

### 3.3 Modos operacionais

- **Disabled:** padrão; nenhuma biblioteca é carregada.
- **Local runtime:** Runtime ativo e persistência local confirmada conforme contrato.
- **Degraded:** Runtime indisponível, incompatível, fila cheia ou armazenamento indisponível; SFI continua operando e registra somente fallback mínimo permitido no logger existente.
- **Supervisor connected:** somente após confirmação real do protocolo/versão; não inferir conexão por Runtime inicializado.
- **Manager confirmed:** estado futuro e separado; nunca inferir de Persisted ou Supervisor-confirmed.

Não mostrar sucesso de persistência central com base em evento apenas aceito ou persistido localmente.

## 4. Contrato de eventos SFI

O SFI deve manter um catálogo próprio, versionado, mapeando eventos de negócio/técnicos a códigos do Diagnostics. Não permitir nomes ou mensagens livres.

Exemplos de eventos permitidos:
- processo iniciado/finalizado;
- API readiness falhou/recuperou;
- worker job começou/concluiu/falhou;
- migration iniciou/concluiu/falhou;
- chamada a provedor externo falhou (somente classe/código do provedor);
- falha de validação de contrato;
- retry esgotado;
- timeout;
- falha de backup/restore;
- integridade de artefato inválida;
- operação técnica de importação concluída/falhou, sem conteúdo importado.

Campos permitidos:
- application_id técnico fixo (ex.: `sfi-api`, `sfi-worker`, `sfi-desktop`);
- event_code e severity enumerados;
- operation_code allowlisted;
- result_code numérico;
- duration_ms;
- correlation_id aleatório e opaco, sem derivação de user ID, account ID ou dados pessoais.

Campos proibidos:
- nome, e-mail, telefone, endereço, IP, MAC, device ID pessoal;
- usuário/tenant ID, account ID ou IDs de transação financeiros;
- saldo, valor, moeda, descrição, categoria ou payload de movimentação;
- CPF, dados bancários, documentos, anexos, OCR ou conteúdo fiscal;
- senha, token, cookie, JWT, API key, segredo, connection string;
- SQL com valores, request/response body, headers de autenticação;
- caminhos locais, nome de arquivo, stack trace bruto ou mensagem arbitrária;
- prompt, conteúdo de conversa ou resposta de IA.

A allowlist é a regra. Campo desconhecido é descartado; não deve ser serializado como fallback.

## 5. Correlação e auditoria

- Usar correlation ID aleatório por operação técnica, sem codificar identidade.
- Manter trilha de auditoria financeira oficial do SFI no banco, com autorização, transação e política própria. Diagnostics não substitui ledger, auditoria de domínio ou histórico de segurança.
- A ligação entre evento técnico e operação de negócio não deve permitir reconstruir dados financeiros sem autorização específica. Preferir correlação efêmera e escopo restrito.
- Não colocar identificadores pessoais em correlation ID, operation_code ou application_id.

## 6. Robustez e desempenho

- A ausência do Diagnostics nunca pode bloquear login, movimentação financeira, job, inicialização ou shutdown do SFI.
- Inicialização fora do caminho crítico e com timeout limitado.
- Emissão não bloqueante na thread principal/UI; respeitar a fila limitada.
- Não fazer `diag_flush` em request path, thread UI ou transação financeira.
- Flush apenas em worker de manutenção/shutdown, com prazo máximo e sem impedir encerramento.
- Não repetir indefinidamente em fila cheia ou falha de armazenamento.
- Circuit breaker e fallback sem payload sensível.
- Medir CPU, RAM, latência p50/p95/p99, disco, tamanho do journal e impacto sob carga.
- Definir quota, retenção e rotação antes de ativar em ambiente real.
- Testar disco cheio, permissão negada, DLL ausente, ABI incompatível, corrupção, timeout e encerramento abrupto.

## 7. Compatibilidade e distribuição

Antes da implementação:
1. definir licença e direitos de distribuição do Diagnostics;
2. definir versão exata do Runtime e hash dos artefatos;
3. congelar/validar ABI para as plataformas-alvo;
4. testar `diag_get_abi_version` antes de inicializar;
5. distribuir header e biblioteca da mesma versão;
6. confirmar arquitetura x64 e runtime de C/C++ exigido;
7. verificar SBOM, vulnerabilidades e assinatura;
8. validar atualização/rollback sem substituir biblioteca em uso.

A incompatibilidade deve desativar o adaptador e manter o SFI operacional. Não fazer download dinâmico de DLL em runtime.

## 8. Segurança

- Executar com a identidade e permissões do processo hospedeiro, sem serviço privilegiado adicional.
- Diretório de dados com ACL/permissões mínimas e separado por processo/ambiente.
- Não habilitar transmissão remota ou Manager remoto nessa fase.
- Não presumir que CRC32 autentica mensagens. O próprio Diagnostics documenta que o IPC v2 não possui autenticação criptográfica completa.
- Não configurar Supervisor até que handshake, identidade, ACL e proteção contra replay estejam implementados e validados para o cenário.
- Aplicar allowlist e sanitização antes da chamada à ABI.
- Tratar journal como dado confidencial operacional, com retenção, acesso e descarte documentados.

## 9. Plano de implementação em fases

### Fase 0 — preparação (atual)
- [x] inspecionar README, contrato de integração, ABI, header e segurança do Diagnostics;
- [x] identificar ABI experimental e limites atuais;
- [x] identificar ausência de LICENSE;
- [ ] definir licença e política de distribuição;
- [ ] congelar ABI e publicar artefato versionado.

### Fase 1 — contrato e adaptador nulo no SFI
- [ ] criar pacote interno `diagnostics_port` com interface e `NullDiagnostics`;
- [ ] criar catálogo versionado de eventos SFI;
- [ ] testes de allowlist, sanitização e comportamento disabled;
- [ ] integrar logger existente ao adaptador nulo sem alterar semântica de negócio.

### Fase 2 — prova de conceito nativa isolada
- [ ] consumidor externo C/C++/Python contra SDK oficialmente licenciado;
- [ ] teste de ABI mismatch, DLL ausente, fila cheia e timeout;
- [ ] medir latência, memória, CPU e disco;
- [ ] demonstrar que falha do Runtime não afeta API nem Worker.

### Fase 3 — piloto controlado
- [ ] habilitar somente em ambiente local/dev ou homologação isolada;
- [ ] eventos técnicos sintéticos e sem dados reais;
- [ ] revisão de privacidade e segurança;
- [ ] testes de reinício, disco cheio e recuperação;
- [ ] autorização explícita antes de qualquer ambiente compartilhado/produção.

### Fase 4 — expansão
- [ ] avaliar Desktop Tauri como integração nativa independente;
- [ ] avaliar Supervisor/Manager somente após autenticação e controles de acesso;
- [ ] telemetria operacional agregada sem dados pessoais;
- [ ] documentação de instalação, upgrade, rollback e suporte.

## 10. Critérios de aceite

A integração só poderá ser considerada implementada quando:
- SDK e licença estiverem definidos;
- ABI e versão forem verificadas;
- adaptador estiver isolado por interface;
- desligar ou remover Diagnostics não quebrar build ou execução do SFI;
- nenhum dado proibido aparecer em eventos, journals ou testes;
- eventos não bloquearem operações financeiras;
- falhas de runtime/storage/IPC forem tratadas;
- métricas de impacto forem medidas;
- CI cobrir comportamento normal e degradado;
- revisão de segurança e privacidade for aprovada.

**Estado atual:** desenho e descoberta documental concluídos; nenhuma biblioteca, binário, código ou serviço Diagnostics foi incorporado ao SFI.
