import { juntarLinhas, progressoRevisao } from "../formato";
import type { QuestaoPublica, Resultado } from "../tipos";
import Selos from "./Selos";

interface Props {
  questao: QuestaoPublica;
  resposta: Resultado | null;
  onResponder(letra: string): void;
  /** Bloqueia as alternativas (requisição pendente ou simulado recarregando). */
  desabilitada: boolean;
}

export default function Questao({ questao, resposta, onResponder, desabilitada }: Props) {
  const letras = Object.keys(questao.alternativas).sort();
  return (
    <article className="questao">
      <Selos questao={questao} />
      <p className="questao-tema">{questao.tema}</p>
      <p className="enunciado">{juntarLinhas(questao.enunciado)}</p>
      <ul className="alternativas">
        {letras.map((letra) => {
          const escolhida = resposta?.alternativa === letra;
          const certa = resposta !== null && resposta.gabarito === letra;
          // `errada` segue o veredito do servidor: questão retirada (gabarito null) pode ter sido acerto.
          const errada = escolhida && resposta !== null && !resposta.correta;
          const classes = ["alternativa", escolhida && "escolhida", certa && "certa", errada && "errada"]
            .filter(Boolean)
            .join(" ");
          return (
            <li key={letra}>
              <button
                type="button"
                className={classes}
                disabled={desabilitada || resposta !== null}
                onClick={() => onResponder(letra)}
              >
                <span className="letra">{letra}</span>{" "}
                <span className="alternativa-texto">{juntarLinhas(questao.alternativas[letra])}</span>
                {escolhida && <span className="marcador"> Sua resposta</span>}
                {certa && <span className="marcador"> Gabarito</span>}
              </button>
            </li>
          );
        })}
      </ul>
      {resposta && <Explicacao resposta={resposta} />}
    </article>
  );
}

function Explicacao({ resposta }: { resposta: Resultado }) {
  return (
    <div className="explicacao">
      {resposta.gabarito === null ? (
        <div className="aviso">
          <p>Esta questão foi retirada do banco depois de respondida.</p>
        </div>
      ) : (
        <p className={resposta.correta ? "veredito acertou" : "veredito errou"}>
          <strong>{resposta.correta ? "Acertou" : "Errou"}</strong>
          <span>
            Sua resposta: {resposta.alternativa} · Gabarito: {resposta.gabarito}
          </span>
        </p>
      )}
      {resposta.comentario && <p className="comentario">{resposta.comentario}</p>}
      {resposta.trechos.length > 0 && (
        <div className="trechos">
          <h3>Trechos do material</h3>
          {resposta.trechos.map((t, i) => (
            <details key={i}>
              <summary>{t.fonte}</summary>
              <p className="trecho-texto">{t.texto}</p>
            </details>
          ))}
        </div>
      )}
      {resposta.em_revisao && (
        <p className="revisao-nota">
          {resposta.acertos_seguidos === 0
            ? "Entrou na revisão."
            : `Na revisão: ${progressoRevisao(resposta.acertos_seguidos)}.`}
        </p>
      )}
    </div>
  );
}
