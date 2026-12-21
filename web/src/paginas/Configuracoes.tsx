// Chave do LLM de cada pessoa: fica só neste navegador e vai junto com cada pergunta.
import { type FormEvent, useState } from "react";
import { api } from "../api";
import { apagarChave, carregarChave, type Provedor, salvarChave } from "../preferencias";
import type { Config } from "../tipos";
import { usarCarga } from "../usarCarga";

const PROVEDORES: Record<Provedor, { nome: string; link: string }> = {
  groq: { nome: "Groq", link: "https://console.groq.com/keys" },
  gemini: { nome: "Google Gemini", link: "https://aistudio.google.com/apikey" },
};

function final(chave: string): string {
  return chave.length > 4 ? `…${chave.slice(-4)}` : "…";
}

export default function Configuracoes() {
  const config = usarCarga<Config>(() => api.config(), []);
  const [salva, setSalva] = useState(carregarChave);
  const [provedor, setProvedor] = useState<Provedor>(salva?.provedor ?? "groq");
  const [modelo, setModelo] = useState(salva?.modelo ?? "");
  const [chave, setChave] = useState("");
  const [aviso, setAviso] = useState("");

  const padrao = config.dados?.provedores.find((p) => p.nome === provedor)?.modelo_padrao ?? null;
  const publico = config.dados?.modo_publico ?? false;
  const precisaModelo = !padrao && modelo.trim() === "";

  function aoSalvar(e: FormEvent) {
    e.preventDefault();
    const nova = { provedor, chave: chave.trim() || salva?.chave || "", modelo };
    if (!nova.chave) return;
    salvarChave(nova);
    setSalva(carregarChave());
    setChave("");
    setAviso("Chave salva neste navegador. Já pode usar o chat.");
  }

  function aoApagar() {
    apagarChave();
    setSalva(null);
    setChave("");
    setAviso("Chave apagada deste navegador.");
  }

  return (
    <>
      <h1>Configurações</h1>
      <section aria-labelledby="titulo-chave">
        <h2 id="titulo-chave">Sua chave de API</h2>
        <p>
          O chat usa um modelo de linguagem com a <strong>sua</strong> chave gratuita. Ela fica salva só neste
          navegador e vai junto com cada pergunta: o servidor usa e descarta, sem guardar.
        </p>
        {!publico && config.dados && (
          <p className="dica">Sem chave aqui, o chat usa a chave do arquivo .env do servidor.</p>
        )}
        {publico && config.dados?.chave_do_site && (
          <p className="dica">
            Sem chave aqui, o chat usa a chave cedida pelo dono do site, enquanto a cota dela durar. Quando acabar,
            é só adicionar a sua.
          </p>
        )}
        <p className="dica">
          Crie uma chave só para este site e apague-a no provedor se não for mais usar.
        </p>

        {salva && (
          <p className="chave-atual">
            Chave salva: {PROVEDORES[salva.provedor].nome}, terminada em {final(salva.chave)}
            {salva.modelo ? `, modelo ${salva.modelo}` : ""}.
          </p>
        )}

        <form className="form-chave" onSubmit={aoSalvar}>
          <label>
            Provedor
            <select value={provedor} onChange={(e) => setProvedor(e.target.value as Provedor)}>
              {(Object.keys(PROVEDORES) as Provedor[]).map((p) => (
                <option key={p} value={p}>
                  {PROVEDORES[p].nome}
                </option>
              ))}
            </select>
          </label>
          <p className="dica">
            Crie a chave em{" "}
            <a href={PROVEDORES[provedor].link} target="_blank" rel="noreferrer">
              {PROVEDORES[provedor].link.replace("https://", "")}
            </a>
            .
          </p>
          <label>
            Chave de API
            <input
              type="password"
              autoComplete="off"
              spellCheck={false}
              placeholder={salva ? "Deixe em branco para manter a atual" : "Cole a chave aqui"}
              value={chave}
              onChange={(e) => setChave(e.target.value)}
            />
          </label>
          <label>
            Modelo {padrao ? "(opcional)" : ""}
            <input
              type="text"
              spellCheck={false}
              placeholder={padrao ?? "Nome do modelo"}
              value={modelo}
              onChange={(e) => setModelo(e.target.value)}
            />
          </label>
          {padrao && <p className="dica">Em branco, usa {padrao}.</p>}
          <div className="acoes">
            <button type="submit" disabled={(!chave.trim() && !salva) || precisaModelo}>
              Salvar chave
            </button>
            {salva && (
              <button type="button" className="secundario" onClick={aoApagar}>
                Apagar chave
              </button>
            )}
          </div>
        </form>
        {aviso && <p role="status">{aviso}</p>}
      </section>
    </>
  );
}
