#!/bin/sh
# Entrada do container. Com argumentos, roda só o comando pedido (ex.: `docker run IMAGEM rag ingest`, usado no CI).
# Sem argumentos: ingere o material no Postgres se INGERIR_AO_INICIAR=true (o compose local) e sobe o servidor.
# A ingestão é incremental: só reprocessa os PDFs que mudaram, então os inícios seguintes levam segundos.
set -e

if [ "$#" -gt 0 ]; then
    exec "$@"
fi

if [ "${INGERIR_AO_INICIAR:-false}" = "true" ]; then
    echo "Ingerindo o material no banco (a primeira vez leva alguns minutos)..."
    rag ingest
fi

exec rag servir --host 0.0.0.0 --port 8000
