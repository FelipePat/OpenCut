# OpenCut Desktop — Frontend

Interface React, TypeScript, Vite, Tailwind CSS, shadcn/ui e Lucide, com navegação pelo TanStack Router.

A SPA consome o motor Python local pela API JSON do FastAPI. Não há serviço em nuvem, autenticação ou chave secreta no frontend.

## Executar no Windows 10/11

Instale Node.js 22.12 ou mais recente. No terminal:

```powershell
cd frontend
npm install
npm run dev
```

Em outro terminal, inicie o backend na raiz do repositório:

```powershell
uv run opencut ui
```

O Vite roda com base `/app/` e encaminha `/api` para `http://127.0.0.1:8000`. Abra o endereço indicado no terminal.

Para gerar a versão de produção servida pelo FastAPI em `/app`:

```powershell
npm run build
```

Testes e tipos:

```powershell
npm test
npx tsc --noEmit
```

## Páginas

Dashboard, projetos, novo projeto (arquivo local ou URL, drag and drop), análise, editor com player real, renderização e configurações.

Projetos, candidatos, jobs e renders vêm sempre da API `/api`; o progresso é acompanhado por SSE. Apenas preferências locais da interface ficam em `localStorage`.

## Integração com o Python

- `src/features/workspace/api.ts`: cliente HTTP tipado.
- `src/features/workspace/queries.ts`: React Query e SSE.
- `src/features/workspace/store.tsx`: estado real de projetos e preferências.
- O FastAPI serve o build em `/app` com fallback para `index.html`; sem build a rota retorna `503`.
- A UI Jinja original continua disponível em `/` até a paridade funcional.
