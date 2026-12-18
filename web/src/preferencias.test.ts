import { beforeEach, describe, expect, it } from "vitest";
import { apagarChave, CHAVE_LLM, CHAVE_USUARIO, carregarChave, salvarChave, usuarioId } from "./preferencias";

beforeEach(() => localStorage.clear());

describe("usuarioId", () => {
  it("gera um UUID e devolve sempre o mesmo", () => {
    const id = usuarioId();
    expect(id).toMatch(/^[0-9a-f-]{36}$/i);
    expect(usuarioId()).toBe(id);
    expect(localStorage.getItem(CHAVE_USUARIO)).toBe(id);
  });

  it("troca um valor salvo que não é UUID", () => {
    localStorage.setItem(CHAVE_USUARIO, "../../outro");
    expect(usuarioId()).not.toBe("../../outro");
  });
});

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
