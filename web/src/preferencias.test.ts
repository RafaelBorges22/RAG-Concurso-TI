import { beforeEach, describe, expect, it } from "vitest";
import { apagarChave, CHAVE_LLM, carregarChave, salvarChave } from "./preferencias";

beforeEach(() => localStorage.clear());

describe("chave do LLM", () => {
  it("salva sem espaços, carrega e apaga", () => {
    expect(carregarChave()).toBeNull();
    salvarChave({ provedor: "groq", chave: "  gsk_abc  ", modelo: " " });
    expect(carregarChave()).toEqual({ provedor: "groq", chave: "gsk_abc", modelo: "" });
    apagarChave();
    expect(carregarChave()).toBeNull();
  });

  it("ignora conteúdo inválido", () => {
    localStorage.setItem(CHAVE_LLM, '{"provedor":"outro","chave":"x"}');
    expect(carregarChave()).toBeNull();
    localStorage.setItem(CHAVE_LLM, "não é json");
    expect(carregarChave()).toBeNull();
  });
});
