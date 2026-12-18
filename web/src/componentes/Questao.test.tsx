import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { QuestaoPublica, Resultado } from "../tipos";
import Questao from "./Questao";

const questao: QuestaoPublica = {
  id: "q1",
  origem: "prova",
  status: "ok",
  banca: null,
  orgao: null,
  ano: null,
  doc_id: 1,
  tema: "Direito Penal",
  enunciado: "Enunciado",
  alternativas: { A: "Primeira", B: "Segunda" },
};

function resposta(extra: Partial<Resultado>): Resultado {
  return {
    questao_id: "q1",
    alternativa: "A",
    correta: true,
    gabarito: "A",
    comentario: null,
    status: "ok",
    em_revisao: false,
    acertos_seguidos: 0,
    trechos: [],
    ...extra,
  };
}

function botao(letra: string) {
  return screen.getByRole("button", { name: new RegExp(`^${letra}\\b`) });
}

describe("Questao", () => {
  it("questão retirada (gabarito null) com acerto não pinta a escolhida de errada", () => {
    render(<Questao questao={questao} resposta={resposta({ gabarito: null, correta: true })} onResponder={() => {}} desabilitada={false} />);
    expect(botao("A")).toHaveClass("escolhida");
    expect(botao("A")).not.toHaveClass("errada");
  });

  it("escolha errada recebe a classe errada e o gabarito a classe certa", () => {
    render(<Questao questao={questao} resposta={resposta({ alternativa: "B", correta: false })} onResponder={() => {}} desabilitada={false} />);
    expect(botao("B")).toHaveClass("escolhida", "errada");
    expect(botao("A")).toHaveClass("certa");
    expect(botao("A")).not.toHaveClass("errada");
  });
});
