# Avaliação do RAG

Data: 2026-12-17
Modelo de LLM: groq:openai/gpt-oss-120b
Modelo de embeddings: intfloat/multilingual-e5-small
Trechos recuperados por questão (k): 5

> Avaliação in-sample: o material de estudo foi escrito a partir destas mesmas provas, então estes números tendem a ser otimistas e não medem generalização para provas novas.

**Avaliação parcial: 0 de 533 questões avaliadas (lote interrompido: cota do LLM atingida ou provedor indisponível).** Rode `rag avaliar` de novo para continuar.

## Recuperação@5

Fração das questões com DOC conhecido cujo top-k contém um trecho daquele DOC (sem LLM).

| Conjunto | Com DOC 24 | Sem DOC 24 |
|---|---|---|
| prova | 87.0% (87/100) | 86.9% (86/99) |
| material | 100.0% (230/230) | 100.0% (230/230) |

## Acerto de múltipla escolha

### prova

| Banca | N | Com RAG | Sem RAG |
|---|---|---|---|
| Geral | 0 | — (0/0) | — (0/0) |

### material

| Banca | N | Com RAG | Sem RAG |
|---|---|---|---|
| Geral | 0 | — (0/0) | — (0/0) |

## Erros com RAG

Ids das questões respondidas errado (ou sem letra válida) com RAG.

- **prova** (0): nenhum
- **material** (0): nenhum
