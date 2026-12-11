# Política de Segurança

## Escopo

Esta política cobre o SFI, incluindo aplicação, API, persistência, autenticação, autorização, operações financeiras, auditoria e infraestrutura mantida neste repositório.

## Como reportar uma vulnerabilidade

Não publique detalhes exploráveis em Issues, Discussions, Pull Requests ou commits públicos.

Se o recurso **Private vulnerability reporting** estiver habilitado, use a opção de reporte privado na aba **Security** do repositório. Caso contrário, entre em contato com o mantenedor por um canal privado já estabelecido antes de compartilhar detalhes técnicos. Uma Issue pública não é um canal privado.

Inclua, quando possível e seguro:
- componente, versão ou commit afetado;
- impacto e condições necessárias;
- passos mínimos para reproduzir usando dados sintéticos;
- mitigação sugerida, se conhecida.

Nunca inclua nomes, documentos, dados bancários, transações reais, credenciais, tokens, extratos ou dados pessoais em relatos, logs ou exemplos.

## Requisitos de segurança

- Não armazene credenciais ou segredos no repositório.
- Use dados fictícios em testes e demonstrações.
- Preserve trilhas de auditoria e controles de autorização no servidor.
- Aplique menor privilégio a workflows, tokens e integrações.
- Revise migrações, concorrência, isolamento entre tenants e operações financeiras antes de liberar alterações.
- Ao expor um segredo, revogue ou rotacione a credencial imediatamente; remover o arquivo em um commit posterior não elimina o risco.

## Resposta e divulgação

Não há prazo de resposta ou SLA de correção garantido. Mantenha a comunicação privada enquanto o mantenedor avalia o relato e prepara uma correção ou mitigação.
