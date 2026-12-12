import { useCallback, useEffect, useRef, useState } from "react";
import { Chess } from "chess.js";
import PlayBoard from "./PlayBoard";
import { api, START_FEN } from "./api";

interface Puzzle { id: string; fen: string; moves: string[]; rating: number; themes: string[] }
interface Profile { rating: number; solved: number; failed: number; streak: number; best_streak: number }
interface Theme { key: string; name: string; count: number }
type State = "loading" | "playing" | "solved" | "failed";

function apply(fen: string, uci: string): Chess | null {
  try {
    const c = new Chess(fen);
    c.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
    return c;
  } catch { return null; }
}

export default function Puzzles({ player }: { player: string }) {
  const [themes, setThemes] = useState<Theme[]>([]);
  const [theme, setTheme] = useState(() => localStorage.getItem("puzzleTheme") || "");
  const [profile, setProfile] = useState<Profile | null>(null);
  const [pz, setPz] = useState<Puzzle | null>(null);
  const [fen, setFen] = useState(START_FEN);
  const [idx, setIdx] = useState(0);
  const [last, setLast] = useState<string | null>(null);
  const [state, setState] = useState<State>("loading");
  const [msg, setMsg] = useState("");
  const [hint, setHint] = useState(false);
  const [delta, setDelta] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const flags = useRef({ mistakes: 0, reported: false, token: 0, shown: false });
  const timers = useRef<number[]>([]);
  const later = (fn: () => void, ms: number) => { const id = window.setTimeout(fn, ms); timers.current.push(id); };

  const loadProfile = useCallback(() => {
    api<Profile>(`/api/study/profile?player=${encodeURIComponent(player)}`).then(setProfile).catch(() => undefined);
  }, [player]);
  useEffect(loadProfile, [loadProfile]);
  useEffect(() => { api<{ themes: Theme[] }>("/api/study/puzzles/themes").then((r) => setThemes(r.themes)).catch(() => undefined); }, []);

  const next = useCallback(() => {
    timers.current.forEach(clearTimeout);
    timers.current = [];
    flags.current = { mistakes: 0, reported: false, token: flags.current.token + 1, shown: false };
    const token = flags.current.token;
    setState("loading"); setMsg(""); setHint(false); setDelta(null); setError(null);
    api<Puzzle>(`/api/study/puzzles/next?player=${encodeURIComponent(player)}&theme=${encodeURIComponent(theme)}`)
      .then((p) => {
        if (token !== flags.current.token) return;
        setPz(p); setFen(p.fen); setLast(null); setIdx(0);
        later(() => { // el rival juega primero; después te toca a ti
          const c = apply(p.fen, p.moves[0]);
          if (!c || token !== flags.current.token) return;
          setFen(c.fen()); setLast(p.moves[0]); setIdx(1); setState("playing");
        }, 500);
      })
      .catch((e) => { setError(e.message); setPz(null); });
  }, [player, theme]);
  useEffect(() => { next(); return () => timers.current.forEach(clearTimeout); }, [next]);

  const report = (solved: boolean) => {
    if (!pz || flags.current.reported) return;
    flags.current.reported = true;
    api<{ delta: number }>("/api/study/puzzles/result", "POST", { player: player || null, id: pz.id, solved })
      .then((r) => { setDelta(r.delta); loadProfile(); }).catch(() => undefined);
  };

  const finish = (ok: boolean) => {
    setState(ok ? "solved" : "failed");
    if (ok && flags.current.mistakes === 0 && !flags.current.shown) { setMsg("¡Correcto! Puzzle resuelto."); report(true); }
    else { setMsg(ok ? "Resuelto, pero con ayuda o con errores." : ""); report(false); }
  };

  const onMove = (uci: string) => {
    if (!pz || state !== "playing") return;
    const expected = pz.moves[idx];
    const c = apply(fen, uci);
    if (!c) return;
    if (uci !== expected && !c.isCheckmate()) { // cualquier mate también vale
      flags.current.mistakes += 1;
      setMsg("Esa no es la jugada. Inténtalo de nuevo.");
      report(false);
      return;
    }
    setFen(c.fen()); setLast(uci); setMsg(""); setHint(false);
    const after = idx + 1;
    if (c.isCheckmate() || after >= pz.moves.length) { finish(true); setIdx(after); return; }
    setIdx(after);
    const token = flags.current.token;
    later(() => { // respuesta del rival
      const r = apply(c.fen(), pz.moves[after]);
      if (!r || token !== flags.current.token) return;
      setFen(r.fen()); setLast(pz.moves[after]); setIdx(after + 1);
      if (after + 1 >= pz.moves.length) finish(true);
    }, 450);
  };

  const showSolution = () => {
    if (!pz || state !== "playing") return;
    flags.current.shown = true;
    report(false);
    const token = flags.current.token;
    let f = fen;
    pz.moves.slice(idx).forEach((m, i) => later(() => {
      if (token !== flags.current.token) return;
      const c = apply(f, m);
      if (!c) return;
      f = c.fen(); setFen(f); setLast(m);
      if (i === pz.moves.length - idx - 1) { setState("failed"); setMsg("Esta era la solución."); }
    }, 700 * (i + 1)));
  };

  const solver = new Chess(fen).turn() === "w" ? "blancas" : "negras";
  const flipped = pz ? new Chess(pz.fen).turn() === "w" : false; // el rival mueve primero: abajo van las piezas de quien resuelve
  const expected = pz && state === "playing" ? pz.moves[idx] : null;
  const done = state === "solved" || state === "failed";

  return (
    <div className="live">
      <div className="card boardcard">
        <div className="row between wrap">
          <div className="turn">
            {state === "loading" ? <b>Cargando puzzle…</b> : state === "playing" ? <><span className={`dot ${solver === "blancas" ? "white" : "black"}`} /> Juegan las <b>{solver}</b>: busca la mejor jugada</> : <b>{state === "solved" ? "¡Resuelto!" : "No esta vez"}</b>}
          </div>
          {pz && done && <span className="muted">Dificultad {pz.rating}{delta != null && <b className={delta >= 0 ? "up" : "down"}> {delta >= 0 ? "+" : ""}{delta}</b>}</span>}
        </div>
        <div className="boardwrap">
          <PlayBoard fen={fen} flipped={flipped} enabled={state === "playing"} lastMove={last} marks={hint && expected ? [expected.slice(0, 2)] : []} onMove={onMove} />
        </div>
        {msg && <p className={state === "solved" && !msg.includes("ayuda") ? "okmsg" : "muted"} role="status">{msg}</p>}
        {error && <p className="err">{error}</p>}
        {done && pz && <p className="muted small">Temas: {pz.themes.join(" · ") || "—"}</p>}
        <div className="row wrap">
          {state === "playing" && <button onClick={() => setHint(true)} disabled={hint}>Pista</button>}
          {state === "playing" && <button className="ghost" onClick={showSolution}>Ver solución</button>}
          <button className={done ? "primary" : "ghost"} onClick={next}>{done ? "Siguiente puzzle" : "Saltar"}</button>
        </div>
      </div>
      <div className="card">
        <h3>Tu progreso</h3>
        {profile ? (
          <div className="stats">
            <div className="stat"><b>{profile.rating}</b><span>Puntaje</span></div>
            <div className="stat"><b>{profile.streak}</b><span>Racha</span></div>
            <div className="stat"><b>{profile.solved}</b><span>Resueltos</span></div>
            <div className="stat"><b>{profile.failed}</b><span>Fallados</span></div>
          </div>
        ) : <p className="muted">Cargando…</p>}
        <label className="pickcol">Tema
          <select value={theme} onChange={(e) => { setTheme(e.target.value); localStorage.setItem("puzzleTheme", e.target.value); }}>
            <option value="">Todos (según tu nivel)</option>
            {themes.map((t) => <option key={t.key} value={t.key}>{t.name}</option>)}
          </select>
        </label>
        <p className="muted small">Los puzzles se ajustan a tu puntaje: aciertos suben la dificultad, fallos la bajan. Un acierto cuenta solo si no hubo errores ni se usó «Ver solución».</p>
      </div>
    </div>
  );
}
