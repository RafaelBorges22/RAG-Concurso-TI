// Resposta do LLM com Markdown mínimo e citações clicáveis. Só elementos React: o texto nunca vira HTML.
import { segmentarResposta } from "../formato";
import { blocos, inline } from "../markdown";
import type { Citacao } from "../tipos";

interface Props {
  texto: string;
  citacoes: Citacao[];
  /** Prefixo das âncoras das fontes, único por mensagem. */
  prefixo: string;
}

function Linha({ texto, citacoes, prefixo }: Props) {
  return (
    <>
      {segmentarResposta(texto, citacoes).map((s, i) =>
        s.tipo === "cit" ? (
          <sup key={i}>
            <a href={`#${prefixo}-${s.n}`} title={s.fonte}>
              {s.n}
            </a>
          </sup>
        ) : (
          inline(s.valor).map((p, j) => {
            const k = `${i}-${j}`;
            if (p.tipo === "negrito") return <strong key={k}>{p.valor}</strong>;
            if (p.tipo === "italico") return <em key={k}>{p.valor}</em>;
            if (p.tipo === "codigo") return <code key={k}>{p.valor}</code>;
            return <span key={k}>{p.valor}</span>;
          })
        ),
      )}
    </>
  );
}

export default function TextoResposta({ texto, citacoes, prefixo }: Props) {
  return (
    <div className="resposta-texto">
      {blocos(texto).map((b, i) => {
        const linha = (t: string) => <Linha texto={t} citacoes={citacoes} prefixo={prefixo} />;
        if (b.tipo === "h") return <p key={i} className="resposta-titulo">{linha(b.texto)}</p>;
        if (b.tipo === "ul")
          return (
            <ul key={i}>
              {b.itens.map((it, j) => (
                <li key={j}>{linha(it)}</li>
              ))}
            </ul>
          );
        if (b.tipo === "ol")
          return (
            <ol key={i} start={b.inicio}>
              {b.itens.map((it, j) => (
                <li key={j}>{linha(it)}</li>
              ))}
            </ol>
          );
        return <p key={i}>{linha(b.texto)}</p>;
      })}
    </div>
  );
}
