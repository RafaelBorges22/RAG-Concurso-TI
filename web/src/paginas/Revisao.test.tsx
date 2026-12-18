import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "../api";
import type { QuestaoEmRevisao, Simulado } from "../tipos";
import Revisao from "./Revisao";

function questao(i: number, extra: Partial<QuestaoEmRevisao> = {}): QuestaoEmRevisao {
  return {
    id: `q${i}`,
    origem: "prova",
    status: "ok",
    banca: "CESPE",
    orgao: null,
    ano: "2024",
    doc_id: 3,
    tema: "Direito Penal",
    enunciado: `Enunciado ${i}`,
    alternativas: { A: "a", B: "b" },
    acertos_seguidos: 1,
    ultima_tentativa: "2026-12-18T10:00:00",
    ...extra,
  };
}

function abrir() {
  render(
    <MemoryRouter initialEntries={["/revisao"]}>
      <Routes>
        <Route path="/revisao" element={<Revisao />} />
        <Route path="/simulado/:id" element={<h1>Simulado aberto</h1>} />
      </Routes>
    </MemoryRouter>,
  );
}

afterEach(() => vi.restoreAllMocks());

describe("Revisao", () => {
  it("lista vazia explica como a revisão funciona", async () => {
    vi.spyOn(api, "revisao").mockResolvedValue({ questoes: [] });
    abrir();
    expect(
      await screen.findByText("Nenhuma questão em revisão. Uma questão errada entra aqui e sai depois de 2 acertos seguidos."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Revisar agora" })).not.toBeInTheDocument();
  });

  it("mostra selos, enunciado truncado em 200 caracteres e progresso", async () => {
    const longo = "x".repeat(300);
    vi.spyOn(api, "revisao").mockResolvedValue({
      questoes: [
        questao(1, { enunciado: longo, acertos_seguidos: 1 }),
        questao(2, { status: "preliminar", acertos_seguidos: 0 }),
        questao(3, { origem: "ia" }),
      ],
    });
    abrir();
    expect(await screen.findByText("x".repeat(200) + "…")).toBeInTheDocument();
    expect(screen.queryByText(longo)).not.toBeInTheDocument();
    expect(screen.getByText("gabarito preliminar")).toBeInTheDocument();
    expect(screen.getByText("Gerada por IA")).toBeInTheDocument();
    expect(screen.getAllByText("Prova real")).toHaveLength(2);
    expect(screen.getAllByText("1 de 2 acertos seguidos")).toHaveLength(2);
    expect(screen.getByText("0 de 2 acertos seguidos")).toBeInTheDocument();
  });

  it("Revisar agora cria simulado só de revisão e navega", async () => {
    vi.spyOn(api, "revisao").mockResolvedValue({ questoes: [questao(1), questao(2), questao(3)] });
    const criar = vi.spyOn(api, "criarSimulado").mockResolvedValue({ id: 5 } as Simulado);
    abrir();
    const usuario = userEvent.setup();
    await usuario.click(await screen.findByRole("button", { name: "Revisar agora" }));
    expect(await screen.findByRole("heading", { name: "Simulado aberto" })).toBeInTheDocument();
    expect(criar).toHaveBeenCalledWith({ somente_revisao: true, quantidade: 3 });
  });

  it("limita a quantidade a 100", async () => {
    vi.spyOn(api, "revisao").mockResolvedValue({ questoes: Array.from({ length: 130 }, (_, i) => questao(i)) });
    const criar = vi.spyOn(api, "criarSimulado").mockResolvedValue({ id: 5 } as Simulado);
    abrir();
    const usuario = userEvent.setup();
    await usuario.click(await screen.findByRole("button", { name: "Revisar agora" }));
    expect(criar).toHaveBeenCalledWith({ somente_revisao: true, quantidade: 100 });
  });

  it("erro ao criar mostra o detail e reabilita o botão", async () => {
    vi.spyOn(api, "revisao").mockResolvedValue({ questoes: [questao(1)] });
    vi.spyOn(api, "criarSimulado").mockRejectedValue(new ApiError(503, "Índice indisponível."));
    abrir();
    const usuario = userEvent.setup();
    await usuario.click(await screen.findByRole("button", { name: "Revisar agora" }));
    expect(await screen.findByText("Índice indisponível.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Revisar agora" })).toBeEnabled();
  });

  it("erro de carga mostra o detail e Tentar de novo", async () => {
    vi.spyOn(api, "revisao").mockRejectedValue(new ApiError(0, "Sem conexão com o servidor."));
    abrir();
    expect(await screen.findByText("Sem conexão com o servidor.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Tentar de novo" })).toBeInTheDocument();
  });
});
