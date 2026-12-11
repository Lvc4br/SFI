# Fase 2.10 — Importação segura de extratos PDF

## Objetivo

Permitir que a pessoa importe extratos bancários em PDF para a mesma fila de conciliação humana usada por CSV, OFX e XLSX. O PDF não pode gerar movimentações financeiras nem alterar saldos automaticamente.

## Decisão técnica

A implementação será dividida em duas entregas, sem expor um parser de PDF diretamente no processo principal da API:

1. **Extração isolada:** serviço/worker dedicado para ler PDFs não criptografados, com limites de CPU, memória, tempo, páginas, objetos, streams descompactados e texto extraído.
2. **Mapeamento e revisão:** reconhecer somente layouts bancários explicitamente suportados, transformar linhas em prévia estruturada e exigir confirmação humana antes de persistir itens pendentes na conciliação.

A biblioteca candidata é **pypdf** (Python puro, licença BSD-3-Clause). A avaliação inicial confirma extração de texto e limites configuráveis para objetos, streams e decompression. Porém, a própria documentação alerta que extrair texto pode consumir muita memória, mesmo em PDFs pequenos. Portanto, limite de bytes do upload isoladamente não é uma fronteira suficiente de segurança. A dependência não será adicionada ao processo da API até existir isolamento operacional verificável.

## Contrato funcional

- Aceitar somente PDF com texto embutido na primeira versão.
- PDF criptografado/protegido por senha: rejeitar; não solicitar nem armazenar senha.
- PDF digitalizado ou sem texto útil: rejeitar com orientação clara; OCR fica fora desta fase.
- Limitar upload a 2 MiB e impor limites independentes no worker para páginas, objetos, conteúdo descompactado, tempo, memória e texto.
- Não executar JavaScript, ações, anexos ou conteúdo ativo do PDF.
- Não aceitar URLs externas nem buscar conteúdo referenciado pelo documento.
- Não persistir o PDF original após a extração; descartar buffers temporários ao final do processamento.
- Não tentar adivinhar silenciosamente datas, sinais, casas decimais, descrições ou valores.
- Cada layout bancário deve ter fixture anonimizada e testes de regressão. Linhas ambíguas ou não reconhecidas impedem a importação integral; nunca descartar linhas silenciosamente.
- A prévia deve mostrar banco/layout reconhecido, quantidade de linhas, datas, valores e itens não reconhecidos antes da confirmação.
- Após confirmação, reutilizar hash do arquivo, fingerprints, deduplicação, isolamento por usuário/conta e revisão humana já existentes.
- Nenhum lançamento do PDF cria Transaction nem altera saldo.

## Layouts e compatibilidade

A primeira versão não promete compatibilidade universal. Cada banco e variante de extrato deve ser habilitado somente após fixture anonimizada, análise de consistência e testes cobrindo:
- datas e horários, inclusive virada de dia/fuso;
- valores brasileiros e internacionais, débitos/créditos e estornos;
- linhas quebradas, descrições em múltiplas linhas e paginação;
- saldo inicial/final e totais que não podem ser confundidos com transações;
- páginas repetidas, cabeçalhos e rodapés;
- documentos sem texto, criptografados, malformados e adversariais.

## Critérios de aceite

- Worker executa com limites reais de memória/CPU/tempo, sem compartilhar processo com a API.
- Testes adversariais comprovam limites de descompressão, páginas, objetos, loops e arquivos malformados.
- Pelo menos um layout bancário real anonimizado é reconhecido sem perda ou duplicação de linhas.
- Todos os itens são apresentados para revisão antes de serem gravados como pendentes.
- Isolamento multiusuário, idempotência, deduplicação e ausência de efeitos no ledger comprovados.
- CI, testes PostgreSQL/RLS, Browser Session e CodeQL aprovados.

## Fora do escopo desta entrega

- OCR de PDFs digitalizados.
- Open Finance ou acesso a internet banking.
- Execução de JavaScript, formulários, anexos ou ações embutidas no PDF.
- Importação universal baseada em heurísticas genéricas.
- Criação automática de receitas/despesas.
- Persistência de arquivos bancários originais.

## Estado

Planejamento técnico aprovado; implementação bloqueada até a infraestrutura de execução isolada e os fixtures de layouts bancários estarem disponíveis. A API principal não deve fazer parsing de PDF não confiável diretamente.
