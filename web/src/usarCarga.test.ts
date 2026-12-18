import { act, renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ApiError } from "./api";
import { usarCarga } from "./usarCarga";

function adiado<T>() {
  let resolver!: (v: T) => void;
  const promessa = new Promise<T>((r) => (resolver = r));
  return { promessa, resolver };
}

describe("usarCarga", () => {
  it("carrega, expõe erro e recarrega", async () => {
    let n = 0;
    const { result } = renderHook(() =>
      usarCarga(() => (++n === 1 ? Promise.reject(new ApiError(503, "fora")) : Promise.resolve(n)), []),
    );
    expect(result.current.carregando).toBe(true);
    await waitFor(() => expect(result.current.carregando).toBe(false));
    expect(result.current.erro).toMatchObject({ status: 503, detail: "fora" });

    act(() => result.current.recarregar());
    await waitFor(() => expect(result.current.dados).toBe(2));
    expect(result.current.erro).toBeNull();
    expect(result.current.carregando).toBe(false);
  });

  it("ignora a resposta antiga depois de trocar deps", async () => {
    const lento = adiado<string>();
    const rapido = adiado<string>();
    const { result, rerender } = renderHook(
      ({ id }) => usarCarga(() => (id === 1 ? lento.promessa : rapido.promessa), [id]),
      { initialProps: { id: 1 } },
    );
    rerender({ id: 2 });
    await act(async () => rapido.resolver("dois"));
    await act(async () => lento.resolver("um"));
    expect(result.current.dados).toBe("dois");
  });
});
