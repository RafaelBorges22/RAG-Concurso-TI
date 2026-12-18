import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "../api";
import type { Filtros, RespostaPergunta } from "../tipos";
import Perguntar from "./Perguntar";

const filtros: Filtros = {
  temas: [{ doc_id: 7, tema: "Direito Penal", prioridade: null, questoes: 3 }],
  bancas: [],
  origens: [],
  sem_tema: 0,
};

function resposta(extra: Partial<RespostaPergunta> = {}): RespostaPergunta {
  return { texto: "Texto da resposta [1].", recusou: false, sem_citacao: false, citacoes: [], ...extra };
}

async function perguntar(texto = "O que é dolo?") {
  const usuario = userEvent.setup();
  await usuario.type(screen.getByLabelText("Sua pergunta"), texto);
  await usuario.click(screen.getByRole("button", { name: "Perguntar" }));
}

beforeEach(() => {
  vi.spyOn(api, "filtros").mockResolvedValue(filtros);
});
afterEach(() => vi.restoreAllMocks());

describe("Perguntar", () => {
  it("(a) mostra texto, sup com citação e lista de Fontes", async () => {
    vi.spyOn(api, "perguntar").mockResolvedValue(
      resposta({ citacoes: [{ n: 1, fonte: "DOC 01, p. 2", doc_id: 7, tema: "Direito Penal" }] }),
    );
    render(<Perguntar />);
    await perguntar();
    expect(await screen.findByText(/Texto da resposta/)).toBeInTheDocument();
    const sup = document.querySelector("sup");
    expect(sup).toHaveTextContent("1");
    expect(sup?.querySelector("a")).toHaveAttribute("href", "#fonte-1");
    expect(screen.getByRole("heading", { name: "Fontes" })).toBeInTheDocument();
    expect(screen.getByText(/DOC 01, p\. 2/)).toBeInTheDocument();
    expect(api.perguntar).toHaveBeenCalledWith({ pergunta: "O que é dolo?" });
  });

  it("(b) recusou mostra aviso e nenhuma lista de fontes", async () => {
    vi.spyOn(api, "perguntar").mockResolvedValue(
      resposta({ texto: "Não encontrei isso no material.", recusou: true }),
    );
    render(<Perguntar />);
    await perguntar();
    expect(await screen.findByText(/Não encontrei isso no material\./)).toBeInTheDocument();
    expect(screen.getByText(/não encontrou base suficiente/i)).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Fontes" })).not.toBeInTheDocument();
  });

  it("(c) sem_citacao mostra aviso", async () => {
    vi.spyOn(api, "perguntar").mockResolvedValue(resposta({ sem_citacao: true }));
    render(<Perguntar />);
    await perguntar();
    expect(
      await screen.findByText("Resposta sem citação do material: confira antes de confiar."),
    ).toBeInTheDocument();
  });

  it("(d) erro 503 mostra o detail e reabilita o botão", async () => {
    vi.spyOn(api, "perguntar").mockRejectedValue(new ApiError(503, "Nenhum provedor de LLM configurado."));
    render(<Perguntar />);
    await perguntar();
    expect(await screen.findByText("Nenhum provedor de LLM configurado.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Perguntar" })).toBeEnabled();
  });

  it("(e) pendente: botão desabilitado com 'Consultando o material…'", async () => {
    vi.spyOn(api, "perguntar").mockReturnValue(new Promise(() => {}));
    render(<Perguntar />);
    await perguntar();
    const botao = await screen.findByRole("button", { name: "Consultando o material…" });
    expect(botao).toBeDisabled();
  });

  it("(f) HTML na resposta aparece literal", async () => {
    vi.spyOn(api, "perguntar").mockResolvedValue(resposta({ texto: "veja <b>x</b> aqui" }));
    render(<Perguntar />);
    await perguntar();
    expect(await screen.findByText(/<b>x<\/b>/)).toBeInTheDocument();
    expect(document.querySelector("b")).toBeNull();
  });

  it("envia o tema escolhido e aceita Ctrl+Enter", async () => {
    vi.spyOn(api, "perguntar").mockResolvedValue(resposta());
    render(<Perguntar />);
    const usuario = userEvent.setup();
    await usuario.selectOptions(await screen.findByLabelText("Tema"), "Direito Penal");
    await usuario.type(screen.getByLabelText("Sua pergunta"), "Pergunta{Control>}{Enter}{/Control}");
    expect(await screen.findByText(/Texto da resposta/)).toBeInTheDocument();
    expect(api.perguntar).toHaveBeenCalledWith({ pergunta: "Pergunta", doc_ids: [7] });
  });

  it("sem pergunta não envia", async () => {
    const espiao = vi.spyOn(api, "perguntar");
    render(<Perguntar />);
    expect(screen.getByRole("button", { name: "Perguntar" })).toBeDisabled();
    expect(espiao).not.toHaveBeenCalled();
  });

  it("se filtros falha, o select some e o resto funciona", async () => {
    vi.spyOn(api, "filtros").mockRejectedValue(new ApiError(503, "sem índice"));
    vi.spyOn(api, "perguntar").mockResolvedValue(resposta());
    render(<Perguntar />);
    await perguntar();
    expect(await screen.findByText(/Texto da resposta/)).toBeInTheDocument();
    expect(screen.queryByLabelText("Tema")).not.toBeInTheDocument();
  });
});
