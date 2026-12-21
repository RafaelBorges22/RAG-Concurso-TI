import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "../api";
import Contribuir from "./Contribuir";

function montar(aceita: boolean) {
  vi.spyOn(api, "config").mockResolvedValue({ modo_publico: true, aceita_contribuicoes: aceita, provedores: [] });
  render(
    <MemoryRouter>
      <Contribuir />
    </MemoryRouter>,
  );
}

beforeEach(() => vi.restoreAllMocks());

describe("Contribuir", () => {
  it("mostra o passo a passo e o diagrama do fluxo", () => {
    montar(true);
    for (const t of [
      "O que é bem-vindo",
      "O que não é aceito",
      "Formatos e limites",
      "Como enviar",
      "O que acontece depois",
      "Crédito e privacidade",
    ]) {
      expect(screen.getByRole("heading", { name: t })).toBeInTheDocument();
    }
    expect(screen.getByRole("img", { name: /analisa/ })).toBeInTheDocument();
  });

  it("com o Google Forms, mostra o guia de trabalhos acadêmicos e o botão que abre o formulário", async () => {
    vi.spyOn(api, "config").mockResolvedValue({
      modo_publico: true,
      aceita_contribuicoes: true,
      provedores: [],
      formulario_contribuicao: "https://forms.gle/x6ZGam3rnUa81F3C9",
    });
    render(
      <MemoryRouter>
        <Contribuir />
      </MemoryRouter>,
    );
    const botao = await screen.findByRole("link", { name: /Enviar meu trabalho/ });
    expect(botao).toHaveAttribute("href", "https://forms.gle/x6ZGam3rnUa81F3C9");
    expect(botao).toHaveAttribute("target", "_blank");
    expect(botao).toHaveAttribute("rel", "noopener noreferrer");
    for (const t of ["O que aceitamos", "O que avaliamos", "O que não aceitamos", "Como funciona"]) {
      expect(screen.getByRole("heading", { name: t })).toBeInTheDocument();
    }
    expect(screen.getByText(/conta Google/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Enviar para análise" })).not.toBeInTheDocument();
  });

  it("sem envio configurado, troca o formulário por um aviso", async () => {
    montar(false);
    expect(await screen.findByText("O envio de material não está disponível neste site.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Enviar para análise" })).not.toBeInTheDocument();
  });

  it("envia uma anotação e confirma o recebimento", async () => {
    montar(true);
    const contribuir = vi.spyOn(api, "contribuir").mockResolvedValue({ recebido: true });
    const enviar = await screen.findByRole("button", { name: "Enviar para análise" });
    expect(enviar).toBeDisabled();
    await userEvent.click(screen.getByLabelText("Escrever uma anotação"));
    await userEvent.type(screen.getByLabelText("Título"), "GitOps");
    await userEvent.type(screen.getByLabelText("Autor ou fonte"), "Fulana");
    await userEvent.type(screen.getByLabelText("Anotação"), "Texto bom.");
    expect(enviar).toBeDisabled();
    await userEvent.click(screen.getByLabelText(/Tenho direito de compartilhar/));
    await userEvent.click(enviar);
    const dados = contribuir.mock.calls[0][0];
    expect(dados.get("titulo")).toBe("GitOps");
    expect(dados.get("autor_ou_fonte")).toBe("Fulana");
    expect(dados.get("texto")).toBe("Texto bom.");
    expect(dados.get("declaracao_direitos")).toBe("true");
    expect(dados.get("arquivo")).toBeNull();
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Recebido! O material vai ser analisado antes de entrar na base.",
    );
  });

  it("mostra o erro do servidor", async () => {
    montar(true);
    vi.spyOn(api, "contribuir").mockRejectedValue(new ApiError(422, "O PDF não tem texto que dê para ler."));
    await userEvent.click(await screen.findByLabelText("Escrever uma anotação"));
    await userEvent.type(screen.getByLabelText("Título"), "GitOps");
    await userEvent.type(screen.getByLabelText("Autor ou fonte"), "Fulana");
    await userEvent.type(screen.getByLabelText("Anotação"), "x");
    await userEvent.click(screen.getByLabelText(/Tenho direito de compartilhar/));
    await userEvent.click(screen.getByRole("button", { name: "Enviar para análise" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("O PDF não tem texto que dê para ler.");
  });

  it("trocar para anotação descarta o arquivo escolhido e esvazia o campo", async () => {
    montar(true);
    const campo = (await screen.findByLabelText("Arquivo")) as HTMLInputElement;
    await userEvent.upload(campo, new File(["oi"], "notas.md", { type: "text/markdown" }));
    await userEvent.type(screen.getByLabelText("Título"), "T");
    await userEvent.type(screen.getByLabelText("Autor ou fonte"), "A");
    await userEvent.click(screen.getByLabelText(/Tenho direito de compartilhar/));
    const enviar = screen.getByRole("button", { name: "Enviar para análise" });
    expect(enviar).toBeEnabled();
    await userEvent.click(screen.getByLabelText("Escrever uma anotação"));
    await userEvent.click(screen.getByLabelText("Enviar um arquivo"));
    expect(enviar).toBeDisabled();
    expect((screen.getByLabelText("Arquivo") as HTMLInputElement).files).toHaveLength(0);
  });

  it("depois de enviar, o campo de arquivo volta vazio", async () => {
    montar(true);
    vi.spyOn(api, "contribuir").mockResolvedValue({ recebido: true });
    const campo = (await screen.findByLabelText("Arquivo")) as HTMLInputElement;
    await userEvent.upload(campo, new File(["oi"], "notas.md", { type: "text/markdown" }));
    await userEvent.type(screen.getByLabelText("Título"), "T");
    await userEvent.type(screen.getByLabelText("Autor ou fonte"), "A");
    await userEvent.click(screen.getByLabelText(/Tenho direito de compartilhar/));
    await userEvent.click(screen.getByRole("button", { name: "Enviar para análise" }));
    await screen.findByRole("status");
    expect((screen.getByLabelText("Arquivo") as HTMLInputElement).files).toHaveLength(0);
  });

  it("recusa arquivo acima de 4 MB (limite do Lambda) antes de enviar", async () => {
    montar(true);
    const campo = (await screen.findByLabelText("Arquivo")) as HTMLInputElement;
    const grande = new File([new Uint8Array(4 * 1024 * 1024 + 1)], "grande.pdf", { type: "application/pdf" });
    await userEvent.upload(campo, grande);
    expect(await screen.findByText("O arquivo passou de 4 MB.")).toBeInTheDocument();
    expect((screen.getByLabelText("Arquivo") as HTMLInputElement).files).toHaveLength(0);
  });
});
