# Contabilidade Residencial

Aplicação pessoal para receber comprovantes e movimentações, processar os arquivos e consultar gastos sem duplicar pagamentos.

## Escopo inicial

1. Upload de imagens e documentos para o backend, com confirmação do resultado.
2. Extração assistida de dados e persistência no MongoDB; a compra é um gasto e cartão/vale são pagamentos associados, nunca gastos adicionais.
3. Telas de consulta dos documentos/gastos e resumo de insights.

## Desenvolvimento local

Requisitos: Python 3.11+, Node.js 20+, MongoDB, Tesseract com idiomas `por` e `eng`, e Poppler (`pdftotext`) para extratos PDF com texto embutido.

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

Quando o OCR reconhece subtotal, desconto e total líquido, o documento guarda os três e indica se `subtotal - desconto = total`. Totais agregados de faturas e extratos nunca viram despesas; históricos com transações individuais seguem a classificação por linha abaixo. A conciliação entre comprovante e lançamento bancário ainda não é presumida apenas por semelhança de valor.

Capturas de histórico bancário e cartão são classificadas por linha: compras identificadas entram como despesas idempotentes; Pix recebido, Pix enviado, estorno e pagamento de fatura ficam separados e não são contados como uma nova compra. Capturas sobrepostas deduplicam por data, hora, descrição, valor e tipo. Linhas sem data/hora ou identificação confiável permanecem para revisão; telas de atividade da Uber servem como comprovantes de apoio e não são somadas outra vez ao histórico bancário.

Tesseract e Poppler executam localmente, sem envio a serviços externos. PDFs de extrato Neon no formato textual “Extrato por período” têm seus lançamentos individuais extraídos; PDFs digitalizados sem texto embutido permanecem pendentes e exigem OCR de PDF. PIX recebido, resgate/aplicação, transferência e pagamento de fatura não entram como compra; PIX enviado a comerciantes reconhecidos pode ser classificado como despesa. Estornos são registrados como valores negativos. A classificação é heurística e deve ser revisada; não substitui validação fiscal nem garante conciliação automática de todo pagamento. Dados pessoais não devem ser adicionados a fixtures ou commits públicos; os testes usam conteúdo sintético.

## Notas fiscais, preços e estoque

O envio aceita imagens HEIC/HEIF além dos formatos existentes. O OCR local extrai dados da empresa, data, hora, endereço e itens da nota. O total da nota gera um único gasto. Na tela **Notas fiscais**, revise os campos e os itens antes de adicionar ao estoque. A comparação usa preços líquidos por unidade ou kg das notas revisadas. Em **Estoque**, registre baixas por consumo ou perda.

As coleções existentes continuam armazenando documentos e gastos. A coleção `inventory` guarda saldos e movimentações. Notas antigas podem ser reprocessadas pela tela. A leitura depende da qualidade da imagem e exige revisão dos códigos e valores.

O backend lê `backend/.env` quando presente. Configure `MONGODB_URI`, `MONGODB_DATABASE` e `UPLOAD_STORAGE_DIR` nesse arquivo local ou no ambiente do processo. O arquivo deve permanecer fora do Git. `GET /api/health` verifica o acesso ao banco.

No Debian, o arquivo `ecosystem.config.cjs` inicia a API e a prévia do frontend pelo PM2. Faça o build do frontend antes de iniciar. Defina `WEB_HOST` para o endereço de rede desejado. A API escuta apenas em loopback.

## Testes

```bash
cd backend
pytest -q
cd ../frontend
npm test
npm run build
```

O teste Mongo/OCR ponta a ponta é marcado `integration` e só roda quando `TEST_MONGODB_URI` aponta para uma instância descartável isolada. Ele cria e remove um banco com nome `contabilidade_residencial_test_*`; nunca aponte esse teste para a base de uso pessoal.

## MongoDB exclusivo no Debian

A instalação no Debian usa MongoDB autenticado em `127.0.0.1:27018`, com
usuário `contabilidade_app` limitado a `readWrite` no banco
`contabilidade_residencial`. A API recebe a URI pelo arquivo ignorado
`backend/.env`, com permissão 0600. As credenciais administrativas ficam em
`~/.local/state/contabilidade-residencial/mongodb-credentials.json`, também
com permissão 0600. Mantenha esses arquivos fora do Git e faça backup seguro.

O processo MongoDB pode ser iniciado pelo PM2 com
`pm2 start ecosystem.mongo.config.cjs` após a inicialização dos usuários.
A instância tem armazenamento próprio e não importa dados de outras instâncias.
