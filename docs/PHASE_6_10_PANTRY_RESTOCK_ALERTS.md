# Fase 6.10 — Estimativa de reposição e alertas configuráveis

## Objetivo
Ajudar a planejar reposições da despensa com base no consumo realmente registrado, mantendo os valores como estimativas e permitindo configurar os alertas exibidos no painel.

## Estimativa
- O backend considera apenas operações de consumo (out) do usuário autenticado dentro da janela configurada.
- Quantidades são lidas na unidade-base do produto; lotes vencidos não entram no estoque disponível.
- Consumo médio diário = quantidade consumida na janela / dias observados desde o cadastro do produto, limitado à janela escolhida.
- Dias estimados até ruptura = estoque disponível / consumo médio diário.
- Quantidade sugerida = maior valor entre consumo médio × (prazo de reposição + dias desejados de cobertura) e estoque mínimo, menos estoque disponível, nunca abaixo de zero.
- Produtos sem consumo registrado recebem status insufficient_history; o sistema não inventa uma quantidade de compra.
- Ajustes, descartes e entradas não são tratados como consumo.

## Preferências por usuário
- Ativar/desativar avisos de estoque mínimo, validade e reposição.
- Configurar janela de validade (1–365 dias), janela de consumo (7–180 dias), prazo de reposição (1–90 dias) e cobertura desejada (1–180 dias).
- Preferências armazenadas em tabela própria com RLS forçado e isolamento por usuário.
- Defaults aplicados sem exigir criação antecipada de registro.

## Interface e limites
- O painel mostra as estimativas acionáveis e permite editar as preferências.
- Alertas são calculados dentro do SFI e exibidos na interface autenticada.
- Esta entrega não envia e-mail, SMS, push ou notificações de sistema operacional.
- A sugestão é uma estimativa de planejamento, não uma ordem de compra nem uma garantia de disponibilidade.
