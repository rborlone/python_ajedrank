import { useEffect, useMemo, useRef, useState } from "react";
import { sanOf, t, tt } from "./i18n";
import { CLASS_MARK, evalLabel, fmtClock, fmtTime, winPct, type Analysis, type ClockState, type Color, type Eval, type LogEntry, type Move, type Opening } from "./api";

/** Lista de jugadas en dos columnas (blancas / negras). */
export function MoveList({
  moves, selected, onSelect, analysis,
}: { moves: Move[]; selected?: number; onSelect?: (ply: number) => void; analysis?: Analysis }) {
  const rows: { n: number; w?: Move; b?: Move }[] = [];
  for (const m of moves) {
    if (m.color === "white") rows.push({ n: m.number, w: m }); // las blancas abren fila
    else if (rows.length && !rows[rows.length - 1].b && rows[rows.length - 1].n === m.number) rows[rows.length - 1].b = m;
    else rows.push({ n: m.number, b: m });
  }
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    ref.current?.querySelector(".sel")?.scrollIntoView({ block: "nearest" });
  }, [selected, moves.length]);
  const cell = (m?: Move) => {
    const a = m ? analysis?.moves[m.ply - 1] : undefined;
    return m ? (
      <button className={`mv ${selected === m.ply ? "sel" : ""} ${a?.class ?? ""}`} onClick={() => onSelect?.(m.ply)} disabled={!onSelect}
              title={a?.best_san_es && a.class !== "best" ? t("Mejor era: {san}", { san: sanOf(a.best_san ?? a.best_san_es, a.best_san_es) }) : undefined}>
        {sanOf(m.san, m.san_es)}{a && CLASS_MARK[a.class] ? <b className="mark">{CLASS_MARK[a.class]}</b> : null}
        {m.promotion_assumed && <span title={t("Se asumió dama")}> *</span>}
      </button>
    ) : (
      <span />
    );
  };
  if (!moves.length) return <p className="muted">{t("Aún no hay jugadas.")}</p>;
  return (
    <div className="movelist" ref={ref}>
      {rows.map((r) => (
        <div className="mrow" key={`${r.n}-${r.w?.ply ?? r.b?.ply}`}>
          <span className="mnum">{r.n}.</span>
          {cell(r.w)}
          {cell(r.b)}
        </div>
      ))}
    </div>
  );
}

const ICON: Record<string, string> = { error: "⛔", warning: "⚠️", info: "ℹ️" };

/** Registro cronológico de la partida: jugadas, alertas y avisos. */
export function LogList({
  log,
  onSelect,
  follow = false,
}: {
  log: LogEntry[];
  onSelect?: (e: LogEntry) => void;
  follow?: boolean;
}) {
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (follow) end.current?.scrollIntoView({ block: "end" });
  }, [log.length, follow]);
  if (!log.length) return <p className="muted">{t("Sin eventos.")}</p>;
  return (
    <div className="loglist">
      {log.map((e, i) => {
        const cls = e.type === "alert" ? `log alert ${e.severity ?? ""}` : e.type === "move" ? "log move" : "log";
        const text =
          e.type === "move"
            ? `${e.color === "white" ? `${e.number}.` : `${e.number}...`} ${sanOf((e as { san?: string }).san ?? e.san_es ?? "", e.san_es)}${e.manual ? ` ${t("(manual)")}` : ""}`
            : tt(e.message);
        const icon = e.type === "alert" ? ICON[e.severity ?? "error"] : e.type === "move" ? "♟" : e.cleared ? "✅" : ICON[e.severity ?? "info"];
        const clickable = !!onSelect && (e.type === "alert" || e.type === "move");
        return (
          <div key={i} className={cls + (clickable ? " clickable" : "")} onClick={clickable ? () => onSelect!(e) : undefined}>
            <span className="ltime">{fmtTime(e.t)}</span>
            <span className="licon">{icon}</span>
            <span className="ltext">{text}</span>
          </div>
        );
      })}
      <div ref={end} />
    </div>
  );
}

/** Vista previa MJPEG de la cámara, con cambio entre imagen cruda y tablero enderezado. */
export function CameraPanel() {
  const [view, setView] = useState<"raw" | "board">("raw");
  return (
    <div className="card cam">
      <div className="row between">
        <h3>{t("Cámara")}</h3>
        <div className="seg">
          <button className={view === "raw" ? "on" : ""} onClick={() => setView("raw")}>{t("Imagen")}</button>
          <button className={view === "board" ? "on" : ""} onClick={() => setView("board")}>{t("Tablero")}</button>
        </div>
      </div>
      <img key={view} src={`/video?view=${view}`} alt={t("Vista de la cámara")} className="camimg" />
      <p className="muted small">
        {t("La cuadrícula verde muestra lo que el sistema entiende como tablero. Las casillas en rojo son las que cambiaron.")}
      </p>
    </div>
  );
}

/** Apertura reconocida: código ECO + nombre. */
export function OpeningChip({ opening }: { opening: Opening }) {
  return (
    <div className="opening" title={t("Apertura reconocida por las jugadas")}>
      <span className="eco">{opening.eco}</span>
      <span>{tt(opening.name)}</span>
    </div>
  );
}

/** Barra vertical de ventaja: las blancas ocupan la parte de abajo. */
export function EvalBar({ ev }: { ev: Eval | null | undefined }) {
  const w = winPct(ev);
  const label = evalLabel(ev);
  const whiteAhead = w >= 50;
  return (
    <div className="evalbar" title={t("Evaluación de Stockfish: {label}", { label })}>
      <div className="evalwhite" style={{ height: `${w}%` }} />
      <span className={`evallabel ${whiteAhead ? "bottom" : "top"}`}>{label}</span>
    </div>
  );
}

/** Gráfico de la evaluación a lo largo de la partida. Pulsar lleva a esa jugada. */
export function EvalChart({ analysis, ply, onSelect }: { analysis: Analysis; ply: number; onSelect: (ply: number) => void }) {
  const n = analysis.evals.length - 1;
  const W = 300, H = 90;
  const x = (i: number) => (n === 0 ? 0 : (i / n) * W);
  const y = (i: number) => H - (winPct(analysis.evals[i]) / 100) * H;
  const line = analysis.evals.map((_, i) => `${x(i).toFixed(1)},${y(i).toFixed(1)}`).join(" ");
  const area = `0,${H} ${line} ${W},${H}`;
  return (
    <svg
      viewBox={`0 0 ${W} ${H}`}
      className="evalchart"
      preserveAspectRatio="none"
      onClick={(e) => {
        const r = e.currentTarget.getBoundingClientRect();
        onSelect(Math.round(((e.clientX - r.left) / r.width) * n));
      }}
    >
      <rect width={W} height={H} fill="#2a2f3a" />
      <polygon points={area} fill="#e9edf3" />
      <line x1={0} x2={W} y1={H / 2} y2={H / 2} stroke="#8e98ab" strokeWidth={0.6} strokeDasharray="3 3" />
      <polyline points={line} fill="none" stroke="#60a5fa" strokeWidth={1.2} vectorEffect="non-scaling-stroke" />
      {analysis.moves.map((m) =>
        m.class === "blunder" || m.class === "mistake" ? (
          <circle key={m.ply} cx={x(m.ply)} cy={y(m.ply)} r={m.class === "blunder" ? 3.2 : 2.4} fill={m.class === "blunder" ? "#fb7185" : "#fb923c"} />
        ) : null,
      )}
      <line x1={x(ply)} x2={x(ply)} y1={0} y2={H} stroke="#6ee7b7" strokeWidth={1.4} vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

/** Resumen de precisión y errores por jugador. */
export function AccuracySummary({ analysis, white, black }: { analysis: Analysis; white: string; black: string }) {
  const row = (color: "white" | "black", name: string) => {
    const acc = analysis.accuracy[color];
    const c = analysis.counts[color];
    return (
      <div className="accrow">
        <div className="row between">
          <span>{color === "white" ? "⚪" : "⚫"} {name}</span>
          <b>{acc === null ? "—" : `${acc.toFixed(0)} %`}</b>
        </div>
        <div className="accbar"><div style={{ width: `${acc ?? 0}%` }} /></div>
        <div className="muted small">
          {t("{n} imprecisiones", { n: c.inaccuracy })} · {t("{n} errores", { n: c.mistake })} · <span className={c.blunder ? "bad" : ""}>{t("{n} graves", { n: c.blunder })}</span>
        </div>
      </div>
    );
  };
  return <div className="acc">{row("white", white)}{row("black", black)}</div>;
}

/** Tiempo restante de cada bando, con la cuenta corriendo en pantalla entre mensajes del servidor. */
export function useClockMs(clock: ClockState | null | undefined): (c: Color) => number | null {
  const [, setTick] = useState(0);
  const stamp = useMemo(() => performance.now(), [clock]); // instante en que llegó esta lectura
  useEffect(() => {
    if (!clock?.running) return;
    const id = setInterval(() => setTick((t) => t + 1), 100);
    return () => clearInterval(id);
  }, [clock?.running]);
  return (c) => {
    if (!clock) return null;
    const base = c === "white" ? clock.white_ms : clock.black_ms;
    return Math.max(0, base - (clock.running && clock.turn === c ? performance.now() - stamp : 0));
  };
}

/** Reloj de un bando: nombre y tiempo. Se resalta el que corre y se pone rojo cuando queda poco. */
export function ClockFace({ color, name, ms, active, paused }: { color: Color; name: string; ms: number | null; active: boolean; paused?: boolean }) {
  if (ms === null) return null;
  const low = ms < 30_000;
  return (
    <div className={`clockface ${active ? "active" : ""} ${low ? "low" : ""} ${ms <= 0 ? "out" : ""}`}>
      <span className="who"><i className={`dot ${color}`} />{name}</span>
      <span className="time">{paused ? "⏸ " : ""}{fmtClock(ms)}</span>
    </div>
  );
}
