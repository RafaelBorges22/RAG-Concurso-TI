import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router";
import { api, ApiError } from "../api";
import { usarModoPublico } from "../modoPublico";
import Carregando from "../componentes/Carregando";
import Erro from "../componentes/Erro";
import Questao from "../componentes/Questao";
import { juntarLinhas, pct } from "../formato";
import { aplicarResultado, indiceInicial, resumo } from "../simuladoEstado";
import type { Simulado as TSimulado } from "../tipos";
import { usarCarga } from "../usarCarga";

function comoApiError(e: unknown): ApiError {
  return e instanceof ApiError ? e : new ApiError(0, e instanceof Error ? e.message : String(e));
}

/** Teclas de atalho não valem enquanto o foco está num campo de texto/seleção. */
function emCampo(alvo: EventTarget | null): boolean {
  if (!(alvo instanceof HTMLElement)) return false;
  return alvo.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(alvo.tagName);
}

export default function Simulado() {
  const { id = "" } = useParams();
  const carga = usarCarga<TSimulado>(() => api.verSimulado(id), [id]);

  // `sim` é a cópia local (atualizada a cada resposta, sem refazer o GET); `base` é o último
  // simulado vindo da API. Quando a API devolve outro objeto (carga inicial ou recarga), a cópia
  // local é trocada: na primeira vez abre na questão pendente, numa recarga mantém a posição.
  const [base, setBase] = useState<TSimulado | null>(null);
  const [sim, setSim] = useState<TSimulado | null>(null);
  const [indice, setIndice] = useState(0);
  if (carga.dados !== base) {
    const novo = carga.dados;
    setBase(novo);
    setSim(novo);
    if (novo) {
      setIndice(base && base.id === novo.id ? Math.min(indice, novo.questoes.length) : indiceInicial(novo));
    }
  }

  const [enviando, setEnviando] = useState(false);
  const enviandoRef = useRef(false);
  const [erroResposta, setErroResposta] = useState<ApiError | null>(null);
  const [recarregou, setRecarregou] = useState(false);

  const total = sim?.questoes.length ?? 0;
  const noResultado = sim !== null && indice >= total;
  const questao = sim && !noResultado ? sim.questoes[indice] : null;
  const bloqueado = enviando || carga.carregando;

  function irPara(i: number) {
    setErroResposta(null);
    setRecarregou(false);
    setIndice(i);
  }

  async function responder(letra: string) {
    if (!sim || !questao || questao.resposta !== null || enviandoRef.current || carga.carregando) return;
    const simId = sim.id;
    enviandoRef.current = true;
    setEnviando(true);
    setErroResposta(null);
    setRecarregou(false);
    try {
      const r = await api.responder({ questao_id: questao.id, alternativa: letra, simulado_id: simId });
      // Se o usuário trocou de simulado enquanto esperava, o resultado não é deste.
      setSim((s) => (s && s.id === simId ? aplicarResultado(s, r) : s));
    } catch (e) {
      const erro = comoApiError(e);
      if (erro.status === 409) {
        // Já respondida (outra aba, reenvio): o servidor manda; recarrega em vez de supor o resultado.
        setRecarregou(true);
        carga.recarregar();
      } else {
        setErroResposta(erro);
      }
    } finally {
      enviandoRef.current = false;
      setEnviando(false);
    }
  }

  // Atalhos: A–E respondem, seta para a direita avança. Registrado a cada render para ver o estado atual.
  useEffect(() => {
    function aoTeclar(e: KeyboardEvent) {
      if (!sim || noResultado || e.ctrlKey || e.metaKey || e.altKey || emCampo(e.target)) return;
      if (e.key === "ArrowRight") {
        if (bloqueado) return;
        e.preventDefault();
        irPara(indice + 1);
        return;
      }
      const letra = e.key.length === 1 ? e.key.toUpperCase() : "";
      if (questao && /^[A-E]$/.test(letra) && letra in questao.alternativas) {
        e.preventDefault();
        void responder(letra);
      }
    }
    window.addEventListener("keydown", aoTeclar);
    return () => window.removeEventListener("keydown", aoTeclar);
  });

  if (carga.erro) {
    // 422: id que não é número (`/simulado/abc`) — para o usuário, também não existe.
    if (carga.erro.status === 404 || carga.erro.status === 422) {
      return (
        <section>
          <h1>Simulado não encontrado</h1>
          <p>
            Este simulado não existe (ou o banco foi recriado). <Link to="/simulado">Montar um novo simulado</Link>
          </p>
        </section>
      );
    }
    return (
      <section>
        <h1>Simulado</h1>
        <Erro erro={carga.erro} aoTentarDeNovo={carga.recarregar} />
      </section>
    );
  }
  if (!sim) {
    return (
      <section>
        <h1>Simulado</h1>
        <Carregando />
      </section>
    );
  }

  const r = resumo(sim);
  return (
    <section>
      <Avisos faltaram={r.faltaram} indisponiveis={r.indisponiveis} total={r.total} solicitadas={sim.solicitadas} />
      {noResultado ? (
        <ResultadoView sim={sim} aoRever={irPara} />
      ) : (
        questao && (
          <>
            <header className="simulado-topo">
              <h1>
                Questão {indice + 1} de {total}
              </h1>
              <progress
                className="progresso"
                value={r.respondidas}
                max={total}
                aria-label={`${r.respondidas} de ${total} respondidas`}
              />
            </header>
            {recarregou && (
              <div className="aviso">
                <p>Esta questão já tinha sido respondida; o simulado foi recarregado.</p>
              </div>
            )}
            {carga.carregando && <Carregando texto="Atualizando o simulado…" />}
            {enviando && <Carregando texto="Enviando a resposta…" />}
            {erroResposta && <Erro erro={erroResposta} />}
            <Questao
              questao={questao}
              resposta={questao.resposta}
              onResponder={(letra) => void responder(letra)}
              desabilitada={bloqueado}
            />
            <nav className="navegacao" aria-label="Questões">
              <button type="button" className="secundario" disabled={indice === 0 || bloqueado} onClick={() => irPara(indice - 1)}>
                Anterior
              </button>
              <button type="button" disabled={bloqueado} onClick={() => irPara(indice + 1)}>
                {indice + 1 >= total ? "Ver resultado" : "Próxima"}
              </button>
            </nav>
            <p className="dica">Atalhos: teclas A–E respondem; seta para a direita avança.</p>
          </>
        )
      )}
    </section>
  );
}

function Avisos({
  faltaram,
  indisponiveis,
  total,
  solicitadas,
}: {
  faltaram: number;
  indisponiveis: number;
  total: number;
  solicitadas: number;
}) {
  if (faltaram === 0 && indisponiveis === 0) return null;
  return (
    <div className="aviso">
      {faltaram > 0 && (
        <p>
          Vieram {total} de {solicitadas} questões pedidas.
        </p>
      )}
      {indisponiveis > 0 && (
        <p>
          {indisponiveis === 1
            ? "1 questão saiu do banco depois que o simulado foi montado e não aparece aqui."
            : `${indisponiveis} questões saíram do banco depois que o simulado foi montado e não aparecem aqui.`}
        </p>
      )}
    </div>
  );
}

function ResultadoView({ sim, aoRever }: { sim: TSimulado; aoRever(i: number): void }) {
  const publico = usarModoPublico();
  const r = resumo(sim);
  const pendente = indiceInicial(sim);
  return (
    <>
      <h1>Resultado</h1>
      <p className="placar">
        <strong>
          {r.acertos} de {r.total}
        </strong>{" "}
        acertos · aproveitamento nas respondidas: <strong>{pct(r.taxa)}</strong>
      </p>
      {r.respondidas < r.total && (
        <p>
          Você respondeu {r.respondidas} de {r.total} questões.{" "}
          <button type="button" className="secundario" onClick={() => aoRever(pendente)}>
            Continuar respondendo
          </button>
        </p>
      )}
      {r.total === 0 && (
        <div className="aviso">
          <p>Nenhuma questão deste simulado está disponível.</p>
        </div>
      )}
      {r.total > 0 && (
        <ol className="lista-resultado" aria-label="Questões do simulado">
          {sim.questoes.map((q, i) => {
            const resp = q.resposta;
            const estado = resp === null ? "pendente" : resp.correta ? "acertou" : "errou";
            return (
              <li key={q.id} className={`item-resultado ${estado}`}>
                <p className="item-cabecalho">
                  <strong>
                    {resp === null ? "Não respondida" : resp.correta ? "Acertou" : "Errou"}
                  </strong>{" "}
                  · {q.tema}
                </p>
                <p className="item-enunciado">{juntarLinhas(q.enunciado)}</p>
                {resp !== null && (
                  <p>
                    Sua resposta: {resp.alternativa} · Gabarito: {resp.gabarito ?? "retirado do banco"}
                  </p>
                )}
                {resp?.comentario && (
                  <details>
                    <summary>Comentário</summary>
                    <p className="comentario">{resp.comentario}</p>
                  </details>
                )}
                <button type="button" className="link" onClick={() => aoRever(i)}>
                  Rever questão {i + 1}
                </button>
              </li>
            );
          })}
        </ol>
      )}
      <p className="acoes">
        <Link to="/simulado">Novo simulado</Link>
        {publico ? (
          <span className="dica">No site público as respostas não ficam salvas.</span>
        ) : (
          <Link to="/desempenho">Ver desempenho</Link>
        )}
      </p>
    </>
  );
}
