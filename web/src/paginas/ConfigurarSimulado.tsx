import { type FormEvent, useState } from "react";
import { api } from "../api";
import Carregando from "../componentes/Carregando";
import Erro from "../componentes/Erro";
import { rotuloOrigem } from "../formato";
import { montarCorpo } from "../simuladoEstado";
import type { Filtros } from "../tipos";
import { usarModoPublico } from "../modoPublico";
import { usarCarga } from "../usarCarga";
import { usarCriarSimulado } from "../usarCriarSimulado";

function alternar<T>(lista: T[], valor: T): T[] {
  return lista.includes(valor) ? lista.filter((v) => v !== valor) : [...lista, valor];
}

export default function ConfigurarSimulado() {
  const filtros = usarCarga<Filtros>(() => api.filtros(), []);

  const [docIds, setDocIds] = useState<number[]>([]);
  const [bancas, setBancas] = useState<string[]>([]);
  const [origens, setOrigens] = useState<string[]>([]);
  const [quantidade, setQuantidade] = useState("10");
  const [distribuicaoReal, setDistribuicaoReal] = useState(false);
  const [somenteRevisao, setSomenteRevisao] = useState(false);
  const publico = usarModoPublico();
  const { criar, pendente: enviando, erro } = usarCriarSimulado();

  if (filtros.erro) {
    return (
      <section>
        <h1>Novo simulado</h1>
        <Erro erro={filtros.erro} aoTentarDeNovo={filtros.recarregar} />
      </section>
    );
  }
  if (!filtros.dados) {
    return (
      <section>
        <h1>Novo simulado</h1>
        <Carregando />
      </section>
    );
  }

  const f = filtros.dados;
  const totalQuestoes = f.temas.reduce((soma, t) => soma + t.questoes, 0) + f.sem_tema;
  const vazio = totalQuestoes === 0;

  function aoEnviar(e: FormEvent) {
    e.preventDefault();
    void criar(
      montarCorpo({
        doc_ids: docIds,
        bancas,
        origens,
        quantidade,
        distribuicao_real: distribuicaoReal,
        somente_revisao: !publico && somenteRevisao,
      }),
    );
  }

  return (
    <section>
      <h1>Novo simulado</h1>
      {vazio && (
        <div className="aviso">
          <p>Ainda não há questões no banco. Importe as provas antes de montar um simulado.</p>
        </div>
      )}
      <form className="form-simulado" onSubmit={aoEnviar}>
        {f.temas.length > 0 && (
          <fieldset>
            <legend>Temas</legend>
            <p className="dica">Nenhum marcado = todos os temas.</p>
            {f.temas.map((t) => (
              <label key={t.doc_id} className={t.questoes === 0 ? "opcao vazia" : "opcao"}>
                <input
                  type="checkbox"
                  checked={docIds.includes(t.doc_id)}
                  disabled={t.questoes === 0}
                  onChange={() => setDocIds((l) => alternar(l, t.doc_id))}
                />
                <span>
                  {t.tema}
                  {t.prioridade && (
                    <span className="prioridade" title={`Prioridade ${t.prioridade}`}>
                      {" "}
                      {t.prioridade}
                    </span>
                  )}
                  <span className="contagem"> ({t.questoes === 1 ? "1 questão" : `${t.questoes} questões`})</span>
                </span>
              </label>
            ))}
            {f.sem_tema > 0 && (
              <p className="dica">{f.sem_tema === 1 ? "1 questão sem tema" : `${f.sem_tema} questões sem tema`}</p>
            )}
          </fieldset>
        )}
        {f.bancas.length > 0 && (
          <fieldset>
            <legend>Bancas</legend>
            {f.bancas.map((b) => (
              <label key={b} className="opcao">
                <input type="checkbox" checked={bancas.includes(b)} onChange={() => setBancas((l) => alternar(l, b))} />
                <span>{b}</span>
              </label>
            ))}
          </fieldset>
        )}
        {f.origens.length > 0 && (
          <fieldset>
            <legend>Origem</legend>
            {f.origens.map((o) => (
              <label key={o} className="opcao">
                <input type="checkbox" checked={origens.includes(o)} onChange={() => setOrigens((l) => alternar(l, o))} />
                <span>{rotuloOrigem(o)}</span>
              </label>
            ))}
          </fieldset>
        )}
        <label htmlFor="quantidade" className="rotulo">
          Quantidade de questões
        </label>
        <input
          id="quantidade"
          type="number"
          min={1}
          max={100}
          required
          value={quantidade}
          onChange={(e) => setQuantidade(e.target.value)}
        />
        <label className="opcao">
          <input type="checkbox" checked={distribuicaoReal} onChange={(e) => setDistribuicaoReal(e.target.checked)} />
          <span>Seguir a distribuição real das provas</span>
        </label>
        {!publico && (
          <label className="opcao">
            <input type="checkbox" checked={somenteRevisao} onChange={(e) => setSomenteRevisao(e.target.checked)} />
            <span>Só questões em revisão</span>
          </label>
        )}
        {erro && <Erro erro={erro} />}
        <button type="submit" disabled={enviando || vazio}>
          {enviando ? "Montando o simulado…" : "Criar simulado"}
        </button>
      </form>
    </section>
  );
}
