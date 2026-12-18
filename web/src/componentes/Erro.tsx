import type { ApiError } from "../api";

interface Props {
  erro: ApiError;
  /** Se presente, mostra um botão para repetir a operação. */
  aoTentarDeNovo?: () => void;
}

export default function Erro({ erro, aoTentarDeNovo }: Props) {
  return (
    <div className="erro" role="alert">
      <p>{erro.detail}</p>
      {aoTentarDeNovo && (
        <button type="button" onClick={aoTentarDeNovo}>
          Tentar de novo
        </button>
      )}
    </div>
  );
}
