import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "../api";
import App from "../App";
import { salvarChave } from "../preferencias";
import type { Filtros, RespostaPergunta } from "../tipos";

const filtros: Filtros = {
  temas: [{ doc_id: 7, tema: "SQL e SGBDs", prioridade: "A", questoes: 3 }],
  bancas: [],
  origens: [],
  sem_tema: 0,
};

function resposta(extra: Partial<RespostaPergunta> = {}): RespostaPergunta {
  return { texto: "Texto da resposta [1].", recusou: false, sem_citacao: false, citacoes: [], ...extra };
}

function abrir(caminho = "/") {
  return render(
    <MemoryRouter initialEntries={[caminho]}>
      <App />
    </MemoryRouter>,
  );
}

async function perguntar(texto = "O que é dolo?") {
  const usuario = userEvent.setup();
  await usuario.type(screen.getByLabelText("Sua pergunta"), texto);
  await usuario.keyboard("{Enter}");
  return usuario;
}

beforeEach(() => {
  localStorage.clear();
  vi.spyOn(api, "filtros").mockResolvedValue(filtros);
});
afterEach(() => vi.restoreAllMocks());

describe("Chat", () => {
  it("nova conversa mostra a saudação e as sugestões preenchem a caixa", async () => {
    abrir();
    expect(screen.getByRole("heading", { level: 1, name: "O que vamos estudar hoje?" })).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("button", { name: /UNION e UNION ALL/ }));
    expect(screen.getByLabelText("Sua pergunta")).toHaveValue("Qual a diferença entre UNION e UNION ALL?");
  });

  it("Enter envia: mostra a pergunta, a resposta com citação, as fontes e a conversa na lateral", async () => {
    vi.spyOn(api, "perguntar").mockResolvedValue(
      resposta({ citacoes: [{ n: 1, fonte: "DOC 01, p. 2", doc_id: 7, tema: "SQL e SGBDs" }] }),
    );
    abrir();
    await perguntar();
    expect(await screen.findByText(/Texto da resposta/)).toBeInTheDocument();
    expect(screen.getByText("O que é dolo?", { selector: ".msg-usuario p" })).toBeInTheDocument();
    const link = document.querySelector("sup a");
    expect(link).toHaveTextContent("1");
    expect(link?.getAttribute("href")).toMatch(/^#fonte-.+-1$/);
    expect(screen.getByText("Fontes")).toBeInTheDocument();
    expect(screen.getByText(/DOC 01, p\. 2/)).toBeInTheDocument();
    expect(api.perguntar).toHaveBeenCalledWith({ pergunta: "O que é dolo?" });
    const recentes = screen.getByRole("navigation", { name: "Conversas recentes" });
    expect(within(recentes).getByRole("link", { name: "O que é dolo?" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByLabelText("Sua pergunta")).toHaveValue("");
  });

  it("Shift+Enter quebra a linha sem enviar", async () => {
    const perguntarApi = vi.spyOn(api, "perguntar");
    abrir();
    const usuario = userEvent.setup();
    await usuario.type(screen.getByLabelText("Sua pergunta"), "linha 1{Shift>}{Enter}{/Shift}linha 2");
    expect(perguntarApi).not.toHaveBeenCalled();
    expect(screen.getByLabelText("Sua pergunta")).toHaveValue("linha 1\nlinha 2");
  });

  it("filtro de tema envia doc_ids", async () => {
    vi.spyOn(api, "perguntar").mockResolvedValue(resposta());
    abrir();
    const usuario = userEvent.setup();
    await usuario.selectOptions(await screen.findByLabelText("Tema"), "7");
    await usuario.type(screen.getByLabelText("Sua pergunta"), "x{Enter}");
    expect(api.perguntar).toHaveBeenCalledWith({ pergunta: "x", doc_ids: [7] });
  });

  it("enquanto consulta, mostra o status e bloqueia o envio", async () => {
    vi.spyOn(api, "perguntar").mockReturnValue(new Promise(() => {}));
    abrir();
    const usuario = await perguntar();
    expect(await screen.findByRole("status")).toHaveTextContent("Consultando o material");
    await usuario.type(screen.getByLabelText("Sua pergunta"), "outra");
    expect(screen.getByRole("button", { name: "Enviar pergunta" })).toBeDisabled();
  });

  it("recusou mostra aviso e nenhuma fonte", async () => {
    vi.spyOn(api, "perguntar").mockResolvedValue(resposta({ texto: "O material não cobre esta pergunta.", recusou: true }));
    abrir();
    await perguntar();
    expect(await screen.findByText(/não encontrou base suficiente/i)).toBeInTheDocument();
    expect(screen.queryByText("Fontes")).not.toBeInTheDocument();
    const convite = screen.getByRole("link", { name: "envie um trabalho seu" });
    expect(convite).toHaveAttribute("href", "/contribuir");
  });

  it("a tela inicial avisa que a base é limitada e convida a contribuir", () => {
    abrir();
    expect(screen.getByText(/A base de estudo ainda é limitada/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Contribua com um trabalho seu" })).toHaveAttribute("href", "/contribuir");
  });

  it("sem_citacao mostra aviso", async () => {
    vi.spyOn(api, "perguntar").mockResolvedValue(resposta({ sem_citacao: true }));
    abrir();
    await perguntar();
    expect(await screen.findByText(/sem citação do material/i)).toBeInTheDocument();
  });

  it("texto com marcação aparece literal", async () => {
    vi.spyOn(api, "perguntar").mockResolvedValue(resposta({ texto: "use <b>x</b> aqui" }));
    abrir();
    await perguntar();
    expect(await screen.findByText(/<b>x<\/b>/)).toBeInTheDocument();
    expect(document.querySelector(".msg-assistente b")).toBeNull();
  });

  it("erro aparece na conversa e 'Tentar de novo' pergunta outra vez", async () => {
    const perguntarApi = vi
      .spyOn(api, "perguntar")
      .mockRejectedValueOnce(new ApiError(503, "Nenhum provedor de LLM configurado."))
      .mockResolvedValueOnce(resposta({ texto: "Agora foi." }));
    abrir();
    const usuario = await perguntar();
    expect(await screen.findByText("Nenhum provedor de LLM configurado.")).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByText("Agora foi.")).toBeInTheDocument();
    expect(screen.queryByText("Nenhum provedor de LLM configurado.")).not.toBeInTheDocument();
    expect(perguntarApi).toHaveBeenCalledTimes(2);
    expect(screen.getAllByText("O que é dolo?", { selector: ".msg-usuario p" })).toHaveLength(1);
  });

  it("a conversa fica salva no navegador e reabre pela lateral", async () => {
    vi.spyOn(api, "perguntar").mockResolvedValue(resposta({ texto: "Resposta guardada." }));
    const { unmount } = abrir();
    await perguntar("Pergunta antiga");
    await screen.findByText("Resposta guardada.");
    unmount();

    abrir();
    const usuario = userEvent.setup();
    await usuario.click(screen.getByRole("link", { name: "Pergunta antiga" }));
    expect(await screen.findByText("Resposta guardada.")).toBeInTheDocument();
  });

  it("apagar uma conversa tira da lateral e volta para uma nova", async () => {
    vi.spyOn(api, "perguntar").mockResolvedValue(resposta());
    abrir();
    const usuario = await perguntar("Apague-me");
    await screen.findByText(/Texto da resposta/);
    await usuario.click(screen.getByRole("button", { name: "Apagar a conversa “Apague-me”" }));
    expect(screen.queryByRole("link", { name: "Apague-me" })).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "O que vamos estudar hoje?" })).toBeInTheDocument();
  });

  it("conversa inexistente avisa e oferece uma nova", () => {
    abrir("/c/nao-existe");
    expect(screen.getByRole("heading", { name: "Conversa não encontrada" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Começar uma nova conversa" })).toHaveAttribute("href", "/");
  });
});

describe("Chat no site público", () => {
  it("sem chave, mostra onde adicionar e não deixa enviar", async () => {
    localStorage.clear();
    vi.spyOn(api, "filtros").mockRejectedValue(new Error("sem filtros"));
    vi.spyOn(api, "config").mockResolvedValue({ modo_publico: true, aceita_contribuicoes: false, provedores: [] });
    const perguntar = vi.spyOn(api, "perguntar");
    render(
      <MemoryRouter>
        <App />
      </MemoryRouter>,
    );
    expect(await screen.findByText(/adicione a sua chave gratuita/)).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Configurações" })).toHaveLength(2);
    await userEvent.type(screen.getByLabelText("Sua pergunta"), "Oi?{Enter}");
    expect(perguntar).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Enviar pergunta" })).toBeDisabled();
  });

  it("com a chave do site, deixa perguntar sem chave e avisa que a cota pode acabar", async () => {
    localStorage.clear();
    vi.spyOn(api, "filtros").mockRejectedValue(new Error("sem filtros"));
    vi.spyOn(api, "config").mockResolvedValue({
      modo_publico: true, aceita_contribuicoes: false, provedores: [], chave_do_site: true,
    });
    vi.spyOn(api, "perguntar").mockResolvedValue(resposta());
    render(
      <MemoryRouter>
        <App />
      </MemoryRouter>,
    );
    expect(await screen.findByText(/cota é dividida entre todos e pode acabar/)).toBeInTheDocument();
    expect(screen.queryByText(/Para usar o chat, adicione/)).not.toBeInTheDocument();
    await perguntar();
    expect(await screen.findByText(/Texto da resposta/)).toBeInTheDocument();
  });

  it("com a chave do site e uma chave própria salva, não mostra o aviso da cota", async () => {
    localStorage.clear();
    salvarChave({ provedor: "groq", chave: "gsk_minha", modelo: "" });
    vi.spyOn(api, "config").mockResolvedValue({
      modo_publico: true, aceita_contribuicoes: false, provedores: [], chave_do_site: true,
    });
    abrir();
    await screen.findByLabelText("Sua pergunta");
    await vi.waitFor(() => expect(api.config).toHaveBeenCalled());
    expect(screen.queryByText(/cota é dividida entre todos e pode acabar/)).not.toBeInTheDocument();
  });
});
