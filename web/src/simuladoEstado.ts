// Funções puras do simulado, sem acesso a rede nem a DOM.
import type { NovoSimulado, Resultado, Simulado } from "./tipos";

/** Índice da primeira questão pendente; `questoes.length` significa "mostrar o resultado". */
export function indiceInicial(sim: Simulado): number {
  const i = sim.questoes.findIndex((q) => q.resposta === null);
  return i === -1 ? sim.questoes.length : i;
}

/** Cópia do simulado com a resposta de `r.questao_id` preenchida; não altera o original. */
export function aplicarResultado(sim: Simulado, r: Resultado): Simulado {
  return {
    ...sim,
    questoes: sim.questoes.map((q) => (q.id === r.questao_id ? { ...q, resposta: r } : q)),
  };
}

export interface Resumo {
  total: number;
  respondidas: number;
  acertos: number;
  taxa: number | null;
  faltaram: number;
  indisponiveis: number;
}

export function resumo(sim: Simulado): Resumo {
  const total = sim.questoes.length;
  let respondidas = 0;
  let acertos = 0;
  for (const q of sim.questoes) {
    if (q.resposta === null) continue;
    respondidas += 1;
    if (q.resposta.correta) acertos += 1;
  }
  return {
    total,
    respondidas,
    acertos,
    taxa: respondidas === 0 ? null : acertos / respondidas,
    faltaram: Math.max(0, sim.solicitadas - total),
    indisponiveis: sim.indisponiveis.length,
  };
}

export interface FormSimulado {
  doc_ids: number[];
  bancas: string[];
  origens: string[];
  quantidade: number | string;
  distribuicao_real: boolean;
  somente_revisao: boolean;
}

/** Corpo do POST /api/simulados: listas vazias são omitidas e `quantidade` vira inteiro. */
export function montarCorpo(form: FormSimulado): NovoSimulado {
  const corpo: NovoSimulado = {};
  if (form.doc_ids.length > 0) corpo.doc_ids = [...form.doc_ids];
  if (form.bancas.length > 0) corpo.bancas = [...form.bancas];
  if (form.origens.length > 0) corpo.origens = [...form.origens];
  corpo.quantidade = Number.parseInt(String(form.quantidade), 10);
  corpo.distribuicao_real = form.distribuicao_real;
  corpo.somente_revisao = form.somente_revisao;
  return corpo;
}
