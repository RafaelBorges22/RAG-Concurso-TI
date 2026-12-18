import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "../api";
import type { Filtros, Simulado } from "../tipos";
import ConfigurarSimulado from "./ConfigurarSimulado";

const filtros: Filtros = {
  temas: [
    { doc_id: 3, tema: "Direito Penal", prioridade: "A", questoes: 12 },
    { doc_id: 4, tema: "Informática", prioridade: "M", questoes: 0 },
  ],
  bancas: ["CESPE", "FGV"],
  origens: ["prova", "ia"],
  sem_tema: 4,
};

function abrir() {
  render(
    <MemoryRouter initialEntries={["/simulado"]}>
      <Routes>
        <Route path="/simulado" element={<ConfigurarSimulado />} />
        <Route path="/simulado/:id" element={<h1>Simulado aberto</h1>} />
      </Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  vi.spyOn(api, "filtros").mockResolvedValue(filtros);
});
afterEach(() => vi.restoreAllMocks());

describe("ConfigurarSimulado", () => {
  it("lista temas, bancas e origens; tema sem questões fica desabilitado", async () => {
    abrir();
    expect(await screen.findByRole("checkbox", { name: /Direito Penal/ })).toBeEnabled();
    expect(screen.getByRole("checkbox", { name: /Informática/ })).toBeDisabled();
    expect(screen.getByRole("checkbox", { name: /Direito Penal/ }).closest("label")).toHaveTextContent("12 questões");
    expect(screen.getByRole("checkbox", { name: "CESPE" })).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Prova real" })).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Gerada por IA" })).toBeInTheDocument();
    expect(screen.getByText("4 questões sem tema")).toBeInTheDocument();
    expect(screen.getByLabelText("Quantidade de questões")).toHaveValue(10);
  });

  it("envia o corpo de montarCorpo e navega para o simulado", async () => {
    const criar = vi.spyOn(api, "criarSimulado").mockResolvedValue({ id: 42 } as Simulado);
    abrir();
    const usuario = userEvent.setup();
    await usuario.click(await screen.findByRole("checkbox", { name: /Direito Penal/ }));
    await usuario.click(screen.getByRole("checkbox", { name: "FGV" }));
    await usuario.click(screen.getByRole("checkbox", { name: "Seguir a distribuição real das provas" }));
    const qtd = screen.getByLabelText("Quantidade de questões");
    await usuario.clear(qtd);
    await usuario.type(qtd, "15");
    await usuario.click(screen.getByRole("button", { name: "Criar simulado" }));
    expect(await screen.findByRole("heading", { name: "Simulado aberto" })).toBeInTheDocument();
    expect(criar).toHaveBeenCalledWith({
      doc_ids: [3],
      bancas: ["FGV"],
      quantidade: 15,
      distribuicao_real: true,
      somente_revisao: false,
    });
  });

  it("422 aparece no formulário e o botão volta a funcionar", async () => {
    vi.spyOn(api, "criarSimulado").mockRejectedValue(new ApiError(422, "Nenhuma questão atende aos filtros."));
    abrir();
    const usuario = userEvent.setup();
    await usuario.click(await screen.findByRole("checkbox", { name: "Só questões em revisão" }));
    await usuario.click(screen.getByRole("button", { name: "Criar simulado" }));
    expect(await screen.findByText("Nenhuma questão atende aos filtros.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Criar simulado" })).toBeEnabled();
  });

  it("pendente: botão desabilitado", async () => {
    vi.spyOn(api, "criarSimulado").mockReturnValue(new Promise(() => {}));
    abrir();
    const usuario = userEvent.setup();
    await screen.findByRole("checkbox", { name: /Direito Penal/ });
    await usuario.click(screen.getByRole("button", { name: "Criar simulado" }));
    expect(await screen.findByRole("button", { name: "Montando o simulado…" })).toBeDisabled();
  });

  it("filtros com erro mostram o detail e Tentar de novo", async () => {
    vi.spyOn(api, "filtros").mockRejectedValue(new ApiError(0, "Sem conexão com o servidor."));
    abrir();
    expect(await screen.findByText("Sem conexão com o servidor.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Tentar de novo" })).toBeInTheDocument();
  });

  it("banco vazio avisa e não deixa criar", async () => {
    vi.spyOn(api, "filtros").mockResolvedValue({ temas: [], bancas: [], origens: [], sem_tema: 0 });
    abrir();
    expect(await screen.findByText(/Ainda não há questões no banco/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Criar simulado" })).toBeDisabled();
  });
});
