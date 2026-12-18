import { selos } from "../formato";
import type { QuestaoPublica } from "../tipos";

interface Props {
  questao: Pick<QuestaoPublica, "origem" | "status" | "banca" | "orgao" | "ano">;
}

export default function Selos({ questao }: Props) {
  return (
    <p className="selos">
      {selos(questao).map((s) => (
        <span key={s.classe} className={`selo ${s.classe}`}>
          {s.texto}
        </span>
      ))}
    </p>
  );
}
