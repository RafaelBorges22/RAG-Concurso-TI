import { describe, expect, it } from "vitest";
import {
  adicionarMensagem,
  carregarConversas,
  CHAVE_CONVERSAS,
  criarConversa,
  removerConversa,
  removerMensagem,
  salvarConversas,
  tituloDe,
  type Conversa,
} from "./conversasEstado";

function armazenamento(inicial: Record<string, string> = {}) {
  const dados = { ...inicial };
  return {
    dados,
    getItem: (k: string) => (k in dados ? dados[k] : null),
    setItem: (k: string, v: string) => {
      dados[k] = v;
    },
  };
}

const conversa = (id: string, extra: Partial<Conversa> = {}): Conversa => ({
  id,
  titulo: `Conversa ${id}`,
  atualizada_em: "2026-12-18T10:00:00.000Z",
  mensagens: [],
  ...extra,
});

describe("tituloDe", () => {
  it("usa a primeira linha, sem espaços extras", () => {
    expect(tituloDe("  O que é   dolo?\nsegunda linha")).toBe("O que é dolo?");
  });

  it("corta perguntas longas em 48 caracteres com reticências", () => {
    const titulo = tituloDe("a".repeat(60));
    expect(titulo).toHaveLength(48);
    expect(titulo.endsWith("…")).toBe(true);
  });
});

describe("criarConversa", () => {
  it("abre com a mensagem do usuário e o título da pergunta", () => {
    const c = criarConversa("c1", "m1", "Qual a diferença entre UNION e UNION ALL?", "2026-12-18T10:00:00.000Z");
    expect(c).toEqual({
      id: "c1",
      titulo: "Qual a diferença entre UNION e UNION ALL?",
      atualizada_em: "2026-12-18T10:00:00.000Z",
      mensagens: [{ id: "m1", papel: "usuario", texto: "Qual a diferença entre UNION e UNION ALL?" }],
    });
  });
});

describe("adicionarMensagem", () => {
  it("acrescenta a mensagem, atualiza a data e leva a conversa para o topo sem mutar", () => {
    const lista = [conversa("a"), conversa("b")];
    const nova = adicionarMensagem(lista, "b", { id: "m", papel: "usuario", texto: "oi" }, "2026-12-18T11:00:00.000Z");
    expect(nova.map((c) => c.id)).toEqual(["b", "a"]);
    expect(nova[0].mensagens).toHaveLength(1);
    expect(nova[0].atualizada_em).toBe("2026-12-18T11:00:00.000Z");
    expect(lista[1].mensagens).toHaveLength(0);
  });

  it("ignora conversa inexistente", () => {
    const lista = [conversa("a")];
    expect(adicionarMensagem(lista, "x", { id: "m", papel: "usuario", texto: "oi" }, "t")).toBe(lista);
  });
});

describe("removerMensagem e removerConversa", () => {
  it("tiram só o item pedido", () => {
    const lista = [
      conversa("a", {
        mensagens: [
          { id: "m1", papel: "usuario", texto: "oi" },
          { id: "m2", papel: "erro", detail: "falhou", pergunta: "oi", docId: "" },
        ],
      }),
      conversa("b"),
    ];
    expect(removerMensagem(lista, "a", "m2")[0].mensagens.map((m) => m.id)).toEqual(["m1"]);
    expect(removerConversa(lista, "a").map((c) => c.id)).toEqual(["b"]);
  });
});

describe("carregar e salvar", () => {
  it("salva e carrega de volta", () => {
    const arm = armazenamento();
    salvarConversas(arm, [conversa("a")]);
    expect(carregarConversas(arm)).toEqual([conversa("a")]);
  });

  it("devolve lista vazia sem armazenamento, com JSON inválido ou formato errado", () => {
    expect(carregarConversas(null)).toEqual([]);
    expect(carregarConversas(armazenamento({ [CHAVE_CONVERSAS]: "{quebrado" }))).toEqual([]);
    expect(carregarConversas(armazenamento({ [CHAVE_CONVERSAS]: '{"a":1}' }))).toEqual([]);
    expect(carregarConversas(armazenamento({ [CHAVE_CONVERSAS]: '[{"id":1},{"id":"ok","titulo":"t","atualizada_em":"x","mensagens":[]}]' }))).toEqual([
      { id: "ok", titulo: "t", atualizada_em: "x", mensagens: [] },
    ]);
  });

  it("não quebra se o armazenamento recusar gravar", () => {
    const arm = {
      getItem: () => null,
      setItem: () => {
        throw new Error("cota cheia");
      },
    };
    expect(() => salvarConversas(arm, [conversa("a")])).not.toThrow();
  });

  it("guarda no máximo 50 conversas", () => {
    const arm = armazenamento();
    salvarConversas(arm, Array.from({ length: 60 }, (_, i) => conversa(String(i))));
    expect(carregarConversas(arm)).toHaveLength(50);
  });
});
