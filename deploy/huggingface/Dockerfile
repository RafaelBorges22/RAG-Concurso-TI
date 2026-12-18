# Space do Hugging Face: usa a imagem publicada pelo GitHub Actions e liga o modo público.
# Cada visitante informa a própria chave do Groq ou do Gemini em Configurações; o Space não guarda chave nenhuma.
FROM ghcr.io/rafaelborges22/rag-concurso-ti:latest

ENV MODO_PUBLICO=true \
    LIMITE_PERGUNTAS_POR_MINUTO=10 \
    LIMITE_ESCRITAS_POR_MINUTO=30
