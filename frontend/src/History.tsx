import { useCallback, useEffect, useRef, useState } from "react";
import Board from "./Board";
import { AccuracySummary, ClockFace, EvalBar, EvalChart, LogList, MoveList, OpeningChip } from "./parts";
import { getLang, sanOf, t, tt } from "./i18n";
import { api, CLASS_TEXT, clockLabel, fmtDelta, fmtTime, resultText, START_FEN, type Game, type GameSummary, type LogEntry, type VsKind } from "./api";

function fmtDate(iso: string | null): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString(getLang() === "en" ? "en-US" : "es-CL", { dateStyle: "medium", timeStyle: "short" });
}

const KIND_LABEL: Record<string, string> = { human: t("Cámara"), cpu: t("Vs CPU"), local: t("Mismo PC"), online: t("Online") };
const KIND_TITLE: Record<string, string> = {
  human: t("Partida entre personas, con tablero físico"), cpu: t("Partida contra la CPU"),
  local: t("Partida entre dos personas en el mismo PC"), online: t("Partida online contra otra persona"),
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
  if (!games) return <p className="muted">{t("Cargando…")}</p>;
  if (!games.length) return <div className="card"><p className="muted">{t("Todavía no hay partidas guardadas. Inicia una desde «En vivo».")}</p></div>;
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
          <label className="muted small" htmlFor="kf">{t("Tipo")}</label>
          <select id="kf" value={kind} onChange={(e) => setKind(e.target.value as "" | VsKind)}>
            <option value="">{t("Todas ({n})", { n: games.length })}</option>
            <option value="human">{t("Con cámara ({n})", { n: nHuman })}</option>
            <option value="cpu">{t("Vs CPU ({n})", { n: nCpu })}</option>
            <option value="local">{t("Mismo PC ({n})", { n: nLocal })}</option>
            <option value="online">{t("Online ({n})", { n: nOnline })}</option>
          </select>
        </div>
      )}
      {names.length > 0 && (
        <div className="row">
          <label className="muted small" htmlFor="opf">{t("Apertura")}</label>
          <select id="opf" value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="">{t("Todas ({n})", { n: games.length })}</option>
            {names.map((n) => <option key={n} value={n}>{tt(n)} ({games.filter((g) => g.opening?.name === n).length})</option>)}
          </select>
        </div>
      )}
      <table className="games">
        <thead>
          <tr><th>{t("Fecha")}</th><th>{t("Jugadores")}</th><th>{t("Apertura")}</th><th>{t("Precisión")}</th><th>{t("Jugadas")}</th><th>{t("Resultado")}</th><th>{t("Alertas")}</th><th /></tr>
        </thead>
        <tbody>
          {shown.map((g) => (
            <tr key={g.id} onClick={() => onOpen(g.id)} className="clickable">
              <td>{fmtDate(g.started_at)}</td>
              <td>
                {tt(g.white)} {t("vs")} {tt(g.black)}
                <span className={`tag ${g.vs === "cpu" ? "cpu" : g.vs === "online" || g.vs === "local" ? "net" : "hum"}`} title={KIND_TITLE[g.vs ?? "human"]}>
                  {KIND_LABEL[g.vs ?? "human"]}</span>
                {g.ranked ? <span className="tag ranked" title={g.rating ? t("ELO: {w} {dw}, {b} {db}", { w: tt(g.white), dw: fmtDelta(g.rating.white.delta), b: tt(g.black), db: fmtDelta(g.rating.black.delta) }) : t("Ranked")}>
                  {t("Ranked")}{g.rating ? ` ${fmtDelta(g.rating.white.delta)} / ${fmtDelta(g.rating.black.delta)}` : ""}</span> : null}
                {g.clock ? <span className="muted small"> · ⏱ {clockLabel(g.clock)}</span> : null}</td>
              <td>{g.opening ? <><span className="eco">{g.opening.eco}</span> {tt(g.opening.name)}</> : <span className="muted">—</span>}</td>
              <td>{g.accuracy ? <span className="muted">⚪ {g.accuracy.white?.toFixed(0) ?? "—"} · ⚫ {g.accuracy.black?.toFixed(0) ?? "—"}</span> : <span className="muted">—</span>}</td>
              <td>{g.moves}</td>
              <td>{g.live ? <span className="tag">{t("En curso")}</span> : resultText(g.result)}</td>
              <td>{(g.vs ?? "human") !== "human" ? <span className="muted">—</span> : g.alerts ? <span className="tag danger">{g.alerts}</span> : "0"}</td>
              <td>
                {!g.live && (
                  <button
                    className="ghost"
                    title={t("Borrar partida")}
                    onClick={(e) => {
                      e.stopPropagation();
                      if (confirm(t("¿Borrar esta partida y sus capturas? No se puede deshacer.")))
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
    const iv = window.setInterval(() => setPly((p) => (p >= total ? (setAuto(false), p) : p + 1)), 1200);
    return () => window.clearInterval(iv);
  }, [auto, total]);

  if (err) return <div className="card"><p className="err">{err}</p><button onClick={onBack}>{t("Volver")}</button></div>;
  if (!game) return <p className="muted">{t("Cargando…")}</p>;

  const cur = ply > 0 ? game.moves[ply - 1] : null;
  const analysis = game.analysis;
  const curAn = analysis && ply > 0 ? analysis.moves[ply - 1] : undefined;
  const poor = curAn && ["inaccuracy", "mistake", "blunder"].includes(curAn.class) && curAn.best_uci;
  const evalHere = analysis ? analysis.evals[ply] : cur?.eval;
  // relojes tras la jugada que se está viendo (en la posición inicial, el tiempo base): [arriba, abajo]
  const clockFaces = game.clock ? (() => {
    const times = cur?.clock ?? { white: game.clock.base, black: game.clock.base };
    const turn = ply % 2 === 0 ? "white" : "black";
    const face = (c: "white" | "black") => <ClockFace key={c} color={c} name={c === "white" ? tt(game.white) : tt(game.black)} ms={times[c] * 1000} active={turn === c && ply < total} />;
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
          <button onClick={onBack}>{t("← Partidas")}</button>
          <div className="row">
            <a className="btn" href={`/api/games/${game.id}/pgn`}>PGN</a>
            <button className="ghost" onClick={() => setFlipped((f) => !f)} title={t("Girar tablero")}>⇅</button>
          </div>
        </div>
        <div className="card boardcard">
          <div className="row between">
            <b>{tt(game.white)} {t("vs")} {tt(game.black)}</b>
            <span>{resultText(game.result)}{game.termination ? ` · ${tt(game.termination)}` : ""}</span>
          </div>
          {game.ranked && (
            <p className="muted small">
              <span className="tag ranked">{t("Ranked")}</span>{" "}
              {game.rating
                ? <>{t("ELO:")} {tt(game.white)} {game.rating.white.before} → {game.rating.white.after} ({fmtDelta(game.rating.white.delta)}) · {tt(game.black)} {game.rating.black.before} → {game.rating.black.after} ({fmtDelta(game.rating.black.delta)})</>
                : t("no cuenta para el ELO (sin resultado o jugadores sin registrar)")}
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
            <button onClick={() => go(0)} disabled={ply === 0} title={t("Inicio|jugadas")}>⏮</button>
            <button onClick={() => go(ply - 1)} disabled={ply === 0} title={t("Anterior (←)")}>◀</button>
            <button className="primary" onClick={() => { if (ply >= total) go(0); setAuto((a) => !a); }}>{auto ? "⏸" : "▶"}</button>
            <button onClick={() => go(ply + 1)} disabled={ply >= total} title={t("Siguiente (→)")}>▶|</button>
            <button onClick={() => go(total)} disabled={ply >= total} title={t("Final|jugadas")}>⏭</button>
          </div>
          <input type="range" min={0} max={total} value={ply} onChange={(e) => go(Number(e.target.value))} className="slider" />
          <p className="muted small center">
            {cur ? t("Jugada {ply} de {total}: {san} · {time} de reflexión", { ply, total, san: sanOf(cur.san, cur.san_es), time: fmtTime(cur.t - prevT) }) : t("Posición inicial")}
          </p>
        </div>
        <div className="card">
          <div className="row between">
            <h3>{t("Análisis de Stockfish")}</h3>
            {analysis && <span className="muted small">{analysis.engine} · {t("prof.")} {analysis.depth}</span>}
          </div>
          {analysis ? (
            <>
              <AccuracySummary analysis={analysis} white={tt(game.white)} black={tt(game.black)} />
              <EvalChart analysis={analysis} ply={ply} onSelect={go} />
              <p className="muted small">{t("Gráfico de ventaja (arriba: negras · abajo: blancas). Pulsa para saltar a esa jugada. Rojo: error grave · naranja: error.")}</p>
              {curAn && (
                <div className={`verdict ${curAn.class}`}>
                  <b>{cur ? sanOf(cur.san, cur.san_es) : ""}</b> · {CLASS_TEXT[curAn.class]}
                  {poor && (
                    <>
                      <span> — {t("mejor era")} <b>{sanOf(curAn.best_san ?? curAn.best_san_es ?? "", curAn.best_san_es)}</b></span>
                      <button className="ghost" onClick={() => setShowBest((v) => !v)}>{showBest ? t("Volver a la partida") : t("Verlo en el tablero")}</button>
                    </>
                  )}
                </div>
              )}
            </>
          ) : an?.state === "running" ? (
            <>
              <div className="accbar"><div style={{ width: `${Math.round(((an.done ?? 0) / (an.total || 1)) * 100)}%` }} /></div>
              <p className="muted small"><span className="spinner" /> {t("Analizando la partida…")} {an.done}/{an.total}</p>
            </>
          ) : (
            <>
              <p className="muted small">{t("Esta partida aún no está analizada.")}</p>
              <button className="primary" onClick={startAnalysis} disabled={!total}>{t("Analizar con Stockfish")}</button>
              {an?.state === "error" && <p className="err">{tt(an.error)}</p>}
            </>
          )}
        </div>
        {alertsHere.map((a, i) => (
          <div key={i} className={`banner ${a.severity}`}><strong>{t("Alerta en esta posición")}</strong><span>{tt(a.message)}</span></div>
        ))}
        {(game.vs ?? "human") === "human" && <div className="card">
          <div className="row between">
            <h3>{t("Lo que vio la cámara")}</h3>
            {snap && <button className="ghost" onClick={() => setSnap(null)}>{t("Ver la jugada")}</button>}
          </div>
          <img key={shownSnap} className="snap" src={`/api/games/${game.id}/snap/${shownSnap}`} alt={t("Captura de la cámara")}
               onError={(e) => ((e.target as HTMLImageElement).style.visibility = "hidden")}
               onLoad={(e) => ((e.target as HTMLImageElement).style.visibility = "visible")} />
        </div>}
      </section>
      <section className="right">
        <div className="card">
          <h3>{t("Jugadas")}</h3>
          <MoveList moves={game.moves} selected={ply || undefined} onSelect={go} analysis={analysis} />
        </div>
        {(game.vs ?? "human") === "human" && <div className="card logcard">
          <h3>{t("Registro")}</h3>
          <LogList log={game.log} onSelect={select} />
        </div>}
      </section>
    </div>
  );
}
