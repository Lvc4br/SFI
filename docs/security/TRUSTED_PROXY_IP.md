# Política de IP de cliente e proxies confiáveis

## Objetivo

O rate limiting de autenticação usa o endereço do cliente como parte da chave. O cabeçalho `X-Forwarded-For` não é uma fonte confiável por si só: qualquer cliente pode enviá-lo diretamente.

## Comportamento implementado

- Sem proxies confiáveis configurados, a API usa exclusivamente `request.client.host`.
- `X-Forwarded-For` só é considerado quando o IP da conexão imediata pertence a uma rede explicitamente configurada em `SFI_TRUSTED_PROXY_IPS`.
- A cadeia é percorrida da direita para a esquerda; o primeiro endereço que não pertence às redes confiáveis é o cliente efetivo.
- Endereços inválidos no cabeçalho fazem a função retornar ao IP do peer conhecido, sem confiar no conteúdo encaminhado.
- A configuração de redes é validada no carregamento das configurações. CIDRs inválidos impedem a inicialização.

## Configuração de implantação

Defina `SFI_TRUSTED_PROXY_IPS` com os IPs/CIDRs exatos dos proxies que se conectam diretamente à API. Exemplo apenas ilustrativo:

```dotenv
SFI_TRUSTED_PROXY_IPS=10.20.0.0/16,2001:db8:1234::/48
```

Não copie os CIDRs ilustrativos. Use os intervalos publicados pelo provedor/infraestrutura real. Prefira IPs ou CIDRs estreitos. A aplicação rejeita explicitamente `0.0.0.0/0` e `::/0`, pois confiar em toda a internet anula a proteção.

O proxy de borda deve sobrescrever ou acrescentar corretamente `X-Forwarded-For` e impedir acesso público direto à origem da API. Se houver mais de um proxy, documente a cadeia real e inclua somente os saltos controlados. A lista de confiança deve refletir os peers que realmente chegam à aplicação.

## Checklist antes do beta

- [ ] Identificar o provedor de hospedagem e os IPs/CIDRs dos proxies de entrada.
- [ ] Configurar `SFI_TRUSTED_PROXY_IPS` no ambiente da API.
- [ ] Restringir a origem para aceitar tráfego somente do proxy, quando a plataforma permitir.
- [ ] Confirmar em logs temporários e sem dados pessoais que o IP observado corresponde ao cliente de teste.
- [ ] Testar acesso direto à origem e tentativa de falsificação de `X-Forwarded-For`.
- [ ] Repetir os testes de limite de login, cadastro e recuperação por IP.

## Limite desta implementação

A API não adivinha os endereços do provedor. Até que a hospedagem seja escolhida e a configuração real seja testada, o rate limiting usa o peer da conexão como fallback seguro. Não declare a validação de IP de produção concluída somente porque os testes unitários passaram.
