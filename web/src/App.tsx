import { Navigate, NavLink, Route, Routes, useLocation } from "react-router";
import ConfigurarSimulado from "./paginas/ConfigurarSimulado";
import Desempenho from "./paginas/Desempenho";
import Perguntar from "./paginas/Perguntar";
import Revisao from "./paginas/Revisao";
import Simulado from "./paginas/Simulado";

const LINKS = [
  { para: "/perguntar", texto: "Perguntar" },
  { para: "/simulado", texto: "Simulado" },
  { para: "/desempenho", texto: "Desempenho" },
  { para: "/revisao", texto: "Revisão" },
];

export default function App() {
  const { pathname } = useLocation();
  return (
    <>
      <header className="topo">
        <p className="marca">RAG Concursos</p>
        <nav aria-label="Principal" className="nav">
          {LINKS.map(({ para, texto }) => (
            <NavLink
              key={para}
              // Na raiz (que também é Perguntar) o link aponta para "/" para ficar ativo.
              to={para === "/perguntar" && pathname === "/" ? "/" : para}
              end={para === "/perguntar"}
              className={({ isActive }) => (isActive ? "ativo" : undefined)}
            >
              {texto}
            </NavLink>
          ))}
        </nav>
      </header>
      <main className="conteudo">
        <Routes>
          <Route path="/" element={<Perguntar />} />
          <Route path="/perguntar" element={<Perguntar />} />
          <Route path="/simulado" element={<ConfigurarSimulado />} />
          <Route path="/simulado/:id" element={<Simulado />} />
          <Route path="/desempenho" element={<Desempenho />} />
          <Route path="/revisao" element={<Revisao />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </>
  );
}
