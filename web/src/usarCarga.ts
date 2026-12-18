import { type DependencyList, useCallback, useEffect, useState } from "react";
import { ApiError } from "./api";

export interface Carga<T> {
  dados: T | null;
  erro: ApiError | null;
  carregando: boolean;
  recarregar(): void;
}

function comoApiError(e: unknown): ApiError {
  if (e instanceof ApiError) return e;
  return new ApiError(0, e instanceof Error ? e.message : String(e));
}

/**
 * Carrega dados ao montar e sempre que `deps` mudar. Respostas que chegam depois do desmonte
 * ou de uma troca de `deps` (ou de um `recarregar` mais novo) são ignoradas.
 */
export function usarCarga<T>(carregar: () => Promise<T>, deps: DependencyList): Carga<T> {
  const [dados, setDados] = useState<T | null>(null);
  const [erro, setErro] = useState<ApiError | null>(null);
  const [carregando, setCarregando] = useState(true);
  const [versao, setVersao] = useState(0);

  useEffect(() => {
    let vigente = true;
    setCarregando(true);
    setErro(null);
    carregar().then(
      (d) => {
        if (!vigente) return;
        setDados(d);
        setCarregando(false);
      },
      (e: unknown) => {
        if (!vigente) return;
        setErro(comoApiError(e));
        setCarregando(false);
      },
    );
    return () => {
      vigente = false;
    };
    // `carregar` muda a cada render; quem decide quando recarregar são `deps` e `versao`.
  }, [...deps, versao]);

  const recarregar = useCallback(() => setVersao((v) => v + 1), []);
  return { dados, erro, carregando, recarregar };
}
