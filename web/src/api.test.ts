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
