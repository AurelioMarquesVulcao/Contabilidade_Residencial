# Interface residencial

Frontend React + TypeScript + Vite com telas de envio, gastos e insights. A tela de envio aceita JPG, PNG, GIF, WebP e PDF até 10 MB; cada arquivo é enviado para `POST /api/uploads` como `FormData` e, após confirmação do backend, inicia OCR via `POST /api/processing/{upload_id}`. Os estados de armazenamento e análise são exibidos separadamente.

## Requisitos

- Node.js 20 ou superior
- npm 9 ou superior

## Desenvolvimento local

```sh
cd frontend
npm install
npm run dev
```

O Vite serve a interface em `http://localhost:5173` e já encaminha `/api` para o backend local em `http://127.0.0.1:8000`. Inicie o backend conforme as instruções do README raiz antes de enviar arquivos.

## Testes e build

```sh
npm test
npm run build
```

Os testes de componente usam Vitest, jsdom e Testing Library; os endpoints são simulados, sem dados pessoais nem serviço externo.
