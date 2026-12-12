import { useCallback, useEffect, useRef, useState } from "react";
import { getLang, t, tt } from "./i18n";

export type Color = "white" | "black";

export interface Opening {
  eco: string;
  name: string;
}

export interface Eval {
  cp: number | null; // centipeones desde el punto de vista de las blancas
  mate: number | null; // jugadas hasta el mate (positivo: ganan blancas)
  winner?: Color;
}

export type MoveClass = "best" | "good" | "inaccuracy" | "mistake" | "blunder";

export interface MoveAnalysis {
  ply: number;
  class: MoveClass;
  loss: number;
  accuracy: number;
  best_uci: string | null;
  best_san: string | null;
  best_san_es: string | null;
}

export interface Analysis {
  engine: string;
  depth: number;
  evals: Eval[]; // posición 0..n
  moves: MoveAnalysis[];
  accuracy: Record<Color, number | null>;
  counts: Record<Color, { inaccuracy: number; mistake: number; blunder: number }>;
}

export interface Move {
  ply: number;
  number: number;
  color: Color;
  san: string;
  san_es: string;
  uci: string;
  fen: string;
  check: boolean;
  t: number;
  promotion_assumed?: boolean;
  opening?: Opening | null;
  eval?: Eval;
  clock?: Record<Color, number>; // segundos que le quedaban a cada bando tras la jugada
}

export interface LogEntry {
  t: number;
  at: string;
  type: "move" | "alert" | "info";
  message?: string;
  severity?: "error" | "warning" | "info";
  kind?: string;
  squares?: string[];
  snapshot?: string;
  ply?: number;
  san_es?: string;
  color?: Color;
  number?: number;
  manual?: boolean;
  cleared?: boolean;
}

export interface ClockState {
  white_ms: number;
  black_ms: number;
  turn: Color;
  running: boolean;
  base_s: number;
  inc_s: number;
  flagged: Color | null;
}

export interface ClockConfig { base: number; inc: number }

export interface RatingChange { id: string; before: number; after: number; delta: number }
export interface GameRating { white: RatingChange; black: RatingChange }

export interface Game {
  id: string;
  started_at: string;
  ended_at: string | null;
  white: string;
  black: string;
  result: string;
  termination: string | null;
  moves: Move[];
  log: LogEntry[];
  opening?: Opening | null;
  analysis?: Analysis;
  clock?: ClockConfig;
  white_id?: string | null;
  black_id?: string | null;
  ranked?: boolean;
  rating?: GameRating | null;
  vs?: VsKind; // tablero físico, CPU, mismo PC u online
  cpu?: { level: number; name: string; elo: number } | null;
  human?: Color; // en partidas vs CPU, el color de la persona
}

export interface ActiveAlert {
  kind: string;
  severity: "error" | "warning" | "info";
  message: string;
  squares: string[];
}

export interface Status {
  mode: "idle" | "playing" | "finished";
  camera: { index: number | null; name: string; connected: boolean; error: string | null };
  board_detected: boolean;
  tracker: {
    state: "idle" | "moving" | "occluded" | "stable" | "alert" | "over";
    turn: Color;
    fen: string;
    ply: number;
    check: boolean;
    over: boolean;
    alert: ActiveAlert | null;
  } | null;
  game_id: string | null;
  moves: number;
  warnings: string[];
  engine: { available: boolean; live_eval: boolean };
  lens: { k1: number };
  clock: ClockState | null;
}

export type VsKind = "human" | "cpu" | "local" | "online";

export interface GameSummary {
  id: string;
  started_at: string;
  ended_at: string | null;
  result: string;
  termination: string | null;
  white: string;
  black: string;
  moves: number;
  alerts: number;
  opening?: Opening | null;
  accuracy?: Record<Color, number | null> | null;
  clock?: ClockConfig | null;
  white_id?: string | null;
  black_id?: string | null;
  ranked?: boolean;
  rating?: GameRating | null;
  vs?: VsKind;
  cpu?: { level: number; name: string; elo: number } | null;
  live?: boolean;
}

export interface PlayerRow {
  id: string;
  name: string;
  created_at: string | null;
  rating: number;
  peak: number;
  games: number;
  decided: number;
  ranked: number;
  wins: number;
  draws: number;
  losses: number;
  win_rate: number | null;
  score_rate: number | null;
  streak: number;
  accuracy: number | null;
  last_played: string | null;
}

export interface PlayerDetail {
  player: PlayerRow;
  history: { game_id: string; date: string | null; before: number; after: number; opponent_id: string; opponent: string; score: number }[];
  openings: { name: string; eco: string | null; games: number; score: number; decided: number }[];
  versus: { id: string; name: string; games: number; wins: number; draws: number; losses: number }[];
  recent: { id: string; started_at: string | null; color: Color; opponent: string; result: string; moves: number | null; ranked: boolean;
            opening: Opening | null; delta: number | null }[];
  by_color: Record<Color, { games: number; wins: number }>;
}

export const START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";

export async function api<T = unknown>(path: string, method = "GET", body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method,
    headers: { "x-lang": getLang(), ...(body ? { "content-type": "application/json" } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    let detail = `Error ${res.status}`;
    try {
      const j = await res.json();
      if (j.detail) detail = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch {
      /* sin cuerpo JSON */
    }
    throw new Error(tt(detail));
  }
  return res.json() as Promise<T>;
}

/** Estado en vivo vía WebSocket, con reconexión automática. */
export function useLive(onAlert: (entry: LogEntry) => void, enabled = true) {
  const [status, setStatus] = useState<Status | null>(null);
  const [game, setGame] = useState<Game | null>(null);
  const [connected, setConnected] = useState(false);
  const alertCb = useRef(onAlert);
  alertCb.current = onAlert;

  useEffect(() => {
    if (!enabled) return;
    let ws: WebSocket | null = null;
    let timer: number | undefined;
    let closed = false;
    let retry = 0;

    const connect = () => {
      const proto = location.protocol === "https:" ? "wss" : "ws";
      ws = new WebSocket(`${proto}://${location.host}/ws`);
      ws.onopen = () => {
        retry = 0;
        setConnected(true);
      };
      ws.onclose = () => {
        setConnected(false);
        if (!closed) timer = window.setTimeout(connect, Math.min(1000 * 2 ** retry++, 8000));
      };
      ws.onmessage = (m) => {
        const ev = JSON.parse(m.data);
        switch (ev.type) {
          case "hello":
            setStatus(ev.status);
            setGame(ev.game);
            break;
          case "status":
            setStatus(ev.status);
            break;
          case "game_started":
          case "game_ended":
          case "undo":
          case "move_replaced":
            setGame(ev.game);
            break;
          case "move":
            setGame((g) =>
              g && !g.moves.some((x) => x.ply === ev.move.ply)
                ? {
                    ...g,
                    moves: [...g.moves, ev.move],
                    log: [
                      ...g.log,
                      {
                        t: ev.move.t,
                        at: new Date().toISOString(),
                        type: "move",
                        ply: ev.move.ply,
                        number: ev.move.number,
                        color: ev.move.color,
                        san_es: ev.move.san_es,
                      },
                    ],
                  }
                : g,
            );
            break;
          case "eval":
            setGame((g) =>
              g ? { ...g, moves: g.moves.map((m) => (m.ply === ev.ply ? { ...m, eval: ev.eval } : m)) } : g,
            );
            break;
          case "analysis_done":
            setGame((g) => (g && g.id === ev.game_id ? ev.game : g));
            break;
          case "log":
            setGame((g) => (g ? { ...g, log: [...g.log, ev.entry] } : g));
            break;
          case "alert":
            alertCb.current(ev.entry);
            break;
        }
      };
    };
    connect();
    return () => {
      closed = true;
      window.clearTimeout(timer);
      ws?.close();
    };
  }, [enabled]);

  return { status, game, connected };
}

export function useAsync() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const run = useCallback(async <T,>(fn: () => Promise<T>): Promise<T | undefined> => {
    setBusy(true);
    setError(null);
    try {
      return await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      return undefined;
    } finally {
      setBusy(false);
    }
  }, []);
  return { busy, error, run, setError };
}

export function fmtTime(sec: number): string {
  const s = Math.max(0, Math.round(sec));
  const m = Math.floor(s / 60);
  return `${m}:${String(s % 60).padStart(2, "0")}`;
}

export function resultText(r: string): string {
  return r === "1-0" ? t("Ganan blancas") : r === "0-1" ? t("Ganan negras") : r === "1/2-1/2" ? t("Tablas") : t("Sin terminar");
}

/** Probabilidad de ganar de las blancas (0-100) para una evaluación. */
export function winPct(ev: Eval | null | undefined): number {
  if (!ev) return 50;
  if (ev.mate !== null) {
    if (ev.mate === 0) return ev.winner === "black" ? 0 : 100;
    return ev.mate > 0 ? 100 : 0;
  }
  const cp = ev.cp ?? 0;
  return 50 + 50 * (2 / (1 + Math.exp(-0.00368208 * cp)) - 1);
}

/** Texto corto de una evaluación: "+0.8", "-1.2", "#3". */
export function evalLabel(ev: Eval | null | undefined): string {
  if (!ev) return "";
  if (ev.mate !== null) return ev.mate === 0 ? "#" : `#${Math.abs(ev.mate)}`;
  const v = (ev.cp ?? 0) / 100;
  return (v > 0 ? "+" : "") + v.toFixed(1);
}

export const CLASS_TEXT: Record<MoveClass, string> = {
  best: t("Mejor jugada"),
  good: t("Buena jugada"),
  inaccuracy: t("Imprecisión"),
  mistake: t("Error"),
  blunder: t("Error grave"),
};
export const CLASS_MARK: Partial<Record<MoveClass, string>> = { inaccuracy: "?!", mistake: "?", blunder: "??" };

/** "m:ss" (o "h:mm:ss"; con décimas cuando quedan menos de 10 s). */
export function fmtClock(ms: number): string {
  const s = Math.max(0, ms) / 1000;
  if (s < 10) return s.toFixed(1);
  const t = Math.floor(s);
  const h = Math.floor(t / 3600), m = Math.floor((t % 3600) / 60), sec = t % 60;
  return h ? `${h}:${String(m).padStart(2, "0")}:${String(sec).padStart(2, "0")}` : `${m}:${String(sec).padStart(2, "0")}`;
}

/** "5+2" a partir de la configuración del reloj. */
export function clockLabel(c: ClockConfig | null | undefined): string {
  return c ? `${Number((c.base / 60).toFixed(2))}+${c.inc}` : "";
}

/** "+16" / "−8" / "0" para un cambio de ELO. */
export function fmtDelta(d: number): string {
  return d > 0 ? `+${d}` : d < 0 ? `−${Math.abs(d)}` : "±0";
}

// ---- Partidas contra otra persona (mismo PC / online) ----
export interface MatchMove { ply: number; color: Color; uci: string; san_es: string; clock?: Record<Color, number> }
export interface MatchState {
  id: string; code: string; mode: "local" | "online"; status: "open" | "active" | "over" | "cancelled";
  you: Color | "both" | null; role: string | null;
  players: Record<Color, { name: string; player_id: string | null } | null>;
  host_color: Color; ranked: boolean; public: boolean; to: string | null;
  clock: { white_ms: number; black_ms: number; running: boolean; turn: Color; base_s: number; inc_s: number; flagged: Color | null } | null;
  clock_cfg: [number, number] | null;
  fen: string; moves: MatchMove[]; turn: Color; legal: Record<string, string[]>; check: boolean; last_uci: string | null;
  over: boolean; result: string; termination: string | null; draw_offer: Color | null; can_abort: boolean;
  series: { best_of: number; game: number; score: { host: number; guest: number }; over: boolean; host: string; guest: string | null };
  next_id: string | null; version: number;
}
export interface LobbyEntry {
  id: string; code: string; mode: string; status: string; host: string; host_id: string | null; host_color: Color; guest: string | null;
  ranked: boolean; clock: [number, number] | null; best_of: number; to: string | null;
}
export interface Lobby {
  open: LobbyEntry[]; mine: LobbyEntry[]; incoming: LobbyEntry[]; active: LobbyEntry[]; me: string | null;
  players: { key: string; name: string; player_id: string | null; registered: boolean }[];
}

/** Fichas (tokens) de las partidas en las que participa este navegador. */
export const vsTokens = {
  get(id: string): string | null { try { return JSON.parse(localStorage.getItem("vsTokens") || "{}")[id] ?? null; } catch { return null; } },
  set(id: string, token: string) {
    let all: Record<string, string> = {};
    try { all = JSON.parse(localStorage.getItem("vsTokens") || "{}"); } catch { /* vacío */ }
    all[id] = token;
    const keys = Object.keys(all);
    for (const k of keys.slice(0, Math.max(0, keys.length - 40))) delete all[k];
    localStorage.setItem("vsTokens", JSON.stringify(all));
  },
};

export function clockText(c: [number, number] | null | undefined): string {
  return c ? `${Math.round(c[0] / 60 * 10) / 10}+${Math.round(c[1])}` : t("sin reloj");
}
