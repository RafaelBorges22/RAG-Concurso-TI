// O que fica só neste navegador: a chave do LLM.
// Nada disso vai para o repositório nem fica guardado no servidor.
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
