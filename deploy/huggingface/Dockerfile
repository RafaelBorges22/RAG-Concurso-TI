# Space do Hugging Face: usa a imagem publicada pelo GitHub Actions e liga o modo público.
# Cada visitante informa a própria chave do Groq ou do Gemini em Configurações; o Space não guarda chave nenhuma.
# O banco é o Postgres do Neon: DATABASE_URL (papel rag_publico, criado por `rag criar-papel-publico`) é um segredo do
# Space. O Space não ingere: o GitHub Actions roda `rag ingest` no Neon depois de publicar a imagem.
FROM ghcr.io/rafaelborges22/rag-concurso-ti:latest

ENV MODO_PUBLICO=true \
    INGERIR_AO_INICIAR=false \
    LIMITE_PERGUNTAS_POR_MINUTO=10 \
    LIMITE_ESCRITAS_POR_MINUTO=30
