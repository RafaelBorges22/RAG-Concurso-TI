// Único módulo que faz HTTP. O modo demo troca este objeto `api` por uma versão com localStorage.
import { carregarChave } from "./preferencias";
import type {
  Config,
  Desempenho,
  Filtros,
  NovaPergunta,
  NovaResposta,
  NovoSimulado,
  Resultado,
  RespostaPergunta,
  Revisao,
  Simulado,
} from "./tipos";

export class ApiError extends Error {
  status: number;
  detail: string;

  /** `status` 0 = sem resposta do servidor (rede fora do ar). */
  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

async function detalheDoErro(resposta: Response): Promise<string> {
  try {
    const corpo: unknown = await resposta.json();
    if (corpo && typeof corpo === "object" && "detail" in corpo && typeof corpo.detail === "string") {
      return corpo.detail;
    }
  } catch {
    // corpo não é JSON: cai na mensagem genérica
  }
  return `Erro ${resposta.status}.`;
}

export async function chamar<T>(
  metodo: string,
  caminho: string,
  corpo?: unknown,
  extras: Record<string, string> = {},
): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json", ...extras };
  const init: RequestInit = { method: metodo, headers };
  if (corpo instanceof FormData) {
    init.body = corpo; // o navegador põe o Content-Type multipart com o boundary
  } else if (corpo !== undefined) {
    headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(corpo);
  }
  let resposta: Response;
  try {
    resposta = await fetch(caminho, init);
  } catch {
    throw new ApiError(0, "Sem conexão com o servidor.");
  }
  if (!resposta.ok) {
    throw new ApiError(resposta.status, await detalheDoErro(resposta));
  }
  try {
    return (await resposta.json()) as T;
  } catch {
    throw new ApiError(resposta.status, "Resposta inválida do servidor.");
  }
}

/** Chave do LLM salva neste navegador, enviada só nas perguntas; o servidor usa e descarta. */
function cabecalhosDoLLM(): Record<string, string> {
  const c = carregarChave();
  return c ? { "X-LLM-Provedor": c.provedor, "X-LLM-Chave": c.chave, "X-LLM-Modelo": c.modelo } : {};
}

// No site público o servidor não guarda simulados: o criado fica nesta aba (sessionStorage) até ela fechar.
const PREFIXO_SIMULADO = "rag-concursos:simulado:";

function guardarSimulado(sim: Simulado): Simulado {
  try {
    sessionStorage.setItem(PREFIXO_SIMULADO + sim.id, JSON.stringify(sim));
  } catch {
    // sem armazenamento: o simulado só não sobrevive a recarregar a página
  }
  return sim;
}

function simuladoGuardado(id: number | string): Simulado | null {
  try {
    const bruto = sessionStorage.getItem(PREFIXO_SIMULADO + String(id));
    return bruto ? (JSON.parse(bruto) as Simulado) : null;
  } catch {
    return null;
  }
}

async function verSimulado(id: number | string): Promise<Simulado> {
  try {
    return await chamar<Simulado>("GET", `/api/simulados/${encodeURIComponent(String(id))}`);
  } catch (e) {
    const guardado = e instanceof ApiError && e.status === 404 ? simuladoGuardado(id) : null;
    if (guardado) return guardado;
    throw e;
  }
}

export const api = {
  contribuir: (dados: FormData) => chamar<{ recebido: boolean }>("POST", "/api/contribuicoes", dados),
  config: () => chamar<Config>("GET", "/api/config"),
  filtros: () => chamar<Filtros>("GET", "/api/filtros"),
  criarSimulado: async (c: NovoSimulado) => guardarSimulado(await chamar<Simulado>("POST", "/api/simulados", c)),
  verSimulado,
  responder: (r: NovaResposta) => chamar<Resultado>("POST", "/api/respostas", r),
  desempenho: () => chamar<Desempenho>("GET", "/api/desempenho"),
  revisao: () => chamar<Revisao>("GET", "/api/revisao"),
  perguntar: (p: NovaPergunta) => chamar<RespostaPergunta>("POST", "/api/perguntar", p, cabecalhosDoLLM()),
};
