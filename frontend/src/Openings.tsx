import { useCallback, useEffect, useRef, useState } from "react";
import { Chess } from "chess.js";
import PlayBoard from "./PlayBoard";
import { api, START_FEN } from "./api";
import { toEs } from "./notation";
import { t, tt, sanOf } from "./i18n";

interface Child { uci: string; san?: string; san_es: string; eco: string; name: string; lines: number; named: boolean }
interface Explore { known: boolean; fen?: string; total?: number; ends?: boolean; opening?: { eco: string; name: string } | null; children?: Child[] }
interface Summary { id: string; name: string; eco: string; side: "white" | "black"; level: string; style: string; summary: string; plies: number; traps: number }
interface Mv { ply: number; uci: string; san: string; san_es: string; fen: string }
interface Trap { name: string; text: string; moves: Mv[] }
interface Rep extends Omit<Summary, "traps"> { moves: Mv[]; ideas: string[]; plan: string; notes: Record<string, string>; traps: Trap[] }

const side = (s: "white" | "black") => (s === "white" ? t("Blancas") : t("Negras"));
const label = (ply: number, san: string) => `${Math.ceil(ply / 2)}${ply % 2 ? "." : "..."} ${san}`;

export default function Openings({ onAnalyze }: { onAnalyze: (fen: string) => void }) {
  const [mode, setMode] = useState<"explore" | "rep">("explore");
  return (
    <>
      <nav className="subnav">
        <button className={mode === "explore" ? "on" : ""} onClick={() => setMode("explore")}>{t("Explorador de aperturas")}</button>
        <button className={mode === "rep" ? "on" : ""} onClick={() => setMode("rep")}>{t("Repertorio y práctica")}</button>
      </nav>
      {mode === "explore" ? <Explorer onAnalyze={onAnalyze} /> : <Repertoire />}
    </>
  );
}

/** Recorre el árbol de ~3.800 aperturas: ves qué jugadas hay en el libro y cómo se llama cada línea. */
function Explorer({ onAnalyze }: { onAnalyze: (fen: string) => void }) {
  const [moves, setMoves] = useState<string[]>([]);
  const [data, setData] = useState<Explore | null>(null);
  const [flipped, setFlipped] = useState(false);
  const [msg, setMsg] = useState("");
  useEffect(() => { api<Explore>(`/api/study/openings/explore?moves=${moves.join(",")}`).then(setData).catch(() => undefined); }, [moves]);

  const sans = (() => {
    const c = new Chess();
    return moves.map((u) => { const m = c.move({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4] }); return sanOf(m.san, toEs(m.san)); });
  })();
  const play = (uci: string) => {
    if (data?.children?.some((c) => c.uci === uci)) { setMoves([...moves, uci]); setMsg(""); }
    else setMsg(t("Esa jugada no está en el libro de aperturas. Prueba una de las de la lista."));
  };
  const fen = data?.fen ?? START_FEN;
  return (
    <div className="live">
      <div className="card boardcard">
        <div className="row between wrap">
          <div className="turn">
            {data?.opening ? <><span className="tag">{data.opening.eco}</span> <b>{tt(data.opening.name)}</b></> : <b>{t("Posición inicial")}</b>}
          </div>
          <span className="muted small">{data?.total ?? "…"} {t("líneas desde aquí")}</span>
        </div>
        <div className="boardwrap"><PlayBoard fen={fen} flipped={flipped} lastMove={moves[moves.length - 1] ?? null} onMove={play} /></div>
        <div className="row wrap">
          <button onClick={() => { setMoves(moves.slice(0, -1)); setMsg(""); }} disabled={!moves.length}>{t("◀ Atrás")}</button>
          <button className="ghost" onClick={() => { setMoves([]); setMsg(""); }} disabled={!moves.length}>{t("Reiniciar")}</button>
          <button className="ghost" onClick={() => setFlipped(!flipped)} title={t("Girar tablero")}>⇅</button>
          <button className="ghost" onClick={() => onAnalyze(fen)}>{t("Analizar posición")}</button>
        </div>
        {sans.length > 0 && <p className="muted small">{sans.map((s, i) => (i % 2 ? s : `${i / 2 + 1}. ${s}`)).join(" ")}</p>}
        {msg && <p className="muted" role="status">{msg}</p>}
      </div>
      <div className="card">
        <h3>{t("Jugadas del libro")}</h3>
        {!data ? <p className="muted">{t("Cargando…")}</p> : !data.children?.length ? <p className="muted">{t("Fin de la teoría registrada en esta línea. Desde aquí, ¡a pensar por tu cuenta!")}</p> : (
          <div className="keymoments tall">
            {data.children.map((c) => (
              <button key={c.uci} className="ghost" onClick={() => play(c.uci)}>
                <span className="row between"><b>{label(moves.length + 1, sanOf(c.san ?? c.san_es, c.san_es))}</b><span className="muted small">{c.lines} {c.lines === 1 ? t("línea") : t("líneas")}</span></span>
                <span className="muted small"><span className="tag">{c.eco}</span> {c.name}{c.named ? "" : " …"}</span>
              </button>
            ))}
          </div>
        )}
        <p className="muted small">{t("Haz clic en una jugada de la lista o juégala en el tablero. «…» indica que la línea sigue con más variantes.")}</p>
      </div>
    </div>
  );
}

function Repertoire() {
  const [list, setList] = useState<Summary[] | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  useEffect(() => { api<{ openings: Summary[] }>("/api/study/openings/repertoire").then((r) => setList(r.openings)).catch(() => setList([])); }, []);
  if (open) return <Detail id={open} onBack={() => setOpen(null)} />;
  if (!list) return <p className="muted">{t("Cargando…")}</p>;
  return (
    <div className="studygrid">
      {list.map((o) => (
        <button key={o.id} className="card studycard" onClick={() => setOpen(o.id)}>
          <div className="row between"><span className="tag">{o.eco} · {side(o.side)}</span><span className="muted small">{o.level}</span></div>
          <h3>{o.name}</h3>
          <p className="muted small">{o.summary}</p>
          <p className="muted small">{o.style}{o.traps ? ` · ${o.traps} ${o.traps === 1 ? t("trampa") : t("trampas")}` : ""}</p>
        </button>
      ))}
    </div>
  );
}

function Detail({ id, onBack }: { id: string; onBack: () => void }) {
  const [rep, setRep] = useState<Rep | null>(null);
  const [line, setLine] = useState<number>(-1); // -1 = línea principal; 0.. = trampa
  const [ply, setPly] = useState(0);
  const [practice, setPractice] = useState(false);
  useEffect(() => { api<Rep>(`/api/study/openings/repertoire/${id}`).then(setRep).catch(() => undefined); }, [id]);
  if (!rep) return <p className="muted">{t("Cargando…")}</p>;
  if (practice) return <Practice rep={rep} onBack={() => setPractice(false)} />;

  const moves = line < 0 ? rep.moves : rep.traps[line].moves;
  const fen = ply > 0 ? moves[ply - 1].fen : START_FEN;
  const note = line < 0 ? rep.notes[String(ply)] : undefined;
  const pick = (l: number) => { setLine(l); setPly(0); };
  return (
    <div className="live">
      <div className="card boardcard">
        <div className="row between wrap">
          <button className="ghost" onClick={onBack}>{t("← Repertorio")}</button>
          <span className="tag">{rep.eco} · {side(rep.side)} · {rep.level}</span>
        </div>
        <h3 style={{ textTransform: "none", letterSpacing: 0, fontSize: 17, color: "inherit" }}>{line < 0 ? rep.name : t("Trampa: {name}", { name: rep.traps[line].name })}</h3>
        <div className="boardwrap"><PlayBoard fen={fen} flipped={rep.side === "black"} lastMove={ply > 0 ? moves[ply - 1].uci : null} enabled={false} /></div>
        <div className="row wrap">
          <button onClick={() => setPly(0)} disabled={ply === 0} aria-label={t("Primera jugada")}>⏮</button>
          <button onClick={() => setPly(ply - 1)} disabled={ply === 0} aria-label={t("Anterior")}>◀</button>
          <button onClick={() => setPly(ply + 1)} disabled={ply === moves.length} aria-label={t("Siguiente")}>▶</button>
          <button onClick={() => setPly(moves.length)} disabled={ply === moves.length} aria-label={t("Última jugada")}>⏭</button>
          <span className="muted small">{ply}/{moves.length}</span>
          {line < 0 && <button className="primary" onClick={() => setPractice(true)}>{t("Practicar esta línea")}</button>}
        </div>
        <p className="muted small">{moves.slice(0, ply).map((m, i) => (i % 2 ? sanOf(m.san, m.san_es) : `${i / 2 + 1}. ${sanOf(m.san, m.san_es)}`)).join(" ") || t("Pulsa ▶ para recorrer la línea.")}</p>
        {note && <div className="banner info"><strong>{label(ply, sanOf(moves[ply - 1].san, moves[ply - 1].san_es))}</strong><span>{note}</span></div>}
        {line >= 0 && ply === moves.length && <div className="explain warn"><b>{rep.traps[line].name}</b><p>{rep.traps[line].text}</p></div>}
      </div>
      <div className="side">
        <div className="card">
          <h3>{t("La idea")}</h3>
          <p>{rep.summary}</p>
          <ul className="learned">{rep.ideas.map((idea, i) => <li key={i}>{idea}</li>)}</ul>
          <p><b>{t("Plan:")}</b> {rep.plan}</p>
        </div>
        <div className="card">
          <h3>{t("Líneas")}</h3>
          <div className="keymoments">
            <button className={`ghost ${line < 0 ? "sel" : ""}`} onClick={() => pick(-1)}><b>{t("Línea principal")}</b><span className="muted small">{rep.moves.length} {t("jugadas")}</span></button>
            {rep.traps.map((tr, i) => (
              <button key={i} className={`ghost ${line === i ? "sel" : ""}`} onClick={() => pick(i)}><b>⚠ {tr.name}</b><span className="muted small">{t("Trampa")}</span></button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

/** Tú juegas tu bando; el rival responde con el libro. Si te sales de la línea, te dice cuál era. */
function Practice({ rep, onBack }: { rep: Rep; onBack: () => void }) {
  const mine = rep.side === "white" ? 1 : 0; // paridad de los ply del jugador (impar = blancas)
  const [ply, setPly] = useState(0);
  const [msg, setMsg] = useState<{ kind: "ok" | "bad" | "info"; text: string } | null>(null);
  const [mistakes, setMistakes] = useState(0);
  const [hint, setHint] = useState(false);
  const timer = useRef<number | undefined>(undefined);
  const total = rep.moves.length;
  const done = ply >= total;
  const myTurn = !done && (ply + 1) % 2 === mine;

  useEffect(() => { // el rival juega su jugada del libro
    if (done || myTurn) return;
    timer.current = window.setTimeout(() => setPly((p) => p + 1), ply === 0 ? 400 : 700);
    return () => window.clearTimeout(timer.current);
  }, [ply, done, myTurn]);

  const restart = useCallback(() => { setPly(0); setMsg(null); setMistakes(0); setHint(false); }, []);
  const fen = ply > 0 ? rep.moves[ply - 1].fen : START_FEN;
  const expected = myTurn ? rep.moves[ply] : null;

  const onMove = async (uci: string) => {
    if (!expected) return;
    setHint(false);
    if (uci === expected.uci) {
      setPly(ply + 1);
      const n = rep.notes[String(ply + 1)];
      setMsg({ kind: "ok", text: n ? `${t("¡Correcto!")} ${n}` : t("¡Correcto!") });
      return;
    }
    setMistakes((m) => m + 1);
    const seq = rep.moves.slice(0, ply).map((m) => m.uci).concat(uci);
    const r = await api<Explore>(`/api/study/openings/explore?moves=${seq.join(",")}`).catch(() => null);
    const book = t("El libro juega {move}.", { move: label(ply + 1, sanOf(expected.san, expected.san_es)) });
    setMsg(r?.known
      ? { kind: "info", text: `${t("Esa jugada es teoría válida ({name}), pero no la línea que practicamos.", { name: r.opening?.name ?? t("otra variante") })} ${book}` }
      : { kind: "bad", text: `${t("Te saliste del libro.")} ${book}` });
  };

  return (
    <div className="live">
      <div className="card boardcard">
        <div className="row between wrap">
          <button className="ghost" onClick={onBack}>{t("← Volver a la apertura")}</button>
          <span className="muted small">{rep.side === "white" ? t("Juegas con blancas") : t("Juegas con negras")} · {t("errores:")} {mistakes}</span>
        </div>
        <h3 style={{ textTransform: "none", letterSpacing: 0, fontSize: 17, color: "inherit" }}>{t("Practicando: {name}", { name: rep.name })}</h3>
        <div className="boardwrap">
          <PlayBoard fen={fen} flipped={rep.side === "black"} enabled={myTurn} lastMove={ply > 0 ? rep.moves[ply - 1].uci : null}
                     marks={hint && expected ? [expected.uci.slice(0, 2)] : []} onMove={onMove} />
        </div>
        {done ? (
          <div className="explain ok"><b>{t("¡Línea completa!")}</b><p>{mistakes === 0 ? t("Sin ningún error. Prueba con otra apertura o repítela para fijarla.") : t("La terminaste con {n} {errores}. Repítela hasta que salga sin fallos.", { n: mistakes, errores: mistakes === 1 ? t("error") : t("errores") })}</p></div>
        ) : msg ? (
          <div className={`explain ${msg.kind === "bad" ? "bad" : msg.kind === "ok" ? "ok" : "warn"}`}><p>{msg.text}</p></div>
        ) : <p className="muted small">{myTurn ? t("Te toca: juega la jugada de la línea.") : t("Juega el rival…")}</p>}
        <div className="row wrap">
          {myTurn && <button onClick={() => setHint(true)} disabled={hint}>{t("Pista")}</button>}
          <button className={done ? "primary" : "ghost"} onClick={restart}>{done ? t("Repetir") : t("Reiniciar")}</button>
        </div>
      </div>
      <div className="card">
        <h3>{t("Progreso")}</h3>
        <div className="bar"><div style={{ width: `${(ply / total) * 100}%` }} /></div>
        <p className="muted small">{t("{a} de {b} jugadas. Se avanza solo si juegas la jugada de la línea; el rival responde con el libro.", { a: ply, b: total })}</p>
        <p className="muted small">{rep.moves.slice(0, ply).map((m, i) => (i % 2 ? sanOf(m.san, m.san_es) : `${i / 2 + 1}. ${sanOf(m.san, m.san_es)}`)).join(" ")}</p>
      </div>
    </div>
  );
}
