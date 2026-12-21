import { type FormEvent, useState } from "react";
import { api, ApiError } from "../api";
import type { Config } from "../tipos";
import { usarCarga } from "../usarCarga";

const LIMITE_ARQUIVO = 4 * 1024 * 1024; // o mesmo do servidor (no AWS Lambda a requisição tem de caber em 6 MB)
const LIMITE_ANOTACAO = 20_000;

type Modo = "arquivo" | "anotacao";

/** Enviar → análise → entra na base (aprovado) ou não entra (recusado). */
function Fluxo() {
  return (
    <svg
      className="fluxo"
      viewBox="0 0 560 150"
      role="img"
      aria-label="Você envia o material; o responsável analisa; se aprovado, ele entra na base na próxima atualização; se recusado, não entra."
    >
      <defs>
        <marker id="seta" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
          <path d="M0 0L10 5L0 10z" className="fluxo-seta" />
        </marker>
      </defs>
      <g className="fluxo-caixa">
        <rect x="8" y="50" width="130" height="50" rx="10" />
        <text x="73" y="80">Você envia</text>
      </g>
      <g className="fluxo-caixa">
        <rect x="200" y="50" width="150" height="50" rx="10" />
        <text x="275" y="80">Análise do dono</text>
      </g>
      <g className="fluxo-caixa fluxo-ok">
        <rect x="412" y="12" width="140" height="50" rx="10" />
        <text x="482" y="42">Entra na base</text>
      </g>
      <g className="fluxo-caixa fluxo-nao">
        <rect x="412" y="88" width="140" height="50" rx="10" />
        <text x="482" y="118">Não entra</text>
      </g>
      <path d="M138 75H196" className="fluxo-linha" markerEnd="url(#seta)" />
      <path d="M350 68L408 40" className="fluxo-linha" markerEnd="url(#seta)" />
      <path d="M350 82L408 110" className="fluxo-linha" markerEnd="url(#seta)" />
      <text x="372" y="44" className="fluxo-rotulo">aprovado</text>
      <text x="372" y="118" className="fluxo-rotulo">recusado</text>
    </svg>
  );
}

function Guia() {
  return (
    <div className="guia-contribuir">
      <section>
        <h2>O que é bem-vindo</h2>
        <p>
          Resumos, anotações, mapas mentais em texto, artigos com licença aberta e documentação oficial que permita
          reprodução, sobre os temas do concurso.
        </p>
      </section>
      <section>
        <h2>O que não é aceito</h2>
        <p>
          Material pago ou de cursos, livros, provas com marca d'água, conteúdo copiado sem permissão, dados pessoais e
          PDF escaneado sem texto.
        </p>
      </section>
      <section>
        <h2>Formatos e limites</h2>
        <p>
          PDF, TXT ou Markdown de até 4 MB, ou uma anotação escrita aqui mesmo (até 20 000 caracteres). Até 3 envios
          por hora.
        </p>
      </section>
      <section>
        <h2>Como enviar</h2>
        <ol>
          <li>Preencha o título e o autor ou a fonte.</li>
          <li>Anexe o arquivo ou escreva a anotação.</li>
          <li>Marque a declaração de que pode compartilhar o conteúdo.</li>
          <li>Clique em "Enviar para análise".</li>
        </ol>
      </section>
      <section>
        <h2>O que acontece depois</h2>
        <p>
          O material vai para a análise do responsável pelo site. Se for aprovado, entra na base na próxima atualização
          e passa a aparecer nas respostas do chat com o crédito (título e autor ou fonte). Se não for aprovado,
          simplesmente não entra: o envio é anônimo, então não há aviso de volta.
        </p>
        <Fluxo />
      </section>
      <section>
        <h2>Crédito e privacidade</h2>
        <p>
          O crédito usa o autor ou a fonte que você informar. Seu nome é opcional. O IP e o navegador de quem envia não
          são guardados com o envio.
        </p>
      </section>
    </div>
  );
}

/** Guia para quem envia um trabalho acadêmico pelo formulário externo (Google Forms). */
function GuiaTrabalhos({ link }: { link: string }) {
  return (
    <div className="guia-contribuir">
      <p>
        Você fez um bom trabalho na faculdade, no curso técnico ou na pós-graduação? Ele pode ajudar outras pessoas a
        estudar. Se for aprovado, entra na base do chat <strong>com o crédito para você</strong>: o título e o nome do
        autor aparecem nas fontes de cada resposta que o usar.
      </p>
      <section>
        <h2>O que aceitamos</h2>
        <ul>
          <li>TCCs, monografias, artigos, dissertações, relatórios técnicos, resumos e trabalhos de disciplina.</li>
          <li>Feitos por você, sozinho ou em grupo, com a concordância dos coautores.</li>
          <li>
            Sobre temas de concursos de TI: banco de dados, redes, segurança da informação, engenharia de software,
            governança, LGPD, sistemas operacionais e afins.
          </li>
        </ul>
      </section>
      <section>
        <h2>O que avaliamos</h2>
        <ul>
          <li>Conteúdo correto e bem fundamentado, sem informações falsas ou desatualizadas apresentadas como atuais.</li>
          <li>Fontes citadas, quando o texto se apoia em outros autores.</li>
          <li>Clareza: o texto precisa ajudar quem está estudando.</li>
        </ul>
      </section>
      <section>
        <h2>O que não aceitamos</h2>
        <ul>
          <li>Trabalhos de outras pessoas ou com trechos copiados sem citação.</li>
          <li>Material pago, apostilas de cursos, livros ou provas com marca d'água.</li>
          <li>Dados pessoais de terceiros (CPF, telefone, endereço, notas de alunos).</li>
          <li>PDF escaneado como imagem, sem texto selecionável.</li>
        </ul>
      </section>
      <section>
        <h2>Como funciona</h2>
        <ol>
          <li>Você envia o arquivo (PDF, DOCX, TXT ou Markdown) pelo formulário.</li>
          <li>O trabalho passa por uma análise manual de autoria, qualidade e adequação aos temas.</li>
          <li>
            Se aprovado, entra na base na próxima atualização do site, com o seu crédito. Se não, não é publicado e o
            arquivo é apagado.
          </li>
        </ol>
        <p>
          Ao enviar, você autoriza o uso gratuito do conteúdo no RAG Concursos, em trechos citados nas respostas,
          sempre com a autoria. Você continua sendo o autor e pode pedir a remoção a qualquer momento.
        </p>
      </section>
      <p>
        <a className="botao-primario" href={link} target="_blank" rel="noopener noreferrer">
          Enviar meu trabalho (abre o Google Forms)
        </a>
      </p>
      <p className="dica">
        Para enviar arquivos, o Google pede que você entre com uma conta Google. Seu e-mail serve só para contato sobre
        o envio e não aparece no site.
      </p>
    </div>
  );
}

function Formulario() {
  const [modo, setModo] = useState<Modo>("arquivo");
  const [titulo, setTitulo] = useState("");
  const [autor, setAutor] = useState("");
  const [link, setLink] = useState("");
  const [licenca, setLicenca] = useState("");
  const [observacao, setObservacao] = useState("");
  const [nome, setNome] = useState("");
  const [texto, setTexto] = useState("");
  const [arquivo, setArquivo] = useState<File | null>(null);
  // Muda a cada limpeza: recria o <input type="file">, que não pode ser esvaziado pelo estado do React.
  const [versaoCampo, setVersaoCampo] = useState(0);
  const [declaracao, setDeclaracao] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState("");
  const [recebido, setRecebido] = useState(false);

  const temConteudo = modo === "arquivo" ? arquivo !== null : texto.trim() !== "";
  const pronto = titulo.trim() !== "" && autor.trim() !== "" && declaracao && temConteudo && !enviando;

  function limparArquivo() {
    setArquivo(null);
    setVersaoCampo((v) => v + 1);
  }

  function escolherModo(m: Modo) {
    setModo(m);
    limparArquivo();
  }

  function escolherArquivo(f: File | null) {
    setErro("");
    if (f && f.size > LIMITE_ARQUIVO) {
      setErro("O arquivo passou de 4 MB.");
      limparArquivo();
      return;
    }
    setArquivo(f);
  }

  async function aoEnviar(e: FormEvent) {
    e.preventDefault();
    if (!pronto) return;
    const dados = new FormData();
    dados.set("titulo", titulo);
    dados.set("autor_ou_fonte", autor);
    dados.set("link", link);
    dados.set("licenca", licenca);
    dados.set("observacao", observacao);
    dados.set("enviado_por", nome);
    dados.set("declaracao_direitos", "true");
    if (modo === "arquivo" && arquivo) dados.set("arquivo", arquivo);
    else dados.set("texto", texto);
    setEnviando(true);
    setErro("");
    setRecebido(false);
    try {
      await api.contribuir(dados);
      setRecebido(true);
      setTitulo("");
      setAutor("");
      setLink("");
      setLicenca("");
      setObservacao("");
      setTexto("");
      limparArquivo();
      setDeclaracao(false);
    } catch (e) {
      setErro(e instanceof ApiError ? e.message : "Não foi possível enviar agora.");
    } finally {
      setEnviando(false);
    }
  }

  return (
    <form className="form-contribuir" onSubmit={aoEnviar}>
      <fieldset className="escolha-modo">
        <legend>O que você quer enviar?</legend>
        <label>
          <input type="radio" name="modo" checked={modo === "arquivo"} onChange={() => escolherModo("arquivo")} />
          Enviar um arquivo
        </label>
        <label>
          <input type="radio" name="modo" checked={modo === "anotacao"} onChange={() => escolherModo("anotacao")} />
          Escrever uma anotação
        </label>
      </fieldset>

      <label>
        Título
        <input value={titulo} maxLength={300} onChange={(e) => setTitulo(e.target.value)} />
      </label>
      <label>
        Autor ou fonte
        <input value={autor} maxLength={300} onChange={(e) => setAutor(e.target.value)} />
      </label>

      {modo === "arquivo" ? (
        <div className="campo">
          <label>
            Arquivo
            <input
              key={versaoCampo}
              type="file"
              accept=".pdf,.txt,.md,.markdown"
              aria-describedby="dica-arquivo"
              onChange={(e) => escolherArquivo(e.target.files?.[0] ?? null)}
            />
          </label>
          <span id="dica-arquivo" className="dica">
            PDF com texto, TXT ou Markdown, até 4 MB.
          </span>
        </div>
      ) : (
        <div className="campo">
          <label>
            Anotação
            <textarea
              rows={10}
              value={texto}
              maxLength={LIMITE_ANOTACAO}
              aria-describedby="dica-anotacao"
              onChange={(e) => setTexto(e.target.value)}
            />
          </label>
          <span id="dica-anotacao" className="dica">
            {texto.length.toLocaleString("pt-BR")} de {LIMITE_ANOTACAO.toLocaleString("pt-BR")} caracteres. Markdown
            é aceito.
          </span>
        </div>
      )}

      <details className="campos-opcionais">
        <summary>Mais detalhes (opcional)</summary>
        <label>
          Link
          <input type="url" value={link} maxLength={300} onChange={(e) => setLink(e.target.value)} />
        </label>
        <label>
          Licença
          <input value={licenca} maxLength={300} placeholder="ex.: CC BY 4.0" onChange={(e) => setLicenca(e.target.value)} />
        </label>
        <label>
          Observação para quem analisa
          <textarea rows={3} value={observacao} maxLength={2000} onChange={(e) => setObservacao(e.target.value)} />
        </label>
        <label>
          Seu nome
          <input value={nome} maxLength={300} onChange={(e) => setNome(e.target.value)} />
        </label>
      </details>

      <label className="opcao">
        <input type="checkbox" checked={declaracao} onChange={(e) => setDeclaracao(e.target.checked)} />
        <span>Tenho direito de compartilhar este conteúdo, ou ele tem licença aberta</span>
      </label>

      <div className="acoes">
        <button type="submit" disabled={!pronto}>
          {enviando ? "Enviando…" : "Enviar para análise"}
        </button>
      </div>
      {recebido && (
        <p role="status" className="envio-ok">
          Recebido! O material vai ser analisado antes de entrar na base.
        </p>
      )}
      {erro && (
        <p role="alert" className="envio-erro">
          {erro}
        </p>
      )}
    </form>
  );
}

export default function Contribuir() {
  const config = usarCarga<Config>(() => api.config(), []);
  const formulario = config.dados?.formulario_contribuicao;
  if (formulario) {
    return (
      <>
        <h1>Contribuir</h1>
        <GuiaTrabalhos link={formulario} />
      </>
    );
  }
  return (
    <>
      <h1>Contribuir</h1>
      <p>
        Tem um resumo, uma anotação ou um artigo aberto que ajudaria quem estuda? Envie aqui. Tudo passa pela análise
        do responsável antes de virar base para as respostas do chat.
      </p>
      <Guia />
      <section aria-labelledby="titulo-envio">
        <h2 id="titulo-envio">Enviar material</h2>
        {config.dados &&
          (config.dados.aceita_contribuicoes ? (
            <Formulario />
          ) : (
            <p className="dica">O envio de material não está disponível neste site.</p>
          ))}
        {config.erro && <p className="dica">O envio de material não está disponível neste site.</p>}
      </section>
    </>
  );
}
