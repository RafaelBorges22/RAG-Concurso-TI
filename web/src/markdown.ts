// Markdown mínimo das respostas do LLM (parágrafos, listas, títulos, negrito, itálico, código).
// Só devolve estruturas de dados: quem renderiza monta elementos React, nunca HTML cru.

export type Bloco =
  | { tipo: "p"; texto: string }
  | { tipo: "h"; nivel: number; texto: string }
  | { tipo: "ul"; itens: string[] }
  | { tipo: "ol"; inicio: number; itens: string[] };

export type Inline = { tipo: "texto" | "negrito" | "italico" | "codigo"; valor: string };

const ITEM_UL = /^\s*[-*•]\s+(.*)$/;
const ITEM_OL = /^\s*(\d+)[.)]\s+(.*)$/;
const TITULO = /^\s*(#{1,4})\s+(.*)$/;

export function blocos(texto: string): Bloco[] {
  const saida: Bloco[] = [];
  let paragrafo: string[] = [];
  const fecharParagrafo = () => {
    if (paragrafo.length) saida.push({ tipo: "p", texto: paragrafo.join("\n") });
    paragrafo = [];
  };

  for (const linha of texto.replace(/\r\n/g, "\n").split("\n")) {
    const ul = ITEM_UL.exec(linha);
    const ol = ITEM_OL.exec(linha);
    const h = TITULO.exec(linha);
    const ultimo = saida[saida.length - 1];
    if (linha.trim() === "") {
      fecharParagrafo();
    } else if (h) {
      fecharParagrafo();
      saida.push({ tipo: "h", nivel: h[1].length, texto: h[2].trim() });
    } else if (ul) {
      fecharParagrafo();
      if (ultimo?.tipo === "ul" && paragrafo.length === 0) ultimo.itens.push(ul[1]);
      else saida.push({ tipo: "ul", itens: [ul[1]] });
    } else if (ol) {
      fecharParagrafo();
      if (ultimo?.tipo === "ol") ultimo.itens.push(ol[2]);
      else saida.push({ tipo: "ol", inicio: Number(ol[1]), itens: [ol[2]] });
    } else {
      paragrafo.push(linha);
    }
  }
  fecharParagrafo();
  return saida;
}

// **negrito**, *itálico* (sem espaço logo depois da abertura) e `código`.
const INLINE = /\*\*([^*\n]+?)\*\*|\*(?!\s)([^*\n]+?)\*|`([^`\n]+)`/g;

export function inline(texto: string): Inline[] {
  const saida: Inline[] = [];
  let pos = 0;
  for (const m of texto.matchAll(INLINE)) {
    const inicio = m.index ?? 0;
    if (inicio > pos) saida.push({ tipo: "texto", valor: texto.slice(pos, inicio) });
    if (m[1] !== undefined) saida.push({ tipo: "negrito", valor: m[1] });
    else if (m[2] !== undefined) saida.push({ tipo: "italico", valor: m[2] });
    else saida.push({ tipo: "codigo", valor: m[3] });
    pos = inicio + m[0].length;
  }
  if (pos < texto.length) saida.push({ tipo: "texto", valor: texto.slice(pos) });
  return saida;
}
