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

## Estado — atualização de implementação

A persistência inicial do resultado de extração foi adicionada em uma branch de trabalho (PR empilhada sobre a PR #135):
- migration `0039_pdf_extraction_results`, dependente de `0038_private_objects`;
- resultado vinculado a usuário, tarefa, objeto privado e token de lease;
- texto limitado a 400.000 caracteres e metadados JSON limitados a 64 KiB;
- estados `pending_review`, `accepted` e `rejected`, com auditoria de criação/revisão;
- RLS para titular e política de INSERT do worker condicionada a tarefa ativa, lease correspondente e objeto associado;
- worker recebe somente INSERT; não recebe SELECT/UPDATE/DELETE dos resultados;
- runtime recebe SELECT e atualização apenas dos campos `status` e `reviewed_at`;
- testes de contrato do modelo e teste PostgreSQL/RLS para inserção vinculada ao lease adicionados, ainda não executados.

Isso não habilita importação PDF. Ainda faltam o serviço sandbox executável e operacional, integração do handler com o worker, API de consulta/revisão, reconhecimento de layouts bancários e testes completos. Nenhuma migration foi executada em banco real, nenhum bucket foi acessado e nenhum deploy foi realizado.

A API principal continua proibida de fazer parsing de PDF não confiável diretamente. A branch permanece não validada até que testes locais e CI estejam disponíveis.

## Continuidade — expiração e limpeza de objetos privados

A migration `0040_private_object_expiry_cleanup` adiciona políticas RLS específicas para o worker:
- só permite consultar objetos com `expires_at <= now()`, ainda não marcados como excluídos e sem job `queued` ou `processing`;
- só permite atualizar a coluna `deleted_at`; não concede UPDATE de chave, titular, hash ou tamanho;
- o worker marca a exclusão lógica somente depois de `DeleteObject` bem-sucedido;
- a operação é idempotente e processada em lotes limitados;
- o bucket lifecycle de 30 dias continua necessário como backstop para objetos órfãos sem linha no banco.

A limpeza foi adicionada ao worker na PR #143 e ainda depende de validação real de PostgreSQL/RLS e permissões S3. Nenhum objeto foi apagado em bucket real.


## Continuidade — submissão privada de PDF

Foi implementado em uma branch empilhada sobre a PR #141 o endpoint `POST /api/v1/jobs/pdf-extractions`:
- recebe o corpo bruto como `application/pdf`, limitado a 2 MiB e com assinatura PDF validada;
- exige `Idempotency-Key` e calcula SHA-256 do conteúdo;
- grava no bucket S3 compatível com chave aleatória sob prefixo do titular, sem ACL pública e com SSE-S3 AES256;
- cria metadados `private_objects` com expiração lógica em 30 dias e job `bank_statement.pdf.extract.v1` na fila PostgreSQL;
- repetição com mesma chave e mesmo conteúdo retorna o job existente; chave reutilizada com conteúdo diferente retorna conflito;
- em falha de integridade concorrente, tenta remover o objeto órfão; em resultado ambíguo de commit, preserva o objeto para não quebrar uma tarefa que talvez tenha sido confirmada.

O endpoint e a interface de upload/revisão estão nas PRs #144/#145; candidatos e importação assistida estão na #146. Nada disso está na `main` ou implantado. `SFI_PDF_IMPORT_ENABLED=false` e `VITE_PDF_IMPORT_ENABLED=false` por padrão; ambas as flags devem permanecer desligadas até homologação. A limpeza horária de objetos expirados está em #141/#143; objetos órfãos sem linha no banco dependem do lifecycle de 30 dias, ainda não aplicado. Não houve testes de integração, deploy ou acesso a bucket real.


## Continuidade — candidatos de conciliação a partir do texto aceito

A nova etapa de candidatos não cria transações:
- Só fica disponível depois de o usuário aceitar a revisão do texto extraído.
- Reconhece linhas com data no início, descrição e valor com sinal explícito (+/−) ou sufixo de direção `D/C`; valores sem direção são descartados como ambíguos.
- Datas aceitas: ISO `YYYY-MM-DD` e formato brasileiro `DD/MM/YYYY` / `DD-MM-YYYY`.
- Limites: 10.000 linhas de texto e até 500 candidatos por PDF; acima disso a etapa pede outro formato de importação.
- O usuário escolhe a conta e marca individualmente as linhas que quer enviar à conciliação; a moeda não é inferida nem convertida, então a conta/moeda precisam ser conferidas.
- A API cria somente `bank_statement_imports` e `bank_statement_entries` em estado `unmatched`; não cria `transactions`, não altera saldo e não faz matching automático.
- Fingerprints são compatíveis com a importação CSV/OFX existente; duplicatas são ignoradas e a mesma importação PDF pode receber seleções adicionais sem duplicar linhas.
- Linhas ambíguas ou formatos não reconhecidos permanecem fora da importação; CSV/OFX continua sendo alternativa.

Esta etapa é conservadora e não substitui perfis específicos de cada banco. A homologação com extratos reais anonimizados, testes de regressão e validação visual ainda são necessários. Nenhum extrato real foi enviado.


## Portabilidade de dados

A exportação de privacidade inclui tarefas PDF, metadados de objetos privados, resultados extraídos, importações de extrato e linhas de conciliação. Segredos de storage, object keys, payloads internos, idempotency keys e lease tokens são omitidos. O conteúdo extraído continua disponível no export do titular. Os bytes do PDF original não são incorporados ao JSON; o objeto é temporário e expira após 30 dias.


## Ponto pendente de privacidade

A exportação de dados está coberta; o fluxo de solicitação e execução de exclusão integral da conta/dados e a remoção coordenada dos objetos privados ainda não estão implementados. Não anunciar conformidade completa de exclusão/retention até existir fluxo autenticado, confirmação explícita, auditoria e validação de exclusão no storage.
