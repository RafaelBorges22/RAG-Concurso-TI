// Diagramas da página "Como funciona": SVG inline, cores do tema (classes d-* em estilo.css).
// Cada diagrama tem role="img" e um aria-label que diz o mesmo que o desenho.
import type { ReactNode } from "react";

type Tipo = "normal" | "destaque" | "externo" | "dado";

interface CaixaProps {
  x: number;
  y: number;
  w: number;
  h?: number;
  linhas: string[];
  tipo?: Tipo;
}

/** Caixa com até três linhas de texto centralizadas. */
function Caixa({ x, y, w, h = 50, linhas, tipo = "normal" }: CaixaProps) {
  const meio = y + h / 2;
  const passo = 17;
  const primeira = meio - ((linhas.length - 1) * passo) / 2;
  return (
    <g className={`d-caixa d-${tipo}`}>
      <rect x={x} y={y} width={w} height={h} rx={10} />
      <text x={x + w / 2} y={primeira}>
        {linhas.map((l, i) => (
          <tspan key={l} x={x + w / 2} y={primeira + i * passo}>
            {l}
          </tspan>
        ))}
      </text>
    </g>
  );
}

/** Banco de dados desenhado como cilindro. */
function Cilindro({ x, y, w, linhas }: { x: number; y: number; w: number; linhas: string[] }) {
  const h = 56;
  const r = 7;
  return (
    <g className="d-caixa d-dado">
      <path d={`M${x} ${y + r}v${h - 2 * r}a${w / 2} ${r} 0 0 0 ${w} 0v${-(h - 2 * r)}`} />
      <ellipse cx={x + w / 2} cy={y + r} rx={w / 2} ry={r} />
      <text x={x + w / 2} y={y + h / 2 + 4}>
        {linhas.map((l, i) => (
          <tspan key={l} x={x + w / 2} y={y + h / 2 + 4 + (i - (linhas.length - 1) / 2) * 16}>
            {l}
          </tspan>
        ))}
      </text>
    </g>
  );
}

function Seta({ d, id }: { d: string; id: string }) {
  return <path d={d} className="d-linha" markerEnd={`url(#${id})`} />;
}

function Rotulo({ x, y, children }: { x: number; y: number; children: ReactNode }) {
  return (
    <text x={x} y={y} className="d-rotulo">
      {children}
    </text>
  );
}

function Diagrama({ id, largura, altura, rotulo, minimo, maximo, children }: {
  id: string;
  largura: number;
  altura: number;
  rotulo: string;
  minimo: number;
  maximo?: number;
  children: ReactNode;
}) {
  return (
    <figure className="diagrama">
      <div className="diagrama-rolagem">
        <svg viewBox={`0 0 ${largura} ${altura}`} role="img" aria-label={rotulo} style={{ minWidth: `${minimo}px`, maxWidth: maximo ? `${maximo}px` : undefined }}>
          <defs>
            <marker id={id} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
              <path d="M0 0L10 5L0 10z" className="d-seta" />
            </marker>
          </defs>
          {children}
        </svg>
      </div>
    </figure>
  );
}

/** Chat comum x RAG: o que muda é a busca no material antes do modelo. */
export function DiagramaSemComRag() {
  const s = "seta-rag";
  return (
    <Diagrama
      id={s}
      largura={720}
      altura={300}
      minimo={560}
      rotulo={
        "Chat comum: a pergunta vai direto ao modelo, que responde de memória, sem fonte. " +
        "Com RAG: a pergunta passa antes por uma busca no seu material; os trechos encontrados vão com a pergunta " +
        "para o modelo, que responde com base neles e cita as fontes."
      }
    >
      <text x="10" y="22" className="d-titulo">Chat comum</text>
      <Caixa x={10} y={36} w={110} linhas={["Pergunta"]} />
      <Caixa x={310} y={36} w={130} linhas={["Modelo de", "linguagem"]} />
      <Caixa x={600} y={36} w={110} linhas={["Resposta", "sem fonte"]} tipo="externo" />
      <Seta id={s} d="M120 61H306" />
      <Seta id={s} d="M440 61H596" />
      <Rotulo x={525} y={110}>responde de memória (pode inventar)</Rotulo>

      <line x1="10" y1="128" x2="710" y2="128" className="d-divisa" />

      <text x="10" y="156" className="d-titulo">Com RAG</text>
      <Caixa x={10} y={170} w={110} linhas={["Pergunta"]} />
      <Caixa x={150} y={170} w={130} linhas={["Busca no", "material"]} tipo="destaque" />
      <Caixa x={310} y={170} w={130} linhas={["Trechos +", "pergunta"]} />
      <Caixa x={470} y={170} w={100} linhas={["Modelo de", "linguagem"]} />
      <Caixa x={600} y={170} w={110} linhas={["Resposta", "com fontes"]} tipo="destaque" />
      <Cilindro x={160} y={236} w={110} linhas={["Seu material"]} />
      <Seta id={s} d="M120 195H146" />
      <Seta id={s} d="M280 195H306" />
      <Seta id={s} d="M440 195H466" />
      <Seta id={s} d="M570 195H596" />
      <Seta id={s} d="M215 236V224" />
    </Diagrama>
  );
}

/** As duas buscas em paralelo, a fusão e a geração. */
export function DiagramaPergunta() {
  const s = "seta-pergunta";
  return (
    <Diagrama
      id={s}
      largura={730}
      altura={350}
      minimo={600}
      rotulo={
        "A pergunta segue por dois caminhos ao mesmo tempo. Em cima, vira um embedding de 384 números e o pgvector " +
        "acha os 20 trechos de significado mais parecido. Embaixo, é separada em palavras e o BM25 acha os 20 " +
        "trechos com mais termos em comum. A fusão RRF junta as duas listas; os 5 melhores trechos vão numerados " +
        "ao modelo (Groq ou Gemini); o servidor confere as citações e devolve a resposta com as fontes."
      }
    >
      <Caixa x={10} y={110} w={120} linhas={["Sua pergunta"]} tipo="destaque" />

      <Caixa x={170} y={40} w={150} linhas={["Embedding", "(384 números)"]} />
      <Caixa x={360} y={40} w={160} linhas={["pgvector: os 20", "mais parecidos"]} />
      <Caixa x={170} y={180} w={150} linhas={["Palavras da", "pergunta"]} />
      <Caixa x={360} y={180} w={160} linhas={["BM25: os 20 com", "mais termos iguais"]} />
      <Caixa x={560} y={110} w={150} linhas={["Fusão RRF", "(junta as listas)"]} tipo="destaque" />

      <Seta id={s} d="M130 126L166 72" />
      <Seta id={s} d="M130 144L166 198" />
      <Seta id={s} d="M320 65H356" />
      <Seta id={s} d="M320 205H356" />
      <Seta id={s} d="M520 72L556 124" />
      <Seta id={s} d="M520 198L556 146" />
      <Rotulo x={245} y={28}>por significado</Rotulo>
      <Rotulo x={245} y={252}>por palavras exatas</Rotulo>

      <Seta id={s} d="M635 160V262H85V286" />
      <Rotulo x={400} y={256}>os 5 melhores</Rotulo>

      <Caixa x={10} y={290} w={150} linhas={["5 trechos", "numerados [1]…[5]"]} />
      <Caixa x={200} y={290} w={150} linhas={["Modelo", "(Groq ou Gemini)"]} />
      <Caixa x={390} y={290} w={150} linhas={["Confere as", "citações [n]"]} />
      <Caixa x={580} y={290} w={140} linhas={["Resposta", "com fontes"]} tipo="destaque" />
      <Seta id={s} d="M160 315H196" />
      <Seta id={s} d="M350 315H386" />
      <Seta id={s} d="M540 315H576" />
    </Diagrama>
  );
}

const PONTOS: { x: number; y: number; t: string; grupo: 1 | 2 | 3 }[] = [
  { x: 95, y: 80, t: "1FN", grupo: 1 },
  { x: 70, y: 150, t: "formas normais", grupo: 1 },
  { x: 185, y: 165, t: "dependência funcional", grupo: 1 },
  { x: 380, y: 175, t: "UNION ALL", grupo: 2 },
  { x: 430, y: 130, t: "JOIN", grupo: 2 },
  { x: 345, y: 220, t: "subconsulta", grupo: 2 },
  { x: 370, y: 50, t: "LGPD", grupo: 3 },
  { x: 405, y: 85, t: "dados pessoais", grupo: 3 },
];

/** Embeddings como um mapa: textos de sentido parecido ficam perto. */
export function DiagramaEmbeddings() {
  return (
    <Diagrama
      id="seta-emb"
      largura={540}
      altura={260}
      minimo={420}
      maximo={600}
      rotulo={
        "Mapa ilustrativo dos embeddings: textos sobre normalização (1FN, formas normais, dependência funcional) " +
        "ficam próximos entre si; textos sobre consultas SQL (UNION ALL, JOIN, subconsulta) formam outro grupo; " +
        "LGPD e dados pessoais, um terceiro. A pergunta 'o que é normalização?' cai perto do primeiro grupo, e são " +
        "esses trechos que a busca devolve."
      }
    >
      <rect x="1" y="1" width="538" height="258" rx="10" className="d-plano" />
      <circle cx="125" cy="125" r="78" className="d-raio" />
      {PONTOS.map((p) => (
        <g key={p.t} className={`d-ponto d-grupo-${p.grupo}`}>
          <circle cx={p.x} cy={p.y} r="6" />
          <text x={p.x + 10} y={p.y + 4}>{p.t}</text>
        </g>
      ))}
      <g className="d-consulta">
        <circle cx="125" cy="118" r="8" />
        <text x="125" y="102">"o que é normalização?"</text>
      </g>
      <Rotulo x={125} y={235}>mais perto = sentido mais parecido</Rotulo>
    </Diagrama>
  );
}

/** Esteira da ingestão, do PDF ao banco. */
export function DiagramaIngestao() {
  const s = "seta-ing";
  const etapas: [string[], string][] = [
    [["PDFs do", "material"], "Documents/"],
    [["Texto", "extraído"], "pypdf"],
    [["Seções", "do documento"], "com páginas"],
    [["Trechos", "≤ 1800 caract."], "sem partir linhas"],
    [["Vetores", "384 números"], "modelo e5"],
  ];
  return (
    <Diagrama
      id={s}
      largura={790}
      altura={130}
      minimo={620}
      rotulo={
        "Ingestão: os PDFs do material têm o texto extraído com pypdf, são separados em seções com as páginas, " +
        "cortados em trechos de até 1800 caracteres, transformados em vetores de 384 números pelo modelo e5 e " +
        "gravados no Postgres com pgvector."
      }
    >
      {etapas.map(([linhas, nota], i) => (
        <g key={nota}>
          <Caixa x={10 + i * 130} y={20} w={104} h={56} linhas={linhas} tipo={i === 0 ? "destaque" : "normal"} />
          <Rotulo x={62 + i * 130} y={100}>{nota}</Rotulo>
          <Seta id={s} d={`M${114 + i * 130} 48H${136 + i * 130}`} />
        </g>
      ))}
      <Cilindro x={660} y={20} w={120} linhas={["Postgres", "+ pgvector"]} />
    </Diagrama>
  );
}

/** Onde cada peça roda no site público. */
export function DiagramaArquitetura() {
  const s = "seta-arq";
  return (
    <Diagrama
      id={s}
      largura={800}
      altura={380}
      minimo={620}
      rotulo={
        "Arquitetura do site público: o navegador acessa o Worker do Cloudflare (endereço workers.dev), que repassa " +
        "a requisição com o IP do visitante e um segredo para a função no AWS Lambda. Dentro da função, o Lambda Web " +
        "Adapter entrega a requisição à API FastAPI, que usa o modelo e5 na CPU. A API consulta o Postgres com " +
        "pgvector no Neon e chama o Groq ou o Gemini. A cada push, o GitHub Actions monta a imagem, envia ao ECR, " +
        "atualiza a função e ingere o material no Neon."
      }
    >
      <Caixa x={10} y={150} w={130} h={60} linhas={["Navegador", "(React)"]} />
      <Caixa x={190} y={150} w={140} h={60} linhas={["Cloudflare Worker", "workers.dev"]} />

      <rect x="380" y="70" width="210" height="210" rx="14" className="d-grupo" />
      <text x="485" y="92" className="d-titulo d-centro">AWS Lambda</text>
      <Caixa x={398} y={104} w={174} h={42} linhas={["Lambda Web Adapter"]} />
      <Caixa x={398} y={160} w={174} h={42} linhas={["API FastAPI (Python)"]} tipo="destaque" />
      <Caixa x={398} y={216} w={174} h={42} linhas={["Modelo e5 (CPU)"]} />
      <Seta id={s} d="M485 146V156" />
      <Seta id={s} d="M485 202V212" />

      <Cilindro x={640} y={92} w={120} linhas={["Postgres +", "pgvector (Neon)"]} />
      <Caixa x={640} y={210} w={120} h={56} linhas={["Groq ou", "Gemini"]} tipo="externo" />

      <Caixa x={380} y={318} w={210} h={50} linhas={["GitHub Actions", "(a cada push na main)"]} />

      <Seta id={s} d="M140 180H186" />
      <Seta id={s} d="M330 180H376" />
      <Seta id={s} d="M590 125H636" />
      <Seta id={s} d="M590 238H636" />
      <Seta id={s} d="M485 318V284" />
      <Seta id={s} d="M590 355H786V120H764" />
      <Rotulo x={163} y={168}>HTTPS</Rotulo>
      <Rotulo x={353} y={168}>segredo</Rotulo>
      <Rotulo x={613} y={115}>SQL</Rotulo>
      <Rotulo x={613} y={228}>API</Rotulo>
      <Rotulo x={430} y={304}>imagem (ECR)</Rotulo>
      <Rotulo x={690} y={348}>rag ingest</Rotulo>
    </Diagrama>
  );
}
