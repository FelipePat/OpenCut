# OpenCut Desktop — Frontend

Interface independente em React, TypeScript, Vite, Tailwind CSS, shadcn/ui e Lucide, com navegação pelo TanStack Router.

Este diretório não altera nem substitui o motor Python em `../src`. Nenhum serviço Lovable, backend em nuvem, autenticação ou chave secreta é necessário para executar a interface.

## Executar no Windows 10/11

Instale Node.js 22.12 ou mais recente. No terminal:

```powershell
cd frontend
npm install
npm run dev
```

Abra o endereço indicado no terminal. Para gerar a versão de produção:

```powershell
npm run build
npm run preview
```

Testes: `npm test` (após a primeira execução ou build, que gera as rotas).

## Páginas

Dashboard, projetos (pesquisa, ordenação, filtros, cards/lista e exclusão com confirmação), novo projeto (arquivo local ou URL, drag and drop), análise, editor, renderização e configurações.

Projetos e preferências são salvos localmente. As imagens são arquivos locais, e as fontes são do sistema. Os projetos de exemplo e seus processamentos são demonstrativos. Não há transcrição, processamento com IA, renderização real ou player de vídeo conectado nesta etapa.

## Integração futura com o Python

O host Windows poderá expor a ponte tipada `window.openCutDesktop`, definida em `src/features/workspace/local-bridge.ts`:

- `selectVideo()` — seleção nativa de um vídeo;
- `selectDirectory()` — seleção nativa da pasta de saída;
- `analyze({ projectId, source, options })` — encaminhamento ao motor Python original.

`options` inclui pasta de saída, idioma, auto-crop e legendas. No navegador, a seleção recebe apenas o nome do arquivo, não o caminho absoluto do Windows, e não envia o vídeo a nenhuma nuvem. O adaptador local, eventos de progresso, acesso aos arquivos, renderização e empacotamento Electron ainda precisam ser implementados.

A versão exportada usa Vite e TanStack Router como aplicação frontend, sem o ambiente de hospedagem e sem os componentes de diagnóstico exclusivos do Lovable. O motor Python continua separado.
