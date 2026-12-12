import { useEffect, useState } from "react";
import Analysis from "./Analysis";
import Classics from "./Classics";
import Learn from "./Learn";
import Openings from "./Openings";
import Puzzles from "./Puzzles";
import { api, type PlayerRow } from "./api";

type Sub = "home" | "puzzles" | "openings" | "classics" | "learn" | "analysis";

const CARDS: { key: Sub; icon: string; title: string; text: string }[] = [
  { key: "puzzles", icon: "♞", title: "Tácticas", text: "Resuelve puzzles de mate, horquillas, clavadas y más. Tu puntaje sube a medida que aciertas." },
  { key: "openings", icon: "♝", title: "Aperturas", text: "Explora el árbol de teoría, aprende las ideas de cada apertura y practica las líneas contra el libro." },
  { key: "classics", icon: "♛", title: "Partidas clásicas", text: "Repasa partidas famosas jugada a jugada, con comentarios y la evaluación de Stockfish." },
  { key: "learn", icon: "♙", title: "Aprender ajedrez", text: "Lecciones cortas para principiantes, con ejercicios en el tablero." },
  { key: "analysis", icon: "♜", title: "Tablero de análisis", text: "Juega cualquier posición y pregunta por qué una jugada es buena o mala." },
];

export default function Study() {
  const [sub, setSub] = useState<Sub>(() => (localStorage.getItem("studySub") as Sub) || "home");
  const [player, setPlayer] = useState(() => localStorage.getItem("studyPlayer") || "");
  const [roster, setRoster] = useState<PlayerRow[]>([]);
  const [fen, setFen] = useState<string | null>(null); // posición a abrir en el tablero de análisis
  const [rating, setRating] = useState<number | null>(null);
  useEffect(() => { api<{ players: PlayerRow[] }>("/api/players").then((r) => setRoster(r.players)).catch(() => undefined); }, []);
  useEffect(() => {
    api<{ rating: number }>(`/api/study/profile?player=${encodeURIComponent(player)}`).then((p) => setRating(p.rating)).catch(() => undefined);
  }, [player, sub]);
  const go = (s: Sub) => { setSub(s); setFen(null); localStorage.setItem("studySub", s); };
  const who = roster.some((p) => p.id === player) ? player : "";

  return (
    <div className="study">
      <div className="row between wrap studybar">
        <nav className="subnav">
          <button className={sub === "home" ? "on" : ""} onClick={() => go("home")}>Inicio</button>
          {CARDS.map((c) => <button key={c.key} className={sub === c.key ? "on" : ""} onClick={() => go(c.key)}>{c.title}</button>)}
        </nav>
        <label className="row muted small">Estudiando como
          <select value={who} onChange={(e) => { setPlayer(e.target.value); localStorage.setItem("studyPlayer", e.target.value); }}>
            <option value="">Invitado</option>
            {roster.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </label>
      </div>
      {sub === "home" && (
        <>
          {rating != null && <p className="muted">Tu puntaje de tácticas: <b>{rating}</b></p>}
          <div className="studygrid">
            {CARDS.map((c) => (
              <button key={c.key} className="card studycard" onClick={() => go(c.key)}>
                <span className="studyicon">{c.icon}</span>
                <h3>{c.title}</h3>
                <p>{c.text}</p>
              </button>
            ))}
          </div>
        </>
      )}
      {sub === "puzzles" && <Puzzles player={who} />}
      {sub === "openings" && <Openings onAnalyze={(f) => { setSub("analysis"); setFen(f); }} />}
      {sub === "classics" && <Classics onAnalyze={(f) => { setSub("analysis"); setFen(f); }} />}
      {sub === "learn" && <Learn player={who} />}
      {sub === "analysis" && <Analysis initialFen={fen} />}
    </div>
  );
}
