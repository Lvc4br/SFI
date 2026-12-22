# Governança de Engenharia de Software — SFI

**Versão:** 1.0  
**Estado:** proposta normativa do projeto; passa a orientar novas alterações após aprovação e integração.  
**Escopo:** Web, API, Worker, Desktop, serviços auxiliares, banco, infraestrutura como código, documentação e cadeia de distribuição.

## 1. Objetivo

Estabelecer um ciclo de vida repetível, auditável, seguro e sustentável, alinhado às práticas de engenharia de software adotadas em produtos profissionais. A governança deve acompanhar o produto desde a descoberta do requisito até operação, manutenção, descontinuação e eliminação segura dos dados.

Esta política é interna ao projeto SFI. Não declara certificação ISO, conformidade integral com NIST/OWASP nem aprovação para produção.

## 2. Referências normativas e técnicas

- **ABNT NBR ISO 9001:2026 — Sistemas de gestão da qualidade — Requisitos.** O Catálogo ABNT consultado registra publicação em 13/10/2026 e status “em vigor”. A norma trata do sistema de gestão da qualidade da organização; não é, isoladamente, um padrão técnico de segurança de software. A aplicabilidade ao SGQ de qualquer organização, a transição e a interpretação formal devem ser confirmadas com o responsável pelo SGQ e com cópia oficial controlada.
- **NIST SP 800-218, SSDF v1.1.** Práticas de desenvolvimento seguro integráveis ao ciclo de vida existente.
- **OWASP ASVS 5.0.0.** Requisitos verificáveis de segurança para aplicações Web e serviços. O nível e os requisitos aplicáveis devem ser definidos por risco e registrados em uma matriz de rastreabilidade.
- **Semantic Versioning 2.0.0**, Conventional Commits e GitHub Flow como convenções de versionamento e colaboração do projeto.
- **OWASP SAMM** e **CIS Software Supply Chain Security** podem ser usados como referências complementares de maturidade e cadeia de suprimentos, sem substituir os requisitos acima.

Referências oficiais:
- ABNT: https://www.abntcatalogo.com.br/ e https://landingpage.abnt.org.br/iso9001
- NIST SSDF: https://csrc.nist.gov/pubs/sp/800/218/final
- OWASP ASVS: https://asvs.owasp.org/
- Semantic Versioning: https://semver.org/
- Conventional Commits: https://www.conventionalcommits.org/

## 3. Princípios obrigatórios

1. Requisito, risco, implementação, teste e evidência devem ser rastreáveis.
2. Toda mudança deve ser revisável e reproduzível a partir do Git.
3. A segurança deve ser considerada desde o desenho, não somente no fim.
4. A integridade financeira e o isolamento entre usuários prevalecem sobre conveniência.
5. Falhas devem ser observáveis sem registrar segredos, conteúdo financeiro desnecessário ou dados pessoais.
6. Dependências, ferramentas, artefatos e versões devem ser identificáveis.
7. Não declarar concluído, seguro, compatível, homologado ou conforme sem evidência correspondente.
8. A aplicação deve permanecer funcional quando um recurso auxiliar opcional, inclusive Diagnostics, estiver indisponível.

## 4. Gestão de requisitos e mudanças

Cada funcionalidade relevante deve possuir:
- identificador estável (issue, requisito ou ADR);
- problema e usuário/ator afetado;
- comportamento esperado e critérios de aceite objetivos;
- regras de negócio e restrições;
- classificação de dados e requisitos de privacidade;
- análise de risco e impacto;
- componentes, APIs, tabelas e migrações afetados;
- plano de testes e evidências;
- estratégia de rollout, rollback e observabilidade.

Mudança de escopo após início deve ser registrada. Alterações em regras financeiras, autorização, schema, criptografia, sessão, importação fiscal ou infraestrutura exigem revisão de impacto específica.

## 5. Git, branches e commits

### 5.1 Branches

- `main`: linha principal; deve permanecer implantável em ambiente controlado.
- `feat/<slug>`: funcionalidade.
- `fix/<slug>`: correção.
- `docs/<slug>`: documentação e governança.
- `security/<slug>`: correção ou endurecimento de segurança.
- `release/<versão>`: preparação de release, quando necessária.
- `hotfix/<slug>`: correção urgente de versão liberada.

Trabalho deve ocorrer em branch própria. Não desenvolver diretamente em `main`. Não reescrever histórico compartilhado nem executar force-push, salvo procedimento excepcional aprovado e documentado.

### 5.2 Commits

Adotar Conventional Commits:
- `feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `perf:`, `build:`, `ci:`, `chore:`, `security:`.
- Usar escopo quando ajudar: `fix(api): ...`.
- Um commit deve representar uma alteração coerente, com mensagem no imperativo e sem incluir segredos ou artefatos locais.
- Mudança incompatível deve usar `!` e descrever `BREAKING CHANGE:` no corpo.

Commits pequenos facilitam revisão, bisect, rollback e auditoria. Squash merge é preferencial para PRs comuns, preservando contexto e referência da PR.

## 6. Pull requests e revisão

Toda alteração funcional ou de risco deve entrar por PR. A PR deve conter:
- objetivo e contexto;
- issue/requisito associado;
- resumo do comportamento anterior e novo;
- riscos, privacidade e segurança;
- migrações/compatibilidade;
- testes executados e resultados;
- screenshots ou evidências quando aplicável;
- estratégia de rollout/rollback;
- limitações conhecidas.

Revisão mínima:
- autor não deve aprovar sozinho sua própria mudança;
- revisão independente para autenticação, autorização, dados financeiros, RLS, criptografia, upload, parser, infraestrutura e pipeline de release;
- comentários bloqueadores devem ser resolvidos ou formalmente aceitos pelo responsável;
- PR não pode ser integrada com checks obrigatórios falhos ou pendentes;
- alterações de dependência, workflows e permissões devem ser revisadas como código de produção.

## 7. Qualidade de código e arquitetura

- Separar domínio, aplicação, infraestrutura e apresentação.
- Regras financeiras ficam no backend e usam Decimal/Numeric.
- Validar entrada na fronteira; não confiar em validação de interface.
- Erros são tipados, tratados e não expõem stack traces, tokens ou detalhes internos ao usuário.
- Evitar duplicação de regra de negócio e dependências circulares.
- APIs devem ter contratos versionados e compatibilidade documentada.
- Mudanças de banco devem usar migrations revisáveis, preferencialmente aditivas e com plano de reversão/compatibilidade.
- Não adicionar abstrações sem necessidade demonstrável; registrar decisões arquiteturais relevantes em ADR.
- Código morto, flags temporárias e TODOs críticos devem ter issue, responsável e condição de remoção.

## 8. Testes e evidências

Pirâmide mínima conforme risco:
- unitários para regras puras e cálculos;
- integração para banco, RLS, autenticação, filas e storage;
- contrato para API e eventos;
- E2E para jornadas críticas;
- segurança para autorização, isolamento, sessão, upload e dependências;
- desempenho e resiliência para limites e operações de alto impacto.

Para operações financeiras, testar valores-limite, arredondamento, concorrência, idempotência, retries, estorno, duplicidade, moedas e falha parcial. Testes devem incluir cenários negativos e de recuperação.

Um teste só é evidência quando registra versão/commit, ambiente, procedimento, resultado e limitações. Teste mockado não substitui validação contra serviço real; CI verde não equivale a homologação de campo.

## 9. Dependências e cadeia de suprimentos

- Fixar versões e manter lockfiles atualizados.
- Avaliar manutenção, licença, origem, vulnerabilidades e necessidade de cada dependência.
- Preferir dependências mantidas e versões suportadas.
- Executar análise automatizada de vulnerabilidades e licenças no pipeline.
- Gerar SBOM (CycloneDX ou SPDX) por release.
- Registrar proveniência dos artefatos e associá-los ao commit e workflow que os produziu.
- Proteger tokens de CI com menor privilégio, escopo mínimo e duração curta.
- Fixar actions de terceiros por SHA completo quando aplicável e revisar atualizações.
- Não executar scripts de dependências ou artefatos não confiáveis com credenciais de produção.
- Publicar hashes e, quando viável, assinar artefatos e releases.

## 10. Versionamento e releases

Usar SemVer:
- MAJOR: quebra incompatível de contrato público;
- MINOR: funcionalidade compatível;
- PATCH: correção compatível.

Antes de release:
1. definir versão e changelog;
2. confirmar PRs e commits incluídos;
3. executar todos os gates;
4. gerar SBOM e artefatos reproduzíveis;
5. verificar migrações, backup/restore e plano de rollback;
6. validar assinatura, hashes e proveniência;
7. executar smoke tests no ambiente-alvo;
8. aprovar release com responsável identificado;
9. publicar notas de versão, limitações e instruções de atualização.

Não reutilizar tag. Não promover artefato que não corresponda ao commit testado. Release candidate não é release de produção.

## 11. Operação, incidentes e manutenção

Manter runbooks de deploy, rollback, backup/restore, rotação de segredos, incidentes e recuperação. Vulnerabilidades devem ter severidade, prazo, responsável, mitigação e evidência de correção. Incidentes e não conformidades devem gerar análise de causa, ação corretiva e verificação de eficácia.

## 12. Critérios de exceção

Exceções devem ser explícitas, limitadas no tempo, aprovadas pelo responsável técnico, conter justificativa, risco residual, mitigação compensatória e issue de acompanhamento. Não se aceita exceção silenciosa para integridade financeira, segregação de usuários ou exposição de segredos.

## 13. Métricas de engenharia

Acompanhar tendências, sem transformar métricas em metas que incentivem atalhos:
- frequência de deploy e lead time;
- taxa de falha de mudanças e tempo de recuperação;
- defeitos escapados e reincidência;
- cobertura dos requisitos críticos por testes;
- vulnerabilidades por severidade e idade;
- dependências sem manutenção;
- tempo de correção de falhas de segurança;
- sucesso de backup/restore e rollback.

## 14. Estado de adoção

A existência desta política não significa que todos os controles já estejam implantados. Cada controle deve ser classificado como:
- **Definido:** regra documentada;
- **Implementado:** controle existe no repositório ou pipeline;
- **Verificado:** teste/evidência comprova funcionamento;
- **Operacional:** validado no ambiente real;
- **Aprovado:** responsável autorizado aceitou formalmente.

A matriz de adoção deve ser atualizada por PR e não pode promover controle de um estado ao seguinte sem evidência.
