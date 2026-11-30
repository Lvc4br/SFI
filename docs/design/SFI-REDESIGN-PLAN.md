# SFI — Plano mestre de redesign UX/UI e desenvolvimento

> Documento único de referência. Atualizar este arquivo; evitar documentos redundantes. PT-BR, mobile-first, API existente como fonte de verdade.

## 1. Visão
O SFI ajuda pessoas comuns a entender o dinheiro sem exigir conhecimento contábil. A tela Início responde: quanto tenho, o que aconteceu e o que faço agora? Clareza, segurança, rastreabilidade e ação rápida; não representar funções inexistentes como implementadas.

## 2. MVP
- Início: saldo, entradas/saídas, fluxo de caixa, movimentações recentes e Adicionar movimentação.
- Movimentações: busca, listagem, paginação, período/tipo/categoria e demais filtros em Mais filtros.
- Planejar: orçamento, repetir todo mês, previsão e listas de compras (listas/itens e conclusão vinculada a despesa estão implementados; importação de compras permanece pendente).
- Perfil: contas, categorias, segurança e preferências.
- Transferência e desfazer transferência contextual, dentro dos detalhes.
- Fora: cartões/crédito, investimentos, dívidas, Open Finance, importação bancária, OCR, despensa, histórico de preços, relatórios avançados, gamificação e notificações complexas.

## 3. Design system
### Paleta semântica
Contraste alvo WCAG AA (4.5:1 texto comum, 3:1 texto grande e elementos gráficos). Auditar pares reais com ferramenta de contraste antes do release.

Tema claro:
- bg #F7F9F7; surface #FFFFFF; surface-muted #EEF3EF; inverse #173B2B
- text #17231C; muted #53645A; border #D6E1D9
- primary #176B45; hover #125637; pressed #0D442B; soft #E1F2E8
- success #176B45; warning #8A4B08; danger #B42318; info #245EA8

Tema escuro:
- bg #101713; surface #18231C; muted surface #233129; inverse #F0F6F1
- text #F0F6F1; muted #B2C2B7; border #34483B
- primary #69C494; hover #86D5A9; pressed #4BA878; soft #203E2D
- success #69C494; warning #F3B66B; danger #FF8278; info #82B6F2

### Tipografia
Inter (fallback system-ui, sans-serif), se disponível/licenciada. Escala: 12 caption, 14 supporting, 16 base, 18 label, 20–24 seção, 28–32 headline, 36–40 saldo. Line-height 1.4–1.6; valores com números tabulares. Moeda pt-BR: R$ 1.234,56.

### Espaçamento e dimensões
Base 4px; escala 4, 8, 12, 16, 20, 24, 32, 40, 48, 64. Mobile padding 16px, cards 16px, gaps 16–24px. Desktop padding 24–32px e max-width inicial 1440px. Toque mínimo 44×44px, preferencial 48px.

### Raios e sombras
Raios 8, 12, 16, 24px e pill 999px. Sombra discreta em overlay (0 2px 8px rgba(16,24,16,.06)); dark mode prioriza bordas. Evitar elevar todos os cards.

### Ícones e tom
Lucide com stroke 1.8–2px; texto junto quando ação não for universalmente compreensível. Linguagem direta, gentil e sem culpa. “Ainda não há movimentações. Adicione seu primeiro gasto.” “Não conseguimos salvar. Verifique a conexão e tente novamente.” “Desfazer transferência” (não “estorno pareado”). Receita/despesa também usam sinal e ícone, não só cor.

## 4. Componentes e estados
- Botão: primary, secondary, tertiary, danger; ≥44px; default, hover, focus-visible, pressed, disabled, loading.
- Campo: label persistente, helper/error, disabled/focus, máscara monetária; valor em foco inicial.
- Card saldo: saldo, rótulo, opção ocultar, skeleton, retry em erro.
- Item movimento: ícone, descrição, categoria, data e valor sinalizado; foco e hover.
- Barra orçamento: usado/limite/restante; texto e ícone no excedido, não só cor.
- Gráfico: responsivo, legenda, tooltip acessível e resumo textual alternativo.
- Tabela: desktop, cabeçalho semântico; mobile converte para cards/lista.
- Dialog: título, contexto, foco contido, cancelamento e confirmação apenas para ação destrutiva/irreversível.
- Toast: aria-live; Desfazer somente quando backend suportar reversão segura.
- Skeleton: forma correspondente ao conteúdo; não usar spinner global eterno.
- Estado vazio: explicar e ensinar ação seguinte.
- Bottom navigation: 4 destinos, safe-area, ativo identificável sem depender da cor.
- Sidebar: 4 destinos; ícone+label; estado ativo com contraste.
- Filtros: três visíveis e demais agrupados.
- Sheet/drawer: filtros e ações auxiliares no mobile, com foco gerenciado.

## 5. Navegação
Quatro áreas: Início, Movimentações, Planejar, Perfil. Desktop sidebar; mobile barra inferior. Breakpoints iniciais 640, 768, 1024, 1280px, validados em QA. Evitar overflow horizontal.

## 6. Telas
### Login/cadastro
Objetivo autenticar/criar conta. Hierarquia: marca/benefício, campos, ação, alternância. E-mail/senha; não inventar provedores. Senha com mínimo de 8 e máximo de 15 caracteres no cadastro, login e troca de senha. Loading “Entrando…”, erros acionáveis e foco/labels acessíveis.

### Primeiro acesso — 3 passos
1. Criar conta financeira: nome e saldo inicial (validar API/contrato).
2. Lançar primeira despesa.
3. Definir limite mensal.
Indicador de progresso; pular somente se o onboarding não comprometer consistência. Validar campos e recuperação de erros.

### Início
Saldo consolidado; CTA; entradas/saídas; fluxo; últimas movimentações. Loading skeleton, empty explicando como começar, erro com retry. Não incluir widgets sem dados/endpoints.

### Movimentações
Busca; período, tipo e categoria; Mais filtros; paginação. Estados: loading, empty, sem resultados filtrados, erro e lista.

### Detalhe
Valor/tipo, descrição, data, categoria, conta e ações suportadas. Transferência com histórico e Desfazer transferência/estorno pareado e confirmação. “Desfazer” genérico apenas se a reversão for suportada.

### Adicionar/editar
Tipo, valor, descrição, categoria, conta, data. Defaults hoje e última conta (persistência pode ser lacuna); teclado numérico, valor primeiro. Sem confirmação redundante para operação comum; feedback/toast.

### Planejar
Saldo previsto por período, orçamentos, repetições e listas; distinguir real de previsto. Loading, vazio e erro por seção.

### Orçamentos
Limite, gasto, restante, progresso; criar/editar. Destacar o restante em linguagem simples.

### Repetir todo mês
Lista de regras, valor, próxima ocorrência e operações suportadas. Linguagem leiga, sem jargão.

### Previsão
Entradas/saídas, saldo projetado, período e eventos, se endpoint fornecer. Marcar como estimativa, não garantia.

### Listas de compras (planejada, ainda não disponível)
Lista, itens, quantidade, estimativa, total e categoria de orçamento. Mostrar comparação estimativa/limite sem insinuar que estimativa já é despesa contabilizada. Concluir: informar valor real e conta, criar despesa e mostrar previsto versus real.
API necessária: CRUD de listas e itens, categoria/ orçamento associado, conclusão segura e idempotente, prevenção de duplicidade e atomicidade.

### Perfil
Contas, categorias, segurança e preferências; apenas operações sustentadas pela API.

### Segurança
Troca de senha, logout e sair de todas sessões; confirmação contextual, feedback e erros que não exponham informação sensível.

## 7. Fluxos
### Lançar gasto (meta abaixo de 15 segundos, hipótese a medir)
Início → adicionar → tipo despesa → valor → descrição → categoria → conta/data defaults → salvar → saldo atualizado. Validar com teste cronometrado; não declarar sucesso antes.

### Quanto resta
Início/Planejar → orçamento → categoria → ver limite, gasto e restante.

### Criar orçamento
Planejar → orçamento → criar → categoria → limite → salvar.

### Compras
Planejar → lista → criar → vincular categoria → itens/quantidade/estimativa → total e limite. Concluir com valor real, conta e criação de despesa.

## 8. Acessibilidade e responsividade
- WCAG 2.2 AA como objetivo; auditar contraste, foco, teclado, zoom e leitura.
- Foco ordenado, visível e não encoberto; foco contido em modal e retorno ao gatilho.
- Labels persistentes; erros associados; aria-live; reduced motion.
- Gráfico com alternativa textual; não depender exclusivamente de cor.
- Toque ≥44px; teclado numérico; sem overflow em viewport pequeno.
- Tabela desktop vira lista/cards mobile; filtros drawer; gráficos adaptados.
- Testes com teclado e leitor de tela antes de release.

## 9. Lacunas/backlog da API
P0 para compras: CRUD listas; CRUD itens (nome, quantidade, estimativa); associação à categoria do orçamento; conclusão com valor real; criação de despesa atômica/idempotente; comparação previsto-real.
P1 a confirmar: saldo inicial e criação de conta; edição de contas/categorias/orçamento/recorrências; preferência última conta; reversão de movimentação comum; filtros disponíveis; persistência de tema.
P2: alertas e insights.
Confirmar contratos no código antes de considerar endpoints existentes.

## 10. Plano de execução
**Fase 0 — Infra/testes (em andamento):** consolidar fixtures, auditar CI, PostgreSQL/migrations em ambiente CI, pooler Neon; PR isolada. Nunca migrar produção.
**Fase 1 — Fundação UX:** tokens, temas, tipografia, breakpoints, primitives acessíveis, conventions e testes.
**Fase 2 — App shell:** rotas, navegação, sidebar/bottom nav, layout, preferências de tema.
**Fase 3 — Início:** saldo, fluxo, movimentos recentes, CTA, estados responsivos.
**Fase 4 — Movimentações:** listagem, paginação, busca, filtros, detalhe e ações seguras.
**Fase 5 — Entrada:** formulário rápido, validação, defaults, feedback e regressão.
**Fase 6 — Planejar (API atual):** orçamento, repetição, previsão, contratos e reconciliação UI/API.
**Fase 7 — Perfil:** contas, categorias, segurança e preferências.
**Fase 8 — Compras:** API/migration, CRUD, conclusão idempotente, UI e testes; aprovação de escopo.
**Fase 9 — Hardening:** WCAG, responsividade, performance, integração, CI e polish.
**Fase 10 — Release:** review de migration, staging, backup, checklist e changelog; não aplicar migrations de produção automaticamente.

### Definition of Done de cada fase
Escopo alinhado à API; testes adicionados (não apagar para passar); Ruff/pytest/typecheck/build verdes conforme aplicável; acessibilidade/foco/contraste; mobile e desktop validados; commit Conventional e PR; sem segredo ou dados financeiros reais; merge somente conforme critérios aprovados.

## 11. Conflitos multidisciplinares
- Contador: consistência/auditabilidade vs simplicidade → campos essenciais e detalhe completo.
- Administrador: controle vs fricção → gerenciamento no Perfil.
- Financeiro: realizado vs projeção → rotular claramente.
- Banqueiro: segurança vs conveniência → confirmação contextual para irreversíveis.
- UX: descoberta vs poluição → quatro áreas, ações contextuais.
- Compras estimadas vs saldo: não registrar estimativas como despesas; distinguir planejado de realizado.

## 12. Checklist release
- [ ] Tokens e contraste AA verificados
- [ ] Teclado, foco e leitor de tela verificados
- [ ] Breakpoints e zoom testados
- [ ] Loading, vazio e erro
- [ ] Formato monetário/sinais corretos
- [ ] Previsões identificadas
- [ ] Estorno de transferência testado
- [ ] Lacunas de API declaradas
- [ ] Tests/build/CI verdes
- [ ] Sem segredos/dados pessoais reais
- [ ] PR reviewed; migrations de produção não automáticas

## 13. Governança do plano
Este arquivo é a referência única para design e roadmap. Atualizar o conteúdo quando API, arquitetura ou prioridade mudar; evitar documentos redundantes, protótipos paralelos e scope creep.


## Registro de execução — 28/11/2026

- Infraestrutura de testes da API e build web validados pela CI: execução #1614 concluída com sucesso (Ruff, pytest e build web).
- Fixture `test_transfer_history.py` consolidada com o fixture compartilhado, eliminando setup/cleanup local redundante.
- PR #41 segue aberta e em draft/revisão; não foi integrada à `main`.
- Próximo gate: smoke test de migrações em PostgreSQL na CI e revisão final de cobertura antes de avançar à implementação visual.


## Gate de infraestrutura PostgreSQL — implementação

- CI passa a provisionar PostgreSQL 16 como serviço isolado por execução.
- Configuração usa credenciais efêmeras de CI (`sfi_ci`), sem acesso ao banco de produção.
- Pipeline executa `alembic upgrade head` e `alembic current` após Ruff e testes SQLite.
- Objetivo: validar migrations no dialeto PostgreSQL além dos testes rápidos SQLite.
- Status: workflow alterado, aguardando resultado de CI antes de considerar gate aprovado.

## Registro de execução — 28/11/2026 (fundação do produto)

- Frontend agora autentica com cadastro/login, valida sessão e renova access token usando refresh token com coordenação de chamadas concorrentes.
- Primeiro acesso sem conta mostra orientação para cadastrar a primeira conta; o saldo disponível não soma valores de cartões de crédito como dinheiro disponível.
- Perfil permite cadastrar, renomear e excluir contas/categorias quando não há vínculos históricos, além de alterar a senha. A alteração invalida a sessão e exige novo login, conforme contrato da API. Sessões renovam access token via refresh token com coordenação de chamadas concorrentes. Orçamentos podem ser editados e excluídos; listas de compras permitem editar itens ainda não concluídos.
- Início consome resumo, saldos e movimentações reais da API; sem valores financeiros fictícios. O saldo disponível exclui cartões de crédito, e os totais de fluxo excluem transferências internas e movimentações estornadas.
- Movimentações permite registrar receitas/despesas com data/hora escolhida, pesquisar por descrição, filtrar por tipo, conta e categoria no servidor e carregar páginas adicionais com total de resultados (200 por chamada). Cada lançamento tem visualização de detalhes; correções são feitas por estorno compensatório, preservando o histórico.
- Planejar lista orçamentos do mês atual com gasto, limite, restante, percentual e estado; permite criar orçamento por categoria. Inclui gestão de recorrências (criar, pausar/retomar), previsão dos próximos 30 dias (estimativa) e listas de compras com itens, quantidades, preços estimados, categorias, total planejado e conclusão vinculada a uma despesa real na conta escolhida.
- Tema claro/escuro persiste entre sessões no navegador; navegação adaptável e estados de sincronização foram mantidos. A interface Planejar já permite criar listas, adicionar itens, informar valor pago, escolher conta e lançar a despesa ao concluir; mostra totais planejados e realizados. Busca por descrição e filtros por tipo, conta e categoria são aplicados no servidor; a paginação informa o total de registros. Transferências entre contas podem ser criadas e desfeitas pelo histórico com lançamentos compensatórios.
- Lacunas restantes: testes automatizados de componentes e fluxos ponta a ponta no frontend (há testes unitários dos utilitários financeiros); auditoria manual com leitor de tela e contraste; QA de performance/segurança; revisão de autenticação em produção (cookies HttpOnly/SameSite); provisionamento e homologação de ambiente de produção.
- API de listas de compras: revisão 0010 cria listas e itens com isolamento por usuário, quantidade decimal, preço estimado, categoria de despesa, totais planejado/realizado e conclusão transacional com lançamento de despesa vinculado; conclusão bloqueia concorrência por item; itens já registrados não podem ser removidos nem ter seu vínculo financeiro apagado.
- Gate técnico validado no commit 66a8189: Ruff, 43 testes da API, migrações PostgreSQL 16 até `0010_shopping_lists` e build React/TypeScript aprovados.
- Gestão financeira API: contas e categorias podem ser renomeadas; contas/categorias só podem ser excluídas quando não possuem saldo inicial nem vínculos; orçamentos podem ser ajustados e removidos; detalhes de movimentação são consultáveis, mas lançamentos permanecem append-only e correções usam estorno compensatório.
- Gate técnico validado no commit efc51c9: Ruff, 48 testes da API, migrações PostgreSQL 16 até `0010_shopping_lists` e build React/TypeScript aprovados. A busca/paginação server-side inclui total; cálculo de orçamento ignora lançamentos estornados e transferências internas.
- A interface usa armazenamento de sessão do navegador para tokens; avaliar migração para cookies HttpOnly/SameSite antes de produção, conforme arquitetura de autenticação disponível. Foi adicionada indicação de foco por teclado (`:focus-visible`) e respeito a `prefers-reduced-motion`; isso é uma base, não substitui auditoria WCAG.
- Testes frontend: `pnpm --filter @sfi/web test` executa quatro testes unitários Node para interpretação de valores monetários em formato brasileiro/internacional e formatação BRL. Os testes verificam entradas válidas, valores inválidos e não finitos. O build TypeScript/Vite continua separado.
- Gate técnico validado no commit 336194f: Ruff, 49 testes da API, quatro testes unitários frontend, migrações PostgreSQL 16 até `0010_shopping_lists` e build React/TypeScript aprovados (CI #1755).



## Registro de execução — 28/11/2026 (acessibilidade de diálogos)

- Todas as janelas modais do frontend agora recebem foco inicial ao abrir, mantêm a navegação por Tab/Shift+Tab dentro do diálogo, fecham pelo teclado com Escape e devolvem o foco ao elemento que abriu a janela.
- O gerenciamento é centralizado no shell da aplicação e acompanha a troca entre tipos de diálogo, sem duplicar lógica em cada formulário.
- Esta melhoria cobre comportamento de teclado; ainda é necessário validar com leitores de tela, navegação real em navegador e auditoria WCAG/contraste antes de release.


## Registro de execução — 28/11/2026 (hardening de configuração)

- A API agora valida a configuração quando o ambiente é explicitamente `production`: exige URL de banco, segredo JWT com pelo menos 32 bytes, algoritmo HS256 e origens CORS HTTPS explícitas (sem wildcard).
- Swagger, ReDoc e OpenAPI ficam desabilitados em produção; permanecem disponíveis nos ambientes de desenvolvimento e teste.
- Adicionados testes de configuração para caminhos válidos, ausência de segredos/banco, CORS inseguro, algoritmo JWT diferente e defaults locais.
- Esta proteção é um gate de configuração, não uma auditoria completa: rate limiting, cookies HttpOnly/SameSite, gestão de segredos, observabilidade e revisão de infraestrutura continuam pendentes.


- A primeira execução de CI deste hardening encontrou somente problemas de lint (ordenação de imports e linhas longas); os testes de frontend passaram. Os pontos de lint foram corrigidos e a validação foi reenviada.


## Registro de execução — 28/11/2026 (gate de hardening e regressão de acessibilidade)

- CI #46203056248 concluída com sucesso nos dois jobs: testes/build web e Ruff/pytest/smoke de migrações PostgreSQL 16 da API.
- O hardening de configuração de produção foi validado pela CI; isso não equivale a auditoria integral nem autoriza deploy.
- Adicionado teste automatizado de contrato que verifica se todos os diálogos possuem `role="dialog"`, `aria-modal="true"` e título associado por `aria-labelledby`.
- O teste também protege a presença do fluxo de teclado para Escape, Tab e restauração do foco.
- Limitação: é uma verificação estática de regressão; não substitui testes de interação em navegador, leitor de tela ou auditoria WCAG.


## Registro de execução — 28/11/2026 (caminho de execução local)

- CI #46203605482 validada no commit `69de65e`: jobs `api` e `web` concluídos com sucesso, incluindo Ruff, pytest, migrations PostgreSQL 16 e build web.
- Adicionado exemplo de configuração pública do frontend (`apps/web/.env.example`) com apenas `VITE_API_URL`; nenhum segredo ou dado de banco é exposto ao navegador.
- README principal passa a documentar a execução local em dois terminais, configuração do backend, confirmação explícita de migrations, health check e comandos de teste.
- Limitação operacional atual: não há ambiente público de homologação provisionado. O uso local depende de uma conexão PostgreSQL de desenvolvimento configurada pelo operador; não aplicar migrations em produção.
- Próximo gate: validar a inicialização real ponta a ponta com banco de desenvolvimento, ampliar testes de interação do navegador e concluir revisão de segurança antes de disponibilizar a terceiros.


## Registro de execução — 28/11/2026 (provisionamento de banco isolado)

- Criado no Neon o projeto `sfi-development` (`green-river-86855647`), na região AWS São Paulo (`aws-sa-east-1`), PostgreSQL 18.
- Branch padrão `development` (`br-noisy-sky-b6dls6yv`) e banco `neondb` provisionados; o banco está acessível e vazio, sem tabelas ou marcador `alembic_version`.
- O projeto `sfi` existente, cuja branch se chama `production`, não foi alterado. Nenhuma migration foi executada ainda.
- A connection string foi obtida e conferida para o endpoint do novo projeto; credenciais não foram adicionadas ao repositório nem expostas neste documento.
- Próximo passo operacional: configurar `SFI_DATABASE_URL` no ambiente local/CI com a connection string do projeto `sfi-development` e executar `alembic upgrade head`/script de inicialização após confirmação do host. Validar a revisão `0010_shopping_lists` e o health check com a API.


### Atualização de autenticação — 2026-11-28
- Padronizada a política de senha entre 8 e 128 caracteres na interface e nos schemas da API para cadastro, login e nova senha.
- Campos da interface aplicam `minLength=8` e `maxLength=15`; a API valida os mesmos limites.
- Testes de autenticação atualizados e adicionados para rejeitar senhas abaixo de 8 ou acima de 15 caracteres.


### Correção da regressão de senha — 29/11/2026
- A primeira CI após a política 8–15 falhou porque fixtures de oito módulos de teste ainda usavam a senha antiga com 21 caracteres; isso causou 30 falhas em cascata no cadastro e nos testes dependentes de autenticação.
- Fixtures atualizadas para senhas dentro da política. Foram adicionados testes de fronteira aceitando exatamente 8 e 128 caracteres, além de rejeitar valores abaixo e acima dos limites no cadastro/login.
- Interface e API mantêm a mesma regra para cadastro, login, senha atual e nova senha. Nenhuma migration de banco é necessária, pois a política é validada no contrato de entrada e hashes existentes não são alterados.
- CI #46210024689 no SHA `f3ac1e41fe22e2e059eb87d6bbdc12fceb717fa0` concluída com sucesso: Ruff, pytest, migrations PostgreSQL 16/revisão Alembic e testes/build web aprovados (jobs API e web verdes). PR #41 permanece draft, sem merge.


## Registro de execução — 29/11/2026 (CI senha e fixtures)

- CI #46210024689 validou integralmente o commit `f3ac1e41fe22e2e059eb87d6bbdc12fceb717fa0`: jobs API e web verdes.
- API: Ruff, pytest, smoke de migrations PostgreSQL e verificação de revisão concluídos com sucesso.
- Web: testes unitários e build concluídos com sucesso.
- PR #41 permanece aberta em draft. Nenhum merge ou deploy executado.


## Continuação — 29/11/2026 (auditoria operacional)

- Confirmados os dois jobs da CI #46210024689 como sucesso, inclusive migrations em PostgreSQL 16 no ambiente efêmero do workflow.
- Verificado o branch `development` do projeto Neon `sfi-development` (`green-river-86855647`): banco `neondb` não possui tabelas no momento da inspeção; migrations ainda não aplicadas no banco remoto de desenvolvimento.
- O branch `development` é isolado do projeto antigo `sfi`/branch `production`. Nenhuma operação foi executada no projeto de produção.
- Não declarar execução local, conexão real da API ao Neon, smoke test real de health/readiness ou browser E2E como concluídos; esses gates dependem de execução com ambiente e credenciais configurados.
- Próximo gate operacional permanece: configurar connection string direta de desenvolvimento (fora do Git), aplicar migrations via Alembic, confirmar `alembic current` em `0010_shopping_lists`, iniciar API/frontend e exercitar fluxos com browser.


## Registro de execução — 29/11/2026 (preservação e autenticação)

### Matriz de preservação funcional

| Domínio | Contrato/funcionalidade que deve permanecer | Proteção de regressão |
|---|---|---|
| Autenticação | cadastro, login, refresh coordenado, logout, alteração de senha e revogação de sessões | testes de API existentes; testes de contrato de interface; não alterar limites de senha sem migração planejada |
| Contas e categorias | CRUD permitido conforme vínculos históricos e isolamento por usuário | testes de gestão financeira e autorização |
| Movimentações | receitas/despesas, paginação, filtros, detalhes e histórico append-only | testes de filtros, paginação e estorno; nunca editar/excluir silenciosamente lançamentos |
| Transferências | origem/destino, histórico e reversão compensatória pareada | testes de histórico e reversão; transferências não contam como receita/despesa |
| Orçamentos | limite, gasto, restante, edição e exclusão conforme regras | testes financeiros; valores realizados não se confundem com previstos |
| Recorrências e previsão | regras ativas/inativas e projeção identificada como estimativa | testes de recorrência e previsão |
| Listas de compras | listas/itens, quantidades decimais, estimativas e conclusão com despesa real vinculada | testes de compras, atomicidade, idempotência e concorrência |
| Dashboard | saldo por conta/moeda, totais por moeda e despesas por categoria | testes de resumo; nunca somar moedas diferentes sem conversão explícita |
| Temas e acessibilidade | tema persistido, foco visível, diálogos com teclado e movimento reduzido | testes de contrato e validação manual em navegador |

### Entrega incremental

- Login/cadastro recebeu controle mostrar/ocultar senha com rótulo acessível, estado aria-pressed e associação ao campo.
- O limite de senha existente (8–128 caracteres) foi preservado.
- Teste de contrato frontend cobre visibilidade e semântica acessível do controle.
- O README distingue explicitamente o banco Neon de desenvolvimento da produção.
- Não foram alteradas rotas financeiras, modelos, migrations ou regras de contabilização nesta entrega.

### Lacunas de produto confirmadas

- Gráficos e evolução temporal do dashboard ainda precisam de agregações reais na API.
- Importação CSV/XLSX e leitura de documentos fiscais XML/OCR ainda não estão implementadas.
- Testes E2E, auditoria completa WCAG, hardening de sessão e homologação continuam pendentes.
