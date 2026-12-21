// Ícones de traço em SVG inline (nada externo). Decorativos: quem os usa dá o nome acessível.
import type { ReactNode } from "react";

function Icone({ children }: { children: ReactNode }) {
  return (
    <svg
      className="icone"
      viewBox="0 0 24 24"
      width="20"
      height="20"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {children}
    </svg>
  );
}

export const IconeLateral = () => (
  <Icone>
    <rect x="3" y="4" width="18" height="16" rx="3" />
    <path d="M9 4v16" />
  </Icone>
);

export const IconeNova = () => (
  <Icone>
    <path d="M12 5v14M5 12h14" />
  </Icone>
);

export const IconeSimulado = () => (
  <Icone>
    <circle cx="7" cy="7" r="2.5" />
    <circle cx="7" cy="17" r="2.5" />
    <path d="M13 7h7M13 17h7" />
  </Icone>
);

export const IconeDesempenho = () => (
  <Icone>
    <path d="M5 20V11M12 20V5M19 20v-6" />
  </Icone>
);

export const IconeRevisao = () => (
  <Icone>
    <path d="M4 12a8 8 0 1 0 2.4-5.7" />
    <path d="M4 4v4h4" />
  </Icone>
);

export const IconeEnviar = () => (
  <Icone>
    <path d="M12 19V5M6 11l6-6 6 6" />
  </Icone>
);

export const IconeApagar = () => (
  <Icone>
    <path d="M6 6l12 12M18 6L6 18" />
  </Icone>
);

export const IconeContribuir = () => (
  <Icone>
    <path d="M12 16V4M7 9l5-5 5 5" />
    <path d="M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4" />
  </Icone>
);

export const IconeChave = () => (
  <Icone>
    <circle cx="8" cy="15" r="4" />
    <path d="M11 12l9-9M17 6l3 3M14 9l2 2" />
  </Icone>
);

export const IconeComoFunciona = () => (
  <Icone>
    <circle cx="12" cy="12" r="9" />
    <path d="M12 11v5M12 8h.01" />
  </Icone>
);
