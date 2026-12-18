// O que fica só neste navegador: o identificador anônimo do visitante e a chave do LLM.
// Nada disso vai para o repositório nem fica guardado no servidor.
import { novoId } from "./conversasEstado";

export const CHAVE_USUARIO = "rag-concursos:usuario";
export const CHAVE_LLM = "rag-concursos:llm:v1";

export type Provedor = "groq" | "gemini";

export interface ChaveLLM {
  provedor: Provedor;
  chave: string;
  /** Vazio = modelo padrão do provedor. */
  modelo: string;
}

function armazenamento(): Storage | null {
  try {
    return typeof localStorage === "undefined" ? null : localStorage;
  } catch {
    return null;
  }
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Identificador anônimo deste navegador (separa o histórico de estudo no site público). */
export function usuarioId(): string {
  const arm = armazenamento();
  const salvo = arm?.getItem(CHAVE_USUARIO);
  if (salvo && UUID.test(salvo)) return salvo;
  const id = novoId();
  try {
    arm?.setItem(CHAVE_USUARIO, id);
  } catch {
    // sem armazenamento: o id vale só enquanto a página estiver aberta
  }
  return id;
}

export function carregarChave(): ChaveLLM | null {
  try {
    const bruto = armazenamento()?.getItem(CHAVE_LLM);
    if (!bruto) return null;
    const v: unknown = JSON.parse(bruto);
    if (!v || typeof v !== "object") return null;
    const { provedor, chave, modelo } = v as Record<string, unknown>;
    if ((provedor !== "groq" && provedor !== "gemini") || typeof chave !== "string" || !chave.trim()) return null;
    return { provedor, chave, modelo: typeof modelo === "string" ? modelo : "" };
  } catch {
    return null;
  }
}

export function salvarChave(c: ChaveLLM): void {
  armazenamento()?.setItem(CHAVE_LLM, JSON.stringify({ ...c, chave: c.chave.trim(), modelo: c.modelo.trim() }));
}

export function apagarChave(): void {
  armazenamento()?.removeItem(CHAVE_LLM);
}
