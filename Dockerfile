# Imagem do RAG Concursos: interface web compilada, dependências, modelo de embeddings e os PDFs do material.
# O índice fica no Postgres (DATABASE_URL): o container ingere ao iniciar se INGERIR_AO_INICIAR=true.
# Nem a chave do LLM nem a senha do banco entram na imagem: passe-as ao rodar (docker compose lê o .env).

# 1) Compila a interface web (o Node fica só nesta etapa)
FROM node:24-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

# 2) Python + dependências + modelo de embeddings + material
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.16 /uv /usr/local/bin/uv
ENV UV_NO_CACHE=1 \
    UV_COMPILE_BYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/app/modelos
WORKDIR /app

# Dependências do uv.lock, trocando o torch com CUDA (vários GB) pelo build só para CPU.
COPY pyproject.toml uv.lock README.md ./
RUN uv export --frozen --no-dev --no-emit-project --no-hashes > /tmp/todas.txt \
 && TORCH=$(grep '^torch==' /tmp/todas.txt | cut -d'=' -f3 | cut -d' ' -f1) \
 && grep -vE '^(torch|triton|nvidia-|cuda-)' /tmp/todas.txt > /tmp/req.txt \
 && uv pip install --system --index-url https://download.pytorch.org/whl/cpu "torch==${TORCH}" \
 && uv pip install --system -r /tmp/req.txt \
 && rm /tmp/todas.txt /tmp/req.txt

COPY src/ src/
RUN uv pip install --system --no-deps .

# Baixa o modelo de embeddings para dentro da imagem (o container roda offline).
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('intfloat/multilingual-e5-small')"

# O material que o `rag ingest` lê ao iniciar (ou no CI, contra o banco público).
# Contribuições de visitantes já aprovadas: o GitHub Actions copia do repositório privado; localmente fica vazia.
COPY Documents/ Documents/
COPY provas.yaml ./
COPY contribuicoes-aprovadas/ contribuicoes-aprovadas/
ENV CONTRIBUICOES_DIR=/app/contribuicoes-aprovadas

COPY --from=web /web/dist web/dist

COPY docker/iniciar.sh docker/iniciar.sh

# AWS Lambda Web Adapter: no Lambda, repassa cada invocação ao servidor da porta 8000 (o mesmo do compose). Fora do
# Lambda o arquivo fica parado e não faz nada. ASYNC_INIT: o início (importar torch etc.) pode passar dos 10 s do Lambda.
# Prontidão por TCP (porta aberta): com SEGREDO_ORIGEM, um GET sem o segredo levaria 403.
COPY --from=public.ecr.aws/awsguru/aws-lambda-adapter:1.1.0@sha256:17cfd08eff1dfea3f6a9a1e9c65fdac80aa4919b6085e746615530f43f57d2f1 \
     /lambda-adapter /opt/extensions/lambda-adapter
ENV AWS_LWA_PORT=8000 \
    AWS_LWA_READINESS_CHECK_PROTOCOL=tcp \
    AWS_LWA_ASYNC_INIT=true

# Roda sem root; os dados ficam todos no Postgres.
RUN useradd --create-home --uid 1000 rag \
 && chmod 755 /app/docker/iniciar.sh \
 && chown -R rag:rag /app/modelos
USER rag
ENV HF_HUB_OFFLINE=1 \
    INGERIR_AO_INICIAR=false
EXPOSE 8000
ENTRYPOINT ["/app/docker/iniciar.sh"]
