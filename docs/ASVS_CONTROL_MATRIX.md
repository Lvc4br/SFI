# Matriz inicial de aplicabilidade OWASP ASVS — SFI

**Referência:** OWASP ASVS 5.0.0  
**Alvo de projeto:** nível 2 para requisitos aplicáveis; controles selecionados de maior rigor para ativos e operações de maior risco.  
**Estado:** matriz inicial; não representa auditoria nem conformidade.

## Regras de manutenção

- Registrar o ID oficial ASVS e preservar a versão da referência.
- Justificar requisitos não aplicáveis.
- Associar cada requisito a componente, controle, teste, evidência e commit.
- Atualizar a matriz na mesma PR que introduz ou altera o controle.
- Não marcar como verificado apenas por existir implementação; anexar resultado reproduzível.
- Não copiar texto integral da norma. Consultar a fonte oficial.

## Matriz inicial

| Domínio | Escopo SFI | Evidência necessária | Estado |
|---|---|---|---|
| Arquitetura, ameaças e documentação | API, Web, Desktop, Worker | threat model e ADRs | A mapear |
| Autenticação | API e clientes | testes de login, MFA quando aplicável, brute force e recuperação | A mapear |
| Sessão | Web e Desktop | cookies, CSRF, expiração, revogação e testes de sessão | A mapear |
| Controle de acesso | Todos os endpoints e recursos | testes negativos de acesso cruzado e RLS | A mapear |
| Validação e codificação | API e Web | schemas, limites, testes de entrada malformada | A mapear |
| Criptografia | dados em trânsito/repouso e segredos | configuração TLS, gestão de chaves e rotação | A mapear |
| Tratamento de erros e logs | API, Worker, Web e Desktop | testes de redaction e ausência de dados sensíveis | A mapear |
| Proteção de dados | banco, exportações e documentos | inventário, retenção, acesso e exclusão | A mapear |
| Comunicação | API e serviços | TLS, CORS, CSRF, timeouts e rate limit | A mapear |
| Lógica de negócio | ledger, dívidas, metas, transferências | invariantes, idempotência, concorrência e estornos | A mapear |
| Arquivos e recursos | upload, parser e storage | testes de tipo, tamanho, isolamento e conteúdo malicioso | A mapear |
| APIs e serviços Web | FastAPI e integrações | testes de autorização, schema, abuso e contrato | A mapear |
| Configuração | ambientes e infraestrutura | revisão de headers, permissões, secrets e defaults | A mapear |
| Dependências | todos os artefatos | SCA, SBOM, licença e proveniência | A mapear |

## Fontes

- https://asvs.owasp.org/
- https://github.com/OWASP/ASVS

**Próxima etapa:** decompor cada domínio em IDs ASVS 5.0.0 aplicáveis e mapear os controles existentes no SFI com evidência, sem presumir aprovação.
