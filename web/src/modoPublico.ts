// No site público não há histórico: Desempenho, Revisão e "só questões em revisão" ficam escondidos.
import { api } from "./api";
import type { Config } from "./tipos";
import { usarCarga } from "./usarCarga";

/** `true` só quando o servidor confirma o modo público; enquanto carrega ou se falhar, vale o uso local. */
export function usarModoPublico(): boolean {
  const config = usarCarga<Config>(() => api.config(), []);
  return config.dados?.modo_publico ?? false;
}
