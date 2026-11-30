# Fase 3.1 — Conciliação e relatórios

## Conciliação de extratos
- Importa CSV UTF-8 com colunas date, description, amount, type e reference opcional.
- Limite de 1 MiB e 1000 lançamentos; aceita delimitador vírgula ou ponto e vírgula, datas ISO ou dd/mm/aaaa e valores brasileiros ou americanos.
- Cada importação é identificada por hash SHA-256 por usuário/conta.
- O sistema sugere correspondências por conta, tipo, valor e data próxima; **não confirma automaticamente**.
- O usuário confirma cada vínculo; uma transação não pode ser conciliada duas vezes na mesma conciliação.
- A conciliação só conclui quando todos os itens do extrato e todos os lançamentos do período estão vinculados e o saldo final calculado confere com o extrato.
- Transferências internas continuam vinculadas às duas contas e não entram nos relatórios de receita/despesa.

## Relatórios
- Fluxo de caixa mensal por moeda.
- Despesas por categoria e percentual do total da moeda.
- Desempenho de orçamento por categoria: limite, gasto, saldo e percentual utilizado.
- Relatórios respeitam o usuário e excluem transferências internas para evitar dupla contagem.

## Limites
- Não há conexão direta com bancos/Open Finance nem importação OFX/PDF.
- Matching é uma sugestão baseada em data/tipo/valor; a confirmação permanece manual.
- Sem conciliação automática de cartões e faturas externas nesta etapa.

## Correspondência
- Sugestões automáticas são apenas candidatos; a confirmação é sempre explícita.
- Correspondências ambíguas podem ser consultadas por endpoint de candidatos e escolhidas manualmente.
