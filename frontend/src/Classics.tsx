import { useEffect, useRef, useState } from "react";
import Board from "./Board";
import { EvalBar } from "./parts";
import { api, resultText, START_FEN, type Eval } from "./api";
import { t, tt, sanOf } from "./i18n";

interface Summary { id: string; title: string; white: string; black: string; year: number; event: string; result: string; level: string; summary: string; plies: number }
interface Mv { ply: number; uci: string; san: string; san_es: string; fen: string }
interface Classic extends Summary { lessons: string[]; moves: Mv[]; notes: Record<string, string> }
interface Explain { class: string; class_es: string; san?: string; san_es: string; best_san?: string | null; best_san_es: string | null; best_uci: string | null; text: string[] }
interface EvalRes extends Eval { best_uci: string | null; best_san?: string | null; best_san_es: string | null }

const CLS_COLOR: Record<string, string> = { best: "ok", good: "ok", inaccuracy: "warn", mistake: "bad", blunder: "bad" };

export default function Classics({ onAnalyze }: { onAnalyze: (fen: string) => void }) {
  const [list, setList] = useState<Summary[] | null>(null);
  const [openId, setOpenId] = useState<string | null>(null);
  useEffect(() => { api<{ games: Summary[] }>("/api/study/classics").then((r) => setList(r.games)).catch(() => setList([])); }, []);
  if (openId) return <Viewer id={openId} onBack={() => setOpenId(null)} onAnalyze={onAnalyze} />;
  if (!list) return <p className="muted">{t("Cargando…")}</p>;
  return (
    <div className="studygrid">
      {list.map((g) => (
        <button key={g.id} className="card studycard" onClick={() => setOpenId(g.id)}>
          <div className="row between"><span className="tag">{g.level}</span><span className="muted small">{g.year}</span></div>
          <h3>{g.title}</h3>
          <p><b>{g.white}</b> – <b>{g.black}</b> · {tt(resultText(g.result))}</p>
          <p className="muted small">{g.summary}</p>
        </button>
      ))}
    </div>
  );
}

function Viewer({ id, onBack, onAnalyze }: { id: string; onBack: () => void; onAnalyze: (fen: string) => void }) {
  const [g, setG] = useState<Classic | null>(null);
  const [ply, setPly] = useState(0);
  const [auto, setAuto] = useState(false);
  const [flipped, setFlipped] = useState(false);
  const [ev, setEv] = useState<EvalRes | null>(null);
  const [showBest, setShowBest] = useState(false);
  const [why, setWhy] = useState<Explain | null>(null);
  const [busy, setBusy] = useState(false);
  const cache = useRef(new Map<string, EvalRes>());
  useEffect(() => { api<Classic>(`/api/study/classics/${id}`).then(setG).catch(() => undefined); }, [id]);

  const total = g?.moves.length ?? 0;
  const fenAt = (p: number) => (g && p > 0 ? g.moves[p - 1].fen : START_FEN);
  const fen = fenAt(ply);
  const cur = g && ply > 0 ? g.moves[ply - 1] : null;

  useEffect(() => { // evaluación de Stockfish de la posición actual
    setWhy(null);
    const hit = cache.current.get(fen);
    if (hit) { setEv(hit); return; }
    let stop = false;
    const t = window.setTimeout(() => {
      api<EvalRes>("/api/study/eval", "POST", { fen }).then((r) => { cache.current.set(fen, r); if (!stop) setEv(r); }).catch(() => undefined);
    }, 150);
    return () => { stop = true; window.clearTimeout(t); };
  }, [fen]);

  useEffect(() => {
    if (!auto) return;
    const t = window.setInterval(() => setPly((p) => { if (p >= total) { setAuto(false); return p; } return p + 1; }), 1400);
    return () => window.clearInterval(t);
  }, [auto, total]);
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).tagName === "SELECT") return;
      if (e.key === "ArrowRight") setPly((p) => Math.min(total, p + 1));
      else if (e.key === "ArrowLeft") setPly((p) => Math.max(0, p - 1));
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [total]);

  if (!g) return <p className="muted">{t("Cargando…")}</p>;
  const note = g.notes[String(ply)];
  const explain = () => {
    if (!cur) return;
    setBusy(true);
    api<Explain>("/api/study/explain", "POST", { fen: fenAt(ply - 1), uci: cur.uci }).then(setWhy).catch(() => undefined).finally(() => setBusy(false));
  };
  const rows: { n: number; w?: Mv; b?: Mv }[] = [];
  for (const m of g.moves) { if (m.ply % 2 === 1) rows.push({ n: (m.ply + 1) / 2, w: m }); else rows[rows.length - 1].b = m; }
  const keyPlies = Object.keys(g.notes).map(Number).sort((a, b) => a - b);

  return (
    <div className="live">
      <div className="card boardcard">
        <div className="row between wrap">
          <button className="ghost" onClick={onBack}>{t("← Todas las partidas")}</button>
          <span className="muted small">{g.event}, {g.year}</span>
        </div>
        <h3 style={{ textTransform: "none", letterSpacing: 0, fontSize: 17, color: "inherit" }}>{g.title}</h3>
        <p className="muted small">⚪ {g.white} · ⚫ {g.black} · {tt(resultText(g.result))}</p>
        <div className="boardwrap">
          <EvalBar ev={ev} />
          <Board fen={fen} lastMove={cur?.uci} flipped={flipped} arrows={showBest && ev?.best_uci ? [{ uci: ev.best_uci, color: "blue" }] : []} />
        </div>
        <div className="row wrap">
          <button onClick={() => setPly(0)} disabled={ply === 0} aria-label={t("Primera jugada")}>⏮</button>
          <button onClick={() => setPly(Math.max(0, ply - 1))} disabled={ply === 0} aria-label={t("Anterior")}>◀</button>
          <button className={auto ? "primary" : ""} onClick={() => { if (ply >= total) setPly(0); setAuto(!auto); }}>{auto ? t("⏸ Pausa") : t("▶ Reproducir")}</button>
          <button onClick={() => setPly(Math.min(total, ply + 1))} disabled={ply === total} aria-label={t("Siguiente")}>▶</button>
          <button onClick={() => setPly(total)} disabled={ply === total} aria-label={t("Última jugada")}>⏭</button>
          <button className="ghost" onClick={() => setFlipped(!flipped)} title={t("Girar tablero")}>⇅</button>
          <span className="muted small">{ply}/{total} · {t("flechas ← →")}</span>
        </div>
        {note && <div className="banner info"><strong>{cur ? `${Math.ceil(ply / 2)}${ply % 2 ? "." : "..."} ${sanOf(cur.san, cur.san_es)}` : t("Posición inicial")}</strong><span>{note}</span></div>}
        <div className="row wrap">
          <button onClick={explain} disabled={!cur || busy}>{busy ? t("Pensando…") : t("¿Fue buena esta jugada?")}</button>
          <label className="row small"><input type="checkbox" checked={showBest} onChange={(e) => setShowBest(e.target.checked)} /> {t("Flecha: mejor jugada (Stockfish)")}</label>
          <button className="ghost" onClick={() => onAnalyze(fen)}>{t("Probar en el tablero de análisis")}</button>
        </div>
        {ev && <p className="muted small">{t("Stockfish recomienda aquí:")} <b>{ev.best_san_es ? sanOf(ev.best_san ?? ev.best_san_es, ev.best_san_es) : "—"}</b></p>}
        {why && (
          <div className={`explain ${CLS_COLOR[why.class] ?? ""}`}>
            <b>{sanOf(why.san ?? why.san_es, why.san_es)}: {tt(why.class_es)}</b>
            {why.text.map((line, i) => <p key={i}>{tt(line)}</p>)}
          </div>
        )}
      </div>
      <div className="side">
        <div className="card">
          <h3>{t("Resumen")}</h3>
          <p>{g.summary}</p>
          <ul className="learned">{g.lessons.map((l, i) => <li key={i}>{l}</li>)}</ul>
        </div>
        <div className="card">
          <h3>{t("Momentos clave")}</h3>
          <div className="keymoments">
            {keyPlies.map((p) => (
              <button key={p} className={`ghost ${p === ply ? "sel" : ""}`} onClick={() => setPly(p)}>
                <b>{Math.ceil(p / 2)}{p % 2 ? "." : "..."} {sanOf(g.moves[p - 1].san, g.moves[p - 1].san_es)}</b> <span className="muted small">{g.notes[String(p)]}</span>
              </button>
            ))}
          </div>
        </div>
        <div className="card">
          <h3>{t("Jugadas")}</h3>
          <div className="movelist">
            {rows.map((r) => (
              <div className="mrow" key={r.n}>
                <span className="muted">{r.n}.</span>
                {[r.w, r.b].map((m, i) => m ? <button key={i} className={`mv ${ply === m.ply ? "sel" : ""}`} onClick={() => setPly(m.ply)}>{sanOf(m.san, m.san_es)}</button> : <span key={i} />)}
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
