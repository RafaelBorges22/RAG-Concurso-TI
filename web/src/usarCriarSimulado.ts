import { useState } from "react";
import { useNavigate } from "react-router";
import { api, ApiError } from "./api";
import type { NovoSimulado } from "./tipos";

/** Cria um simulado e navega para ele; ignora cliques enquanto pendente e guarda o erro da API. */
export function usarCriarSimulado() {
  const navegar = useNavigate();
  const [pendente, setPendente] = useState(false);
  const [erro, setErro] = useState<ApiError | null>(null);

  async function criar(corpo: NovoSimulado) {
    if (pendente) return;
    setPendente(true);
    setErro(null);
    try {
      const sim = await api.criarSimulado(corpo);
      navegar(`/simulado/${sim.id}`);
    } catch (e) {
      setErro(e instanceof ApiError ? e : new ApiError(0, e instanceof Error ? e.message : String(e)));
      setPendente(false);
    }
  }

  return { criar, pendente, erro };
}
