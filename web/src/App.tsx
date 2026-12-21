import { type ReactNode, useState } from "react";
import { Link, Navigate, Route, Routes } from "react-router";
import BarraLateral from "./componentes/BarraLateral";
import { IconeLateral, IconeNova } from "./componentes/Icones";
import { ConversasProvider } from "./conversas";
import Chat from "./paginas/Chat";
import ComoFunciona from "./paginas/ComoFunciona";
import ConfigurarSimulado from "./paginas/ConfigurarSimulado";
import Configuracoes from "./paginas/Configuracoes";
import Contribuir from "./paginas/Contribuir";
import Desempenho from "./paginas/Desempenho";
import Revisao from "./paginas/Revisao";
import Simulado from "./paginas/Simulado";

const MOVEL = "(max-width: 800px)";

function ehMovel(): boolean {
  return typeof window !== "undefined" && typeof window.matchMedia === "function" && window.matchMedia(MOVEL).matches;
}

function Pagina({ children }: { children: ReactNode }) {
  return <div className="pagina">{children}</div>;
}

export default function App() {
  // No computador a lateral começa aberta; no celular ela é uma gaveta fechada.
  const [aberta, setAberta] = useState(() => !ehMovel());

  function aoNavegar() {
    if (ehMovel()) setAberta(false);
  }

  return (
    <ConversasProvider>
      <div className={aberta ? "app lateral-aberta" : "app lateral-fechada"}>
        {aberta && <BarraLateral aoRecolher={() => setAberta(false)} aoNavegar={aoNavegar} />}
        {aberta && <div className="veu" aria-hidden="true" onClick={() => setAberta(false)} />}
        <div className="principal">
          {!aberta && (
            <div className="barra-topo">
              <button
                type="button"
                className="botao-icone"
                aria-label="Abrir a barra lateral"
                aria-controls="lateral"
                aria-expanded="false"
                onClick={() => setAberta(true)}
              >
                <IconeLateral />
              </button>
              <Link to="/" className="marca marca-pequena">
                RAG Concursos
              </Link>
              <Link to="/" className="botao-icone" aria-label="Nova conversa">
                <IconeNova />
              </Link>
            </div>
          )}
          <main className="area">
            <Routes>
              <Route path="/" element={<Chat />} />
              <Route path="/c/:id" element={<Chat />} />
              <Route path="/perguntar" element={<Navigate to="/" replace />} />
              <Route path="/simulado" element={<Pagina><ConfigurarSimulado /></Pagina>} />
              <Route path="/simulado/:id" element={<Pagina><Simulado /></Pagina>} />
              <Route path="/desempenho" element={<Pagina><Desempenho /></Pagina>} />
              <Route path="/revisao" element={<Pagina><Revisao /></Pagina>} />
              <Route path="/configuracoes" element={<Pagina><Configuracoes /></Pagina>} />
              <Route path="/contribuir" element={<Pagina><Contribuir /></Pagina>} />
              <Route path="/como-funciona" element={<Pagina><ComoFunciona /></Pagina>} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </main>
        </div>
      </div>
    </ConversasProvider>
  );
}
