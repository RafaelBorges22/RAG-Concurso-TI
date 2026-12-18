import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Link, MemoryRouter, Route, Routes } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "../api";
import type { QuestaoDoSimulado, Resultado, Simulado as TSimulado } from "../tipos";
import Simulado from "./Simulado";

function resultado(questao_id: string, alternativa: string, gabarito: string | null = "A", extra: Partial<Resultado> = {}): Resultado {
  return {
    questao_id,
    alternativa,
    correta: alternativa === gabarito,
    gabarito,
    comentario: `Comentário da ${questao_id}.`,
    status: "ok",
    em_revisao: alternativa !== gabarito,
    acertos_seguidos: 0,
    trechos: [],
    ...extra,
  };
}

function questao(n: number, resposta: Resultado | null = null): QuestaoDoSimulado {
  return {
    id: `q${n}`,
    origem: "prova",
    status: "ok",
    banca: "CESPE",
    orgao: null,
    ano: "2024",
    doc_id: 1,
    tema: "Direito Penal",
    enunciado: `Enunciado da questão ${n}`,
    alternativas: { A: "Primeira", B: "Segunda", C: "Terceira" },
    ordem: n,
    resposta,
  };
}

function simulado(questoes: QuestaoDoSimulado[], extra: Partial<TSimulado> = {}): TSimulado {
  return { id: 7, criado_em: "2026-12-18T10:00:00", filtros: {}, solicitadas: questoes.length, questoes, indisponiveis: [], ...extra };
}

function abrir() {
  render(
    <MemoryRouter initialEntries={["/simulado/7"]}>
      <Routes>
        <Route path="/simulado" element={<h1>Tela de configurar</h1>} />
        <Route path="/simulado/:id" element={<Simulado />} />
        <Route path="/desempenho" element={<h1>Tela de desempenho</h1>} />
      </Routes>
    </MemoryRouter>,
  );
}

function alternativas() {
  return ["A", "B", "C"].map((l) => screen.getByRole("button", { name: new RegExp(`^${l}\\b`) }));
}

afterEach(() => vi.restoreAllMocks());

describe("Simulado", () => {
  it("(a) abre na primeira questão pendente", async () => {
    vi.spyOn(api, "verSimulado").mockResolvedValue(simulado([questao(1, resultado("q1", "A")), questao(2), questao(3)]));
    abrir();
    expect(await screen.findByText("Questão 2 de 3")).toBeInTheDocument();
    expect(screen.getByText("Enunciado da questão 2")).toBeInTheDocument();
    expect(api.verSimulado).toHaveBeenCalledWith("7");
  });

  it("(b) clique duplo responde uma vez; alternativas desabilitadas enquanto pendente", async () => {
    vi.spyOn(api, "verSimulado").mockResolvedValue(simulado([questao(1), questao(2)]));
    let resolver!: (r: Resultado) => void;
    const espiao = vi.spyOn(api, "responder").mockReturnValue(new Promise((res) => (resolver = res)));
    abrir();
    await screen.findByText("Questão 1 de 2");
    const usuario = userEvent.setup();
    await usuario.dblClick(alternativas()[1]);
    expect(espiao).toHaveBeenCalledTimes(1);
    expect(espiao).toHaveBeenCalledWith({ questao_id: "q1", alternativa: "B", simulado_id: 7 });
    for (const b of alternativas()) expect(b).toBeDisabled();
    // teclado também não reenvia enquanto pendente
    await usuario.keyboard("c");
    expect(espiao).toHaveBeenCalledTimes(1);
    resolver(resultado("q1", "B", "A", { trechos: [{ fonte: "DOC 01, p. 3", texto: "Texto do trecho" }] }));
    expect(await screen.findByText("Errou")).toBeInTheDocument();
    expect(screen.getByText("Comentário da q1.")).toBeInTheDocument();
    expect(screen.getByText("DOC 01, p. 3")).toBeInTheDocument();
    expect(screen.getByText("Entrou na revisão.")).toBeInTheDocument();
    expect(api.verSimulado).toHaveBeenCalledTimes(1);
  });

  it("(c) 409 recarrega o simulado", async () => {
    const ver = vi
      .spyOn(api, "verSimulado")
      .mockResolvedValueOnce(simulado([questao(1), questao(2)]))
      .mockResolvedValueOnce(simulado([questao(1, resultado("q1", "A")), questao(2)]));
    vi.spyOn(api, "responder").mockRejectedValue(new ApiError(409, "Questão já respondida neste simulado."));
    abrir();
    await screen.findByText("Questão 1 de 2");
    await userEvent.setup().click(alternativas()[2]);
    expect(await screen.findByText("Acertou")).toBeInTheDocument();
    expect(ver).toHaveBeenCalledTimes(2);
    expect(screen.getByText("Questão 1 de 2")).toBeInTheDocument();
  });

  it("(d) outro erro mostra o detail e reabilita", async () => {
    vi.spyOn(api, "verSimulado").mockResolvedValue(simulado([questao(1)]));
    vi.spyOn(api, "responder").mockRejectedValue(new ApiError(422, "Alternativa inválida."));
    abrir();
    await screen.findByText("Questão 1 de 1");
    await userEvent.setup().click(alternativas()[0]);
    expect(await screen.findByText("Alternativa inválida.")).toBeInTheDocument();
    for (const b of alternativas()) expect(b).toBeEnabled();
  });

  it("(e) todas respondidas → resultado com a lista", async () => {
    vi.spyOn(api, "verSimulado").mockResolvedValue(
      simulado([questao(1, resultado("q1", "A")), questao(2, resultado("q2", "B")), questao(3, resultado("q3", "A"))]),
    );
    abrir();
    expect(await screen.findByRole("heading", { name: "Resultado" })).toBeInTheDocument();
    expect(screen.getByText("2 de 3")).toBeInTheDocument();
    expect(screen.getByText("67%")).toBeInTheDocument();
    expect(screen.getByText(/aproveitamento nas respondidas/)).toHaveTextContent("aproveitamento nas respondidas: 67%");
    const itens = within(screen.getByRole("list", { name: "Questões do simulado" })).getAllByRole("listitem");
    expect(itens).toHaveLength(3);
    expect(itens[1]).toHaveTextContent("Sua resposta: B");
    expect(itens[1]).toHaveTextContent("Gabarito: A");
    expect(screen.getByRole("link", { name: "Novo simulado" })).toHaveAttribute("href", "/simulado");
    expect(screen.getByRole("link", { name: "Ver desempenho" })).toHaveAttribute("href", "/desempenho");
  });

  it("(f) 404 mostra 'Simulado não encontrado' com link", async () => {
    vi.spyOn(api, "verSimulado").mockRejectedValue(new ApiError(404, "Simulado não encontrado."));
    abrir();
    expect(await screen.findByRole("heading", { name: "Simulado não encontrado" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /novo simulado/i })).toHaveAttribute("href", "/simulado");
  });

  it("422 (id inválido, ex. /simulado/abc) também mostra 'Simulado não encontrado'", async () => {
    vi.spyOn(api, "verSimulado").mockRejectedValue(new ApiError(422, "simulado_id: Input should be a valid integer"));
    abrir();
    expect(await screen.findByRole("heading", { name: "Simulado não encontrado" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /novo simulado/i })).toHaveAttribute("href", "/simulado");
  });

  it("com resposta pendente, Anterior e Próxima ficam desabilitados", async () => {
    vi.spyOn(api, "verSimulado").mockResolvedValue(simulado([questao(1, resultado("q1", "A")), questao(2), questao(3)]));
    vi.spyOn(api, "responder").mockReturnValue(new Promise(() => {}));
    abrir();
    await screen.findByText("Questão 2 de 3");
    const anterior = screen.getByRole("button", { name: "Anterior" });
    const proxima = screen.getByRole("button", { name: "Próxima" });
    expect(anterior).toBeEnabled();
    expect(proxima).toBeEnabled();
    await userEvent.setup().click(alternativas()[0]);
    expect(anterior).toBeDisabled();
    expect(proxima).toBeDisabled();
  });

  it("resposta que chega depois de trocar de simulado não é aplicada ao novo", async () => {
    vi.spyOn(api, "verSimulado").mockImplementation(async (id) =>
      id === "7" ? simulado([questao(1), questao(2)]) : simulado([questao(1), questao(2)], { id: 8 }),
    );
    let resolver!: (r: Resultado) => void;
    vi.spyOn(api, "responder").mockReturnValue(new Promise((res) => (resolver = res)));
    render(
      <MemoryRouter initialEntries={["/simulado/7"]}>
        <Link to="/simulado/8">ir para o 8</Link>
        <Routes>
          <Route path="/simulado/:id" element={<Simulado />} />
        </Routes>
      </MemoryRouter>,
    );
    await screen.findByText("Questão 1 de 2");
    const usuario = userEvent.setup();
    await usuario.click(alternativas()[0]);
    await usuario.click(screen.getByRole("link", { name: "ir para o 8" }));
    await vi.waitFor(() => expect(api.verSimulado).toHaveBeenCalledWith("8"));
    resolver(resultado("q1", "A"));
    await vi.waitFor(() => expect(alternativas()[0]).toBeEnabled());
    expect(screen.getByText("Questão 1 de 2")).toBeInTheDocument();
    expect(screen.queryByText("Acertou")).not.toBeInTheDocument();
  });

  it("outro erro ao carregar mostra o detail com Tentar de novo", async () => {
    vi.spyOn(api, "verSimulado")
      .mockRejectedValueOnce(new ApiError(0, "Sem conexão com o servidor."))
      .mockResolvedValueOnce(simulado([questao(1)]));
    abrir();
    expect(await screen.findByText("Sem conexão com o servidor.")).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByText("Questão 1 de 1")).toBeInTheDocument();
  });

  it("(g) avisos de indisponíveis e faltaram", async () => {
    const questoes = [1, 2, 3, 4, 5, 6, 7].map((n) => questao(n));
    vi.spyOn(api, "verSimulado").mockResolvedValue(simulado(questoes, { solicitadas: 10, indisponiveis: ["x1", "x2"] }));
    abrir();
    expect(await screen.findByText("Vieram 7 de 10 questões pedidas.")).toBeInTheDocument();
    expect(screen.getByText(/2 questões saíram do banco/)).toBeInTheDocument();
  });

  it("gabarito null mostra que a questão foi retirada", async () => {
    vi.spyOn(api, "verSimulado").mockResolvedValue(
      simulado([questao(1, resultado("q1", "A", null, { comentario: null })), questao(2)]),
    );
    abrir();
    await screen.findByText("Questão 2 de 2");
    await userEvent.setup().click(screen.getByRole("button", { name: "Anterior" }));
    expect(screen.getByText("Esta questão foi retirada do banco depois de respondida.")).toBeInTheDocument();
  });

  it("teclado: letra responde, seta avança, ignorado em campos", async () => {
    vi.spyOn(api, "verSimulado").mockResolvedValue(simulado([questao(1), questao(2)]));
    const espiao = vi.spyOn(api, "responder").mockResolvedValue(resultado("q1", "A"));
    abrir();
    await screen.findByText("Questão 1 de 2");
    const input = document.createElement("input");
    document.body.appendChild(input);
    fireEvent.keyDown(input, { key: "a" });
    expect(espiao).not.toHaveBeenCalled();
    input.remove();
    const usuario = userEvent.setup();
    await usuario.keyboard("z");
    expect(espiao).not.toHaveBeenCalled();
    await usuario.keyboard("a");
    expect(espiao).toHaveBeenCalledWith({ questao_id: "q1", alternativa: "A", simulado_id: 7 });
    expect(await screen.findByText("Acertou")).toBeInTheDocument();
    await usuario.keyboard("{ArrowRight}");
    expect(screen.getByText("Questão 2 de 2")).toBeInTheDocument();
  });

  it("Próxima na última vai para o resultado; rever volta à questão", async () => {
    vi.spyOn(api, "verSimulado").mockResolvedValue(simulado([questao(1, resultado("q1", "A")), questao(2)]));
    abrir();
    await screen.findByText("Questão 2 de 2");
    const usuario = userEvent.setup();
    await usuario.click(screen.getByRole("button", { name: "Ver resultado" }));
    expect(screen.getByRole("heading", { name: "Resultado" })).toBeInTheDocument();
    expect(screen.getByText("1 de 2")).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Continuar respondendo" }));
    expect(screen.getByText("Questão 2 de 2")).toBeInTheDocument();
  });
});
