// Espelho de src/rag_concursos/api/schemas.py: mesmos nomes de campo, `null` onde lá é `None`.

// --- Entrada ---

/** Listas vazias valem como "sem filtro" (iguais a omitir o campo). */
export interface NovoSimulado {
  doc_ids?: number[] | null;
  bancas?: string[] | null;
  origens?: string[] | null;
  quantidade?: number;
  distribuicao_real?: boolean;
  somente_revisao?: boolean;
}

export interface NovaResposta {
  questao_id: string;
  alternativa: string;
  simulado_id?: number | null;
}

export interface NovaPergunta {
  pergunta: string;
  doc_ids?: number[] | null;
  secoes?: string[] | null;
}

// --- Saída ---

export interface TemaFiltro {
  doc_id: number;
  tema: string;
  prioridade: string | null;
  questoes: number;
}

export interface Filtros {
  temas: TemaFiltro[];
  bancas: string[];
  origens: string[];
  sem_tema: number;
}

/** Questão sem gabarito e sem comentário: estes só saem em `Resultado`, depois de respondida. */
export interface QuestaoPublica {
  id: string;
  origem: string;
  status: string;
  banca: string | null;
  orgao: string | null;
  ano: string | null;
  doc_id: number | null;
  tema: string;
  enunciado: string;
  alternativas: Record<string, string>;
}

export interface Trecho {
  fonte: string;
  texto: string;
}

export interface Resultado {
  questao_id: string;
  alternativa: string;
  correta: boolean;
  gabarito: string | null;
  comentario: string | null;
  status: string;
  em_revisao: boolean;
  acertos_seguidos: number;
  trechos: Trecho[];
}

export interface QuestaoDoSimulado extends QuestaoPublica {
  ordem: number;
  resposta: Resultado | null;
}

export interface Simulado {
  id: number;
  criado_em: string;
  filtros: Record<string, unknown>;
  solicitadas: number;
  questoes: QuestaoDoSimulado[];
  indisponiveis: string[];
}

export interface QuestaoEmRevisao extends QuestaoPublica {
  acertos_seguidos: number;
  ultima_tentativa: string;
}

export interface Revisao {
  questoes: QuestaoEmRevisao[];
}

export interface LinhaTema {
  doc_id: number | null;
  tema: string;
  prioridade: string | null;
  respondidas: number;
  acertos: number;
  taxa: number | null;
}

export interface LinhaBanca {
  banca: string;
  respondidas: number;
  acertos: number;
  taxa: number | null;
}

export interface LinhaSimulado {
  id: number;
  criado_em: string;
  total: number;
  respondidas: number;
  acertos: number;
  taxa: number | null;
}

export interface ItemFoco {
  doc_id: number;
  tema: string;
  prioridade: string;
  respondidas: number;
  taxa: number;
  score: number;
}

export interface Desempenho {
  respondidas: number;
  acertos: number;
  por_tema: LinhaTema[];
  por_banca: LinhaBanca[];
  historico: LinhaSimulado[];
  foco: ItemFoco[];
  nao_praticados: LinhaTema[];
}

export interface Citacao {
  n: number;
  fonte: string;
  doc_id: number;
  tema: string;
}

export interface RespostaPergunta {
  texto: string;
  recusou: boolean;
  sem_citacao: boolean;
  citacoes: Citacao[];
}

export interface Config {
  modo_publico: boolean;
  aceita_contribuicoes: boolean;
  provedores: { nome: "groq" | "gemini"; modelo_padrao: string | null }[];
  /** Site público com a chave do dono: sem chave própria, o visitante usa essa enquanto a cota durar. */
  chave_do_site?: boolean;
  /** Formulário externo (Google Forms) para enviar trabalhos acadêmicos; null sem formulário. */
  formulario_contribuicao?: string | null;
}
