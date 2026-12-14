
## Backend de upload (desenvolvimento)

Backend isolado em `backend/`, sem OCR nem dependência do frontend. Aceita até 10 arquivos por chamada, PDFs e imagens JPEG/PNG/GIF/WebP, com limite de 10 MiB por arquivo. A API valida tipo declarado e assinatura básica, grava os arquivos em disco e salva metadados/estado no MongoDB. Nomes recebidos nunca são usados como caminho de armazenamento.

### Setup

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

MongoDB deve estar disponível localmente. A coleção `uploads` é criada pelo driver conforme necessário. `POST /api/uploads` recebe formulário `multipart/form-data` com um ou mais campos `files`. Resposta `201` inclui identificador, nome original, tipo, tamanho, estado `stored` e data UTC para verificar o resultado. Erros de validação retornam `400`. Arquivo armazenado é removido caso não seja possível persistir os metadados.

Exemplo sintético de chamada:

```bash
curl -F 'files=@./exemplo.pdf;type=application/pdf' \
     -F 'files=@./exemplo.png;type=image/png' \
     http://localhost:8000/api/uploads
```

### Testes unitários

```bash
cd backend
python3 -m pytest
```

Os testes usam fixtures sintéticas, `tmp_path` e um repositório em memória; não exigem conexão MongoDB.

## Processamento de uploads

`POST /api/processing/{upload_id}` processa um upload previamente salvo. Imagens são lidas do caminho local registrado no upload e passam pelo TesseractOCR local; o texto extraído é normalizado e persistido em `documents`, com uma despesa principal em `expenses` e zero ou mais meios de pagamento associados em `payments`. PDF é registrado com `status: pending` e `reason: pdf_ocr_unsupported` até haver suporte OCR.

A chave `idempotency_key` vem do hash SHA-256 do texto OCR normalizado (para PDFs, usa o ID do upload). Ela é única por documento/despesa; cada pagamento usa a chave do documento mais seu índice. Índices únicos e gravações upsert/setOnInsert tornam chamadas repetidas idempotentes: pagamentos não são convertidos em despesas, e um comprovante tem no máximo uma despesa principal.

## Consultas read-only de despesas e insights

`GET /api/expenses?limit=100` lista até 100 despesas, ordenadas pela criação mais recente (limite aceito de 1 a 100). Cada despesa representa uma compra; pagamentos são retornados apenas como vínculos associados por `document_idempotency_key` e não entram em totais. O objeto inclui `id`, comerciante, valor/moeda, datas, resumo opcional do documento, pagamentos (`method`, `amount`, `raw_label`) e reconciliação (`payments_total`, `matches`; `matches` é `null` quando não há pagamentos).

`GET /api/insights?month=YYYY-MM` agrega despesas pela data de compra no mês informado e retorna moeda, mês, total, quantidade, média, agrupamento por comerciante e contagens de reconciliação. Pagamentos nunca são somados ao total: despesas com pagamentos de mesmo total são `matched`, com diferença `unmatched`, e sem pagamentos `unknown`. Endpoints não expõem `ObjectId` interno nem `source_text` do OCR. Não alteram uploads, documentos, despesas ou pagamentos.
