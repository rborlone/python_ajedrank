import { sanOf, t, tt } from "./i18n";
import { useCallback, useEffect, useState } from "react";
import Board from "./Board";
import { api, START_FEN, useAsync, type PlayerRow } from "./api";

interface Level { level: number; name: string; elo: number }
interface CpuMove { ply: number; color: "white" | "black"; by: "human" | "cpu"; uci: string; san: string; san_es: string }
interface CpuState {
  id: string; fen: string; human: "white" | "black"; level: number; level_name: string; elo: number;
  moves: CpuMove[]; turn: "white" | "black"; your_turn: boolean; legal: Record<string, string[]>;
  cpu_pending: boolean; check: boolean; last_uci: string | null; over: boolean; result: string; termination: string | null;
  winner: "you" | "cpu" | "draw" | null;
}

const PROMO: Record<string, string> = { q: "Dama", r: "Torre", b: "Alfil", n: "Caballo" };

/** Casilla del rey del bando que tiene el turno (para marcar el jaque). */
function kingSquare(fen: string, white: boolean): string | null {
  const rows = fen.split(" ")[0].split("/");
  const k = white ? "K" : "k";
  for (let r = 0; r < 8; r++) {
    let c = 0;
    for (const ch of rows[r]) {
      if (/\d/.test(ch)) c += Number(ch);
      else { if (ch === k) return String.fromCharCode(97 + c) + (8 - r); c++; }
    }
  }
  return null;
}

export default function Cpu() {
  const { busy, error, run, setError } = useAsync();
  const [levels, setLevels] = useState<Level[]>([]);
  const [level, setLevel] = useState(() => Number(localStorage.getItem("cpuLevel")) || 3);
  const [color, setColor] = useState(() => localStorage.getItem("cpuColor") || "white");
  const [roster, setRoster] = useState<PlayerRow[]>([]);
  const [playerId, setPlayerId] = useState(() => localStorage.getItem("cpuPlayer") || "");
  const [g, setG] = useState<CpuState | null>(null);
  const [sel, setSel] = useState<string | null>(null);
  const [promo, setPromo] = useState<{ from: string; to: string; opts: string[] } | null>(null);

  useEffect(() => {
    api<{ levels: Level[] }>("/api/cpu/levels").then((r) => setLevels(r.levels)).catch(() => undefined);
    api<{ players: PlayerRow[] }>("/api/players").then((r) => setRoster(r.players)).catch(() => undefined);
    const id = localStorage.getItem("cpuGame");
    if (id) api<CpuState>(`/api/cpu/${id}`).then(setG).catch(() => localStorage.removeItem("cpuGame"));
  }, []);

  const apply = useCallback((s?: CpuState) => {
    if (!s) return;
    setG(s);
    setSel(null);
    setPromo(null);
    localStorage.setItem("cpuGame", s.id);
  }, []);

  // si le toca a la CPU (tras tu jugada, o porque abre ella), pide su respuesta; tu jugada ya se ve mientras piensa
  const pendingId = g?.cpu_pending ? g.id : null;
  const failed = !!error;
  useEffect(() => {
    if (!pendingId || failed) return;
    void run(() => api<CpuState>(`/api/cpu/${pendingId}/reply`, "POST")).then(apply);
  }, [pendingId, g?.moves.length, failed, run, apply]);

  const start = () => {
    localStorage.setItem("cpuLevel", String(level));
    localStorage.setItem("cpuColor", color);
    localStorage.setItem("cpuPlayer", playerId);
    void run(() => api<CpuState>("/api/cpu/new", "POST", { color, level, player_id: playerId || null })).then(apply);
  };
  const send = (uci: string) => { if (g) void run(() => api<CpuState>(`/api/cpu/${g.id}/move`, "POST", { uci })).then(apply); };
  const act = (what: "undo" | "resign") => { if (g) void run(() => api<CpuState>(`/api/cpu/${g.id}/${what}`, "POST")).then(apply); };

  /** Intenta mover from -> to; devuelve false si no es una jugada legal. */
  const tryMove = (from: string, to: string): boolean => {
    if (!g) return false;
    const opts = (g.legal[from] ?? []).filter((t) => t.startsWith(to));
    if (!opts.length) return false;
    if (opts[0].length === 3) setPromo({ from, to, opts });
    else send(from + to);
    return true;
  };
  const click = (sq: string) => {
    if (!g || !g.your_turn || busy) return;
    if (sel && tryMove(sel, sq)) return;
    setSel(g.legal[sq] ? sq : null);
  };
  const dropped = (from: string, to: string) => {
    if (!g || !g.your_turn || busy) return;
    if (!tryMove(from, to)) setSel(null); // soltada en un sitio ilegal: la pieza vuelve a su casilla
  };

  if (!g) {
    return (
      <div className="card" style={{ maxWidth: 520, margin: "0 auto" }}>
        <h3>{t("Jugar contra la CPU")}</h3>
        <p className="muted">{t("Se juega en pantalla, sin cámara ni tablero físico. La CPU es Stockfish con la fuerza que elijas.")}</p>
        <label className="pickcol">{t("Nivel")}
          <select value={level} onChange={(e) => setLevel(Number(e.target.value))}>
            {levels.map((l) => <option key={l.level} value={l.level}>{tt(l.name)} (~{l.elo})</option>)}
          </select>
        </label>
        <label className="pickcol">{t("Quién juega")}
          <select value={roster.some((p) => p.id === playerId) ? playerId : ""} onChange={(e) => setPlayerId(e.target.value)}>
            <option value="">{t("Tú (invitado)")}</option>
            {roster.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </label>
        <label className="pickcol">{t("Tu color")}
          <select value={color} onChange={(e) => setColor(e.target.value)}>
            <option value="white">{t("Blancas")}</option>
            <option value="black">{t("Negras")}</option>
            <option value="random">{t("Al azar")}</option>
          </select>
        </label>
        {error && <p className="muted" role="alert">{tt(error)}</p>}
        <button className="primary" onClick={start} disabled={busy || !levels.length}>{busy ? t("Preparando…") : t("Empezar partida")}</button>
      </div>
    );
  }

  /** Si la partida sigue abierta y ya tiene jugadas, se cierra como abandonada para que no quede «sin terminar». */
  const newGame = () => {
    const leave = () => { localStorage.removeItem("cpuGame"); setG(null); setError(null); };
    if (g.over || !g.moves.length) return leave();
    if (!window.confirm(t("La partida en curso se guardará como abandonada. ¿Empezar una nueva?"))) return;
    void run(() => api<CpuState>(`/api/cpu/${g.id}/resign`, "POST")).then((s) => s && leave());
  };

  const targets = sel ? [...new Set((g.legal[sel] ?? []).map((t) => t.slice(0, 2)))] : [];
  const rows: { n: number; w?: CpuMove; b?: CpuMove }[] = [];
  for (const m of g.moves) {
    if (m.color === "white") rows.push({ n: rows.length + 1, w: m });
    else if (rows.length && !rows[rows.length - 1].b) rows[rows.length - 1].b = m;
    else rows.push({ n: rows.length + 1, b: m });
  }
  const youWon = g.winner === "you";
  const headline = g.over
    ? g.winner === "draw" ? t("Tablas ({reason})", { reason: tt(g.termination) }) : t("{who} ({reason})", { who: youWon ? t("¡Ganaste!") : t("Ganó la CPU"), reason: tt(g.termination) })
    : g.cpu_pending ? t("La CPU está pensando…") : g.your_turn ? t("Tu turno") : t("Turno de la CPU");

  return (
    <div className="live">
      <div className="card boardcard">
        <div className="row between">
          <div className="turn">
            {!g.over && <span className={`dot ${g.turn}`} />} <b>{headline}</b>
            {g.check && !g.over && <span className="tag danger">{t("¡Jaque!")}</span>}
          </div>
          <span className="muted">{g.human === "white" ? t("Tú: ⚪ blancas") : t("Tú: ⚫ negras")} · {t("CPU {level} (~{elo})", { level: tt(g.level_name), elo: g.elo })}</span>
        </div>
        <div className="boardwrap">
          <Board
            fen={g.fen ?? START_FEN}
            lastMove={g.last_uci}
            flipped={g.human === "black"}
            selected={sel}
            targets={targets}
            checkSquare={g.check ? kingSquare(g.fen, g.turn === "white") : null}
            onSquare={click}
            canDrag={(sq) => !!g.your_turn && !busy && !!g.legal[sq]}
            onDragStart={setSel}
            onMove={dropped}
          />
        </div>
        {promo && (
          <div className="row wrap">
            <span className="muted">{t("Coronar en:")}</span>
            {promo.opts.map((o) => <button key={o} onClick={() => send(promo.from + o)}>{PROMO[o[2]] ?? o[2]}</button>)}
            <button className="ghost" onClick={() => setPromo(null)}>{t("Cancelar")}</button>
          </div>
        )}
        {error && <p className="muted" role="alert">{tt(error)}</p>}
      </div>
      <div className="card">
        <h3>{t("Jugadas")}</h3>
        {rows.length === 0 ? <p className="muted">{t("Aún no hay jugadas.")}</p> : (
          <div className="movelist">
            {rows.map((r) => (
              <div className="mrow" key={r.n}>
                <span className="muted">{r.n}.</span>
                <span className="mv">{r.w ? sanOf(r.w.san, r.w.san_es) : "…"}</span>
                <span className="mv">{r.b ? sanOf(r.b.san, r.b.san_es) : ""}</span>
              </div>
            ))}
          </div>
        )}
        <div className="row wrap">
          {!g.over && <button onClick={() => act("undo")} disabled={busy || !g.moves.some((m) => m.by === "human")}>{t("Deshacer")}</button>}
          {!g.over && <button className="ghost" onClick={() => window.confirm(t("¿Rendirte?")) && act("resign")} disabled={busy}>{t("Rendirse")}</button>}
          <button className={g.over ? "primary" : "ghost"} onClick={newGame} disabled={busy}>{t("Nueva partida")}</button>
        </div>
      </div>
    </div>
  );
}
