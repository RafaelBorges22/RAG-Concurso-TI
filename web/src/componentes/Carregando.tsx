export default function Carregando({ texto = "Carregando…" }: { texto?: string }) {
  return (
    <p className="carregando" role="status" aria-live="polite">
      {texto}
    </p>
  );
}
