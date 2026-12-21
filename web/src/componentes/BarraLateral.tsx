import { Link, NavLink, useMatch, useNavigate } from "react-router";
import { usarConversas } from "../conversas";
import { usarModoPublico } from "../modoPublico";
import {
  IconeApagar,
  IconeChave,
  IconeComoFunciona,
  IconeContribuir,
  IconeDesempenho,
  IconeLateral,
  IconeNova,
  IconeRevisao,
  IconeSimulado,
} from "./Icones";

const ESTUDO = [
  { para: "/simulado", texto: "Simulado", Icone: IconeSimulado },
  { para: "/desempenho", texto: "Desempenho", Icone: IconeDesempenho },
  { para: "/revisao", texto: "Revisão", Icone: IconeRevisao },
];

interface Props {
  aoRecolher(): void;
  /** Chamado ao navegar: no celular a lateral é uma gaveta e fecha sozinha. */
  aoNavegar(): void;
}

export default function BarraLateral({ aoRecolher, aoNavegar }: Props) {
  const { conversas, pendentes, apagar } = usarConversas();
  const atual = useMatch("/c/:id")?.params.id;
  const navegar = useNavigate();
  const publico = usarModoPublico();
  const estudo = publico ? ESTUDO.filter((e) => e.para === "/simulado") : ESTUDO;

  function apagarConversa(id: string) {
    apagar(id);
    if (id === atual) navegar("/");
  }

  return (
    <aside className="lateral" id="lateral">
      <div className="lateral-topo">
        <Link to="/" className="marca" onClick={aoNavegar}>
          RAG Concursos
        </Link>
        <button
          type="button"
          className="botao-icone"
          aria-label="Recolher a barra lateral"
          aria-controls="lateral"
          aria-expanded="true"
          onClick={aoRecolher}
        >
          <IconeLateral />
        </button>
      </div>

      <Link to="/" className="nova-conversa" onClick={aoNavegar}>
        <IconeNova />
        Nova conversa
      </Link>

      <nav aria-label="Estudar" className="lateral-secao">
        {estudo.map(({ para, texto, Icone }) => (
          <NavLink
            key={para}
            to={para}
            className={({ isActive }) => (isActive ? "lateral-item ativo" : "lateral-item")}
            onClick={aoNavegar}
          >
            <Icone />
            {texto}
          </NavLink>
        ))}
      </nav>

      <nav aria-label="Conversas recentes" className="lateral-secao lateral-recentes">
        <h2 className="lateral-titulo">Recentes</h2>
        {conversas.length === 0 ? (
          <p className="lateral-vazio">Suas conversas aparecem aqui.</p>
        ) : (
          <ul>
            {conversas.map((c) => (
              <li key={c.id} className={c.id === atual ? "conversa-item ativo" : "conversa-item"}>
                <Link
                  to={`/c/${c.id}`}
                  aria-current={c.id === atual ? "page" : undefined}
                  onClick={aoNavegar}
                  title={c.titulo}
                >
                  {c.titulo}
                </Link>
                {pendentes.has(c.id) && <span className="conversa-pendente" aria-label="consultando" />}
                <button
                  type="button"
                  className="botao-icone conversa-apagar"
                  aria-label={`Apagar a conversa “${c.titulo}”`}
                  onClick={() => apagarConversa(c.id)}
                >
                  <IconeApagar />
                </button>
              </li>
            ))}
          </ul>
        )}
      </nav>

      <NavLink
        to="/como-funciona"
        className={({ isActive }) => (isActive ? "lateral-item ativo" : "lateral-item")}
        onClick={aoNavegar}
      >
        <IconeComoFunciona />
        Como funciona
      </NavLink>
      <NavLink
        to="/contribuir"
        className={({ isActive }) => (isActive ? "lateral-item ativo" : "lateral-item")}
        onClick={aoNavegar}
      >
        <IconeContribuir />
        Contribuir
      </NavLink>
      <NavLink
        to="/configuracoes"
        className={({ isActive }) => (isActive ? "lateral-item ativo" : "lateral-item")}
        onClick={aoNavegar}
      >
        <IconeChave />
        Configurações
      </NavLink>
      <p className="lateral-rodape">As conversas e a sua chave ficam salvas só neste navegador.</p>
    </aside>
  );
}
