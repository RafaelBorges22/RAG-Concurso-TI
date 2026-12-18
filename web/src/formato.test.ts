import { describe, expect, it } from "vitest";
import { dataCurta, juntarLinhas, pct, progressoRevisao, rotuloOrigem, segmentarResposta, selos } from "./formato";

describe("pct", () => {
  it("formata taxa", () => expect(pct(0.756)).toBe("76%"));
  it("null vira travessão", () => expect(pct(null)).toBe("—"));
  it("zero", () => expect(pct(0)).toBe("0%"));
});

describe("dataCurta", () => {
  it("ISO sem fuso usa os próprios componentes", () => {
    expect(dataCurta("2026-01-02T03:04:00")).toBe("02/01/2026 03:04");
  });
  it("ISO com fuso é convertido para o horário local (TZ fixo no vite.config.ts)", () => {
    expect(Intl.DateTimeFormat().resolvedOptions().timeZone).toBe("America/Sao_Paulo");
    expect(dataCurta("2026-12-18T14:05:00+00:00")).toBe("18/12/2026 11:05");
    expect(dataCurta("2026-12-18T14:05:00.123456+00:00")).toBe("18/12/2026 11:05");
    expect(dataCurta("2026-12-18T01:30:00Z")).toBe("17/12/2026 22:30");
    expect(dataCurta("2026-12-18T14:05:00-03:00")).toBe("18/12/2026 14:05");
  });
});

describe("selos", () => {
  const base = { origem: "prova", status: "ok", banca: "CESPE", orgao: "TRT", ano: "2024" };

  it("prova ok com banca", () => {
    expect(selos(base)).toEqual([
      { texto: "Prova real", classe: "selo-prova" },
      { texto: "CESPE · TRT · 2024", classe: "selo-info" },
    ]);
  });
  it("origens", () => {
    const sem = { banca: null, orgao: null, ano: null, status: "ok" };
    expect(selos({ ...sem, origem: "material" })).toEqual([{ texto: "Material", classe: "selo-material" }]);
    expect(selos({ ...sem, origem: "ia" })).toEqual([{ texto: "Gerada por IA", classe: "selo-ia" }]);
  });
  it("status", () => {
    const sem = { banca: null, orgao: null, ano: null, origem: "prova" };
    expect(selos({ ...sem, status: "preliminar" })[1]).toEqual({
      texto: "gabarito preliminar",
      classe: "selo-preliminar",
    });
    expect(selos({ ...sem, status: "anulada" })[1]).toEqual({ texto: "anulada", classe: "selo-anulada" });
    expect(selos({ ...sem, status: "incompleta" })[1]).toEqual({
      texto: "incompleta",
      classe: "selo-incompleta",
    });
  });
  it("omite partes nulas e o selo se todas forem nulas", () => {
    expect(selos({ ...base, orgao: null })[1].texto).toBe("CESPE · 2024");
    expect(selos({ ...base, banca: null, orgao: null, ano: null })).toHaveLength(1);
  });
});

describe("segmentarResposta", () => {
  const cit = (n: number, fonte = `F${n}`) => ({ n, fonte, doc_id: 1, tema: "x" });

  it("troca citação existente e mantém inexistente", () => {
    expect(segmentarResposta("A [1] e B [3].", [{ n: 1, fonte: "DOC 01, p. 2", doc_id: 1, tema: "x" }])).toEqual([
      { tipo: "texto", valor: "A " },
      { tipo: "cit", n: 1, fonte: "DOC 01, p. 2" },
      { tipo: "texto", valor: " e B [3]." },
    ]);
  });
  it("[1][2] adjacentes", () => {
    expect(segmentarResposta("x[1][2]", [cit(1), cit(2)])).toEqual([
      { tipo: "texto", valor: "x" },
      { tipo: "cit", n: 1, fonte: "F1" },
      { tipo: "cit", n: 2, fonte: "F2" },
    ]);
  });
  it("[1, 2]", () => {
    expect(segmentarResposta("x [1, 2] y", [cit(1), cit(2)])).toEqual([
      { tipo: "texto", valor: "x " },
      { tipo: "cit", n: 1, fonte: "F1" },
      { tipo: "cit", n: 2, fonte: "F2" },
      { tipo: "texto", valor: " y" },
    ]);
  });
  it("sem citações devolve um texto só", () => {
    expect(segmentarResposta("a [1]", [])).toEqual([{ tipo: "texto", valor: "a [1]" }]);
  });
});

describe("progressoRevisao", () => {
  it("formata", () => expect(progressoRevisao(1)).toBe("1 de 2 acertos seguidos"));
});

describe("rotuloOrigem", () => {
  it("conhecidas e desconhecida", () => {
    expect(rotuloOrigem("prova")).toBe("Prova real");
    expect(rotuloOrigem("ia")).toBe("Gerada por IA");
    expect(rotuloOrigem("outra")).toBe("outra");
  });
});

describe("juntarLinhas", () => {
  it("junta quebras do PDF no meio da frase", () => {
    expect(juntarLinhas("40% no sistema B. Sabe-se\nque 10% dos chamados\nsão críticos.")).toBe(
      "40% no sistema B. Sabe-se que 10% dos chamados são críticos.",
    );
  });

  it("mantém quebras depois de pontuação, antes de maiúscula e parágrafos", () => {
    const texto = "Considere:\nI. primeiro item\nII. segundo item.\n\nnovo parágrafo";
    expect(juntarLinhas(texto)).toBe(texto);
  });

  it("não mexe em texto sem quebra", () => {
    expect(juntarLinhas("SELECT * FROM t")).toBe("SELECT * FROM t");
  });
});
