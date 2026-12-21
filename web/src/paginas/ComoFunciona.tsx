// Explicação técnica do projeto: o que é RAG, o caminho de uma pergunta, a ingestão e a arquitetura.
// Texto estático; os números (1800 caracteres, 20 candidatos, k = 60, 5 trechos) são os do código.
import { Link } from "react-router";
import {
  DiagramaArquitetura,
  DiagramaEmbeddings,
  DiagramaIngestao,
  DiagramaPergunta,
  DiagramaSemComRag,
} from "../componentes/Diagramas";

interface Etapa {
  titulo: string;
  texto: string;
}

function Etapas({ itens, rotulo }: { itens: Etapa[]; rotulo: string }) {
  return (
    <ol className="etapas" aria-label={rotulo}>
      {itens.map((e) => (
        <li key={e.titulo}>
          <strong>{e.titulo}</strong>
          <span>{e.texto}</span>
        </li>
      ))}
    </ol>
  );
}

const PERGUNTA: Etapa[] = [
  {
    titulo: "Você pergunta",
    texto: "A pergunta sai do navegador para a API, com o tema escolhido (se houver) e, se você tiver, a sua chave.",
  },
  {
    titulo: "Busca por significado",
    texto:
      "A pergunta vira um vetor de 384 números (embedding) com o modelo multilingual-e5-small, rodando na CPU do " +
      "servidor. O Postgres, com a extensão pgvector, devolve os 20 trechos com vetores mais parecidos.",
  },
  {
    titulo: "Busca por palavras",
    texto:
      "Ao mesmo tempo, o BM25 (o algoritmo clássico dos buscadores) procura os 20 trechos que mais repetem as " +
      "palavras da pergunta. Ele acha siglas e termos exatos, como \"UNION ALL\" ou \"LGPD\", que a busca por " +
      "significado às vezes deixa passar.",
  },
  {
    titulo: "Fusão dos resultados",
    texto:
      "As duas listas são combinadas por Reciprocal Rank Fusion: cada trecho soma 1 / (60 + posição) em cada " +
      "lista. Quem aparece bem nas duas sobe. Os 5 primeiros seguem para o modelo.",
  },
  {
    titulo: "O modelo de linguagem escreve",
    texto:
      "Os 5 trechos vão numerados para o modelo (Groq ou Gemini), com a instrução de usar só aquele material, " +
      "citar cada afirmação com [n] e, se não houver base, responder \"O material não cobre esta pergunta.\".",
  },
  {
    titulo: "As citações são conferidas",
    texto:
      "O servidor lê os [n] da resposta, liga cada um ao documento, seção e páginas do trecho e avisa quando a " +
      "resposta veio sem nenhuma citação. São as fontes que aparecem embaixo de cada resposta.",
  },
];

const INGESTAO: Etapa[] = [
  {
    titulo: "Leitura dos PDFs",
    texto:
      "O comando rag ingest lê os PDFs da pasta Documents e as contribuições aprovadas. Cada arquivo tem um hash: " +
      "só o que é novo ou mudou é processado de novo.",
  },
  {
    titulo: "Seções",
    texto:
      "O texto é extraído com pypdf e separado nas seções de cada documento (Mapa do tema, Teoria essencial, " +
      "questões...), guardando as páginas de cada parte.",
  },
  {
    titulo: "Trechos",
    texto:
      "Cada seção é cortada em trechos de até 1800 caracteres, sem partir linhas nem os itens das pegadinhas de " +
      "banca. Nas seções de teoria, a última linha se repete no começo do trecho seguinte, para uma ideia não " +
      "ficar dividida ao meio.",
  },
  {
    titulo: "Embeddings",
    texto:
      "Cada trecho vira um vetor normalizado de 384 dimensões. Com vetores normalizados, o produto interno que o " +
      "pgvector calcula é a similaridade de cosseno.",
  },
  {
    titulo: "Banco",
    texto:
      "Trechos, vetores e metadados vão para o Postgres (schema material). O BM25 é montado em memória a partir " +
      "dos mesmos trechos quando o servidor recebe a primeira pergunta.",
  },
];

export default function ComoFunciona() {
  return (
    <article className="como-funciona">
      <h1>Como funciona</h1>
      <p className="subtitulo">
        A parte técnica por trás do chat, dos simulados e do site público.
      </p>

      <section aria-labelledby="t-rag">
        <h2 id="t-rag">O que é RAG</h2>
        <p>
          <strong>RAG</strong> (Retrieval-Augmented Generation, ou geração aumentada por recuperação) é uma forma de
          usar um modelo de linguagem sem confiar só na memória dele. Antes de responder, o sistema{" "}
          <strong>busca</strong> no material de estudo os trechos que tratam da pergunta e entrega esses trechos ao
          modelo junto com a pergunta. O modelo passa a <strong>redigir</strong> a resposta a partir do que recebeu,
          como numa prova com consulta.
        </p>
        <DiagramaSemComRag />
        <p className="analogia">
          <strong>Analogia:</strong> um chat comum é um candidato fazendo prova de memória. O RAG é o mesmo candidato
          com o material aberto na mesa: antes de escrever, ele procura as páginas certas e responde dizendo de onde
          tirou cada informação.
        </p>
        <p>Para estudar para concurso, isso resolve três problemas de um chat comum:</p>
        <ul>
          <li>
            <strong>Inventar respostas.</strong> O modelo é instruído a usar só os trechos e a dizer quando o
            material não cobre o assunto.
          </li>
          <li>
            <strong>Não saber de onde veio.</strong> Cada afirmação traz o número do trecho, que aponta para o
            documento e as páginas.
          </li>
          <li>
            <strong>Material desatualizado ou fora do edital.</strong> A base é o seu material, não o que o modelo viu
            no treinamento. Para atualizar, basta ingerir os PDFs novos, sem treinar nada.
          </li>
        </ul>
      </section>

      <section aria-labelledby="t-pergunta">
        <h2 id="t-pergunta">O caminho de uma pergunta</h2>
        <p>
          Entre você apertar Enter e a resposta aparecer, a pergunta passa por duas buscas ao mesmo tempo, uma fusão
          dos resultados e o modelo de linguagem:
        </p>
        <DiagramaPergunta />
        <Etapas itens={PERGUNTA} rotulo="Etapas de uma pergunta" />

        <h3>Embedding: um mapa de significados</h3>
        <p>
          Um <strong>embedding</strong> transforma um texto numa lista de números (aqui, 384) que funciona como uma
          coordenada. O modelo foi treinado para que textos de sentido parecido recebam coordenadas próximas, mesmo
          sem palavras em comum. Buscar por significado é, então, procurar os pontos mais perto da pergunta:
        </p>
        <DiagramaEmbeddings />
        <p className="dica">
          O desenho tem 2 dimensões só para caber na tela; o real tem 384. A distância usada é o cosseno do ângulo
          entre os vetores, calculado pelo Postgres com a extensão pgvector.
        </p>

        <h3>Fusão RRF na prática</h3>
        <p>
          Cada busca devolve uma lista ordenada. A Reciprocal Rank Fusion dá a cada trecho 1 / (60 + posição) em cada
          lista em que ele aparece e soma. Um exemplo com quatro trechos:
        </p>
        <div className="tabela-rolagem">
          <table className="tabela-rrf">
            <thead>
              <tr>
                <th scope="col">Trecho</th>
                <th scope="col">Posição no vetorial</th>
                <th scope="col">Posição no BM25</th>
                <th scope="col">Pontuação</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <th scope="row">A</th>
                <td>1º</td>
                <td>4º</td>
                <td>1/61 + 1/64 = 0,0320</td>
              </tr>
              <tr>
                <th scope="row">D</th>
                <td>3º</td>
                <td>5º</td>
                <td>1/63 + 1/65 = 0,0313</td>
              </tr>
              <tr>
                <th scope="row">C</th>
                <td>não apareceu</td>
                <td>1º</td>
                <td>1/61 = 0,0164</td>
              </tr>
              <tr>
                <th scope="row">B</th>
                <td>2º</td>
                <td>não apareceu</td>
                <td>1/62 = 0,0161</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p className="dica">
          A e D ficam na frente porque as duas buscas concordam sobre eles, mesmo sem serem o 1º de nenhuma. O 60
          suaviza a diferença entre as primeiras posições, para uma única lista não decidir sozinha.
        </p>
        <p className="dica">
          A busca usa dois métodos porque eles erram em lugares diferentes: o vetorial entende sinônimos e
          paráfrases, o BM25 não perde termos exatos. A fusão por posição não depende de as notas dos dois estarem
          na mesma escala.
        </p>
      </section>

      <section aria-labelledby="t-ingestao">
        <h2 id="t-ingestao">Como o material vira índice</h2>
        <p>
          A busca só é rápida porque o trabalho pesado é feito antes, uma vez, quando o material entra na base. É a
          ingestão, uma esteira com cinco estações:
        </p>
        <DiagramaIngestao />
        <Etapas itens={INGESTAO} rotulo="Etapas da ingestão" />
      </section>

      <section aria-labelledby="t-estudo">
        <h2 id="t-estudo">Simulados e questões</h2>
        <p>
          As questões vêm de dois lugares: as que já estão nos documentos e as de provas anteriores, extraídas dos
          PDFs de prova e casadas com o gabarito. O modelo de linguagem classifica cada questão de prova no tema
          (documento) mais adequado, e essa classificação fica guardada para não ser refeita.
        </p>
        <p>
          O simulado sorteia questões pelos temas e bancas escolhidos e corrige na hora. No uso local, cada resposta
          vai para o histórico: a aba Desempenho mostra os acertos por tema, e a Revisão traz de volta as questões
          erradas até você acertá-las duas vezes seguidas.
        </p>
      </section>

      <section aria-labelledby="t-arquitetura">
        <h2 id="t-arquitetura">Arquitetura do sistema</h2>
        <p>O caminho de uma visita ao site público, do seu navegador até o banco e o modelo de linguagem:</p>
        <DiagramaArquitetura />
        <div className="camadas">
          <div className="camada">
            <h3>Navegador</h3>
            <p>
              React 19 com TypeScript, compilado pelo Vite. As conversas e a chave de API ficam no armazenamento do
              navegador.
            </p>
          </div>
          <div className="camada">
            <h3>API</h3>
            <p>
              Python 3.12 com FastAPI. Faz a busca híbrida, chama o modelo de linguagem, corrige simulados e serve a
              própria interface. Conexões ao banco por um pool do psycopg 3.
            </p>
          </div>
          <div className="camada">
            <h3>Banco</h3>
            <p>
              PostgreSQL 17 com pgvector. O schema <code>material</code> guarda documentos, trechos, vetores e
              questões; o <code>estudo</code> guarda simulados, respostas e revisão.
            </p>
          </div>
          <div className="camada">
            <h3>Modelos</h3>
            <p>
              Embeddings com o multilingual-e5-small, embutido na imagem e rodando na CPU. Respostas e classificação
              com Groq ou Gemini, por uma API compatível com a da OpenAI, com troca automática se um falhar.
            </p>
          </div>
        </div>

        <h3>Onde roda</h3>
        <ul>
          <li>
            <strong>No seu computador:</strong> o Docker Compose sobe dois containers, o Postgres e o app, que ingere
            o material ao iniciar.
          </li>
          <li>
            <strong>No site público:</strong> o mesmo container roda no AWS Lambda, que liga só quando chega uma
            visita. O AWS Lambda Web Adapter repassa as requisições para a API, e o banco é um Postgres serverless
            no Neon.
          </li>
          <li>
            <strong>Atualização:</strong> a cada push na branch main, o GitHub Actions monta a imagem, ingere o
            material no Neon e atualiza a função Lambda. O acesso à AWS é por OIDC, sem nenhuma chave guardada no
            GitHub.
          </li>
        </ul>
      </section>

      <section aria-labelledby="t-glossario">
        <h2 id="t-glossario">Glossário</h2>
        <dl className="glossario">
          <dt>LLM (modelo de linguagem)</dt>
          <dd>O programa que escreve as respostas, como os do Groq e do Gemini. Ele gera texto, mas não sabe de onde
            tirou cada coisa: por isso o RAG entrega as fontes a ele.</dd>
          <dt>Trecho (chunk)</dt>
          <dd>Um pedaço do material com até 1800 caracteres. É a unidade que a busca encontra e que vira citação.</dd>
          <dt>Embedding (vetor)</dt>
          <dd>A lista de 384 números que representa o sentido de um texto. Textos parecidos têm vetores próximos.</dd>
          <dt>pgvector</dt>
          <dd>Extensão do Postgres que guarda vetores e acha os mais próximos de um vetor dado.</dd>
          <dt>BM25</dt>
          <dd>Busca clássica por palavras: valoriza termos raros que aparecem no trecho e na pergunta.</dd>
          <dt>RRF</dt>
          <dd>Reciprocal Rank Fusion: junta listas ordenadas somando 1 / (60 + posição) de cada trecho.</dd>
          <dt>Ingestão</dt>
          <dd>O preparo do material: ler os PDFs, cortar em trechos, calcular os vetores e gravar no banco.</dd>
        </dl>
      </section>

      <section aria-labelledby="t-dados">
        <h2 id="t-dados">Onde ficam os seus dados</h2>
        <ul>
          <li>As conversas ficam só no seu navegador. O servidor não guarda perguntas nem respostas.</li>
          <li>
            A sua chave de API também fica só no navegador. Ela vai junto com cada pergunta, e o servidor a usa e
            descarta.
          </li>
          <li>
            No site público não há histórico: o simulado corrige na hora, mas nada do que você responde é gravado no
            banco.
          </li>
        </ul>
        <p>
          Quer ajudar a base a crescer? Veja como <Link to="/contribuir">contribuir com material</Link>.
        </p>
      </section>
    </article>
  );
}
