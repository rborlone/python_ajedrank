import { useCallback, useEffect, useState } from "react";
import Board from "./Board";
import { AccuracySummary, CameraPanel, ClockFace, EvalBar, LogList, MoveList, OpeningChip, useClockMs } from "./parts";
import { api, fmtDelta, resultText, START_FEN, useAsync, type Game, type GameRating, type PlayerRow, type Status } from "./api";

const STATE_TEXT: Record<string, string> = {
  idle: "Esperando…",
  stable: "Tablero quieto, esperando jugada",
  moving: "Movimiento detectado…",
  occluded: "Mano sobre el tablero…",
  alert: "Revisa el tablero",
  over: "Partida terminada",
};

/** Convierte notación española (Cf3, Axb5, e8=D) a la inglesa que entiende el servidor. */
function esToSan(s: string): string {
  const t = s.trim();
  const map: Record<string, string> = { R: "K", D: "Q", T: "R", A: "B", C: "N" };
  if (/^[RDTAC]/.test(t)) return (map[t[0]] ?? t[0]) + t.slice(1).replace(/=([DTAC])/, (_, p) => "=" + map[p]);
  return t.replace(/=([DTAC])/, (_, p) => "=" + map[p]);
}

export default function Live({ status, game, connected }: { status: Status | null; game: Game | null; connected: boolean }) {
  const { busy, error, run, setError } = useAsync();
  const [lensMsg, setLensMsg] = useState<string | null>(null);
  const [white, setWhite] = useState("");
  const [black, setBlack] = useState("");
  const [result, setResult] = useState("*");
  const [manual, setManual] = useState("");
  const [flipped, setFlipped] = useState(false);
  const [tc, setTc] = useState(() => localStorage.getItem("tc") || "none");
  const [customMin, setCustomMin] = useState("5");
  const [customInc, setCustomInc] = useState("0");
  const clockMs = useClockMs(status?.clock);
  const [roster, setRoster] = useState<PlayerRow[]>([]);
  const [whiteId, setWhiteId] = useState(() => localStorage.getItem("whiteId") || "");
  const [blackId, setBlackId] = useState(() => localStorage.getItem("blackId") || "");
  const [ranked, setRanked] = useState(() => localStorage.getItem("ranked") === "on");
  const [newPlayer, setNewPlayer] = useState<string | null>(null);
  const [rating, setRating] = useState<GameRating | null>(null);
  const loadRoster = useCallback(() => {
    api<{ players: PlayerRow[] }>("/api/players").then((r) => setRoster(r.players)).catch(() => undefined);
  }, []);
  const idle = status?.mode === "idle";
  useEffect(() => { if (idle) loadRoster(); }, [idle, loadRoster]);
  // al terminar una partida ranked, el servidor ya sabe cuánto cambió el ELO
  const finishedId = status?.mode === "finished" ? game?.id : undefined;
  const finishedRanked = !!game?.ranked;
  useEffect(() => {
    setRating(null);
    if (finishedId && finishedRanked) api<Game>(`/api/games/${finishedId}`).then((g) => setRating(g.rating ?? null)).catch(() => undefined);
  }, [finishedId, finishedRanked]);

  if (!status) return <div className="card"><p>{connected ? "Cargando…" : "Conectando con el servidor…"}</p></div>;

  const tr = status.tracker;
  const playing = status.mode === "playing";
  const finished = status.mode === "finished";
  const last = game?.moves[game.moves.length - 1];
  const fen = tr?.fen ?? START_FEN;
  const alert = tr?.alert ?? null;
  const camOk = status.camera.connected;
  const opening = last?.opening ?? game?.opening ?? null;
  const liveEval = status.engine.live_eval;
  // última evaluación disponible: así la barra no parpadea mientras Stockfish calcula la jugada nueva
  const clock = status.clock;
  const clockPayload = (): { minutes: number; increment: number } | undefined => {
    if (tc === "none") return undefined;
    if (tc === "custom") return { minutes: Number(customMin.replace(",", ".")) || 0, increment: Number(customInc) || 0 };
    const [m, i] = tc.split("+").map(Number);
    return { minutes: m, increment: i };
  };
  const known = (id: string) => roster.find((p) => p.id === id);
  const whiteP = known(whiteId), blackP = known(blackId);
  const canRank = !!whiteP && !!blackP && whiteP.id !== blackP.id;
  const startBody = () => ({
    white, black, clock: clockPayload(),
    white_id: whiteP?.id, black_id: blackP?.id, ranked: ranked && canRank,
  });
  const pick = (color: "white" | "black", id: string) => {
    (color === "white" ? setWhiteId : setBlackId)(id);
    localStorage.setItem(color === "white" ? "whiteId" : "blackId", id);
  };
  const addPlayer = async () => {
    const name = (newPlayer ?? "").trim();
    if (!name) return;
    const p = await run(() => api<PlayerRow>("/api/players", "POST", { name }));
    if (p) { setNewPlayer(null); loadRoster(); if (!whiteId) pick("white", p.id); else if (!blackId) pick("black", p.id); }
  };
  const nameOf = (c: "white" | "black") => (game ? (c === "white" ? game.white : game.black) : c === "white" ? "Blancas" : "Negras");
  const top = flipped ? "white" : "black", bottom = flipped ? "black" : "white";
  const clockFace = (c: "white" | "black") =>
    clock ? <ClockFace color={c} name={nameOf(c)} ms={clockMs(c)} active={clock.running && clock.turn === c} paused={!clock.running && playing && !clock.flagged} /> : null;
  const evalNow = liveEval ? [...(game?.moves ?? [])].reverse().find((m) => m.eval)?.eval : undefined;

  return (
    <div className="live">
      <section className="left">
        {alert && (
          <div className={`banner ${alert.severity}`} role="alert">
            <strong>{alert.severity === "error" ? "Jugada irregular" : "Atención"}</strong>
            <span>{alert.message}</span>
            {playing && (
              <button className="ghost" onClick={() => run(() => api("/api/game/resync", "POST"))} disabled={busy}>
                Aceptar la posición actual
              </button>
            )}
          </div>
        )}
        <div className="card boardcard">
          <div className="row between">
            <div className="turn">
              {playing && tr ? (
                <>
                  <span className={`dot ${tr.turn}`} /> Turno de las <b>{tr.turn === "white" ? "blancas" : "negras"}</b>
                  {tr.check && <span className="tag danger">¡Jaque!</span>}
                </>
              ) : finished && game ? (
                <b>{resultText(game.result)}</b>
              ) : (
                <span className="muted">Sin partida</span>
              )}
            </div>
            <div className="row">
              {playing && tr && <span className={`chip ${tr.state}`}>{STATE_TEXT[tr.state]}</span>}
              <button className="ghost" onClick={() => setFlipped((f) => !f)} title="Girar tablero">⇅</button>
            </div>
          </div>
          {opening && <OpeningChip opening={opening} />}
          {clockFace(top)}
          <div className="boardwrap">
            {liveEval && <EvalBar ev={evalNow} />}
            <Board fen={fen} lastMove={last?.uci} alertSquares={alert?.squares} flipped={flipped} />
          </div>
          {clockFace(bottom)}
          {game && !clock && (
            <div className="players">
              <span>⚪ {game.white}</span>
              <span>⚫ {game.black}</span>
            </div>
          )}
        </div>
        <CameraPanel />
      </section>

      <section className="right">
        <div className="card">
          <h3>Partida</h3>
          {!playing && !finished && (
            <>
              <div className="checks">
                <span className={camOk ? "ok" : "bad"}>{camOk ? "✔" : "✘"} Cámara {status.camera.name ? `(${status.camera.name})` : ""}</span>
                <span className={status.board_detected ? "ok" : "bad"}>{status.board_detected ? "✔" : "✘"} Tablero detectado</span>
              </div>
              {status.camera.error && <p className="err">{status.camera.error}</p>}
              <p className="muted small">Coloca todas las piezas en la posición inicial, retira las manos del tablero y pulsa iniciar.</p>
              <div className="grid2">
                {(["white", "black"] as const).map((c) => {
                  const id = c === "white" ? whiteId : blackId;
                  const sel = known(id);
                  const guest = c === "white" ? white : black;
                  return (
                    <div key={c} className="pickcol">
                      <select value={sel ? id : ""} onChange={(e) => pick(c, e.target.value)} aria-label={c === "white" ? "Jugador de las blancas" : "Jugador de las negras"}>
                        <option value="">{c === "white" ? "⚪ Blancas · invitado" : "⚫ Negras · invitado"}</option>
                        {roster.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.rating})</option>)}
                      </select>
                      {!sel && (
                        <input placeholder="Nombre (opcional)" value={guest} onChange={(e) => (c === "white" ? setWhite : setBlack)(e.target.value)} />
                      )}
                    </div>
                  );
                })}
              </div>
              {newPlayer === null ? (
                <button className="ghost addplayer" onClick={() => setNewPlayer("")}>＋ Nuevo jugador</button>
              ) : (
                <form className="row" onSubmit={(e) => { e.preventDefault(); void addPlayer(); }}>
                  <input autoFocus placeholder="Nombre del jugador" value={newPlayer} maxLength={30} onChange={(e) => setNewPlayer(e.target.value)} />
                  <button disabled={busy || !newPlayer.trim()}>Añadir</button>
                  <button type="button" className="ghost" onClick={() => setNewPlayer(null)}>Cancelar</button>
                </form>
              )}
              <label className={`switch ${canRank ? "" : "off"}`} title={canRank ? "" : "Elige dos jugadores registrados distintos"}>
                <input type="checkbox" checked={ranked && canRank} disabled={!canRank}
                       onChange={(e) => { setRanked(e.target.checked); localStorage.setItem("ranked", e.target.checked ? "on" : "off"); }} />
                <span>Partida ranked <span className="muted small">{canRank ? "(mueve el ELO)" : "(necesita dos jugadores registrados)"}</span></span>
              </label>
              <div className="row tcrow">
                <label className="muted small" htmlFor="tc">Reloj</label>
                <select id="tc" value={tc} onChange={(e) => { setTc(e.target.value); localStorage.setItem("tc", e.target.value); }}>
                  <option value="none">Sin reloj</option>
                  <option value="1+0">1 + 0 · Bala</option><option value="3+0">3 + 0 · Blitz</option><option value="3+2">3 + 2 · Blitz</option>
                  <option value="5+0">5 + 0 · Blitz</option><option value="5+3">5 + 3 · Blitz</option>
                  <option value="10+0">10 + 0 · Rápida</option><option value="10+5">10 + 5 · Rápida</option>
                  <option value="15+10">15 + 10 · Rápida</option><option value="30+0">30 + 0 · Clásica</option><option value="60+0">60 + 0 · Clásica</option>
                  <option value="custom">Personalizado…</option>
                </select>
                {tc === "custom" && (
                  <>
                    <input className="tcnum" inputMode="decimal" value={customMin} onChange={(e) => setCustomMin(e.target.value)} aria-label="Minutos" title="Minutos por bando" />
                    <span className="muted small">min +</span>
                    <input className="tcnum" inputMode="numeric" value={customInc} onChange={(e) => setCustomInc(e.target.value)} aria-label="Incremento" title="Segundos de incremento por jugada" />
                    <span className="muted small">s</span>
                  </>
                )}
              </div>
              <button className="primary" disabled={busy || !camOk} onClick={() => run(() => api("/api/game/start", "POST", startBody()))}>
                {busy ? "Calibrando…" : "Iniciar partida"}
              </button>
              <div className="row between">
                <span className="muted small">
                  Lente: {status.lens.k1 ? `corregida (k=${status.lens.k1.toFixed(2)})` : "sin corrección"}
                </span>
                <span className="row">
                  <button className="ghost" disabled={busy || !camOk || !status.board_detected}
                          title="Con el tablero a la vista y sin manos, mide si la imagen sale curva y la corrige"
                          onClick={() => run(() => api<{ curved: boolean; k1: number; error_before: number; error_after: number }>("/api/camera/calibrate", "POST"))
                            .then((r) => r && setLensMsg(r.curved
                              ? `Había curvatura: corregida. Error de los bordes ${r.error_before} → ${r.error_after} px.`
                              : `No hay curvatura apreciable (error de los bordes ${r.error_before} px). No se corrige nada.`))}>
                    Calibrar lente
                  </button>
                  {status.lens.k1 !== 0 && (
                    <button className="ghost" disabled={busy}
                            onClick={() => run(() => api("/api/camera/lens/reset", "POST")).then(() => setLensMsg("Corrección quitada."))}>
                      Quitar
                    </button>
                  )}
                </span>
              </div>
              {lensMsg && <p className="muted small">{lensMsg}</p>}
            </>
          )}
          {playing && (
            <>
              <div className="grid2">
                <button onClick={() => run(() => api("/api/game/undo", "POST"))} disabled={busy || !game?.moves.length}>↶ Deshacer jugada</button>
                <button onClick={() => run(() => api("/api/game/resync", "POST"))} disabled={busy}>⟳ Re-sincronizar</button>
              </div>
              {clock && (
                <button onClick={() => run(() => api("/api/game/clock", "POST", { paused: clock.running }))} disabled={busy}>
                  {clock.running ? "Pausar reloj" : "Reanudar reloj"}
                </button>
              )}
              {last?.promotion_assumed && (
                <div className="promo">
                  <span>Promoción: se asumió dama. Cambiar a:</span>
                  {[["r", "Torre"], ["b", "Alfil"], ["n", "Caballo"]].map(([p, n]) => (
                    <button key={p} className="ghost" onClick={() => run(() => api("/api/game/promotion", "POST", { piece: p }))}>{n}</button>
                  ))}
                </div>
              )}
              <form
                className="row"
                onSubmit={async (e) => {
                  e.preventDefault();
                  if (!manual.trim()) return;
                  const ok = await run(() => api("/api/game/move", "POST", { move: esToSan(manual) }));
                  if (ok) setManual("");
                }}
              >
                <input placeholder="Jugada manual: Cf3, e4, O-O, e2e4" value={manual} onChange={(e) => setManual(e.target.value)} />
                <button disabled={busy}>Aplicar</button>
              </form>
              <label className={`switch ${status.engine.available ? "" : "off"}`} title={status.engine.available ? "" : "Stockfish no está instalado"}>
                <input type="checkbox" checked={liveEval} disabled={busy || !status.engine.available}
                       onChange={(e) => run(() => api("/api/engine/live", "POST", { enabled: e.target.checked }))} />
                <span>Evaluación en vivo (Stockfish)</span>
              </label>
              <div className="row end">
                <select value={result} onChange={(e) => setResult(e.target.value)}>
                  <option value="*">Sin resultado</option>
                  <option value="1-0">Ganan blancas</option>
                  <option value="0-1">Ganan negras</option>
                  <option value="1/2-1/2">Tablas</option>
                </select>
                <button className="danger" disabled={busy} onClick={() => run(() => api("/api/game/end", "POST", { result }))}>Terminar partida</button>
              </div>
            </>
          )}
          {finished && game && (
            <>
              <p>
                <b>{resultText(game.result)}</b>
                {game.termination ? ` — ${game.termination}` : ""}
              </p>
              {game.ranked && (
                game.result === "*" ? <p className="muted small">Partida ranked sin resultado: no cambia el ELO.</p>
                : rating ? (
                  <div className="ratingchg">
                    {(["white", "black"] as const).map((c) => (
                      <div key={c}>
                        <span className="muted small">{c === "white" ? "⚪" : "⚫"} {c === "white" ? game.white : game.black}</span>
                        <b>{rating[c].before} → {rating[c].after}</b>
                        <span className={`tag ${rating[c].delta >= 0 ? "good" : "danger"}`}>{fmtDelta(rating[c].delta)}</span>
                      </div>
                    ))}
                  </div>
                ) : null
              )}
              {game.analysis ? (
                <AccuracySummary analysis={game.analysis} white={game.white} black={game.black} />
              ) : status.engine.available && game.moves.length > 0 ? (
                <p className="muted small"><span className="spinner" /> Analizando la partida con Stockfish…</p>
              ) : null}
              <div className="row">
                <button className="primary" onClick={() => run(() => api("/api/game/reset", "POST")).then(() => setError(null))}>Nueva partida</button>
                <a className="btn" href={`/api/games/${game.id}/pgn`}>Descargar PGN</a>
              </div>
            </>
          )}
          {error && <p className="err">{error}</p>}
          {error?.startsWith("Tablero desordenado") && (
            <button className="ghost" disabled={busy}
                    onClick={() => run(() => api("/api/game/start", "POST", { ...startBody(), force: true })).then(() => setError(null))}>
              Iniciar de todos modos
            </button>
          )}
          {status.warnings.map((w) => (
            <p key={w} className="warn">{w}</p>
          ))}
        </div>

        <div className="card">
          <h3>Jugadas</h3>
          <MoveList moves={game?.moves ?? []} selected={last?.ply} analysis={game?.analysis} />
        </div>

        <div className="card logcard">
          <h3>Registro</h3>
          <LogList log={game?.log ?? []} follow />
        </div>
      </section>
    </div>
  );
}
