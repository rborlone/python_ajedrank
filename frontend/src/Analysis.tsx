import { useEffect, useRef, useState } from "react";
import { Chess } from "chess.js";
import PlayBoard from "./PlayBoard";
import { EvalBar } from "./parts";
import { api, START_FEN, type Eval } from "./api";
import { sanLocal, toEs } from "./notation";
import { sanOf, t, tt } from "./i18n";

interface Mv { uci: string; san: string; fen: string }
interface Explain { class: string; class_es: string; san_es: string; best_san_es: string | null; text: string[] }
interface EvalRes extends Eval { best_uci: string | null; best_san_es: string | null; pv_es: string[] }
const CLS_COLOR: Record<string, string> = { best: "ok", good: "ok", inaccuracy: "warn", mistake: "bad", blunder: "bad" };

export default function Analysis({ initialFen }: { initialFen: string | null }) {
  const [start, setStart] = useState(initialFen ?? START_FEN);
  const [moves, setMoves] = useState<Mv[]>([]);
  const [cursor, setCursor] = useState(0);
  const [flipped, setFlipped] = useState(false);
  const [showBest, setShowBest] = useState(true);
  const [ev, setEv] = useState<EvalRes | null>(null);
  const [why, setWhy] = useState<Explain | null>(null);
  const [text, setText] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const cache = useRef(new Map<string, EvalRes>());

  const fen = cursor > 0 ? moves[cursor - 1].fen : start;
  const last = cursor > 0 ? moves[cursor - 1].uci : null;

  useEffect(() => {
    const hit = cache.current.get(fen);
    if (hit) { setEv(hit); return; }
    setEv(null);
    let stop = false;
    const tm = window.setTimeout(() => {
      api<EvalRes>("/api/study/eval", "POST", { fen }).then((r) => { cache.current.set(fen, r); if (!stop) setEv(r); }).catch(() => undefined);
    }, 150);
    return () => { stop = true; window.clearTimeout(tm); };
  }, [fen]);

  const play = (uci: string) => {
    const c = new Chess(fen);
    let m;
    try { m = c.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] }); } catch { return; }
    setMoves([...moves.slice(0, cursor), { uci, san: m.san, fen: c.fen() }]);
    setCursor(cursor + 1);
    setWhy(null);
    api<Explain>("/api/study/explain", "POST", { fen, uci }).then(setWhy).catch(() => undefined);
  };

  const load = () => {
    setErr(null);
    const txt = text.trim();
    if (!txt) return;
    try {
      const c = new Chess();
      if (/^[rnbqkpRNBQKP1-8]+(\/[rnbqkpRNBQKP1-8]+){7}\s/.test(txt)) {
        const f = new Chess(txt); // lanza error si el FEN no es válido
        setStart(f.fen()); setMoves([]);
      } else {
        c.loadPgn(txt);
        const h = c.history({ verbose: true });
        const header = c.getHeaders().FEN;
        setStart(header ?? START_FEN);
        setMoves(h.map((m) => ({ uci: m.from + m.to + (m.promotion ?? ""), san: m.san, fen: m.after })));
      }
      setCursor(0); setWhy(null); setText("");
    } catch { setErr(t("No pude leer eso. Pega un PGN de la partida o un FEN válido.")); }
  };
  const reset = () => { setStart(START_FEN); setMoves([]); setCursor(0); setWhy(null); setErr(null); };

  const sideToMove = new Chess(fen).turn() === "w" ? "white" : "black";
  const rows: { n: number; w?: number; b?: number }[] = [];
  const startWhite = new Chess(start).turn() === "w";
  moves.forEach((_, i) => {
    const white = (i % 2 === 0) === startWhite;
    if (white) rows.push({ n: rows.length + 1, w: i }); else if (rows.length && rows[rows.length - 1].b === undefined && rows[rows.length - 1].w !== undefined) rows[rows.length - 1].b = i; else rows.push({ n: rows.length + 1, b: i });
  });
  const cell = (i?: number) => i === undefined ? <span /> : <button className={`mv ${cursor === i + 1 ? "sel" : ""}`} onClick={() => { setCursor(i + 1); setWhy(null); }}>{sanOf(moves[i].san, toEs(moves[i].san))}</button>;

  return (
    <div className="live">
      <div className="card boardcard">
        <div className="row between wrap">
          <div className="turn"><span className={`dot ${sideToMove}`} /> {t("Juegan las")} <b>{sideToMove === "white" ? t("blancas") : t("negras")}</b></div>
          <label className="row small"><input type="checkbox" checked={showBest} onChange={(e) => setShowBest(e.target.checked)} /> {t("Mostrar mejor jugada")}</label>
        </div>
        <div className="boardwrap">
          <EvalBar ev={ev} />
          <PlayBoard fen={fen} flipped={flipped} lastMove={last} arrows={showBest && ev?.best_uci ? [{ uci: ev.best_uci, color: "blue" }] : []} onMove={play} />
        </div>
        <div className="row wrap">
          <button onClick={() => setCursor(0)} disabled={cursor === 0} aria-label={t("Inicio|jugadas")}>⏮</button>
          <button onClick={() => setCursor(Math.max(0, cursor - 1))} disabled={cursor === 0} aria-label={t("Anterior")}>◀</button>
          <button onClick={() => setCursor(Math.min(moves.length, cursor + 1))} disabled={cursor === moves.length} aria-label={t("Siguiente")}>▶</button>
          <button onClick={() => setCursor(moves.length)} disabled={cursor === moves.length} aria-label={t("Final|jugadas")}>⏭</button>
          <button className="ghost" onClick={() => setFlipped(!flipped)} title={t("Girar tablero")}>⇅</button>
          <button className="ghost" onClick={reset}>{t("Reiniciar")}</button>
        </div>
        {ev && <p className="muted small">{t("Stockfish recomienda:")} <b>{ev.best_san_es ? sanLocal(ev.best_san_es) : "—"}</b>{ev.pv_es.length > 1 ? ` · ${t("línea:")} ${ev.pv_es.slice(0, 4).map(sanLocal).join(" ")}` : ""}</p>}
        {why ? (
          <div className={`explain ${CLS_COLOR[why.class] ?? ""}`}>
            <b>{sanLocal(why.san_es)}: {tt(why.class_es)}</b>
            {why.text.map((line, i) => <p key={i}>{tt(line)}</p>)}
          </div>
        ) : <p className="muted small">{t("Mueve una pieza (clic o arrastrando) y te explico si fue buena jugada.")}</p>}
      </div>
      <div className="side">
        <div className="card">
          <h3>{t("Jugadas")}</h3>
          {rows.length === 0 ? <p className="muted">{t("Juega algo en el tablero.")}</p> : (
            <div className="movelist">
              {rows.map((r) => <div className="mrow" key={r.n}><span className="muted">{r.n}.</span>{cell(r.w)}{cell(r.b)}</div>)}
            </div>
          )}
        </div>
        <div className="card">
          <h3>{t("Cargar partida o posición")}</h3>
          <textarea rows={4} value={text} onChange={(e) => setText(e.target.value)} placeholder={t("Pega aquí un PGN (por ejemplo, de Lichess o chess.com) o un FEN")} />
          {err && <p className="err">{err}</p>}
          <button onClick={load} disabled={!text.trim()}>{t("Cargar")}</button>
        </div>
      </div>
    </div>
  );
}
