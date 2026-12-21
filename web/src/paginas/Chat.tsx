import { type FormEvent, type KeyboardEvent, useEffect, useLayoutEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { api } from "../api";
import { IconeEnviar } from "../componentes/Icones";
import TextoResposta from "../componentes/TextoResposta";
import { usarConversas } from "../conversas";
import type { Mensagem } from "../conversasEstado";
import { carregarChave } from "../preferencias";
import type { Config, Filtros, RespostaPergunta } from "../tipos";
import { usarCarga } from "../usarCarga";

const SUGESTOES = [
  "Qual a diferença entre UNION e UNION ALL?",
  "O que é um ataque man-in-the-middle?",
  "Quais são as pegadinhas de normalização?",
];

export default function Chat() {
  const { id } = useParams();
  const navegar = useNavigate();
  const { conversas, pendentes, perguntar, tentarDeNovo } = usarConversas();
  const conversa = id ? conversas.find((c) => c.id === id) : undefined;
  const pendente = conversa ? pendentes.has(conversa.id) : false;

  const [texto, setTexto] = useState("");
  const [docId, setDocId] = useState("");
  const caixa = useRef<HTMLTextAreaElement>(null);
  const fim = useRef<HTMLDivElement>(null);

  // Se os filtros falharem, o seletor de tema some e o resto continua funcionando.
  const filtros = usarCarga<Filtros>(() => api.filtros(), []);
  const temas = filtros.erro ? [] : (filtros.dados?.temas ?? []);

  // No site público, sem chave própria: usa a chave do site (se o dono deixou uma) ou explica onde adicionar.
  const config = usarCarga<Config>(() => api.config(), []);
  const publicoSemChave = (config.dados?.modo_publico ?? false) && carregarChave() === null;
  const chaveDoSite = publicoSemChave && (config.dados?.chave_do_site ?? false);
  const semChave = publicoSemChave && !chaveDoSite;

  // A caixa cresce com o texto, até um limite (depois rola).
  useLayoutEffect(() => {
    const el = caixa.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 220)}px`;
  }, [texto]);

  const qtd = conversa?.mensagens.length ?? 0;
  useEffect(() => {
    fim.current?.scrollIntoView?.({ block: "end" });
  }, [id, qtd, pendente]);

  if (id && !conversa) {
    return (
      <div className="pagina">
        <h1>Conversa não encontrada</h1>
        <p>Ela pode ter sido apagada ou estar salva em outro navegador.</p>
        <p>
          <Link to="/">Começar uma nova conversa</Link>
        </p>
      </div>
    );
  }

  function enviar() {
    const t = texto.trim();
    if (!t || pendente || semChave) return;
    const novo = perguntar(conversa?.id ?? null, t, docId);
    setTexto("");
    if (!conversa) navegar(`/c/${novo}`);
  }

  function aoEnviar(e: FormEvent) {
    e.preventDefault();
    enviar();
  }

  function aoTeclar(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      enviar();
    }
  }

  function sugerir(s: string) {
    setTexto(s);
    caixa.current?.focus();
  }

  const compositor = (
    <form className="compositor" onSubmit={aoEnviar}>
      {chaveDoSite && (
        <p className="aviso-chave">
          Você está usando a chave cedida pelo dono do site. A cota é dividida entre todos e pode acabar; se isso
          acontecer, adicione a sua chave gratuita do Groq ou do Gemini em{" "}
          <Link to="/configuracoes">Configurações</Link>.
        </p>
      )}
      {semChave && (
        <p className="aviso-chave">
          Para usar o chat, adicione a sua chave gratuita do Groq ou do Gemini em{" "}
          <Link to="/configuracoes">Configurações</Link>.
        </p>
      )}
      <div className="compositor-caixa">
        <textarea
          ref={caixa}
          aria-label="Sua pergunta"
          placeholder="Pergunte sobre o material…"
          rows={1}
          value={texto}
          onChange={(e) => setTexto(e.target.value)}
          onKeyDown={aoTeclar}
        />
        <div className="compositor-rodape">
          {temas.length > 0 ? (
            <select className="compositor-tema" aria-label="Tema" value={docId} onChange={(e) => setDocId(e.target.value)}>
                <option value="">Todos os temas</option>
                {temas.map((t) => (
                  <option key={t.doc_id} value={t.doc_id}>
                    {t.tema}
                  </option>
                ))}
              </select>
          ) : (
            <span />
          )}
          <button
            type="submit"
            className="enviar"
            aria-label="Enviar pergunta"
            disabled={pendente || semChave || texto.trim() === ""}
          >
            <IconeEnviar />
          </button>
        </div>
      </div>
      <p className="compositor-dica">Responde só com o seu material e cita as fontes. Enter envia, Shift+Enter quebra a linha.</p>
    </form>
  );

  if (!conversa) {
    return (
      <div className="chat chat-vazio">
        <div className="boas-vindas">
          <h1>O que vamos estudar hoje?</h1>
          {compositor}
          <ul className="sugestoes">
            {SUGESTOES.map((s) => (
              <li key={s}>
                <button type="button" onClick={() => sugerir(s)}>
                  {s}
                </button>
              </li>
            ))}
          </ul>
          <p className="aviso-base">
            A base de estudo ainda é limitada: o chat só responde com o que está no material. Se a sua pergunta ficar
            sem resposta, ajude a ampliá-la. <Link to="/contribuir">Contribua com um trabalho seu</Link>.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="chat">
      <h1 className="sr-only">{conversa.titulo}</h1>
      <div className="fio">
        {conversa.mensagens.map((m) => (
          <MensagemView key={m.id} msg={m} aoTentar={(erro) => tentarDeNovo(conversa.id, erro)} desabilitado={pendente} />
        ))}
        {pendente && (
          <div className="msg msg-assistente">
            <span className="avatar" aria-hidden="true" />
            <p className="pensando" role="status">
              Consultando o material<span className="pontinhos" aria-hidden="true" />
            </p>
          </div>
        )}
        <div ref={fim} />
      </div>
      {compositor}
    </div>
  );
}

function MensagemView({
  msg,
  aoTentar,
  desabilitado,
}: {
  msg: Mensagem;
  aoTentar(erro: Extract<Mensagem, { papel: "erro" }>): void;
  desabilitado: boolean;
}) {
  if (msg.papel === "usuario") {
    return (
      <div className="msg msg-usuario">
        <p>{msg.texto}</p>
      </div>
    );
  }
  if (msg.papel === "erro") {
    return (
      <div className="msg msg-assistente">
        <span className="avatar" aria-hidden="true" />
        <div className="msg-corpo msg-erro" role="alert">
          <p>{msg.detail}</p>
          <button type="button" className="secundario" disabled={desabilitado} onClick={() => aoTentar(msg)}>
            Tentar de novo
          </button>
        </div>
      </div>
    );
  }
  return (
    <div className="msg msg-assistente">
      <span className="avatar" aria-hidden="true" />
      <Resposta id={msg.id} resposta={msg.resposta} />
    </div>
  );
}

function Resposta({ id, resposta }: { id: string; resposta: RespostaPergunta }) {
  return (
    <div className="msg-corpo">
      {resposta.recusou && (
        <p className="aviso">
          O material não encontrou base suficiente para responder a esta pergunta. A base ainda é limitada: se você
          conhece bem o assunto, <Link to="/contribuir">envie um trabalho seu</Link> para que ela passe a cobri-lo.
        </p>
      )}
      {resposta.sem_citacao && <p className="aviso">Resposta sem citação do material: confira antes de confiar.</p>}
      <TextoResposta texto={resposta.texto} citacoes={resposta.citacoes} prefixo={`fonte-${id}`} />
      {!resposta.recusou && resposta.citacoes.length > 0 && (
        <div className="fontes">
          <p className="fontes-titulo">Fontes</p>
          <ol>
            {resposta.citacoes.map((c) => (
              <li key={c.n} id={`fonte-${id}-${c.n}`} value={c.n}>
                {c.fonte} <span className="fonte-tema">({c.tema})</span>
              </li>
            ))}
          </ol>
        </div>
      )}
    </div>
  );
}
