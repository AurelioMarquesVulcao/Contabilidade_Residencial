# Contabilidade Residencial

Aplicação pessoal para receber comprovantes e movimentações, processar os arquivos e consultar gastos sem duplicar pagamentos.

## Escopo inicial

1. Upload de imagens e documentos para o backend, com confirmação do resultado.
2. Extração assistida de dados e persistência no MongoDB; a compra é um gasto e cartão/vale são pagamentos associados, nunca gastos adicionais.
3. Telas de consulta dos documentos/gastos e resumo de insights.

## Desenvolvimento local

Requisitos: Python 3.11+, Node.js 20+, MongoDB e Tesseract com idiomas `por` e `eng`.

```bash
cd backend
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
export MONGODB_URI='mongodb://localhost:27017'
export MONGODB_DATABASE='contabilidade_residencial'
export UPLOAD_STORAGE_DIR='./data/uploads'
uvicorn app.main:app --reload
```

Em outro terminal (o Vite encaminha `/api` para `127.0.0.1:8000`):

```bash
cd frontend
npm install
npm run dev
```

O backend aceita imagens e PDFs em `POST /api/uploads`. Após gravar o arquivo, a interface chama `POST /api/processing/{upload_id}` automaticamente e mostra separadamente o resultado do upload e do OCR. `GET /api/expenses` lista compras e respectivos pagamentos. `GET /api/insights?month=YYYY-MM` calcula o resumo mensal a partir das despesas.

## Modelo e limites do MVP

- `uploads`: metadados no MongoDB e binário no diretório local configurado.
- `documents`: resultado do OCR e status do comprovante.
- `expenses`: uma compra/nota corresponde a no máximo um gasto, com chave idempotente.
- `payments`: cartão, vale, Pix etc. associados ao gasto, nunca somados como novas despesas.

Quando o OCR reconhece subtotal, desconto e total líquido, o documento guarda os três e indica se `subtotal - desconto = total`. Faturas/extratos/prints de atividade são classificados como documentos pendentes e não viram gastos pelo valor agregado. O vínculo automático dos lançamentos de um extrato com uma nota individual ainda exige uma etapa de revisão; não se afirma conciliação apenas por semelhança de valor.

Tesseract executa localmente, sem serviços externos pagos. OCR e normalização são heurísticos e precisam de revisão; não substituem validação fiscal. PDF é aceito no upload, mas permanece `pending` até haver suporte OCR para PDF. O processamento atual prioriza comprovantes com um total; não promete extrair todos os itens de toda nota nem associar automaticamente movimentações múltiplas de extratos. Dados pessoais não devem ser adicionados a fixtures ou commits públicos; os testes usam conteúdo sintético.

## Testes

```bash
cd backend
pytest -q
cd ../frontend
npm test
npm run build
```

O teste Mongo/OCR ponta a ponta é marcado `integration` e só roda quando `TEST_MONGODB_URI` aponta para uma instância descartável isolada. Ele cria e remove um banco com nome `contabilidade_residencial_test_*`; nunca aponte esse teste para a base de uso pessoal.
