// Único módulo que faz HTTP. O modo demo troca este objeto `api` por uma versão com localStorage.
import type {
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

export async function chamar<T>(metodo: string, caminho: string, corpo?: unknown): Promise<T> {
  const init: RequestInit = { method: metodo, headers: { Accept: "application/json" } };
  if (corpo !== undefined) {
    init.headers = { Accept: "application/json", "Content-Type": "application/json" };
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

export const api = {
  filtros: () => chamar<Filtros>("GET", "/api/filtros"),
  criarSimulado: (c: NovoSimulado) => chamar<Simulado>("POST", "/api/simulados", c),
  verSimulado: (id: number | string) =>
    chamar<Simulado>("GET", `/api/simulados/${encodeURIComponent(String(id))}`),
  responder: (r: NovaResposta) => chamar<Resultado>("POST", "/api/respostas", r),
  desempenho: () => chamar<Desempenho>("GET", "/api/desempenho"),
  revisao: () => chamar<Revisao>("GET", "/api/revisao"),
  perguntar: (p: NovaPergunta) => chamar<RespostaPergunta>("POST", "/api/perguntar", p),
};
