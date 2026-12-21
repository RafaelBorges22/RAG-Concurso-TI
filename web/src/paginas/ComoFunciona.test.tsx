import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api";
import App from "../App";

beforeEach(() => {
  localStorage.clear();
  vi.spyOn(api, "filtros").mockRejectedValue(new Error("sem filtros"));
  vi.spyOn(api, "config").mockResolvedValue({ modo_publico: true, aceita_contribuicoes: false, provedores: [] });
});
afterEach(() => vi.restoreAllMocks());

describe("Como funciona", () => {
  it("a lateral leva à página que explica o RAG e a arquitetura", async () => {
    render(
      <MemoryRouter>
        <App />
      </MemoryRouter>,
    );
    await userEvent.click(screen.getByRole("link", { name: "Como funciona" }));
    expect(screen.getByRole("heading", { level: 1, name: "Como funciona" })).toBeInTheDocument();
    for (const titulo of [
      "O que é RAG",
      "O caminho de uma pergunta",
      "Como o material vira índice",
      "Arquitetura do sistema",
      "Onde ficam os seus dados",
    ]) {
      expect(screen.getByRole("heading", { level: 2, name: titulo })).toBeInTheDocument();
    }
    expect(screen.getByRole("link", { name: "Como funciona" })).toHaveClass("ativo");
  });
});
