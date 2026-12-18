import { describe, expect, it } from "vitest";
import { blocos, inline } from "./markdown";

describe("blocos", () => {
  it("separa parágrafos por linha em branco e junta linhas do mesmo parágrafo", () => {
    expect(blocos("A primeira\nlinha.\n\nSegundo parágrafo.")).toEqual([
      { tipo: "p", texto: "A primeira\nlinha." },
      { tipo: "p", texto: "Segundo parágrafo." },
    ]);
  });

  it("reconhece listas com - ou * e numeradas, e títulos", () => {
    expect(blocos("## Resumo\n- um\n* dois\n\n3. três\n4) quatro")).toEqual([
      { tipo: "h", nivel: 2, texto: "Resumo" },
      { tipo: "ul", itens: ["um", "dois"] },
      { tipo: "ol", inicio: 3, itens: ["três", "quatro"] },
    ]);
  });

  it("texto sem marcação vira um parágrafo só", () => {
    expect(blocos("simples")).toEqual([{ tipo: "p", texto: "simples" }]);
  });
});

describe("inline", () => {
  it("negrito, itálico e código", () => {
    expect(inline("A **UNION** remove *duplicatas* com `SELECT`.")).toEqual([
      { tipo: "texto", valor: "A " },
      { tipo: "negrito", valor: "UNION" },
      { tipo: "texto", valor: " remove " },
      { tipo: "italico", valor: "duplicatas" },
      { tipo: "texto", valor: " com " },
      { tipo: "codigo", valor: "SELECT" },
      { tipo: "texto", valor: "." },
    ]);
  });

  it("asteriscos soltos e marcação HTML continuam como texto", () => {
    expect(inline("2 * 3 = 6 e <b>x</b>")).toEqual([{ tipo: "texto", valor: "2 * 3 = 6 e <b>x</b>" }]);
  });
});
