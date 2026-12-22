# Política de Qualidade e Segurança — SFI

**Versão:** 1.0  
**Estado:** proposta normativa do projeto.  
**Referências:** ABNT NBR ISO 9001:2026 (gestão da qualidade), NIST SP 800-218 SSDF v1.1 e OWASP ASVS 5.0.0.

## 1. Objetivo e limites

Transformar qualidade e segurança em critérios verificáveis durante o ciclo de vida do SFI. A política aplica-se a código, infraestrutura, dados, APIs, clientes, integrações, dependências, documentação e distribuição.

ISO 9001 estabelece requisitos para um sistema de gestão da qualidade organizacional; não é certificação do software. SSDF orienta práticas de desenvolvimento seguro. ASVS fornece requisitos técnicos verificáveis para aplicações Web e serviços. Nenhuma destas referências, isoladamente, autoriza declarar o SFI certificado ou integralmente conforme.

## 2. Classificação de dados e ativos

Classificar dados antes de criar coleta, log, exportação, armazenamento ou compartilhamento:

- **Público:** conteúdo deliberadamente público.
- **Interno:** metadados operacionais sem dados pessoais ou financeiros.
- **Confidencial:** dados financeiros pessoais, documentos, identificadores, dados de conta e informações que possam identificar usuário.
- **Restrito:** credenciais, tokens, chaves, segredos, dados de autenticação e material criptográfico.

Dados confidenciais e restritos não devem aparecer em logs, traces, mensagens de erro, analytics ou ferramentas de terceiros. Usar IDs opacos e minimização. Nunca registrar senha, token, cookie, chave, connection string, documento integral ou payload financeiro completo.

## 3. Gestão de risco

Para cada componente e mudança relevante:
1. identificar ativo, ator, fronteira de confiança e fluxo de dados;
2. identificar ameaças e abuso previsível;
3. estimar impacto em confidencialidade, integridade, disponibilidade e privacidade;
4. definir controles preventivos, detectivos e de recuperação;
5. registrar risco residual, responsável e aceite;
6. testar os controles;
7. revisar após mudança ou incidente.

Mudanças em autenticação, sessão, RLS, movimentações financeiras, importação de documentos, IA, exportação, storage, rede ou infraestrutura exigem análise de ameaça antes da aprovação.

## 4. Baseline NIST SSDF

Mapear as práticas SSDF v1.1 aos processos do SFI:

### Prepare the Organization (PO)
- papéis e responsabilidades de segurança definidos;
- ferramentas, ambientes e repositórios aprovados;
- critérios de segurança incluídos nos requisitos e treinamento;
- políticas e exceções versionadas.

### Protect the Software (PS)
- proteger código-fonte, branches, pipelines e credenciais;
- menor privilégio para humanos, serviços e workflows;
- segredos fora do repositório e dos artefatos clientes;
- dependências e artefatos identificáveis;
- build e release com proveniência e integridade.

### Produce Well-Secured Software ( PW )
- requisitos de segurança e privacidade desde o desenho;
- arquitetura com fronteiras de confiança explícitas;
- validação de entradas e codificação segura;
- revisão de código e análise automatizada;
- testes de segurança e regressão;
- documentação de decisões e limitações.

### Respond to Vulnerabilities (RV)
- canal para reportar vulnerabilidades;
- triagem, severidade, responsável e prazo;
- contenção, correção e comunicação;
- análise de causa e atualização dos testes;
- registro de vulnerabilidades conhecidas e risco residual.

## 5. Baseline OWASP ASVS

O SFI adotará ASVS 5.0.0 como catálogo de verificação para Web/API. **Alvo inicial de projeto: requisitos de nível 2 aplicáveis**, com requisitos selecionados de maior rigor para autenticação, autorização, sessão, dados financeiros, arquivos e operações administrativas. A escolha é uma meta de engenharia, não declaração de conformidade.

Manter uma matriz versionada contendo:
- ID do requisito ASVS e versão;
- componente e endpoint/tela afetados;
- aplicabilidade (sim/não/condicional) e justificativa;
- controle implementado;
- teste automatizado/manual;
- evidência e commit;
- status (não iniciado, implementado, verificado, exceção);
- risco residual e responsável.

Não copiar ou parafrasear a norma integralmente. Usar IDs oficiais e manter referência à edição adotada. Reavaliar a matriz quando a versão do ASVS mudar.

## 6. Controles mínimos por domínio

### Identidade, autenticação e sessão
- senhas armazenadas com algoritmo de hash apropriado e parâmetros atuais;
- proteção contra brute force e enumeração;
- MFA para funções administrativas e operações de alto risco quando aplicável;
- cookies seguros, HttpOnly, SameSite e proteção CSRF adequada;
- rotação, expiração e revogação de sessões;
- reautenticação para ações sensíveis;
- mensagens de erro sem revelar se uma conta existe.

### Autorização e isolamento
- autorização no backend em cada operação e objeto;
- isolamento por usuário/tenant; RLS como defesa adicional;
- testes negativos de acesso cruzado para cada recurso sensível;
- não confiar em IDs fornecidos pelo cliente;
- roles de banco separadas e de menor privilégio.

### Integridade financeira
- valores monetários Decimal/Numeric;
- transações atômicas e constraints no banco;
- idempotência para operações repetíveis;
- controle de concorrência e locks quando necessário;
- histórico append-only ou estorno compensatório, sem apagar silenciosamente;
- auditoria de ator, operação, instante e referência, sem duplicar payload confidencial;
- reconciliação e testes de falha parcial.

### APIs e comunicação
- TLS em trânsito;
- validação estrita de schema, tamanho, formato e limites;
- CORS explícito, rate limiting e proteção contra abuso;
- timeouts, retries limitados e backoff;
- erros padronizados sem detalhes internos;
- autenticação entre serviços e rotação de credenciais.

### Upload, documentos e parsers
- allowlist de formatos e validação de conteúdo real;
- limite de tamanho, páginas, resolução, tempo e memória;
- isolamento de parser e antivírus quando aplicável;
- armazenamento privado e URLs temporárias;
- nomes de arquivo gerados pelo sistema;
- nunca executar conteúdo enviado;
- confirmação humana antes de transformar extração em lançamento financeiro.

### IA e conteúdo não confiável
- tratar arquivos, páginas, prompts e resultados externos como dados não confiáveis;
- não permitir que saída de IA execute operações financeiras sem validação determinística e confirmação;
- segregar ferramentas e permissões;
- proteger contra prompt injection e exfiltração;
- registrar versão do modelo e metadados necessários sem guardar conteúdo sensível por padrão.

### Banco e infraestrutura
- migrations revisáveis e testadas;
- backups criptografados e restore ensaiado;
- segregação entre desenvolvimento, homologação e produção;
- secrets em gerenciador apropriado;
- rede e permissões mínimas;
- logs de infraestrutura sem segredos;
- plano de recuperação e resposta a incidentes.

## 7. Gates de CI e PR

Bloquear integração quando houver:
- testes obrigatórios falhos;
- falha de build, lint ou análise estática obrigatória;
- vulnerabilidade crítica ou alta explorável sem mitigação e aceite formal;
- segredo detectado no diff ou artefato;
- teste de isolamento, autorização ou integridade financeira falho;
- migration sem teste de upgrade/compatibilidade;
- dependência crítica vulnerável sem triagem;
- artefato sem vínculo ao commit de origem.

Controles automatizados previstos/avaliados:
- testes unitários, integração e E2E;
- Ruff, TypeScript build e análise estática;
- CodeQL;
- secret scanning e push protection quando disponíveis;
- dependency review e alertas de dependência;
- SCA e verificação de licença;
- SBOM por release;
- verificação de migrations, RLS e permissões;
- DAST em ambiente isolado antes de release.

A presença de workflow não comprova que o controle está ativo em todas as branches ou ambientes. Confirmar configuração e resultados.

## 8. Severidade e tratamento

- **Crítica:** comprometimento de conta/sistema, acesso cruzado amplo, execução remota, vazamento de credenciais ou corrupção financeira em escala. Bloqueio de release; contenção imediata.
- **Alta:** quebra relevante de autorização, exposição confidencial, bypass de autenticação ou alteração financeira indevida. Bloqueio até correção ou exceção formal excepcional com mitigação comprovada.
- **Média:** impacto limitado ou pré-condições relevantes. Correção priorizada com prazo e risco residual.
- **Baixa:** impacto reduzido; registrar e planejar correção.

A severidade deve considerar explorabilidade, exposição, impacto, escopo e controles compensatórios, não apenas score automático.

## 9. Incidentes e vulnerabilidades

Manter processo para:
- recebimento confidencial do relato;
- confirmação e triagem;
- preservação de evidências;
- contenção e mitigação;
- correção e teste de regressão;
- comunicação a partes afetadas conforme obrigações;
- análise de causa e prevenção;
- encerramento com evidência.

Não publicar detalhes exploráveis antes de correção coordenada.

## 10. Critérios de liberação

Uma versão só pode ser candidata a release quando:
- critérios de aceite e rastreabilidade estão completos;
- gates de CI passaram no commit exato;
- riscos críticos/altos foram corrigidos ou tratados formalmente;
- matriz ASVS aplicável foi atualizada;
- SBOM, hashes e proveniência estão disponíveis;
- migrations, backup e restore foram validados;
- smoke tests e homologação do ambiente-alvo foram executados;
- documentação, changelog e rollback correspondem ao artefato;
- responsável de release aprovou a promoção.

A aprovação dos checks não substitui homologação real, pentest independente ou certificação.

## 11. Qualidade e melhoria contínua

Registrar não conformidades, defeitos escapados, incidentes e falhas de processo. Cada ação corretiva deve indicar causa, contenção, correção, responsável, prazo e teste de eficácia. Revisar indicadores periodicamente e atualizar esta política por PR.

## 12. Referências

- ABNT NBR ISO 9001:2026: https://www.abntcatalogo.com.br/
- NIST SP 800-218 SSDF v1.1: https://csrc.nist.gov/pubs/sp/800/218/final
- OWASP ASVS 5.0.0: https://asvs.owasp.org/
