import { describe, expect, it } from "vitest";
import { aplicarResultado, indiceInicial, montarCorpo, resumo } from "./simuladoEstado";
import type { QuestaoDoSimulado, Resultado, Simulado } from "./tipos";

function resultado(questao_id: string, correta = true): Resultado {
  return {
    questao_id,
    alternativa: "A",
    correta,
    gabarito: correta ? "A" : "B",
    comentario: null,
    status: "ok",
    em_revisao: !correta,
    acertos_seguidos: 0,
    trechos: [],
  };
}

function questao(id: string, resposta: Resultado | null = null): QuestaoDoSimulado {
  return {
    id,
    origem: "prova",
    status: "ok",
    banca: null,
    orgao: null,
    ano: null,
    doc_id: 1,
    tema: "Tema",
    enunciado: "Enunciado",
    alternativas: { A: "a", B: "b" },
    ordem: 1,
    resposta,
  };
}

function simulado(questoes: QuestaoDoSimulado[], extra: Partial<Simulado> = {}): Simulado {
  return { id: 1, criado_em: "2026-12-18T10:00:00", filtros: {}, solicitadas: questoes.length, questoes, indisponiveis: [], ...extra };
}

describe("indiceInicial", () => {
  it("nenhuma respondida → 0", () => {
    expect(indiceInicial(simulado([questao("q1"), questao("q2")]))).toBe(0);
  });
  it("algumas respondidas → primeira pendente", () => {
    expect(indiceInicial(simulado([questao("q1", resultado("q1")), questao("q2"), questao("q3")]))).toBe(1);
  });
  it("pendente depois de uma pulada também conta", () => {
    expect(indiceInicial(simulado([questao("q1"), questao("q2", resultado("q2"))]))).toBe(0);
  });
  it("todas respondidas → length (resultado)", () => {
    expect(indiceInicial(simulado([questao("q1", resultado("q1")), questao("q2", resultado("q2"))]))).toBe(2);
  });
  it("lista vazia → 0 (= length)", () => {
    expect(indiceInicial(simulado([]))).toBe(0);
  });
});

describe("aplicarResultado", () => {
  it("preenche a resposta sem mutar a entrada", () => {
    const sim = simulado([questao("q1"), questao("q2")]);
    const copia = structuredClone(sim);
    const novo = aplicarResultado(sim, resultado("q2", false));
    expect(sim).toEqual(copia);
    expect(novo).not.toBe(sim);
    expect(novo.questoes[0]).toBe(sim.questoes[0]);
    expect(novo.questoes[1].resposta).toEqual(resultado("q2", false));
    expect(sim.questoes[1].resposta).toBeNull();
  });
});

describe("resumo", () => {
  it("conta respondidas, acertos, faltaram e indisponíveis", () => {
    const questoes = [
      questao("q1", resultado("q1", true)),
      questao("q2", resultado("q2", true)),
      questao("q3", resultado("q3", false)),
      questao("q4"),
      questao("q5"),
      questao("q6"),
      questao("q7"),
    ];
    const r = resumo(simulado(questoes, { solicitadas: 10, indisponiveis: ["x1", "x2"] }));
    expect(r).toEqual({ total: 7, respondidas: 3, acertos: 2, taxa: 2 / 3, faltaram: 3, indisponiveis: 2 });
  });
  it("sem respostas → taxa null", () => {
    expect(resumo(simulado([questao("q1")])).taxa).toBeNull();
  });
  it("faltaram nunca é negativo", () => {
    expect(resumo(simulado([questao("q1"), questao("q2")], { solicitadas: 1 })).faltaram).toBe(0);
  });
});

describe("montarCorpo", () => {
  const base = {
    doc_ids: [] as number[],
    bancas: [] as string[],
    origens: [] as string[],
    quantidade: "15" as number | string,
    distribuicao_real: false,
    somente_revisao: false,
  };
  it("omite listas vazias e converte quantidade", () => {
    const corpo = montarCorpo(base);
    expect(corpo).not.toHaveProperty("doc_ids");
    expect(corpo).not.toHaveProperty("bancas");
    expect(corpo).not.toHaveProperty("origens");
    expect(corpo).toEqual({ quantidade: 15, distribuicao_real: false, somente_revisao: false });
  });
  it("mantém listas preenchidas", () => {
    const corpo = montarCorpo({ ...base, doc_ids: [3], bancas: ["CESPE"], origens: ["prova"], quantidade: 5, somente_revisao: true });
    expect(corpo).toEqual({
      doc_ids: [3],
      bancas: ["CESPE"],
      origens: ["prova"],
      quantidade: 5,
      distribuicao_real: false,
      somente_revisao: true,
    });
  });
});
