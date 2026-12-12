import { useCallback, useEffect, useRef, useState } from "react";
import Board from "./Board";
import { AccuracySummary, ClockFace, EvalBar, EvalChart, LogList, MoveList, OpeningChip } from "./parts";
import { api, CLASS_TEXT, clockLabel, fmtDelta, fmtTime, resultText, START_FEN, type Game, type GameSummary, type LogEntry, type VsKind } from "./api";

function fmtDate(iso: string | null): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("es-CL", { dateStyle: "medium", timeStyle: "short" });
}

const KIND_LABEL: Record<string, string> = { human: "Cámara", cpu: "Vs CPU", local: "Mismo PC", online: "Online" };
const KIND_TITLE: Record<string, string> = {
  human: "Partida entre personas, con tablero físico", cpu: "Partida contra la CPU",
  local: "Partida entre dos personas en el mismo PC", online: "Partida online contra otra persona",
};

export default function History({ openId, setOpenId }: { openId: string | null; setOpenId: (id: string | null) => void }) {
  return openId ? <Replay id={openId} onBack={() => setOpenId(null)} /> : <GameList onOpen={setOpenId} />;
}

function GameList({ onOpen }: { onOpen: (id: string) => void }) {
  const [games, setGames] = useState<GameSummary[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [filter, setFilter] = useState("");
  const [kind, setKind] = useState<"" | VsKind>("");
  const load = useCallback(() => {
    api<{ games: GameSummary[] }>("/api/games").then((r) => setGames(r.games)).catch((e) => setErr(String(e.message ?? e)));
  }, []);
  useEffect(load, [load]);

  if (err) return <p className="err">{err}</p>;
  if (!games) return <p className="muted">Cargando…</p>;
  if (!games.length) return <div className="card"><p className="muted">Todavía no hay partidas guardadas. Inicia una desde «En vivo».</p></div>;
  const names = [...new Set(games.map((g) => g.opening?.name).filter((n): n is string => !!n))].sort();
  const byKind = kind ? games.filter((g) => (g.vs ?? "human") === kind) : games;
  const shown = filter ? byKind.filter((g) => g.opening?.name === filter) : byKind;
  const nCpu = games.filter((g) => g.vs === "cpu").length;
  const nLocal = games.filter((g) => g.vs === "local").length;
  const nOnline = games.filter((g) => g.vs === "online").length;
  const nHuman = games.length - nCpu - nLocal - nOnline;
  return (
    <div className="card">
      {(nCpu + nLocal + nOnline > 0) && (
        <div className="row">
          <label className="muted small" htmlFor="kf">Tipo</label>
          <select id="kf" value={kind} onChange={(e) => setKind(e.target.value as "" | VsKind)}>
            <option value="">Todas ({games.length})</option>
            <option value="human">Con cámara ({nHuman})</option>
            <option value="cpu">Vs CPU ({nCpu})</option>
            <option value="local">Mismo PC ({nLocal})</option>
            <option value="online">Online ({nOnline})</option>
          </select>
        </div>
      )}
      {names.length > 0 && (
        <div className="row">
          <label className="muted small" htmlFor="opf">Apertura</label>
          <select id="opf" value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="">Todas ({games.length})</option>
            {names.map((n) => <option key={n} value={n}>{n} ({games.filter((g) => g.opening?.name === n).length})</option>)}
          </select>
        </div>
      )}
      <table className="games">
        <thead>
          <tr><th>Fecha</th><th>Jugadores</th><th>Apertura</th><th>Precisión</th><th>Jugadas</th><th>Resultado</th><th>Alertas</th><th /></tr>
        </thead>
        <tbody>
          {shown.map((g) => (
            <tr key={g.id} onClick={() => onOpen(g.id)} className="clickable">
              <td>{fmtDate(g.started_at)}</td>
              <td>
                {g.white} vs {g.black}
                <span className={`tag ${g.vs === "cpu" ? "cpu" : g.vs === "online" || g.vs === "local" ? "net" : "hum"}`} title={KIND_TITLE[g.vs ?? "human"]}>
                  {KIND_LABEL[g.vs ?? "human"]}</span>
                {g.ranked ? <span className="tag ranked" title={g.rating ? `ELO: ${g.white} ${fmtDelta(g.rating.white.delta)}, ${g.black} ${fmtDelta(g.rating.black.delta)}` : "Ranked"}>
                  Ranked{g.rating ? ` ${fmtDelta(g.rating.white.delta)} / ${fmtDelta(g.rating.black.delta)}` : ""}</span> : null}
                {g.clock ? <span className="muted small"> · ⏱ {clockLabel(g.clock)}</span> : null}</td>
              <td>{g.opening ? <><span className="eco">{g.opening.eco}</span> {g.opening.name}</> : <span className="muted">—</span>}</td>
              <td>{g.accuracy ? <span className="muted">⚪ {g.accuracy.white?.toFixed(0) ?? "—"} · ⚫ {g.accuracy.black?.toFixed(0) ?? "—"}</span> : <span className="muted">—</span>}</td>
              <td>{g.moves}</td>
              <td>{g.live ? <span className="tag">En curso</span> : resultText(g.result)}</td>
              <td>{(g.vs ?? "human") !== "human" ? <span className="muted">—</span> : g.alerts ? <span className="tag danger">{g.alerts}</span> : "0"}</td>
              <td>
                {!g.live && (
                  <button
                    className="ghost"
                    title="Borrar partida"
                    onClick={(e) => {
                      e.stopPropagation();
                      if (confirm("¿Borrar esta partida y sus capturas? No se puede deshacer."))
                        api(`/api/games/${g.id}`, "DELETE").then(load).catch((er) => setErr(er.message));
                    }}
                  >🗑</button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Replay({ id, onBack }: { id: string; onBack: () => void }) {
  const [game, setGame] = useState<Game | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [ply, setPly] = useState(0);
  const [auto, setAuto] = useState(false);
  const [snap, setSnap] = useState<string | null>(null); // nombre de captura mostrada
  const [flipped, setFlipped] = useState(false);
  const [showBest, setShowBest] = useState(false);
  const [an, setAn] = useState<{ state: string; done?: number; total?: number; error?: string } | null>(null);
  const total = game?.moves.length ?? 0;

  useEffect(() => {
    api<Game>(`/api/games/${id}`).then((g) => { setGame(g); setPly(g.moves.length); }).catch((e) => setErr(e.message));
  }, [id]);

  // progreso del análisis: se consulta mientras esté corriendo y, al terminar, se recarga la partida
  useEffect(() => {
    let timer: number | undefined;
    let stop = false;
    const tick = async () => {
      try {
        const st = await api<{ state: string; done?: number; total?: number; error?: string }>(`/api/games/${id}/analysis`);
        if (stop) return;
        setAn(st);
        if (st.state === "running") timer = window.setTimeout(tick, 800);
        else if (st.state === "done") api<Game>(`/api/games/${id}`).then((g) => !stop && setGame(g));
      } catch { /* sin estado */ }
    };
    tick();
    return () => { stop = true; window.clearTimeout(timer); };
  }, [id]);

  const startAnalysis = () => {
    setAn({ state: "running", done: 0, total: 1 });
    api(`/api/games/${id}/analyze`, "POST")
      .then(() => api<{ state: string }>(`/api/games/${id}/analysis`).then((st) => setAn(st)))
      .then(() => { const poll = async () => { const st = await api<{ state: string; done?: number; total?: number }>(`/api/games/${id}/analysis`); setAn(st); if (st.state === "running") window.setTimeout(poll, 800); else if (st.state === "done") api<Game>(`/api/games/${id}`).then(setGame); }; poll(); })
      .catch((e) => setAn({ state: "error", error: e.message }));
  };

  const go = useCallback((p: number) => { setPly(Math.max(0, Math.min(total, p))); setSnap(null); setShowBest(false); }, [total]);
  const goRef = useRef(go);
  goRef.current = go;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLElement && ["INPUT", "SELECT", "TEXTAREA"].includes(e.target.tagName)) return;
      if (e.key === "ArrowLeft") setPly((p) => Math.max(0, p - 1));
      else if (e.key === "ArrowRight") setPly((p) => Math.min(total, p + 1));
      else if (e.key === "Home") setPly(0);
      else if (e.key === "End") setPly(total);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [total]);

  useEffect(() => {
    if (!auto) return;
    const t = window.setInterval(() => setPly((p) => (p >= total ? (setAuto(false), p) : p + 1)), 1200);
    return () => window.clearInterval(t);
  }, [auto, total]);

  if (err) return <div className="card"><p className="err">{err}</p><button onClick={onBack}>Volver</button></div>;
  if (!game) return <p className="muted">Cargando…</p>;

  const cur = ply > 0 ? game.moves[ply - 1] : null;
  const analysis = game.analysis;
  const curAn = analysis && ply > 0 ? analysis.moves[ply - 1] : undefined;
  const poor = curAn && ["inaccuracy", "mistake", "blunder"].includes(curAn.class) && curAn.best_uci;
  const evalHere = analysis ? analysis.evals[ply] : cur?.eval;
  // relojes tras la jugada que se está viendo (en la posición inicial, el tiempo base): [arriba, abajo]
  const clockFaces = game.clock ? (() => {
    const times = cur?.clock ?? { white: game.clock.base, black: game.clock.base };
    const turn = ply % 2 === 0 ? "white" : "black";
    const face = (c: "white" | "black") => <ClockFace key={c} color={c} name={c === "white" ? game.white : game.black} ms={times[c] * 1000} active={turn === c && ply < total} />;
    return flipped ? [face("white"), face("black")] : [face("black"), face("white")];
  })() : null;
  // para ver «qué debió jugar» se muestra la posición anterior con la flecha de la mejor jugada
  const prevFen = ply > 1 ? game.moves[ply - 2].fen : START_FEN;
  const fen = showBest && poor ? prevFen : cur?.fen ?? START_FEN;
  const alertsHere = game.log.filter((e) => e.type === "alert" && e.ply === ply);
  const shownSnap = snap ?? `snap_${ply}.jpg`;
  const select = (e: LogEntry) => {
    if (e.ply !== undefined) setPly(Math.min(e.ply, total));
    setSnap(e.type === "alert" && e.snapshot ? e.snapshot : null);
  };
  const prevT = ply > 1 ? game.moves[ply - 2].t : 0;
  const opening = cur?.opening ?? null;

  return (
    <div className="live">
      <section className="left">
        <div className="row between">
          <button onClick={onBack}>← Partidas</button>
          <div className="row">
            <a className="btn" href={`/api/games/${game.id}/pgn`}>PGN</a>
            <button className="ghost" onClick={() => setFlipped((f) => !f)} title="Girar tablero">⇅</button>
          </div>
        </div>
        <div className="card boardcard">
          <div className="row between">
            <b>{game.white} vs {game.black}</b>
            <span>{resultText(game.result)}{game.termination ? ` · ${game.termination}` : ""}</span>
          </div>
          {game.ranked && (
            <p className="muted small">
              <span className="tag ranked">Ranked</span>{" "}
              {game.rating
                ? <>ELO: {game.white} {game.rating.white.before} → {game.rating.white.after} ({fmtDelta(game.rating.white.delta)}) · {game.black} {game.rating.black.before} → {game.rating.black.after} ({fmtDelta(game.rating.black.delta)})</>
                : "no cuenta para el ELO (sin resultado o jugadores sin registrar)"}
            </p>
          )}
          {opening && <OpeningChip opening={opening} />}
          {clockFaces?.[0]}
          <div className="boardwrap">
            {evalHere && <EvalBar ev={evalHere} />}
            <Board fen={fen} lastMove={showBest && poor ? null : cur?.uci} alertSquares={alertsHere.flatMap((a) => a.squares ?? [])}
                   flipped={flipped} arrow={showBest && poor ? curAn!.best_uci : null} />
          </div>
          {clockFaces?.[1]}
          <div className="controls">
            <button onClick={() => go(0)} disabled={ply === 0} title="Inicio">⏮</button>
            <button onClick={() => go(ply - 1)} disabled={ply === 0} title="Anterior (←)">◀</button>
            <button className="primary" onClick={() => { if (ply >= total) go(0); setAuto((a) => !a); }}>{auto ? "⏸" : "▶"}</button>
            <button onClick={() => go(ply + 1)} disabled={ply >= total} title="Siguiente (→)">▶|</button>
            <button onClick={() => go(total)} disabled={ply >= total} title="Final">⏭</button>
          </div>
          <input type="range" min={0} max={total} value={ply} onChange={(e) => go(Number(e.target.value))} className="slider" />
          <p className="muted small center">
            {cur ? `Jugada ${ply} de ${total}: ${cur.san_es} · ${fmtTime(cur.t - prevT)} de reflexión` : "Posición inicial"}
          </p>
        </div>
        <div className="card">
          <div className="row between">
            <h3>Análisis de Stockfish</h3>
            {analysis && <span className="muted small">{analysis.engine} · prof. {analysis.depth}</span>}
          </div>
          {analysis ? (
            <>
              <AccuracySummary analysis={analysis} white={game.white} black={game.black} />
              <EvalChart analysis={analysis} ply={ply} onSelect={go} />
              <p className="muted small">Gráfico de ventaja (arriba: negras · abajo: blancas). Pulsa para saltar a esa jugada. Rojo: error grave · naranja: error.</p>
              {curAn && (
                <div className={`verdict ${curAn.class}`}>
                  <b>{cur?.san_es}</b> · {CLASS_TEXT[curAn.class]}
                  {poor && (
                    <>
                      <span> — mejor era <b>{curAn.best_san_es}</b></span>
                      <button className="ghost" onClick={() => setShowBest((v) => !v)}>{showBest ? "Volver a la partida" : "Verlo en el tablero"}</button>
                    </>
                  )}
                </div>
              )}
            </>
          ) : an?.state === "running" ? (
            <>
              <div className="accbar"><div style={{ width: `${Math.round(((an.done ?? 0) / (an.total || 1)) * 100)}%` }} /></div>
              <p className="muted small"><span className="spinner" /> Analizando la partida… {an.done}/{an.total}</p>
            </>
          ) : (
            <>
              <p className="muted small">Esta partida aún no está analizada.</p>
              <button className="primary" onClick={startAnalysis} disabled={!total}>Analizar con Stockfish</button>
              {an?.state === "error" && <p className="err">{an.error}</p>}
            </>
          )}
        </div>
        {alertsHere.map((a, i) => (
          <div key={i} className={`banner ${a.severity}`}><strong>Alerta en esta posición</strong><span>{a.message}</span></div>
        ))}
        {(game.vs ?? "human") === "human" && <div className="card">
          <div className="row between">
            <h3>Lo que vio la cámara</h3>
            {snap && <button className="ghost" onClick={() => setSnap(null)}>Ver la jugada</button>}
          </div>
          <img key={shownSnap} className="snap" src={`/api/games/${game.id}/snap/${shownSnap}`} alt="Captura de la cámara"
               onError={(e) => ((e.target as HTMLImageElement).style.visibility = "hidden")}
               onLoad={(e) => ((e.target as HTMLImageElement).style.visibility = "visible")} />
        </div>}
      </section>
      <section className="right">
        <div className="card">
          <h3>Jugadas</h3>
          <MoveList moves={game.moves} selected={ply || undefined} onSelect={go} analysis={analysis} />
        </div>
        {(game.vs ?? "human") === "human" && <div className="card logcard">
          <h3>Registro</h3>
          <LogList log={game.log} onSelect={select} />
        </div>}
      </section>
    </div>
  );
}
