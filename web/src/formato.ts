// Funções puras de formatação, sem acesso a rede nem a DOM.
import type { Citacao, QuestaoPublica } from "./tipos";

export function pct(taxa: number | null): string {
  return taxa === null ? "—" : `${Math.round(taxa * 100)}%`;
}

const dois = (n: number) => String(n).padStart(2, "0");

/**
 * ISO → "dd/mm/aaaa hh:mm". Com fuso (`Z` ou `±hh:mm`, como grava o back-end) converte para o
 * horário local do navegador; sem fuso usa os próprios componentes do ISO.
 */
export function dataCurta(iso: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?(Z|[+-]\d{2}:\d{2})?/.exec(iso);
  if (!m) return iso;
  const [, ano, mes, dia, hora, minuto, segundo = "00", fuso] = m;
  if (fuso === undefined) return `${dia}/${mes}/${ano} ${hora}:${minuto}`;
  const d = new Date(`${ano}-${mes}-${dia}T${hora}:${minuto}:${segundo}${fuso}`);
  if (Number.isNaN(d.getTime())) return iso;
  return `${dois(d.getDate())}/${dois(d.getMonth() + 1)}/${d.getFullYear()} ${dois(d.getHours())}:${dois(d.getMinutes())}`;
}

export interface Selo {
  texto: string;
  classe: string;
}

const ORIGENS: Record<string, string> = { prova: "Prova real", material: "Material", ia: "Gerada por IA" };
const STATUS: Record<string, string> = {
  preliminar: "gabarito preliminar",
  anulada: "anulada",
  incompleta: "incompleta",
};

/** Rótulo legível de uma origem (`prova` → "Prova real"); desconhecida fica como veio. */
export function rotuloOrigem(origem: string): string {
  return ORIGENS[origem] ?? origem;
}

export function selos(q: Pick<QuestaoPublica, "origem" | "status" | "banca" | "orgao" | "ano">): Selo[] {
  const lista: Selo[] = [{ texto: rotuloOrigem(q.origem), classe: `selo-${q.origem}` }];
  if (q.status !== "ok") {
    lista.push({ texto: STATUS[q.status] ?? q.status, classe: `selo-${q.status}` });
  }
  const banca = [q.banca, q.orgao, q.ano].filter((p): p is string => p !== null && p !== "");
  if (banca.length > 0) lista.push({ texto: banca.join(" · "), classe: "selo-info" });
  return lista;
}

export type Segmento = { tipo: "texto"; valor: string } | { tipo: "cit"; n: number; fonte: string };

/** Troca cada `[n]` (ou `[n, m]`) que exista em `citacoes` por um segmento `cit`; o resto fica texto. */
export function segmentarResposta(texto: string, citacoes: Citacao[]): Segmento[] {
  const fontes = new Map(citacoes.map((c) => [c.n, c.fonte]));
  const segmentos: Segmento[] = [];
  const addTexto = (valor: string) => {
    if (valor === "") return;
    const ultimo = segmentos[segmentos.length - 1];
    if (ultimo?.tipo === "texto") ultimo.valor += valor;
    else segmentos.push({ tipo: "texto", valor });
  };
  const padrao = /\[(\d+(?:\s*,\s*\d+)*)\]/g;
  let posicao = 0;
  for (const m of texto.matchAll(padrao)) {
    addTexto(texto.slice(posicao, m.index));
    posicao = m.index + m[0].length;
    const numeros = m[1].split(",").map((s) => Number(s.trim()));
    if (!numeros.some((n) => fontes.has(n))) {
      addTexto(m[0]);
      continue;
    }
    for (const n of numeros) {
      const fonte = fontes.get(n);
      if (fonte === undefined) addTexto(`[${n}]`);
      else segmentos.push({ tipo: "cit", n, fonte });
    }
  }
  addTexto(texto.slice(posicao));
  return segmentos;
}

export function progressoRevisao(acertos: number): string {
  return `${acertos} de 2 acertos seguidos`;
}

/**
 * Desfaz as quebras de linha que o PDF põe no meio das frases: junta a linha seguinte quando ela começa
 * com minúscula e a anterior não termina em pontuação. Itens, parágrafos e listas continuam separados.
 */
export function juntarLinhas(texto: string): string {
  return texto.replace(/([^\n.:;?!])[ \t]*\n(?=[a-zà-öø-ÿ])/g, "$1 ");
}
