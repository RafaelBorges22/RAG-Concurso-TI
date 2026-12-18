import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "./api";
import App from "./App";

function abrir(caminho: string) {
  render(
    <MemoryRouter initialEntries={[caminho]}>
      <App />
    </MemoryRouter>,
  );
}

beforeEach(() => {
  localStorage.clear();
  vi.spyOn(api, "filtros").mockReturnValue(new Promise(() => {}));
  vi.spyOn(api, "desempenho").mockReturnValue(new Promise(() => {}));
});
afterEach(() => vi.restoreAllMocks());

describe("App", () => {
  it("/desempenho mostra a tela e marca o link da lateral", () => {
    abrir("/desempenho");
    expect(screen.getByRole("heading", { level: 1, name: "Desempenho" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Desempenho" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Simulado" })).not.toHaveAttribute("aria-current");
  });

  it("rota desconhecida e /perguntar caem numa nova conversa", () => {
    abrir("/qualquer");
    expect(screen.getByRole("heading", { level: 1, name: "O que vamos estudar hoje?" })).toBeInTheDocument();
  });

  it("/perguntar abre uma nova conversa", () => {
    abrir("/perguntar");
    expect(screen.getByRole("heading", { level: 1, name: "O que vamos estudar hoje?" })).toBeInTheDocument();
  });

  it("a lateral recolhe e abre de novo", async () => {
    abrir("/");
    const usuario = userEvent.setup();
    await usuario.click(screen.getByRole("button", { name: "Recolher a barra lateral" }));
    expect(screen.queryByRole("link", { name: "Simulado" })).not.toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Abrir a barra lateral" }));
    expect(screen.getByRole("link", { name: "Simulado" })).toBeInTheDocument();
  });
});

describe("site público", () => {
  it("a lateral esconde Desempenho e Revisão, que dependem de histórico", async () => {
    vi.spyOn(api, "config").mockResolvedValue({ modo_publico: true, aceita_contribuicoes: false, provedores: [] });
    render(
      <MemoryRouter>
        <App />
      </MemoryRouter>,
    );
    const estudar = screen.getByRole("navigation", { name: "Estudar" });
    await waitFor(() => expect(within(estudar).queryByRole("link", { name: "Desempenho" })).not.toBeInTheDocument());
    expect(within(estudar).queryByRole("link", { name: "Revisão" })).not.toBeInTheDocument();
    expect(within(estudar).getByRole("link", { name: "Simulado" })).toBeInTheDocument();
  });
});
