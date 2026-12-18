import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError, chamar } from "./api";

function resposta(status: number, corpo?: unknown): Response {
  const texto = corpo === undefined ? "erro interno" : JSON.stringify(corpo);
  return new Response(texto, {
    status,
    headers: { "Content-Type": corpo === undefined ? "text/plain" : "application/json" },
  });
}

describe("chamar", () => {
  const fetchOriginal = globalThis.fetch;
  let fetchFalso: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchFalso = vi.fn();
    globalThis.fetch = fetchFalso as unknown as typeof fetch;
  });

  afterEach(() => {
    globalThis.fetch = fetchOriginal;
  });

  it("devolve o JSON de uma resposta 200", async () => {
    fetchFalso.mockResolvedValue(resposta(200, { bancas: ["FGV"] }));
    await expect(chamar("GET", "/api/filtros")).resolves.toEqual({ bancas: ["FGV"] });
    expect(fetchFalso).toHaveBeenCalledWith("/api/filtros", expect.objectContaining({ method: "GET" }));
  });

  it("POST envia Content-Type JSON e o corpo serializado", async () => {
    fetchFalso.mockResolvedValue(resposta(201, { id: 1 }));
    await chamar("POST", "/api/simulados", { quantidade: 5 });
    const [, init] = fetchFalso.mock.calls[0] as [string, RequestInit];
    expect(init.method).toBe("POST");
    expect(new Headers(init.headers).get("Content-Type")).toBe("application/json");
    expect(init.body).toBe(JSON.stringify({ quantidade: 5 }));
  });

  it("422 com detail vira ApiError com status e detail", async () => {
    fetchFalso.mockResolvedValue(resposta(422, { detail: "quantidade: x" }));
    const erro = await chamar("POST", "/api/simulados", {}).catch((e: unknown) => e);
    expect(erro).toBeInstanceOf(ApiError);
    expect(erro).toMatchObject({ status: 422, detail: "quantidade: x" });
  });

  it("500 sem JSON vira 'Erro 500.'", async () => {
    fetchFalso.mockResolvedValue(resposta(500));
    await expect(chamar("GET", "/api/desempenho")).rejects.toMatchObject({ status: 500, detail: "Erro 500." });
  });

  it("falha de rede vira status 0 e 'Sem conexão com o servidor.'", async () => {
    fetchFalso.mockRejectedValue(new TypeError("Failed to fetch"));
    const erro = await chamar("GET", "/api/filtros").catch((e: unknown) => e);
    expect(erro).toBeInstanceOf(ApiError);
    expect(erro).toMatchObject({ status: 0, detail: "Sem conexão com o servidor." });
  });

  it("api.responder faz POST em /api/respostas", async () => {
    const corpo = { questao_id: "q1", alternativa: "A", simulado_id: 3 };
    fetchFalso.mockResolvedValue(resposta(200, { questao_id: "q1" }));
    await api.responder(corpo);
    const [url, init] = fetchFalso.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/respostas");
    expect(init.method).toBe("POST");
    expect(init.body).toBe(JSON.stringify(corpo));
  });
});

describe("cabeçalhos", () => {
  const fetchOriginal = globalThis.fetch;
  let fetchFalso: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    localStorage.clear();
    fetchFalso = vi.fn().mockImplementation(() => Promise.resolve(resposta(200, {})));
    globalThis.fetch = fetchFalso as unknown as typeof fetch;
  });

  afterEach(() => {
    globalThis.fetch = fetchOriginal;
  });

  function cabecalhos(i = 0): Headers {
    return new Headers((fetchFalso.mock.calls[i] as [string, RequestInit])[1].headers);
  }

  it("o simulado criado fica na aba e é usado se o servidor não o guardou", async () => {
    sessionStorage.clear();
    const sim = { id: 42, criado_em: "x", total: 0, respondidas: 0, acertos: 0, questoes: [], indisponiveis: [], aviso: null };
    fetchFalso.mockResolvedValueOnce(resposta(201, sim));
    await api.criarSimulado({ quantidade: 1 });
    fetchFalso.mockResolvedValueOnce(resposta(404, { detail: "Simulado não encontrado." }));
    await expect(api.verSimulado(42)).resolves.toEqual(sim);
    fetchFalso.mockResolvedValueOnce(resposta(404, { detail: "Simulado não encontrado." }));
    await expect(api.verSimulado(7)).rejects.toMatchObject({ status: 404 });
  });

  it("a chave do LLM vai só na pergunta", async () => {
    localStorage.setItem(
      "rag-concursos:llm:v1",
      JSON.stringify({ provedor: "groq", chave: "gsk_x", modelo: "m" }),
    );
    await api.perguntar({ pergunta: "Oi?" });
    await api.desempenho();
    expect(cabecalhos(0).get("X-LLM-Chave")).toBe("gsk_x");
    expect(cabecalhos(0).get("X-LLM-Provedor")).toBe("groq");
    expect(cabecalhos(1).get("X-LLM-Chave")).toBeNull();
  });
});

describe("contribuir", () => {
  const fetchOriginal = globalThis.fetch;
  afterEach(() => {
    globalThis.fetch = fetchOriginal;
  });

  it("envia FormData sem Content-Type manual", async () => {
    const fetchFalso = vi.fn().mockResolvedValue(resposta(201, { recebido: true }));
    globalThis.fetch = fetchFalso as unknown as typeof fetch;
    const dados = new FormData();
    dados.set("titulo", "x");
    await expect(api.contribuir(dados)).resolves.toEqual({ recebido: true });
    const [caminho, init] = fetchFalso.mock.calls[0] as [string, RequestInit];
    expect(caminho).toBe("/api/contribuicoes");
    expect(init.body).toBe(dados);
    expect(new Headers(init.headers).get("Content-Type")).toBeNull();
  });
});
