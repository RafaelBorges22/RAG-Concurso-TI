import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api";
import { carregarChave } from "../preferencias";
import Configuracoes from "./Configuracoes";

function montar(modo_publico = true) {
  vi.spyOn(api, "config").mockResolvedValue({
    modo_publico,
    aceita_contribuicoes: false,
    provedores: [
      { nome: "groq", modelo_padrao: "openai/gpt-oss-120b" },
      { nome: "gemini", modelo_padrao: null },
    ],
  });
  render(
    <MemoryRouter>
      <Configuracoes />
    </MemoryRouter>,
  );
}

beforeEach(() => {
  localStorage.clear();
  vi.restoreAllMocks();
});

describe("Configuracoes", () => {
  it("salva a chave só no navegador e mostra só o final dela", async () => {
    montar();
    await screen.findByText("Em branco, usa openai/gpt-oss-120b.");
    await userEvent.type(screen.getByLabelText("Chave de API"), "gsk_segredo1234");
    await userEvent.click(screen.getByRole("button", { name: "Salvar chave" }));
    expect(carregarChave()).toEqual({ provedor: "groq", chave: "gsk_segredo1234", modelo: "" });
    expect(screen.getByRole("status")).toHaveTextContent("Chave salva");
    expect(screen.getByText(/terminada em …1234/)).toBeInTheDocument();
    expect(screen.queryByText(/gsk_segredo1234/)).not.toBeInTheDocument();
  });

  it("Gemini sem modelo padrão exige o nome do modelo", async () => {
    montar();
    await userEvent.selectOptions(screen.getByLabelText("Provedor"), "gemini");
    await userEvent.type(screen.getByLabelText("Chave de API"), "AIza123");
    expect(await screen.findByRole("button", { name: "Salvar chave" })).toBeDisabled();
    await userEvent.type(screen.getByLabelText(/^Modelo/), "gemini-x");
    expect(screen.getByRole("button", { name: "Salvar chave" })).toBeEnabled();
  });

  it("apaga a chave salva", async () => {
    localStorage.setItem("rag-concursos:llm:v1", JSON.stringify({ provedor: "groq", chave: "gsk_abcd", modelo: "" }));
    montar();
    await userEvent.click(screen.getByRole("button", { name: "Apagar chave" }));
    expect(carregarChave()).toBeNull();
    expect(screen.getByRole("status")).toHaveTextContent("apagada");
  });
});
