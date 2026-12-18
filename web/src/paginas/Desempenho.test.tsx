import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "../api";
import type { Desempenho as DesempenhoDados, Simulado } from "../tipos";
import Desempenho from "./Desempenho";

const vazio: DesempenhoDados = {
  respondidas: 0,
  acertos: 0,
  por_tema: [],
  por_banca: [],
  historico: [],
  foco: [],
  nao_praticados: [{ doc_id: 9, tema: "Direito Tributário", prioridade: "A", respondidas: 0, acertos: 0, taxa: null }],
};

const cheio: DesempenhoDados = {
  respondidas: 20,
  acertos: 15,
  por_tema: [
    { doc_id: 3, tema: "Direito Penal", prioridade: "A", respondidas: 12, acertos: 6, taxa: 0.5 },
    { doc_id: 4, tema: "Informática", prioridade: null, respondidas: 8, acertos: 8, taxa: 1 },
  ],
  por_banca: [{ banca: "CESPE", respondidas: 20, acertos: 15, taxa: 0.75 }],
  historico: [{ id: 12, criado_em: "2026-12-18T14:05:00", total: 10, respondidas: 10, acertos: 7, taxa: 0.7 }],
  foco: [{ doc_id: 3, tema: "Direito Penal", prioridade: "A", respondidas: 12, taxa: 0.5, score: 1.2 }],
  nao_praticados: [],
};

function abrir() {
  render(
    <MemoryRouter initialEntries={["/desempenho"]}>
      <Routes>
        <Route path="/desempenho" element={<Desempenho />} />
        <Route path="/simulado" element={<h1>Configurar</h1>} />
        <Route path="/simulado/:id" element={<h1>Simulado aberto</h1>} />
      </Routes>
    </MemoryRouter>,
  );
}

afterEach(() => vi.restoreAllMocks());

describe("Desempenho", () => {
  it("sem respostas: convida a fazer um simulado e lista os não praticados", async () => {
    vi.spyOn(api, "desempenho").mockResolvedValue(vazio);
    abrir();
    expect(await screen.findByText(/Você ainda não respondeu nenhuma questão/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /simulado/i })).toHaveAttribute("href", "/simulado");
    expect(screen.getByText("Direito Tributário")).toBeInTheDocument();
  });

  it("com dados: totais, tabelas por tema e banca e histórico com link", async () => {
    vi.spyOn(api, "desempenho").mockResolvedValue(cheio);
    abrir();
    expect(await screen.findByText(/15 de 20/)).toBeInTheDocument();
    expect(screen.getByText(/75%/, { selector: ".total" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Por tema" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Por banca" })).toBeInTheDocument();
    const tabelaTema = screen.getByRole("table", { name: "Por tema" });
    expect(within(tabelaTema).getByText("Informática")).toBeInTheDocument();
    expect(within(tabelaTema).getByText("50%")).toBeInTheDocument();
    const tabelaBanca = screen.getByRole("table", { name: "Por banca" });
    expect(within(tabelaBanca).getByText("CESPE")).toBeInTheDocument();
    const link = screen.getByRole("link", { name: /18\/12\/2026 14:05/ });
    expect(link).toHaveAttribute("href", "/simulado/12");
  });

  it("com dados: também lista os não praticados, com prioridade", async () => {
    vi.spyOn(api, "desempenho").mockResolvedValue({ ...cheio, nao_praticados: vazio.nao_praticados });
    abrir();
    expect(await screen.findByRole("heading", { name: "Ainda não praticados" })).toBeInTheDocument();
    expect(screen.getByText("Direito Tributário").closest("li")).toHaveTextContent("Direito Tributário A");
  });

  it("Treinar cria um simulado do tema e navega", async () => {
    vi.spyOn(api, "desempenho").mockResolvedValue(cheio);
    const criar = vi.spyOn(api, "criarSimulado").mockResolvedValue({ id: 77 } as Simulado);
    abrir();
    const usuario = userEvent.setup();
    await usuario.click(await screen.findByRole("button", { name: "Treinar" }));
    expect(await screen.findByRole("heading", { name: "Simulado aberto" })).toBeInTheDocument();
    expect(criar).toHaveBeenCalledWith({ doc_ids: [3], quantidade: 10 });
  });

  it("Treinar com erro mostra o detail e reabilita o botão", async () => {
    vi.spyOn(api, "desempenho").mockResolvedValue(cheio);
    vi.spyOn(api, "criarSimulado").mockRejectedValue(new ApiError(422, "Nenhuma questão atende aos filtros."));
    abrir();
    const usuario = userEvent.setup();
    await usuario.click(await screen.findByRole("button", { name: "Treinar" }));
    expect(await screen.findByText("Nenhuma questão atende aos filtros.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Treinar" })).toBeEnabled();
  });

  it("Treinar pendente fica desabilitado", async () => {
    vi.spyOn(api, "desempenho").mockResolvedValue(cheio);
    vi.spyOn(api, "criarSimulado").mockReturnValue(new Promise(() => {}));
    abrir();
    const usuario = userEvent.setup();
    await usuario.click(await screen.findByRole("button", { name: "Treinar" }));
    expect(await screen.findByRole("button", { name: "Montando…" })).toBeDisabled();
  });

  it("erro de carga mostra o detail e Tentar de novo", async () => {
    vi.spyOn(api, "desempenho").mockRejectedValue(new ApiError(0, "Sem conexão com o servidor."));
    abrir();
    expect(await screen.findByText("Sem conexão com o servidor.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Tentar de novo" })).toBeInTheDocument();
  });
});
