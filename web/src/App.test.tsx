import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import App from "./App";

function abrir(caminho: string) {
  render(
    <MemoryRouter initialEntries={[caminho]}>
      <App />
    </MemoryRouter>,
  );
}

describe("App", () => {
  it("/desempenho mostra a tela e marca o link da nav", () => {
    abrir("/desempenho");
    expect(screen.getByRole("heading", { level: 1, name: "Desempenho" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Desempenho" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Perguntar" })).not.toHaveAttribute("aria-current");
  });

  it("rota desconhecida cai em Perguntar", () => {
    abrir("/qualquer");
    expect(screen.getByRole("heading", { level: 1, name: "Perguntar" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Perguntar" })).toHaveAttribute("aria-current", "page");
  });
});
