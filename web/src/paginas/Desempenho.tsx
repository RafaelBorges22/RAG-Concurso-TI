import { useState } from "react";
import { Link } from "react-router";
import { api } from "../api";
import Carregando from "../componentes/Carregando";
import Erro from "../componentes/Erro";
import { dataCurta, pct } from "../formato";
import type { LinhaTema } from "../tipos";
import { usarCarga } from "../usarCarga";
import { usarCriarSimulado } from "../usarCriarSimulado";

function Barra({ taxa }: { taxa: number | null }) {
  return (
    <span className="barra" aria-hidden="true">
      {taxa !== null && <span className="barra-preenchida" style={{ width: `${taxa * 100}%` }} />}
    </span>
  );
}

function Taxa({ taxa }: { taxa: number | null }) {
  return (
    <span className="taxa">
      <Barra taxa={taxa} />
      <span>{pct(taxa)}</span>
    </span>
  );
}

/** Temas sem nenhuma resposta; não renderiza nada se a lista estiver vazia. */
function NaoPraticados({ temas }: { temas: LinhaTema[] }) {
  if (temas.length === 0) return null;
  return (
    <>
      <h2>Ainda não praticados</h2>
      <ul className="lista-simples">
        {temas.map((t, i) => (
          <li key={t.doc_id ?? `sem-${i}`}>
            <span>{t.tema}</span>
            {t.prioridade && <span className="prioridade"> {t.prioridade}</span>}
          </li>
        ))}
      </ul>
    </>
  );
}

export default function Desempenho() {
  const carga = usarCarga(() => api.desempenho(), []);
  const { criar, pendente, erro: erroCriar } = usarCriarSimulado();
  const [treinando, setTreinando] = useState<number | null>(null);

  if (carga.erro) {
    return (
      <section>
        <h1>Desempenho</h1>
        <Erro erro={carga.erro} aoTentarDeNovo={carga.recarregar} />
      </section>
    );
  }
  if (!carga.dados) {
    return (
      <section>
        <h1>Desempenho</h1>
        <Carregando />
      </section>
    );
  }

  const d = carga.dados;

  function treinar(docId: number) {
    setTreinando(docId);
    void criar({ doc_ids: [docId], quantidade: 10 });
  }

  if (d.respondidas === 0) {
    return (
      <section>
        <h1>Desempenho</h1>
        <div className="aviso">
          <p>Você ainda não respondeu nenhuma questão.</p>
          <p>
            <Link to="/simulado">Fazer um simulado</Link>
          </p>
        </div>
        <NaoPraticados temas={d.nao_praticados} />
      </section>
    );
  }

  return (
    <section>
      <h1>Desempenho</h1>
      <p className="total">
        {d.acertos} de {d.respondidas} acertos ({pct(d.acertos / d.respondidas)})
      </p>

      {d.foco.length > 0 && (
        <>
          <h2>Foco sugerido</h2>
          {erroCriar && <Erro erro={erroCriar} />}
          <ul className="lista-foco">
            {d.foco.map((f) => (
              <li key={f.doc_id}>
                <span className="foco-tema">
                  {f.tema} <span className="prioridade">{f.prioridade}</span>
                  <span className="contagem">
                    {" "}
                    · {pct(f.taxa)} em {f.respondidas}
                  </span>
                </span>
                <button type="button" disabled={pendente} onClick={() => treinar(f.doc_id)}>
                  {pendente && treinando === f.doc_id ? "Montando…" : "Treinar"}
                </button>
              </li>
            ))}
          </ul>
        </>
      )}

      <h2>Por tema</h2>
      <div className="tabela-rolagem">
        <table aria-label="Por tema">
          <thead>
            <tr>
              <th scope="col">Tema</th>
              <th scope="col">Respondidas</th>
              <th scope="col">Acertos</th>
              <th scope="col">Taxa</th>
            </tr>
          </thead>
          <tbody>
            {d.por_tema.map((t, i) => (
              <tr key={t.doc_id ?? `sem-${i}`}>
                <td>
                  {t.tema}
                  {t.prioridade && <span className="prioridade"> {t.prioridade}</span>}
                </td>
                <td>{t.respondidas}</td>
                <td>{t.acertos}</td>
                <td>
                  <Taxa taxa={t.taxa} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h2>Por banca</h2>
      <div className="tabela-rolagem">
        <table aria-label="Por banca">
          <thead>
            <tr>
              <th scope="col">Banca</th>
              <th scope="col">Respondidas</th>
              <th scope="col">Acertos</th>
              <th scope="col">Taxa</th>
            </tr>
          </thead>
          <tbody>
            {d.por_banca.map((b) => (
              <tr key={b.banca}>
                <td>{b.banca}</td>
                <td>{b.respondidas}</td>
                <td>{b.acertos}</td>
                <td>
                  <Taxa taxa={b.taxa} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <NaoPraticados temas={d.nao_praticados} />

      {d.historico.length > 0 && (
        <>
          <h2>Histórico de simulados</h2>
          <ul className="lista-simples">
            {d.historico.map((h) => (
              <li key={h.id}>
                <Link to={`/simulado/${h.id}`}>{dataCurta(h.criado_em)}</Link>
                <span className="contagem">
                  {" "}
                  · {h.acertos}/{h.respondidas} de {h.total} · {pct(h.taxa)}
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
