# Backend de upload (desenvolvimento)

Backend isolado em `backend/app`, sem OCR nem dependência do frontend. Aceita até 10 arquivos por chamada, PDFs e imagens JPEG/PNG/GIF/WebP, com limite de 10 MiB por arquivo. A API valida tipo declarado e assinatura básica, grava os arquivos em disco e salva metadados/estado no MongoDB. Nomes recebidos nunca são usados como caminho de armazenamento.

## Setup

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

Exemplo sintético:

```bash
curl -F 'files=@./exemplo.pdf;type=application/pdf' \
     -F 'files=@./exemplo.png;type=image/png' \
     http://localhost:8000/api/uploads
```

## Testes

```bash
cd backend
python3 -m pytest -q tests/test_upload.py
```

Os testes usam fixtures sintéticas, `tmp_path` e um repositório em memória; não exigem conexão MongoDB.
