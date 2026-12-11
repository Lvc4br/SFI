# Auditoria de estado do projeto SFI

**Data da auditoria:** 11/12/2026  
**Repositório:** [Lvc4br/SFI](https://github.com/Lvc4br/SFI)  
**Branch de referência:** `main`  
**Commit de referência:** `66f9668855e7bdf787e8dbfa366c106fba9c0e1e`  
**Objetivo:** registrar o estado verificável do produto, distinguir código integrado de trabalho em PR e organizar os bloqueios para uma versão 1.0.0.

> Esta auditoria é um retrato do repositório e dos resultados do GitHub Actions consultados em 11/12/2026. “Integrado” significa presente na `main`; não significa, por si só, homologado em ambiente real ou pronto para produção.

## 1. Resumo executivo

O SFI possui um núcleo financeiro Web/API substancial, com autenticação por sessão, contas, categorias, movimentações, saldos, orçamentos, transferências, estornos, recorrências, projeção de fluxo de caixa, histórico filtrável, cartões/faturas, conciliação bancária assistida, documentos fiscais XML, listas de compras, catálogo, estoque, indicadores econômicos e módulos informativos de investimentos.

O projeto **não está pronto para beta público nem para produção**. Ainda faltam homologação operacional, backup/restauração comprovados, ambiente de staging, SMTP real, políticas completas de exclusão/retenção, operação hospedada com privilégios mínimos, e clientes Desktop/Mobile integrados e testados. A cobertura funcional de alguns módulos também permanece incompleta.

A prioridade imediata é estabilizar a conciliação bancária (PR #126), consolidar as pendências operacionais e fazer a auditoria das PRs antigas/empilhadas antes de decidir o que reaproveitar. A meta de SFI v1.0.0 em janeiro de 2027 deve ser tratada como **meta agressiva condicionada a critérios de saída**, não como data garantida.

## 2. Estado da branch principal

A `main` auditada aponta para `66f9668855e7bdf787e8dbfa366c106fba9c0e1e` (PR #125, atualização do README). A PR #125 está fechada e integrada.

### Capacidades presentes na main

- Web React + TypeScript e API Python/FastAPI.
- Autenticação com cookies de sessão HttpOnly, proteção CSRF, renovação coordenada e controles de origem/CORS.
- Contas, categorias, receitas/despesas, saldos, dashboard, histórico, filtros e exportação.
- Orçamentos, transferências, estornos auditáveis, recorrências e projeção de fluxo de caixa.
- Cartões, compras parceladas, faturas e pagamentos.
- Importação CSV e conciliação bancária assistida por CSV, com revisão/vínculo humano.
- Ingestão de NF-e/NFC-e XML com revisão humana e confirmação idempotente.
- Listas de compras, catálogo/variantes, histórico de preços, despensa/estoque, validade, consumo e devoluções fiscais dentro das regras implementadas.
- Indicadores oficiais consultados no SGS/BCB (Selic, IPCA e IGP-M).
- Carteira informativa manual, ledger de eventos e análises de desempenho nominal/real, com proveniência e limitações de cotação.
- Migration de observações de cotações de investimento (0036) presente na main; isso não significa que exista provedor externo aprovado/ativo.
- Contrato arquitetural de integração Desktop e testes de compatibilidade de sessão incorporados pela PR #122. Isso **não** equivale a um aplicativo Desktop pronto.
- README atualizado pela PR #125 para refletir o estado e as limitações.

### Banco e segurança

- PostgreSQL/Neon é o banco central; SQLite não substitui o modelo PostgreSQL nem suas garantias de RLS.
- O Neon de desenvolvimento isolado `sfi-development/development` foi reportado como aplicado até `0013_rate_limit_buckets`, com RLS e papel `sfi_runtime` provisionados.
- A main avançou até a migration `0036_quote_observations`; migrations posteriores a 0013 são verificadas em CI/bancos descartáveis, mas não devem ser consideradas aplicadas no Neon só por passarem na CI.
- Testes PostgreSQL/RLS, Browser Session E2E e CodeQL passaram em commits de integração anteriores. A CI de uma PR específica pode falhar sem invalidar automaticamente a main.
- Não foram executados deploy, seed ou migrations em produção nesta auditoria.

## 3. Trabalho em andamento — PR #126

**PR:** [#126 — importação OFX](https://github.com/Lvc4br/SFI/pull/126)  
**Branch:** `feat/reconciliation-ofx-import`  
**Head auditado:** `40660fd1522c30ce79bf0eb1e0194ef57108b0ab`  
**Estado:** aberta, não integrada.

A PR implementa endpoint autenticado de importação OFX e suporte correspondente na interface de conciliação. O parser aceita SGML/XML, aplica limite de 2 MiB e 5.000 movimentações, interpreta valor/data/descrição/FITID, preserva offset de fuso e mantém os lançamentos pendentes para revisão humana. Não cria movimentações no ledger nem altera saldos automaticamente.

### CI observado para esse head

- Web: sucesso.
- Browser Session E2E: sucesso.
- CodeQL: sucesso.
- API: falha no pytest — **245 passaram e 1 falhou**.
- Falha localizada: o teste de identidade temporal espera `2026-11-16T13:30:00+00:00`, mas a resposta serializada veio como `2026-11-16T13:30:00` (sem sufixo de offset). Ruff passou; etapas PostgreSQL subsequentes foram puladas após a falha do pytest.
- Reviews e threads inline: nenhuma registrada na consulta.

**Decisão:** não fazer merge enquanto o teste falhar. Corrigir a semântica/serialização de timezone ou a expectativa do contrato de forma consistente, acrescentar teste que valide o comportamento público desejado e aguardar uma nova execução completa da CI no SHA atualizado. Reconsultar reviews, threads e estado de merge imediatamente antes de integrar.

## 4. PRs abertas e tratamento recomendado

A busca encontrou as seguintes PRs abertas. Muitas são antigas, empilhadas ou apontam para branches-base que não são `main`; estar aberta não significa que esteja pronta para integração.

| PR | Tema | Estado observado | Tratamento |
|---|---|---|---|
| #126 | Importação OFX | Aberta; CI API falhou no head auditado | Corrigir e validar antes de integrar |
| #69 | Conciliação/relatórios | Draft; base `feat/launch-readiness` | Auditar diff contra main; não integrar em bloco |
| #68 | Launch readiness/legal | Aberta; stack antiga | Extrair apenas documentos ainda válidos |
| #67 | PWA | Aberta; stack antiga | Reavaliar requisitos atuais; evitar merge cego |
| #66 | IA/insights | Aberta; stack antiga | Comparar com módulos atuais e políticas de consentimento |
| #65 | Ledger/indicadores de investimentos | Aberta; stack antiga | Grande parte do domínio já evoluiu na main; auditar diferenças |
| #64 | Fiscal/estoque | Aberta; stack antiga | Grande parte do escopo já está na main; auditar diferenças |
| #40 | Preview do dashboard | Aberta | Verificar se ainda há código exclusivo útil |
| #38, #36, #31, #28 | Correções de concorrência/estornos/recorrências/faturas | PRs empilhadas sobre bases antigas | Conferir se correções já existem na main; portar correções pontuais com testes |
| #26, #25 | Snapshot/migrations SQLite | Dependem do ramo Desktop antigo | Não aplicar sobre migrations PostgreSQL; reavaliar arquitetura |
| #20, #19 | Diagramas/roadmap | Documentação antiga | Consolidar conteúdo útil e fechar duplicações após revisão |
| #18, #17, #16 | Desktop/local-first e base Web antiga | Divergência grande em relação à main | Não integrar diretamente; preservar funcionalidades úteis e portar por fatias compatíveis |

A PR #16 foi observada como não mergeable e divergente. A PR #17 é Draft, com centenas de commits, baseada na #16. A arquitetura antiga tenta inicializar SQLite e executar migrations incompatíveis com o banco PostgreSQL/RLS atual. A decisão arquitetural vigente é manter PostgreSQL como fonte central e projetar o Desktop online-first com armazenamento offline isolado e sincronização explícita. Não remover RLS nem executar migrations PostgreSQL sobre SQLite para “fazer passar”.

## 5. Lacunas funcionais por domínio

### Conciliação e importações
- CSV genérico e conciliação assistida por CSV estão na main.
- OFX está somente na PR #126 e bloqueado por falha de teste.
- XLSX genérico, PDF de extrato, mapeamento assistido de colunas/contas e parsers bancários adicionais continuam pendentes.
- Importação deve manter idempotência, proveniência, isolamento por usuário e revisão humana; nunca converter automaticamente itens incertos em lançamentos financeiros.

### Documentos fiscais e consumo
- NF-e/NFC-e XML, revisão humana, catálogo, listas, preços e estoque possuem entregas integradas.
- OCR/PDF fiscal, NFSe, CTe e notificações externas ainda não estão completos.
- A associação fiscal e a baixa/retorno de estoque precisam continuar rastreáveis, idempotentes e auditáveis.

### Investimentos e economia
- Indicadores SGS/BCB, carteira manual, ledger e desempenho estão presentes.
- Não há provedor de cotação externa aprovado para produção; licença, cobertura, rate limits, proveniência, atualização em lote e tratamento de preço stale precisam ser concluídos.
- O SFI não executa ordens nem movimenta dinheiro em corretoras.

### IA
- A IA deve permanecer opcional, consentida e subordinada às regras determinísticas do backend.
- Faltam completar validação de qualidade/segurança, avaliação de alucinação, privacidade, redaction e operação de provedores reais conforme os critérios da arquitetura.

### Desktop e Mobile
- O contrato de compatibilidade Desktop não é aplicativo funcional.
- Desktop precisa de autenticação segura na WebView, testes reais de cookies/CORS/CSRF/refresh/logout/revogação, instalador, atualização segura e política offline/cache/outbox.
- Mobile Expo precisa de cliente, autenticação, armazenamento seguro e sincronização testada.
- Conflitos financeiros não podem usar sobrescrita silenciosa.

## 6. Bloqueios operacionais para beta/produção

1. Staging hospedado reproduzível, com configuração e segredos fora do repositório.
2. API hospedada comprovadamente operando com papel de privilégio mínimo `sfi_runtime`.
3. Configuração e validação dos CIDRs reais do proxy confiável e dos headers de segurança/CSP.
4. SMTP real testado para recuperação de senha e notificações.
5. Backup e restauração testados ponta a ponta, com evidência de recuperação.
6. Políticas de exclusão, retenção, exportação e ciclo de vida de dados pessoais.
7. Observabilidade, alertas, logs redigidos e resposta a incidentes.
8. Testes de carga, acessibilidade, segurança e regressão nas jornadas críticas.
9. Desktop e Mobile com builds e testes reais, inclusive sincronização/offline.
10. Processo de release, assinatura, atualização, rollback e suporte.

## 7. Plano de execução recomendado

### P0 — estabilização imediata
- Resolver a falha de timezone da PR #126 e concluir CI/revisão.
- Atualizar a documentação de conciliação para distinguir CSV integrado de OFX pendente.
- Fazer triagem das PRs abertas antigas: identificar código já integrado, correções exclusivas, documentos úteis e branches obsoletas.
- Manter uma única fonte de verdade para status, decisões arquiteturais e critérios de aceite.

### P1 — fechar os fluxos essenciais
- Completar importação bancária (OFX, XLSX, PDF e mapeamento) com revisão humana e testes de idempotência/concor­rência.
- Completar relatórios históricos, exportação e consistência entre moedas/fusos.
- Fechar os fluxos fiscais e de compras definidos para a primeira versão, sem declarar OCR/NFSe/CTe concluídos antes de testes completos.
- Terminar investimentos informativos com política de cotações e proveniência, sem execução de ordens.

### P2 — confiabilidade e operação
- Implementar staging, SMTP, proxy/CSP, observabilidade, exclusão/retenção e backup/restauração.
- Executar auditorias de segurança, acessibilidade, desempenho e carga.
- Homologar Desktop e Mobile, inclusive autenticação e sincronização.

### P3 — release 1.0.0
- Congelar escopo por critérios de aceite, não por corte arbitrário de funcionalidades obrigatórias.
- Publicar matriz de funcionalidades por plataforma, limitações conhecidas, política de privacidade, instruções de recuperação e procedimento de atualização/rollback.
- Só marcar 1.0.0 quando todos os critérios críticos de integridade, segurança, operação e jornadas essenciais forem demonstrados.

## 8. Critérios mínimos para declarar SFI v1.0.0

- [ ] Todas as jornadas essenciais dos módulos incluídos têm critérios de aceite e testes automatizados.
- [ ] Nenhum bug crítico/alto conhecido em autenticação, isolamento, dinheiro, importação, sincronização ou recuperação.
- [ ] Migrations aplicadas somente em ambiente correto, com backup e plano de rollback; RLS verificada com papel runtime.
- [ ] Staging reproduzível e smoke tests automatizados.
- [ ] Backup e restauração demonstrados, com tempos e integridade verificados.
- [ ] Exclusão/retenção/exportação de dados testadas.
- [ ] SMTP, proxy, CSP, logs e alertas configurados e validados.
- [ ] Web, Desktop e Mobile incluídos na promessa de release têm builds e testes reais; qualquer plataforma fora do release deve ser explicitamente excluída do escopo 1.0.0.
- [ ] Acessibilidade, desempenho, segurança e documentação de operação revisados.
- [ ] Release assinada, atualização/rollback e suporte documentados.

## 9. Limites desta auditoria

Esta auditoria foi baseada no estado da `main`, README, roadmap, lista de PRs abertas, metadados/revisões da PR #126 e execuções GitHub Actions do head dessa PR. Não foi feita execução local do sistema, teste manual de navegador, acesso a dados de usuários, deploy, migração no Neon, seed ou operação de produção. Portanto, não afirma que serviços hospedados, instaladores ou clientes funcionem em ambiente real.

**Conclusão:** a base técnica do SFI está avançada, mas o produto ainda está em fase de integração e fechamento de capacidades. O caminho mais rápido e seguro para 1.0.0 é eliminar falhas de CI, reduzir a dívida das PRs empilhadas, concluir os fluxos essenciais e provar a operação em staging — não simplesmente fazer merge de branches antigas ou marcar módulos como concluídos por documentação.
