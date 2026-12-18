import { type FormEvent, type KeyboardEvent, useState } from "react";
import { api, ApiError } from "../api";
import Erro from "../componentes/Erro";
import { segmentarResposta } from "../formato";
import type { Filtros, NovaPergunta, RespostaPergunta } from "../tipos";
import { usarCarga } from "../usarCarga";

export default function Perguntar() {
  const [pergunta, setPergunta] = useState("");
  const [docId, setDocId] = useState("");
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState<ApiError | null>(null);
  const [resposta, setResposta] = useState<RespostaPergunta | null>(null);

  // Se os filtros falharem, o select some e o resto continua funcionando.
  const filtros = usarCarga<Filtros>(() => api.filtros(), []);
  const temas = filtros.erro ? [] : (filtros.dados?.temas ?? []);

  async function enviar() {
    const texto = pergunta.trim();
    if (!texto || enviando) return;
    const corpo: NovaPergunta = { pergunta: texto };
    if (docId !== "") corpo.doc_ids = [Number(docId)];
    setEnviando(true);
    setErro(null);
    try {
      setResposta(await api.perguntar(corpo));
    } catch (e) {
      setResposta(null);
      setErro(e instanceof ApiError ? e : new ApiError(0, e instanceof Error ? e.message : String(e)));
    } finally {
      setEnviando(false);
    }
  }

  function aoEnviar(e: FormEvent) {
    e.preventDefault();
    void enviar();
  }

  function aoTeclar(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      void enviar();
    }
  }

  return (
    <section>
      <h1>Perguntar</h1>
      <form onSubmit={aoEnviar} className="form-pergunta">
        <label htmlFor="pergunta">Sua pergunta</label>
        <textarea
          id="pergunta"
          rows={4}
          required
          value={pergunta}
          onChange={(e) => setPergunta(e.target.value)}
          onKeyDown={aoTeclar}
        />
        {temas.length > 0 && (
          <>
            <label htmlFor="tema">Tema</label>
            <select id="tema" value={docId} onChange={(e) => setDocId(e.target.value)}>
              <option value="">Todos os temas</option>
              {temas.map((t) => (
                <option key={t.doc_id} value={t.doc_id}>
                  {t.tema}
                </option>
              ))}
            </select>
          </>
        )}
        <button type="submit" disabled={enviando || pergunta.trim() === ""}>
          {enviando ? "Consultando o material…" : "Perguntar"}
        </button>
      </form>

      {erro && <Erro erro={erro} />}
      {resposta && <RespostaView resposta={resposta} />}
    </section>
  );
}

function RespostaView({ resposta }: { resposta: RespostaPergunta }) {
  const segmentos = segmentarResposta(resposta.texto, resposta.citacoes);
  return (
    <div className="resposta">
      {resposta.recusou && (
        <div className="aviso">
          <p>O material não encontrou base suficiente para responder a esta pergunta.</p>
        </div>
      )}
      {resposta.sem_citacao && (
        <div className="aviso">
          <p>Resposta sem citação do material: confira antes de confiar.</p>
        </div>
      )}
      <p className="resposta-texto">
        {segmentos.map((s, i) =>
          s.tipo === "texto" ? (
            <span key={i}>{s.valor}</span>
          ) : (
            <sup key={i}>
              <a href={`#fonte-${s.n}`} title={s.fonte}>
                {s.n}
              </a>
            </sup>
          ),
        )}
      </p>
      {!resposta.recusou && resposta.citacoes.length > 0 && (
        <>
          <h2>Fontes</h2>
          <ol className="fontes">
            {resposta.citacoes.map((c) => (
              <li key={c.n} id={`fonte-${c.n}`} value={c.n}>
                {c.fonte} <span className="fonte-tema">({c.tema})</span>
              </li>
            ))}
          </ol>
        </>
      )}
    </div>
  );
}
