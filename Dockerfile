# Imagem do RAG Concursos: interface web compilada, dependências instaladas e material já indexado.
# A chave do LLM NÃO entra na imagem: passe-a ao rodar (docker compose lê o .env).

# 1) Compila a interface web (o Node fica só nesta etapa)
FROM node:24-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

# 2) Python + dependências + ingestão do material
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

# Indexa os PDFs na construção: baixa o modelo de embeddings para dentro da imagem e gera data/.
# Contribuições de visitantes já aprovadas: o GitHub Actions copia do repositório privado; localmente fica vazia.
COPY Documents/ Documents/
COPY provas.yaml ./
COPY contribuicoes-aprovadas/ contribuicoes-aprovadas/
ENV CONTRIBUICOES_DIR=/app/contribuicoes-aprovadas
RUN rag ingest

COPY --from=web /web/dist web/dist

# Roda sem root; o histórico de estudo fica num volume separado do índice.
RUN useradd --create-home --uid 1000 rag \
 && mkdir -p /app/historico \
 && chown -R rag:rag /app/data /app/historico
USER rag
ENV HISTORICO_DIR=/app/historico \
    HF_HUB_OFFLINE=1
VOLUME ["/app/historico"]
EXPOSE 8000
CMD ["rag", "servir", "--host", "0.0.0.0", "--port", "8000"]
