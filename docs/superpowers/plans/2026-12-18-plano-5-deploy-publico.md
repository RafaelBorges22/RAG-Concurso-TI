# Plano 5: deploy público com a chave de cada pessoa

**Objetivo:** publicar o RAG Concursos num endereço aberto (Hugging Face Spaces, via Docker), onde cada visitante usa a
própria chave do Groq ou do Gemini e tem o próprio histórico de estudo.

**Arquitetura:** um `MODO_PUBLICO` no servidor. Nele o servidor nunca usa chave própria: a chave vem do navegador a
cada pergunta (cabeçalhos HTTP), é usada só naquela chamada e não é guardada nem registrada. O histórico vira um
arquivo SQLite por visitante, escolhido por um identificador anônimo que o navegador gera. Fora do modo público
(uso local) nada muda.

## Decisões

- **Chave por requisição:** cabeçalhos `X-LLM-Provedor` (`groq` | `gemini`), `X-LLM-Chave`, `X-LLM-Modelo`.
  Com chave no cabeçalho, ela é usada também no modo local. Sem chave: modo local usa o `.env`; modo público
  responde 401 `Adicione a sua chave de API em Configurações para usar o chat.`
- **A chave nunca aparece em mensagens de erro:** o texto do erro do provedor passa por uma limpeza que troca a chave
  por `***`.
- **Histórico por visitante:** cabeçalho `X-Usuario` (UUID). No modo público é obrigatório nas rotas de estudo
  (400 sem ele) e o banco é `HISTORICO_DIR/usuarios/<uuid>.db`. No modo local o cabeçalho é ignorado e vale o
  `desempenho.db` de sempre (o histórico atual não muda de lugar). Nenhuma migração de esquema.
- **Limite de uso:** `LIMITE_PERGUNTAS_POR_MINUTO` por IP no `/api/perguntar` (0 = sem limite; o Space usa 10).
  Resposta 429. No modo público o uvicorn confia nos cabeçalhos de proxy para ver o IP real.
- **`GET /api/config`:** `{modo_publico, provedores: [{nome, modelo_padrao}]}`. O modelo padrão do Groq é
  `openai/gpt-oss-120b`; o do Gemini vem de `GEMINI_MODEL` (pode ser vazio, e aí a pessoa digita).
- **Front-end:**
  - tela `/configuracoes`: provedor, modelo e chave (campo de senha), botões Salvar e Apagar a chave. A chave fica
    só no `localStorage` deste navegador.
  - `api.ts` manda `X-Usuario` em toda chamada e os `X-LLM-*` quando há chave salva.
  - no modo público e sem chave, o chat mostra um aviso com link para Configurações e não deixa enviar.
  - item "Configurações" na barra lateral.
- **Deploy:**
  - GitHub Actions publica a imagem em `ghcr.io/rafaelborges22/rag-concurso-ti` a cada push na `main`.
  - O Space do Hugging Face tem só um `README.md` (cabeçalho do Spaces) e um `Dockerfile` de duas linhas
    (`FROM` a imagem do GHCR + `MODO_PUBLICO=1`). Ficam em `deploy/huggingface/`.
- **Fora do escopo:** login, histórico que sobrevive a reinícios no plano gratuito do Spaces (o disco é temporário;
  fica documentado), histórico das conversas do chat no servidor (já fica no navegador).

## Tarefas

1. **Back-end:** `modo_publico`, `limite_perguntas_por_minuto` em `Settings`; `build_llm_da_requisicao`;
   limpeza da chave nos erros; `X-Usuario` → banco por visitante; `GET /api/config`; limitador; proxy headers no
   `rag servir`. Testes em `tests/test_api.py` e `tests/test_llm_client.py`.
2. **Front-end:** `chaveLLM.ts` e `usuario.ts` (localStorage), cabeçalhos no `api.ts`, `api.config`, página
   `Configuracoes`, aviso no chat, item na lateral. Testes com Vitest.
3. **Deploy:** workflow do GHCR, `deploy/huggingface/`, README (seção "Publicar na internet").

## Riscos para revisar

- Chave vazando em log, erro ou cache → teste que confere que a chave não aparece no `detail` do erro.
- Visitante lendo histórico de outro → `X-Usuario` validado como UUID (sem `../`), teste de isolamento.
- Uso local quebrando → testes existentes continuam sem cabeçalhos.
