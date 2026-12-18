// Estado das conversas compartilhado entre a lateral e o chat. A consulta ao material mora aqui,
// e não na tela, para continuar e cair na conversa certa mesmo se a pessoa trocar de tela no meio.
import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, ApiError } from "./api";
import {
  adicionarMensagem,
  carregarConversas,
  type Conversa,
  criarConversa,
  type Mensagem,
  novoId,
  removerConversa,
  removerMensagem,
  salvarConversas,
} from "./conversasEstado";
import type { NovaPergunta } from "./tipos";

interface ConversasCtx {
  conversas: Conversa[];
  pendentes: ReadonlySet<string>;
  /** Pergunta numa conversa (ou cria uma, se `conversaId` for null) e devolve o id dela. */
  perguntar(conversaId: string | null, texto: string, docId: string): string;
  tentarDeNovo(conversaId: string, erro: Extract<Mensagem, { papel: "erro" }>): void;
  apagar(conversaId: string): void;
}

const Contexto = createContext<ConversasCtx | null>(null);

function armazenamento(): Storage | null {
  try {
    return globalThis.localStorage ?? null;
  } catch {
    return null;
  }
}

const agora = () => new Date().toISOString();

export function ConversasProvider({ children }: { children: ReactNode }) {
  const [conversas, setConversas] = useState<Conversa[]>(() => carregarConversas(armazenamento()));
  const [pendentes, setPendentes] = useState<ReadonlySet<string>>(new Set());

  useEffect(() => salvarConversas(armazenamento(), conversas), [conversas]);

  const consultar = useCallback((conversaId: string, texto: string, docId: string) => {
    const corpo: NovaPergunta = { pergunta: texto };
    if (docId !== "") corpo.doc_ids = [Number(docId)];
    setPendentes((p) => new Set(p).add(conversaId));
    api
      .perguntar(corpo)
      .then(
        (resposta): Mensagem => ({ id: novoId(), papel: "assistente", resposta }),
        (e: unknown): Mensagem => ({
          id: novoId(),
          papel: "erro",
          detail: e instanceof ApiError ? e.detail : e instanceof Error ? e.message : String(e),
          pergunta: texto,
          docId,
        }),
      )
      .then((msg) => setConversas((cs) => adicionarMensagem(cs, conversaId, msg, agora())))
      .finally(() =>
        setPendentes((p) => {
          const n = new Set(p);
          n.delete(conversaId);
          return n;
        }),
      );
  }, []);

  const perguntar = useCallback(
    (conversaId: string | null, texto: string, docId: string) => {
      const id = conversaId ?? novoId();
      const msgId = novoId();
      setConversas((cs) =>
        conversaId
          ? adicionarMensagem(cs, id, { id: msgId, papel: "usuario", texto }, agora())
          : [criarConversa(id, msgId, texto, agora()), ...cs],
      );
      consultar(id, texto, docId);
      return id;
    },
    [consultar],
  );

  const tentarDeNovo = useCallback(
    (conversaId: string, erro: Extract<Mensagem, { papel: "erro" }>) => {
      setConversas((cs) => removerMensagem(cs, conversaId, erro.id));
      consultar(conversaId, erro.pergunta, erro.docId);
    },
    [consultar],
  );

  const apagar = useCallback((conversaId: string) => setConversas((cs) => removerConversa(cs, conversaId)), []);

  const valor = useMemo(
    () => ({ conversas, pendentes, perguntar, tentarDeNovo, apagar }),
    [conversas, pendentes, perguntar, tentarDeNovo, apagar],
  );
  return <Contexto.Provider value={valor}>{children}</Contexto.Provider>;
}

export function usarConversas(): ConversasCtx {
  const ctx = useContext(Contexto);
  if (!ctx) throw new Error("usarConversas precisa estar dentro de <ConversasProvider>.");
  return ctx;
}
