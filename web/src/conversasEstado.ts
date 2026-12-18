// Conversas do chat: funções puras e persistência no navegador (localStorage).
// A API responde uma pergunta por vez; a conversa é só o histórico que a interface guarda.
import type { RespostaPergunta } from "./tipos";

export const CHAVE_CONVERSAS = "rag-concursos:conversas:v1";
const MAX_CONVERSAS = 50;
const MAX_TITULO = 48;

export type Mensagem =
  | { id: string; papel: "usuario"; texto: string }
  | { id: string; papel: "assistente"; resposta: RespostaPergunta }
  | { id: string; papel: "erro"; detail: string; pergunta: string; docId: string };

export interface Conversa {
  id: string;
  titulo: string;
  atualizada_em: string;
  mensagens: Mensagem[];
}

interface Armazenamento {
  getItem(chave: string): string | null;
  setItem(chave: string, valor: string): void;
}

export function tituloDe(texto: string): string {
  const linha = (texto.trim().split("\n")[0] ?? "").replace(/\s+/g, " ").trim();
  return linha.length > MAX_TITULO ? `${linha.slice(0, MAX_TITULO - 1).trimEnd()}…` : linha;
}

export function criarConversa(id: string, mensagemId: string, texto: string, agora: string): Conversa {
  return {
    id,
    titulo: tituloDe(texto),
    atualizada_em: agora,
    mensagens: [{ id: mensagemId, papel: "usuario", texto }],
  };
}

/** Acrescenta a mensagem e leva a conversa para o topo da lista (a mais recente primeiro). */
export function adicionarMensagem(lista: Conversa[], conversaId: string, msg: Mensagem, agora: string): Conversa[] {
  const atual = lista.find((c) => c.id === conversaId);
  if (!atual) return lista;
  const nova = { ...atual, atualizada_em: agora, mensagens: [...atual.mensagens, msg] };
  return [nova, ...lista.filter((c) => c.id !== conversaId)];
}

export function removerMensagem(lista: Conversa[], conversaId: string, mensagemId: string): Conversa[] {
  return lista.map((c) =>
    c.id === conversaId ? { ...c, mensagens: c.mensagens.filter((m) => m.id !== mensagemId) } : c,
  );
}

export function removerConversa(lista: Conversa[], conversaId: string): Conversa[] {
  return lista.filter((c) => c.id !== conversaId);
}

function ehConversa(x: unknown): x is Conversa {
  if (typeof x !== "object" || x === null) return false;
  const c = x as Record<string, unknown>;
  return (
    typeof c.id === "string" &&
    typeof c.titulo === "string" &&
    typeof c.atualizada_em === "string" &&
    Array.isArray(c.mensagens)
  );
}

export function carregarConversas(arm: Armazenamento | null): Conversa[] {
  if (!arm) return [];
  try {
    const bruto = JSON.parse(arm.getItem(CHAVE_CONVERSAS) ?? "[]");
    return Array.isArray(bruto) ? bruto.filter(ehConversa) : [];
  } catch {
    return [];
  }
}

export function salvarConversas(arm: Armazenamento | null, lista: Conversa[]): void {
  if (!arm) return;
  try {
    arm.setItem(CHAVE_CONVERSAS, JSON.stringify(lista.slice(0, MAX_CONVERSAS)));
  } catch {
    // Sem espaço ou armazenamento bloqueado: o chat continua funcionando, só não lembra depois.
  }
}

export function novoId(): string {
  return globalThis.crypto?.randomUUID?.() ?? `${Date.now().toString(36)}${Math.random().toString(36).slice(2)}`;
}
