import { api } from "../api";
import Carregando from "../componentes/Carregando";
import Erro from "../componentes/Erro";
import Selos from "../componentes/Selos";
import { juntarLinhas, progressoRevisao } from "../formato";
import { usarCarga } from "../usarCarga";
import { usarCriarSimulado } from "../usarCriarSimulado";

const LIMITE_ENUNCIADO = 200;

function truncar(texto: string): string {
  return texto.length > LIMITE_ENUNCIADO ? `${texto.slice(0, LIMITE_ENUNCIADO)}…` : texto;
}

export default function Revisao() {
  const carga = usarCarga(() => api.revisao(), []);
  const { criar, pendente, erro } = usarCriarSimulado();

  if (carga.erro) {
    return (
      <section>
        <h1>Revisão de erros</h1>
        <Erro erro={carga.erro} aoTentarDeNovo={carga.recarregar} />
      </section>
    );
  }
  if (!carga.dados) {
    return (
      <section>
        <h1>Revisão de erros</h1>
        <Carregando />
      </section>
    );
  }

  const questoes = carga.dados.questoes;
  if (questoes.length === 0) {
    return (
      <section>
        <h1>Revisão de erros</h1>
        <div className="aviso">
          <p>Nenhuma questão em revisão. Uma questão errada entra aqui e sai depois de 2 acertos seguidos.</p>
        </div>
      </section>
    );
  }

  return (
    <section>
      <h1>Revisão de erros</h1>
      <p>
        {questoes.length === 1 ? "1 questão em revisão." : `${questoes.length} questões em revisão.`}
      </p>
      {erro && <Erro erro={erro} />}
      <button
        type="button"
        disabled={pendente}
        onClick={() => void criar({ somente_revisao: true, quantidade: Math.min(questoes.length, 100) })}
      >
        {pendente ? "Montando…" : "Revisar agora"}
      </button>
      <ul className="lista-revisao">
        {questoes.map((q) => (
          <li key={q.id} className="item-revisao">
            <Selos questao={q} />
            <p className="questao-tema">{q.tema}</p>
            <p className="enunciado">{truncar(juntarLinhas(q.enunciado))}</p>
            <p className="contagem">{progressoRevisao(q.acertos_seguidos)}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}
