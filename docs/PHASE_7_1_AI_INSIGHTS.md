# Fase 7.1 — Análise financeira assistida por IA

## Privacidade e consentimento
- O recurso fica desativado no servidor por padrão.
- Cada usuário precisa autorizar explicitamente o compartilhamento antes de solicitar uma análise.
- O consentimento pode ser revogado a qualquer momento; sem consentimento, a API retorna 403.
- O SFI envia somente totais agregados mensais de receitas, despesas e saldo por moeda dos últimos 90 dias.
- Descrições, nomes de contas, categorias, e-mails, IDs e dados brutos de transações não são enviados.
- A resposta não é persistida pelo SFI e a chamada usa store=false no provedor.
- Limite de uma geração por usuário a cada minuto.

## Funcionalidade
- Gera um resumo, observações objetivas e ações práticas de organização orçamentária.
- Não recomenda compra/venda de ativos, não promete retornos e não substitui orientação profissional.
- Se a configuração do provedor estiver ausente, a API informa indisponibilidade sem enviar dados.

## Configuração
Definir no ambiente do backend:
- SFI_AI_ENABLED=true
- SFI_AI_API_KEY=<chave secreta do provedor>
- SFI_AI_MODEL=<modelo habilitado na conta>
- SFI_AI_BASE_URL=https://api.openai.com/v1/responses

A chave deve permanecer em secret manager/variável de ambiente do servidor; nunca no frontend, repositório ou logs.

## Segurança
- Migration 0018_ai_consent.
- Consentimento persistido por usuário com RLS ENABLE + FORCE.
- Nenhuma migration aplicada no Neon.
- O provedor externo recebe somente dados agregados após consentimento explícito.

## Proteção contra custo
- Cada usuário pode gerar no máximo uma análise por minuto.
- Se o servidor não estiver configurado, a solicitação falha antes de consultar os lançamentos ou enviar dados.
