import { useEffect, useRef, useState } from "react";
import { fmtTime, type LogEntry, type Move, type Opening } from "./api";

/** Lista de jugadas en dos columnas (blancas / negras). */
export function MoveList({ moves, selected, onSelect }: { moves: Move[]; selected?: number; onSelect?: (ply: number) => void }) {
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
  const cell = (m?: Move) =>
    m ? (
      <button className={`mv ${selected === m.ply ? "sel" : ""}`} onClick={() => onSelect?.(m.ply)} disabled={!onSelect}>
        {m.san_es}
        {m.promotion_assumed && <span title="Se asumió dama"> *</span>}
      </button>
    ) : (
      <span />
    );
  if (!moves.length) return <p className="muted">Aún no hay jugadas.</p>;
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
  if (!log.length) return <p className="muted">Sin eventos.</p>;
  return (
    <div className="loglist">
      {log.map((e, i) => {
        const cls = e.type === "alert" ? `log alert ${e.severity ?? ""}` : e.type === "move" ? "log move" : "log";
        const text =
          e.type === "move"
            ? `${e.color === "white" ? `${e.number}.` : `${e.number}...`} ${e.san_es}${e.manual ? " (manual)" : ""}`
            : e.message;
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
        <h3>Cámara</h3>
        <div className="seg">
          <button className={view === "raw" ? "on" : ""} onClick={() => setView("raw")}>Imagen</button>
          <button className={view === "board" ? "on" : ""} onClick={() => setView("board")}>Tablero</button>
        </div>
      </div>
      <img key={view} src={`/video?view=${view}`} alt="Vista de la cámara" className="camimg" />
      <p className="muted small">
        La cuadrícula verde muestra lo que el sistema entiende como tablero. Las casillas en rojo son las que cambiaron.
      </p>
    </div>
  );
}

/** Apertura reconocida: código ECO + nombre. */
export function OpeningChip({ opening }: { opening: Opening }) {
  return (
    <div className="opening" title="Apertura reconocida por las jugadas">
      <span className="eco">{opening.eco}</span>
      <span>{opening.name}</span>
    </div>
  );
}
