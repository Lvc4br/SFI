# Auditoria de estado e prontidão de release — SFI

**Data:** 13/12/2026  
**Branch de referência:** main  
**Commit de referência:** 91206b6408449e8ca8bbb99e70c56b60c5385e07  
**Escopo:** estado integrado, PRs antigas, arquitetura, segurança, operação e critérios da V1.0.0.

> Esta auditoria distingue código presente na main, código apenas em PR e validação automatizada. CI verde não comprova, sozinha, operação real, segurança operacional ou homologação de usuário.

## 1. Resumo executivo

O SFI possui uma base Web/API substancial e módulos de finanças pessoais, compras, estoque, documentos fiscais, conciliação, economia e investimentos informativos. A main tem testes automatizados recentes aprovados, incluindo API, Web, Worker, parser PDF e sandbox PDF.

**Estado: desenvolvimento avançado; não está liberado como V1.0.0, beta público ou produção.**

Principais bloqueios:
- homologação operacional em staging;
- backup e restauração demonstrados de ponta a ponta;
- validação real do isolamento multiusuário com papel runtime;
- configuração de proxy confiável/rate limit no ambiente hospedado;
- SMTP, observabilidade, alertas e política de retenção/exclusão;
- conclusão do cliente Desktop online-first e Mobile, caso estejam no escopo da primeira release;
- auditoria de concorrência e consistência financeira;
- proteção da branch principal e processo de release/rollback.

## 2. Main e CI

Commit atual auditado: 91206b6408449e8ca8bbb99e70c56b60c5385e07.

Os oito check-runs da integração mais recente (#157) terminaram com sucesso:
- API;
- Worker;
- PDF Parser;
- PDF Sandbox;
- Web;
- análise Python/TypeScript.

Isso valida os workflows executados nesse commit, não substitui staging, teste manual, homologação Windows ou teste de recuperação.

A branch main foi consultada como protected=false. Antes de uma release, configurar proteção para exigir checks apropriados, impedir force-push e evitar integração sem revisão. Definir os nomes exatos dos checks obrigatórios e testar o fluxo de manutenção antes de ativar a regra.

## 3. Capacidades presentes na main

Com base na auditoria anterior e na inspeção do código/documentação atual:
- autenticação, sessão, proteção CSRF e gestão de refresh/revogação;
- contas, categorias, receitas, despesas, saldos, dashboard e histórico;
- orçamento, transferências, estornos e recorrências;
- cartões, compras parceladas, faturas e pagamentos;
- importação CSV e conciliação assistida;
- importação OFX integrada pela PR #126, com idempotência e revisão humana;
- ingestão de NF-e/NFC-e XML com revisão humana;
- listas de compras, catálogo, variantes, histórico de preços e estoque doméstico;
- indicadores econômicos e carteira informativa manual;
- endpoints e infraestrutura de jobs, resultados e revisão de extração PDF;
- upload de extrato PDF protegido por feature flag.

### Limites importantes
- O SFI não movimenta dinheiro nem executa ordens em corretoras.
- Sugestões e importações bancárias devem permanecer pendentes até revisão/confirmação humana.
- Não há provedor de cotação externa aprovado para produção.
- OCR/PDF escaneado, layouts bancários específicos e outros formatos fiscais não devem ser considerados completos sem implementação e homologação.
- A presença de endpoints de PDF não significa que o fluxo completo esteja habilitado ou aprovado.

## 4. Importação PDF — estado de segurança

A PR #154 foi integrada à main. O endpoint de upload exige SFI_PDF_IMPORT_ENABLED=true; o padrão é false. Sem habilitação, o upload responde 404. A flag não deve ser ativada antes de storage privado, lifecycle/expiração, limpeza de órfãos, worker/sandbox e revisão de segurança estarem aprovados.

A PR #151 transplantou componentes de interface de revisão para a main. As PRs antigas #144 e #146 foram fechadas como supersedidas, mantendo suas branches preservadas. A implementação de upload/extração privada já está na main pelas integrações #149/#154. O recurso de extração de candidatos foi portado seletivamente para a PR #157, baseada na main atual; a primeira CI apontou falha de lint por import ausente/ordem, corrigida no head subsequente, cuja nova CI ainda precisa ser concluída. Não ativar o upload antes da homologação do storage privado, lifecycle, limpeza de órfãos e fluxo completo.

## 5. PRs antigas e arquitetura

### PR #16 — MVP Web inicial
Fechada como supersedida. Comparação atual: 85 commits exclusivos, 414 commits atrás de main, diff de 29 arquivos. A main evoluiu além desse recorte. A branch continua preservada; não houve exclusão de commits.

### PR #17 — pivot Desktop local-first
Fechada por incompatibilidade com a arquitetura vigente. A branch antiga implementa pivot local-first com SQLite como fonte de verdade/sidecar. A arquitetura documentada na main define Neon PostgreSQL como fonte central, API FastAPI como autoridade e Desktop online-first com armazenamento offline isolado e sincronização explícita. A PR tinha CI verde no seu próprio head, mas isso não demonstra compatibilidade com a main atual.

Comparação atual: 855 commits exclusivos no ramo antigo, 414 commits atrás de main, diff de 169 arquivos. A branch permanece preservada. Componentes compatíveis (UI, instalador, hardening) podem ser portados individualmente em PRs novas, após adaptação aos contratos atuais de API, sessão, CSRF e sincronização.

### PR #18
Marcada como merged na cadeia antiga. Sua integração histórica não altera a decisão arquitetural acima.

### Atualização de status — 13/12/2026
As PRs #16 e #17 foram fechadas como supersedidas/incompatíveis, preservando as branches. A PR #155 integrou esta auditoria documental e #159 atualizou o status. A PR #157 foi integrada após CI completa. A PR #158 integrou testes PostgreSQL de isolamento entre tenants e rate limit concorrente. As issues #21 (reconciliação da cadeia antiga), #30 (arquivamento de conta não existente no modelo atual), #37 (visão ajustada de estornos) e #39 (semântica histórica/ajustada e testes entre meses) foram encerradas com justificativas registradas. A issue #35 permanece aberta: pagamento de fatura usa `FOR UPDATE`, mas falta teste concorrente PostgreSQL com chaves distintas. A issue #156 registra a necessidade de proteção da branch main, ainda sem ruleset ativo.

### PR #126 — OFX
Integrada à main. A falha de timezone descrita em auditoria anterior foi resolvida antes do merge. A importação mantém os lançamentos pendentes para conciliação humana e não altera automaticamente o ledger/saldo.

## 6. Pendências financeiras e de segurança

Priorizar:
1. Testes de isolamento real entre dois tenants usando PostgreSQL e papel sfi_runtime sem BYPASSRLS (issue #46 concluída na PR #158; repetir também em staging).
2. Testes operacionais de rate limit, cadeia de proxies, headers malformados e concorrência (testes automatizados integrados; validação de CIDRs/edge em staging ainda aberta na issue #47).
3. Concorrência/idempotência em pagamentos de faturas, transferências, recorrências e estornos.
4. Consistência temporal dos estornos em resumos e relatórios históricos.
5. Equivalência do cálculo de saldo entre consulta, arquivamento e lançamentos.
6. Validação de timezone, moeda, precisão Decimal e limites de período.
7. Testes de restauração e backup íntegro antes de migrations.

Não tratar testes sequenciais SQLite como prova de concorrência PostgreSQL. Não aplicar migrations em Neon de produção durante esta fase de auditoria.

## 7. Operação e plataformas

### Web/API
- Criar staging reproduzível com segredos fora do repositório.
- Executar API hospedada com papel de privilégio mínimo.
- Validar TLS, CORS, CSP, proxy confiável e rate limit.
- Configurar SMTP real e testar recuperação de senha.
- Adicionar observabilidade, logs redigidos, alertas e runbook de incidentes.

### Desktop
A arquitetura alvo é Desktop online-first compatível com a API central. Falta cliente empacotado e homologado contra autenticação real (cookies, CSRF, refresh, logout, revogação), atualização segura, assinatura, armazenamento offline e sincronização sem sobrescrita silenciosa.

### Mobile
Se incluído na promessa da V1.0.0, faltam cliente, armazenamento seguro, autenticação, sincronização e testes reais. Caso não seja possível homologar, excluir explicitamente Mobile do escopo da V1.0.0.

## 8. Critérios mínimos de V1.0.0

- [ ] Escopo da release por plataforma definido e documentado.
- [ ] Todas as jornadas essenciais incluídas têm critérios de aceite e testes.
- [ ] Nenhum bug crítico/alto conhecido em autenticação, isolamento, dinheiro, importação ou recuperação.
- [ ] Testes PostgreSQL/RLS com papel runtime e dois usuários aprovados.
- [ ] Rate limit e proxy confiável validados no ambiente real.
- [ ] Staging reproduzível e smoke tests aprovados.
- [ ] Backup e restauração demonstrados, com integridade verificada.
- [ ] SMTP, observabilidade, alertas, logs redigidos e runbook validados.
- [ ] Políticas de retenção, exportação e exclusão testadas.
- [ ] Desktop/Mobile homologados se estiverem no escopo anunciado.
- [ ] Acessibilidade, desempenho, segurança e documentação revisados.
- [ ] Release assinada, atualização/rollback e suporte documentados.
- [ ] Branch principal protegida e workflow de release testado.

## 9. Decisão de execução

O caminho de menor risco não é mesclar branches antigas em bloco. É manter a arquitetura vigente da main, fechar os bloqueios P0, portar seletivamente correções exclusivas com testes atuais e homologar o produto integrado.

Nenhum deploy, seed, migration em produção ou operação com dados financeiros reais foi executado nesta auditoria.


## 10. Atualização após integração da PR #157 — 13/12/2026

- Main: `016ffe47c23622620054d71d482e1ae29f296196`.
- PR #157 integrada com 8/8 checks relevantes aprovados; nenhum dado real, Neon ou produção foi alterado.
- Exportação de privacidade passou a incluir `bank_statement_imports`, `bank_statement_entries`, `worker_jobs` e `private_objects`, removendo campos internos sensíveis (`payload`, `object_key`, `lease_token`, `idempotency_key`, `request_hash`).
- Importação PDF permanece dependente de revisão humana e da flag `SFI_PDF_IMPORT_ENABLED`, desabilitada por padrão.
- Issues #21 e #37 encerradas; #39, #47 e #156 continuam abertas por validação temporal/operacional e proteção administrativa.
- A release V1.0.0 continua bloqueada por staging/homologação, backup/restore demonstrados, SMTP/observabilidade, validação de proxy/CIDRs e decisão/homologação de Desktop/Mobile. A CI verde não substitui esses gates.


## 11. Atualização de homologação e auditoria complementar — 13/12/2026

- Main: `91206b6408449e8ca8bbb99e70c56b60c5385e07` (PR #161 integrada).
- PR #161 adicionou teste PostgreSQL/SQLite da semântica de estornos entre meses: histórico por data de ocorrência e visão ajustada, incluindo categorias, timezone America/Sao_Paulo e saldo da conta. CI: 8/8 checks aprovados.
- Issue #39 encerrada após cobertura entre períodos; issue #30 encerrada como não aplicável porque o modelo atual não tem arquivamento de contas (há exclusão protegida por FKs e validação de histórico).
- Issue #35: o pagamento de fatura já bloqueia a linha da fatura com `FOR UPDATE`; continua pendente teste com duas sessões PostgreSQL e chaves de idempotência distintas.
- Vercel: foi localizado `sfi-dashboard-preview`, mas o projeto não tem repositório Git associado e seu último deployment está marcado como `production`; não foi encontrado preview deployment. Portanto, não é staging homologável. Nenhuma configuração foi alterada.
- `main` segue sem proteção (`protected=false`); o conector disponível não tem permissão administrativa para criar ruleset/branch protection (issue #156).
- Não foi executado deploy, nem criada branch Neon, nem aplicado migration em produção.


## 12. Atualização de execução contínua — 13/12/2026

- Main no início desta etapa: `86411d9cd4c1681425e0b0b109b4b923a360a2b3`.
- PR #164 integrada com 8/8 checks aprovados: cobertura de orçamentos separa BRL/USD e valida over-limit com Decimal (125.00%, remaining negativo). Issue #33 encerrada. Limites timezone e exclusão de despesas revertidas já tinham regressões.
- PR #163 aberta para testes PostgreSQL concorrentes de transfer reversal com chaves diferentes, criação idempotente de recorrência e pagamento de fatura sem overpayment. Primeira execução encontrou apenas erros de asserção nos testes (as pernas compensatórias têm descrições/foreign keys distintas); asserções corrigidas no commit `c52405501df114fd33fd457bfa0bfface939cb51`. A nova execução da CI está em andamento; issues #29/#32/#35 permanecem abertas até resultado verde e merge.
- A lógica de produção correspondente já está presente na main: reversão captura `IntegrityError` e retorna conflito; recorrência trata chave concorrente (payload igual retorna 200 idempotente); pagamento de fatura adquire `SELECT FOR UPDATE` antes de recalcular o saldo.
- PRs antigas #28, #31 e #36 foram encerradas como supersedidas pela implementação já existente na main; branches preservadas. As provas de concorrência continuam pendentes na PR #163.
- Desktop: PR #25 recebeu correção para evitar snapshot pré-migration redundante quando o banco já está na head Alembic. Estados desconhecidos, múltiplas revisões ou múltiplas heads bloqueiam o startup. PR #26 recebeu testes para essas condições; ainda aguardam CI integrada/homologação da cadeia Desktop. Issue #24 permanece aberta para instalação, restore e upgrade reais em Windows.
- PR #164 cobre currency isolation e over-limit. Categoria não tem arquivamento no modelo atual e sua exclusão é restrita por FK enquanto referenciada.
- A auditoria F0 (#23) permanece aberta: reconciliação/importação, dívidas/investimentos, property-based e consistência integral de relatórios ainda precisam de revisão dirigida.
- Pendências externas sem acesso suficiente nesta sessão: criar ruleset de proteção em `main` (issue #156), conectar/configurar staging real com variáveis e SMTP aprovados, definir CIDRs reais do edge/proxy e executar backup/restore em ambiente homologável. Não foi feita alteração de produção, Neon ou secrets.


## 13. Fechamento dos testes financeiros e runbook de staging — 13/12/2026

- Main: `f533a6f40013f69b472ecd3f243c50b630b5ea4e` para a integração financeira; PR #166 adicionou o runbook operacional.
- PR #163 integrada com 8/8 checks aprovados: testes concorrentes PostgreSQL para estorno de transferência com chaves distintas (201/409 e duas compensações atômicas), recorrência idempotente concorrente (201/200 e uma linha), pagamento de fatura concorrente (201/422, sem overpayment, sem HTTP 500, saldo e duas pernas contábeis consistentes).
- Issues #29, #32 e #35 encerradas com evidência da PR #163. Issue #33 encerrada pela PR #164 (8/8 checks): isolamento BRL/USD e over-limit com Decimal.
- PRs #28/#31/#36 encerradas como supersedidas porque a lógica correspondente já estava na main; branches preservadas. PR #26 encerrada após portar seus testes para a branch da PR #25.
- PR #166 integrada com 8/8 checks: `docs/STAGING_HOMOLOGATION_RUNBOOK.md` especifica variáveis, isolamento de recursos, proxy/CIDRs, SMTP sandbox, storage, backup/restore e critérios de promoção.
- Auditoria financeira F0 (#23) segue aberta para fechar a revisão completa do domínio e decidir se property-based testing será adotado; a cobertura determinística de concorrência e os principais fluxos financeiros foi ampliada.
- Desktop: PR #25 contém snapshot pré-migration, skip quando banco já está na head e fail-closed para estados Alembic desconhecidos/múltiplos; testes de falha, retenção e decisão pré-migration foram consolidados na branch. CI Desktop Windows está em execução; instalação/restore/upgrade em máquina real continuam exigindo homologação.
- Bloqueios não executáveis sem infraestrutura/permissão: staging real com secrets/SMTP/banco/storage isolados (#47), CIDRs oficiais do provedor, ruleset de `main` (#156) e homologação Desktop em Windows de destino (#22/#24).
- Nenhuma alteração foi feita em produção, Neon ou secrets; nenhuma release V1.0.0 foi publicada.


## 14. Fechamento F0 e validação Windows Desktop — 13/12/2026

- Main: `c8c6b0b390f5d8b7869663dc2c1e5a802357bc3d` após PR #168.
- PR #168 integrada com 8/8 checks: Hypothesis gera valores em centavos, cria despesa e estorno e confirma que o saldo retorna ao valor inicial. Issue #23 encerrada após revisão de testes de finanças, reconciliação CSV/OFX/XLSX/PDF, patrimônio/dívidas, investimentos/XIRR/IPCA, relatórios, timezone, RLS e concorrência.
- Issues financeiras fechadas nesta sequência: #23, #29, #32, #33 e #35; #39 e #37 já haviam sido fechadas anteriormente.
- Desktop: a execução Windows #49156431041 passou no build do sidecar, smoke test e suíte `test_desktop_runtime.py`, incluindo snapshot safety e skip quando banco já está na Alembic head. O build NSIS/MSI ainda estava em andamento no último acompanhamento.
- A execução Windows anterior encontrou WinError 32 por handles SQLite abertos; correção aplicada com `contextlib.closing` e os testes subsequentes passaram.
- PR #25 permanece draft e encadeada sobre base antiga `fix/backup-automation-dpapi-integrity`; não foi mesclada porque o runtime usa SQLite local e precisa de reconciliação arquitetural com a main online-first/PostgreSQL. Issue #27 não deve ser encerrada como funcionalidade entregue na main até essa decisão/portabilidade.
- Staging permanece bloqueado: tentativa Vercel de criar projeto Git-linked falhou porque a integração GitHub não está instalada na equipe. Runbook `docs/STAGING_HOMOLOGATION_RUNBOOK.md` e instruções de branch ruleset foram integrados pelas PRs #166 e #169.
- `main` ainda sem ruleset e sem staging; backup/restore operacional, SMTP sandbox, proxy/CIDRs e homologação de máquina Windows de destino não foram demonstrados. Não houve deploy ou alteração de produção.


## 15. Estado consolidado após execução contínua — 13/12/2026

- Main: `f751043011ffca664c2f549645e346b4a15b3eae`.
- Integrações recentes: #157 PDF assistido; #160/#162/#165/#166/#167/#169/#170 documentação/runbook; #161 estornos entre períodos; #163 concorrência financeira; #164 orçamento por moeda; #168 property-based ledger; #171 upgrades GitHub Actions/Node 24. As PRs de código recentes passaram nos checks correspondentes antes do merge.
- Issues financeiras #23/#29/#32/#33/#35 e #37/#39 encerradas com evidência de teste. Auditoria F0 automatizada concluída.
- CI actions: checkout v7, setup-python v7, setup-node v7, CodeQL v4; pnpm v6 já estava na main. PR #171 passou 8/8 checks.
- PRs antigas #18/#19/#20/#38/#40 e #28/#31/#36 encerradas como incompatíveis/supersedidas; branches preservadas. PRs #64–69 encerradas como expansões pós-V1.0.0 (inventário fiscal, indicadores, IA, PWA, textos legais e relatórios), branches preservadas. PRs #49–52/#80 encerradas após atualização consolidada #171.
- Desktop: PR #25 continua draft e encadeada em base antiga; Windows CI #49156431041 passou sidecar, smoke test, testes de runtime/snapshot e build NSIS/MSI, com artefato `SFI-Windows` de 129 MB disponível até 27/12/2026. Não houve instalação/restore em máquina de destino e a arquitetura SQLite local ainda precisa ser reconciliada com main online-first. Issues #22/#24/#27 abertas.
- Vercel: tentativa de criar projeto Git-linked de staging falhou porque a integração GitHub não está instalada no team. Runbook está integrado, mas staging real não existe. Issue #47 aberta.
- `main` continua sem ruleset (`protected=false`); instruções foram documentadas, mas a permissão administrativa não está disponível nesta conexão. Issue #156 aberta.
- Dependências: PR #57 foi integrada (8/8 checks); PRs #54 (TypeScript 7), #81 (plugin React 6) e #147 (Vite 8) foram encerradas sem merge por serem mudanças major/compatibilidade e ficaram adiadas. PR #55 foi substituída pela #174, que reaplica o intervalo pytest sobre a main atual; PR #173 foi fechada após a sincronização da branch. Branches históricas preservadas.
- Nenhum deploy, migration ou alteração de dados reais/Neon foi executado. Não foi publicada V1.0.0; os gates operacionais externos permanecem.


## 16. Atualização após consolidação documental — 13/12/2026

- Main atual após PR #172: `1cd148f3907ad79393ca51d61192e34c0cf6392a`.
- PR #172 integrada com 8/8 checks: auditoria de release consolidada, com pendências externas e trabalho Desktop claramente separados de funcionalidades já integradas.
- PR #174 aberta para ampliar a faixa de desenvolvimento do pytest para `>=8.3,<10.0`; foi transplantada sobre a main atual. Aguardar todos os checks antes de integrar.
- PR #57 foi integrada (tipos React 19.3.3). PR #54/#81/#147 foram encerradas sem merge por envolverem mudanças major de ferramentas/compatibilidade, adiadas para pós-release. PR #55 foi substituída por #174; PR #173 foi encerrada após sincronização.
- Issues ainda abertas: #156 (ruleset de main, requer permissão administrativa), #47 (staging real, proxy/CIDRs e SMTP), #22/#24/#27 (homologação e arquitetura Desktop). Nenhuma delas pode ser declarada concluída com base apenas em CI.
- Nenhum staging foi provisionado, nenhum deployment de produção foi feito, nenhum banco/secret real foi alterado e nenhuma release V1.0.0 foi publicada.


## 17. Verificação posterior à integração da PR #174 — 13/12/2026

**Commit de referência:** `150bb3849913ea02d3615e246921767ba861f16b`  
**Branch:** `main`

### CI e análise estática
Todos os seis checks associados ao commit de referência terminaram com sucesso:
- API — success;
- Web — success;
- Worker — success;
- PDF Parser — success;
- PDF Sandbox — success;
- Analyze Python and TypeScript — success.

O workflow CodeQL também terminou com conclusão `success`. Execuções:
- CI: https://github.com/Lvc4br/SFI/actions/runs/49159139294
- CodeQL: https://github.com/Lvc4br/SFI/actions/runs/49159139293

Isso confirma a validação automatizada do commit atual. Não comprova staging, produção, restore real, instalação em máquina Windows de destino nem aprovação operacional.

### Integrações e PRs
- PR #174 foi integrada à main após 8/8 checks aprovados. Atualizou a faixa de pytest de desenvolvimento para `>=8.3,<10.0` e atualizou este relatório.
- PR #172 e as atualizações anteriores já estão incorporadas conforme o histórico das seções anteriores.
- A única PR aberta identificada nesta verificação é a #25, em Draft: https://github.com/Lvc4br/SFI/pull/25.
- PR #25 continua apontando para a base `fix/backup-automation-dpapi-integrity`, não diretamente para `main`. A implementação proposta protege o SQLite local experimental com snapshot pré-migration, mas esse caminho não deve ser incorporado automaticamente ao produto online-first/PostgreSQL. A cópia de snapshot descrita na PR não é criptografada e ainda não há prova de instalação, upgrade e restore em máquina Windows de destino. Manter Draft até revisão arquitetural, portabilidade seletiva se aplicável e homologação explícita.

### Pendências abertas confirmadas
- #156 — ruleset/branch protection da main. Continua sem proteção; a conexão disponível não possui escrita administrativa para configurar o ruleset.
- #47 — staging, CIDRs oficiais do proxy/edge, comportamento de forwarded headers e SMTP. Os valores dependem do provedor e do ambiente final; não inventar CIDRs nem testar em produção.
- #22 — homologação Desktop em Windows real com dados sintéticos, incluindo instalação, backup criptografado, restore, upgrade e desinstalação.
- #24 e #27 — segurança de backup e política de snapshots do Desktop; dependem da decisão arquitetural sobre o cliente local e de testes reais.

### Decisão de release
- Nenhuma release foi publicada; V1.0.0 continua bloqueada pelos gates operacionais acima.
- Nenhum deploy de produção, migration no Neon, alteração de secrets ou operação com dados financeiros reais foi executado.
- O artefato Windows do workflow #49156431041 é evidência de build/CI, não homologação de instalação ou recuperação.

### Próximas ações permitidas sem credenciais externas
1. Manter main sem alterações diretas e usar PRs com checks obrigatórios quando o ruleset estiver disponível.
2. Revisar/decidir a arquitetura da PR #25 sem mesclá-la por conveniência.
3. Preparar ambiente isolado de staging, credenciais de teste e dados sintéticos; só executar testes dependentes do provedor após provisionamento autorizado.
4. Executar a homologação Windows de destino e anexar evidências redigidas antes de fechar #22/#24/#27.
5. Publicar V1.0.0 somente após todos os gates acima serem demonstrados.


## 18. Verificação pós-PR #178 — 13/12/2026

**Commit de referência:** `7fb0821057821890d44fb696f6035dbcfb82b560`  
**Branch:** `main`

### CI e segurança automatizada

A execução pós-merge terminou com sucesso:
- CI: https://github.com/Lvc4br/SFI/actions/runs/49170831919 — success.
- CodeQL: https://github.com/Lvc4br/SFI/actions/runs/49170831957 — success.

A CI executou os jobs API (Ruff, pytest, migrations PostgreSQL, provisionamento de papéis de menor privilégio e verificação RLS), Web, Worker, PDF Parser e PDF Sandbox. A PR #178 também passou Browser Session E2E e CodeQL antes da integração.

### PR #178 — cotações externas manual-first

- Integrada por squash no commit de referência acima.
- `persist_quote_observation` armazena observações externas sem modificar `InvestmentPosition`, `PatrimonyItem` ou avaliações manuais.
- Teste de regressão verifica que observação classificada como válida não altera preço, data, fonte ou timestamp da avaliação manual.
- Documentação da fase 7.6 e do contrato de adaptadores foi atualizada: promoção futura depende de confirmação explícita e auditável, ainda não implementada.
- Nenhum provedor externo foi aprovado ou habilitado; `SFI_QUOTE_ADAPTER_MODE` deve permanecer `disabled` em produção.

### Estado das PRs e issues abertas

- A única PR aberta identificada é #25, Draft, baseada em `fix/backup-automation-dpapi-integrity`, não em `main`. Não integrar a cadeia SQLite antiga em bloco: a arquitetura online-first/PostgreSQL continua sendo a referência. A proposta de snapshot é código experimental e não prova instalação, upgrade e restauração em Windows real.
- Issues abertas confirmadas: #22 (homologação Desktop), #24 (backup SQLite), #27 (política de snapshots Desktop), #47 (staging/proxy/rate limit) e #156 (proteção de `main`).
- A proteção de `main` continua sem configuração administrativa demonstrada. O conector atual não possui permissão administrativa para criar ruleset.
- A issue #47 permanece bloqueada por staging real, CIDRs oficiais do edge/proxy e validação operacional. A tentativa anterior de provisionar staging Vercel falhou porque a integração GitHub não está instalada no time.
- A homologação Desktop depende de máquina Windows de destino e dados sintéticos. O build automatizado não equivale a instalação/upgrade/restore real.

### Critérios de release ainda não satisfeitos

- Staging reproduzível com banco, storage, SMTP e secrets segregados.
- API hospedada executando com `sfi_runtime` e isolamento multi-tenant validado no ambiente.
- Proxy confiável, CIDRs oficiais e rate limit testados no edge real.
- Backup e restauração demonstrados em ambiente isolado.
- SMTP, observabilidade, alertas, retenção e recuperação operacional homologados.
- Decisão explícita sobre escopo e homologação Desktop/Mobile.
- Ruleset da branch `main` ativo e testado.

Nenhum deploy, migration em produção, alteração de secrets, alteração de dados financeiros reais ou publicação de release foi executado. A V1.0.0 continua bloqueada pelos gates operacionais acima.


## 19. Verificação pós-PR #180 — exportação de dados — 13/12/2026

**Commit de referência:** `4cfdad42acc67fcf22b641a1f825ef16074f374c`  
**Branch:** `main`

### Exportação de dados pessoais

- PR #180 integrada por squash.
- O endpoint autenticado `GET /api/v1/privacy/export` agora retorna schema `1.1` e inclui registros de cartões/faturas, dívidas/pagamentos, metas/contribuições, patrimônio, posições/eventos/avaliações de investimentos, mapeamentos e observações de cotações, catálogo, despensa, listas, documentos fiscais, extratos, jobs e metadados de objetos privados.
- Todas as coleções são consultadas por `user_id`; a ordenação usa as colunas reais da chave primária, inclusive para modelos com chave composta.
- Campos internos de idempotência, lease, payload de fila, hashes de requisição/arquivos e chave opaca de storage permanecem excluídos. O perfil inclui timestamps de criação/atualização, sem exportar o token_version. Tokens de autenticação/recuperação e buckets de rate limit não fazem parte do arquivo.
- Testes verificam versão, dados financeiros, isolamento entre usuários, coleções previstas, ausência de campos sensíveis, exclusão de metadados internos de fila/storage e cabeçalho Cache-Control: no-store.
- A exclusão de conta e a política de retenção continuam pendentes de decisão jurídica/operacional.

### Checks da PR #180

Todos os checks da PR terminaram com sucesso antes do merge:
- CI: https://github.com/Lvc4br/SFI/actions/runs/49171870692 — success (API, Web, Worker, PDF Parser e PDF Sandbox).
- Browser Session E2E: https://github.com/Lvc4br/SFI/actions/runs/49171870660 — success.
- CodeQL: https://github.com/Lvc4br/SFI/actions/runs/49171870666 — success.

As execuções pós-merge do commit `4cfdad42acc67fcf22b641a1f825ef16074f374c` foram iniciadas:
- CI: https://github.com/Lvc4br/SFI/actions/runs/49172338279.
- CodeQL: https://github.com/Lvc4br/SFI/actions/runs/49172338247.

### Estado após a integração

A única PR aberta identificada continua sendo #25, Draft e baseada em branch experimental SQLite, não em `main`. As issues externas #22, #24, #27, #47 e #156 permanecem abertas. Não houve deploy, alteração de Neon/produção, alteração de secrets ou publicação de release.

A V1.0.0 continua bloqueada pela ausência de staging e homologação operacional, proteção administrativa de `main`, validação de proxy/edge, SMTP real e testes reais de backup/restore/instalação Desktop.


## 20. Verificação pós-PRs #181 e #182 — 13/12/2026

**Commit de referência:** `d0c5268bd86e4cd039a24c2b6d778b436d6bb40b`  
**Branch:** `main`

### Exportação e privacidade — PR #181

- Atualiza a auditoria e a matriz de prontidão para o schema de exportação 1.1.
- O perfil exportado inclui `created_at` e `updated_at`, mas não expõe `password_hash` ou `token_version`.
- A serialização exclui payloads de fila, chaves de idempotência, leases, hashes internos de requisição/arquivos e chaves opacas de armazenamento.
- Testes verificam exclusão desses campos, `Cache-Control: no-store`, versão do schema e isolamento por usuário.
- CI, Browser Session E2E e CodeQL passaram no head final da PR #181 antes do merge.

### Rate limiting — PR #182

- Adiciona teste de regressão para a limpeza de buckets expirados.
- O teste executa a função real `enforce_rate_limit` contra SQLite em memória, verifica remoção do bucket expirado e preservação da janela atual.
- CI (incluindo API, migrações PostgreSQL, papéis de menor privilégio e RLS), Browser Session E2E e CodeQL passaram antes do merge.
- No PostgreSQL, a limpeza continua protegida por advisory transaction lock e usa o índice de `expires_at`.
- O teste automatizado não substitui métricas/custo e validação de proxy/edge em staging.

### Checks pós-merge e estado operacional

Execuções pós-merge do commit de referência:
- CI: https://github.com/Lvc4br/SFI/actions/runs/49173284659.
- CodeQL: https://github.com/Lvc4br/SFI/actions/runs/49173284677.

No snapshot do merge da PR #182, a única PR aberta era #25, Draft, na cadeia experimental SQLite e fora da base `main`. Após esse snapshot, as PRs #184 (teste PostgreSQL de limpeza) e #185 (runbook Vercel) também foram integradas. Issues abertas: #22, #24, #27, #47 e #156.

A V1.0.0 permanece bloqueada por staging e hospedagem não homologados, CIDRs/proxy oficiais, SMTP real, proteção administrativa da branch principal e homologação Desktop/backup/restore em Windows real. Nenhum ambiente de produção ou dado financeiro real foi alterado.


## 21. Verificação pós-PRs #184 e #185 — 13/12/2026

**Commit de referência:** `d6b1b7a3527f77ef7cc1e2b0945340e4995a6d73`  
**Branch:** `main`

### Rate limit PostgreSQL — PR #184

- Adicionado teste de regressão PostgreSQL para limpeza de buckets expirados.
- O teste executa `enforce_rate_limit` com o papel runtime da CI, incluindo o caminho de advisory transaction lock.
- Confirma que o bucket expirado é removido e o bucket da janela atual permanece.
- CI, Browser Session E2E e CodeQL passaram na PR antes do merge.
- PR #182 já havia adicionado a cobertura SQLite equivalente.
- A limpeza está coberta em ambos os dialetos; staging ainda precisa confirmar volume, custo e comportamento do proxy/edge.

### Runbook Vercel — PR #185

- Documentado o bloqueio de integração GitHub do Vercel para o repositório SFI.
- Runbook agora exige autorização da integração, vínculo Git do repositório, Preview ligado ao SHA da PR e isolamento de API, Neon, storage, SMTP e secrets.
- CI, Browser Session E2E e CodeQL passaram antes do merge.
- Nenhum projeto Vercel ou deployment foi criado nesta execução.

### Estado após as integrações

- PRs #180, #181, #182, #183, #184 e #185 integradas.
- Única PR aberta: #25, Draft, branch experimental SQLite baseada fora da main.
- Issues abertas: #22 (homologação Desktop), #24 (backup SQLite), #27 (snapshots Desktop), #47 (proxy/staging) e #156 (proteção de main).
- A V1.0.0 continua bloqueada por homologação operacional externa e decisão/validação Desktop.
- Nenhum deploy, migration em produção, alteração de secrets, alteração de dados financeiros reais ou publicação de release foi executado.
