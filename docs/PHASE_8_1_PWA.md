# Fase 8.1 — Aplicativo web instalável (PWA)

## Entregue nesta etapa
- Manifesto PWA com nome, ícone, cores, orientação e modo standalone.
- Service worker registrado apenas em produção.
- Shell offline com página de indisponibilidade.
- Cache apenas de recursos estáticos versionados.
- Rotas /api nunca entram no cache: autenticação, saldos, transações e dados pessoais exigem conexão.
- Metadados de instalação mobile/desktop no HTML.

## Instalação
- Android/Chrome: menu do navegador > Instalar app / Adicionar à tela inicial.
- Desktop Chrome/Edge: ícone de instalação na barra de endereço ou menu > Instalar SFI.
- iOS/Safari: Compartilhar > Adicionar à Tela de Início; suporte ao ícone/tela inicial depende das regras do Safari.

## Limites
- Este pacote é um PWA, não um aplicativo nativo publicado em lojas.
- Offline é somente uma tela informativa; nenhuma informação financeira é armazenada offline.
- Aplicativos nativos Android/iOS e desktop via Capacitor/Tauri ainda não foram construídos.
- Push notifications, sincronização em background e biometria nativa ainda pendentes.

## Segurança do cache
- O service worker nunca intercepta ou armazena respostas da API; dados financeiros continuam dependentes de conexão autenticada.
