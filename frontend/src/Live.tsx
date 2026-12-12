import { useCallback, useEffect, useState } from "react";
import Board from "./Board";
import { AccuracySummary, CameraPanel, ClockFace, EvalBar, LogList, MoveList, OpeningChip, useClockMs } from "./parts";
import { t, tt } from "./i18n";
import { api, fmtDelta, resultText, START_FEN, useAsync, type Game, type GameRating, type PlayerRow, type Status } from "./api";

const STATE_TEXT: Record<string, string> = {
  idle: t("Esperando…"),
  stable: t("Tablero quieto, esperando jugada"),
  moving: t("Movimiento detectado…"),
  occluded: t("Mano sobre el tablero…"),
  alert: t("Revisa el tablero"),
  over: t("Partida terminada"),
};

/** Convierte notación española (Cf3, Axb5, e8=D) a la inglesa que entiende el servidor. */
function esToSan(s: string): string {
  const x = s.trim();
  const map: Record<string, string> = { R: "K", D: "Q", T: "R", A: "B", C: "N" };
  if (/^[RDTAC]/.test(x)) return (map[x[0]] ?? x[0]) + x.slice(1).replace(/=([DTAC])/, (_, p) => "=" + map[p]);
  return x.replace(/=([DTAC])/, (_, p) => "=" + map[p]);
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

  if (!status) return <div className="card"><p>{connected ? t("Cargando…") : t("Conectando con el servidor…")}</p></div>;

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
  const nameOf = (c: "white" | "black") => (game ? (c === "white" ? tt(game.white) : tt(game.black)) : c === "white" ? t("Blancas") : t("Negras"));
  const top = flipped ? "white" : "black", bottom = flipped ? "black" : "white";
  const clockFace = (c: "white" | "black") =>
    clock ? <ClockFace color={c} name={nameOf(c)} ms={clockMs(c)} active={clock.running && clock.turn === c} paused={!clock.running && playing && !clock.flagged} /> : null;
  const evalNow = liveEval ? [...(game?.moves ?? [])].reverse().find((m) => m.eval)?.eval : undefined;

  return (
    <div className="live">
      <section className="left">
        {alert && (
          <div className={`banner ${alert.severity}`} role="alert">
            <strong>{alert.severity === "error" ? t("Jugada irregular") : t("Atención")}</strong>
            <span>{tt(alert.message)}</span>
            {playing && (
              <button className="ghost" onClick={() => run(() => api("/api/game/resync", "POST"))} disabled={busy}>
                {t("Aceptar la posición actual")}
              </button>
            )}
          </div>
        )}
        <div className="card boardcard">
          <div className="row between">
            <div className="turn">
              {playing && tr ? (
                <>
                  <span className={`dot ${tr.turn}`} /> {t("Turno de las")} <b>{tr.turn === "white" ? t("blancas") : t("negras")}</b>
                  {tr.check && <span className="tag danger">{t("¡Jaque!")}</span>}
                </>
              ) : finished && game ? (
                <b>{resultText(game.result)}</b>
              ) : (
                <span className="muted">{t("Sin partida")}</span>
              )}
            </div>
            <div className="row">
              {playing && tr && <span className={`chip ${tr.state}`}>{STATE_TEXT[tr.state]}</span>}
              <button className="ghost" onClick={() => setFlipped((f) => !f)} title={t("Girar tablero")}>⇅</button>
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
              <span>⚪ {tt(game.white)}</span>
              <span>⚫ {tt(game.black)}</span>
            </div>
          )}
        </div>
        <CameraPanel />
      </section>

      <section className="right">
        <div className="card">
          <h3>{t("Partida")}</h3>
          {!playing && !finished && (
            <>
              <div className="checks">
                <span className={camOk ? "ok" : "bad"}>{camOk ? "✔" : "✘"} {t("Cámara")} {status.camera.name ? `(${status.camera.name})` : ""}</span>
                <span className={status.board_detected ? "ok" : "bad"}>{status.board_detected ? "✔" : "✘"} {t("Tablero detectado")}</span>
              </div>
              {status.camera.error && <p className="err">{tt(status.camera.error)}</p>}
              <p className="muted small">{t("Coloca todas las piezas en la posición inicial, retira las manos del tablero y pulsa iniciar.")}</p>
              <div className="grid2">
                {(["white", "black"] as const).map((c) => {
                  const id = c === "white" ? whiteId : blackId;
                  const sel = known(id);
                  const guest = c === "white" ? white : black;
                  return (
                    <div key={c} className="pickcol">
                      <select value={sel ? id : ""} onChange={(e) => pick(c, e.target.value)} aria-label={c === "white" ? t("Jugador de las blancas") : t("Jugador de las negras")}>
                        <option value="">{c === "white" ? t("⚪ Blancas · invitado") : t("⚫ Negras · invitado")}</option>
                        {roster.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.rating})</option>)}
                      </select>
                      {!sel && (
                        <input placeholder={t("Nombre (opcional)")} value={guest} onChange={(e) => (c === "white" ? setWhite : setBlack)(e.target.value)} />
                      )}
                    </div>
                  );
                })}
              </div>
              {newPlayer === null ? (
                <button className="ghost addplayer" onClick={() => setNewPlayer("")}>{t("＋ Nuevo jugador")}</button>
              ) : (
                <form className="row" onSubmit={(e) => { e.preventDefault(); void addPlayer(); }}>
                  <input autoFocus placeholder={t("Nombre del jugador")} value={newPlayer} maxLength={30} onChange={(e) => setNewPlayer(e.target.value)} />
                  <button disabled={busy || !newPlayer.trim()}>{t("Añadir")}</button>
                  <button type="button" className="ghost" onClick={() => setNewPlayer(null)}>{t("Cancelar")}</button>
                </form>
              )}
              <label className={`switch ${canRank ? "" : "off"}`} title={canRank ? "" : t("Elige dos jugadores registrados distintos")}>
                <input type="checkbox" checked={ranked && canRank} disabled={!canRank}
                       onChange={(e) => { setRanked(e.target.checked); localStorage.setItem("ranked", e.target.checked ? "on" : "off"); }} />
                <span>{t("Partida ranked")} <span className="muted small">{canRank ? t("(mueve el ELO)") : t("(necesita dos jugadores registrados)")}</span></span>
              </label>
              <div className="row tcrow">
                <label className="muted small" htmlFor="tc">{t("Reloj")}</label>
                <select id="tc" value={tc} onChange={(e) => { setTc(e.target.value); localStorage.setItem("tc", e.target.value); }}>
                  <option value="none">{t("Sin reloj")}</option>
                  <option value="1+0">1 + 0 · {t("Bala")}</option><option value="3+0">3 + 0 · {t("Blitz")}</option><option value="3+2">3 + 2 · {t("Blitz")}</option>
                  <option value="5+0">5 + 0 · {t("Blitz")}</option><option value="5+3">5 + 3 · {t("Blitz")}</option>
                  <option value="10+0">10 + 0 · {t("Rápida")}</option><option value="10+5">10 + 5 · {t("Rápida")}</option>
                  <option value="15+10">15 + 10 · {t("Rápida")}</option><option value="30+0">30 + 0 · {t("Clásica")}</option><option value="60+0">60 + 0 · {t("Clásica")}</option>
                  <option value="custom">{t("Personalizado…")}</option>
                </select>
                {tc === "custom" && (
                  <>
                    <input className="tcnum" inputMode="decimal" value={customMin} onChange={(e) => setCustomMin(e.target.value)} aria-label={t("Minutos")} title={t("Minutos por bando")} />
                    <span className="muted small">{t("min +")}</span>
                    <input className="tcnum" inputMode="numeric" value={customInc} onChange={(e) => setCustomInc(e.target.value)} aria-label={t("Incremento")} title={t("Segundos de incremento por jugada")} />
                    <span className="muted small">{t("s")}</span>
                  </>
                )}
              </div>
              <button className="primary" disabled={busy || !camOk} onClick={() => run(() => api("/api/game/start", "POST", startBody()))}>
                {busy ? t("Calibrando…") : t("Iniciar partida")}
              </button>
              <div className="row between">
                <span className="muted small">
                  {t("Lente:")} {status.lens.k1 ? t("corregida (k={k})", { k: status.lens.k1.toFixed(2) }) : t("sin corrección")}
                </span>
                <span className="row">
                  <button className="ghost" disabled={busy || !camOk || !status.board_detected}
                          title={t("Con el tablero a la vista y sin manos, mide si la imagen sale curva y la corrige")}
                          onClick={() => run(() => api<{ curved: boolean; k1: number; error_before: number; error_after: number }>("/api/camera/calibrate", "POST"))
                            .then((r) => r && setLensMsg(r.curved
                              ? t("Había curvatura: corregida. Error de los bordes {a} → {b} px.", { a: r.error_before, b: r.error_after })
                              : t("No hay curvatura apreciable (error de los bordes {a} px). No se corrige nada.", { a: r.error_before })))}>
                    {t("Calibrar lente")}
                  </button>
                  {status.lens.k1 !== 0 && (
                    <button className="ghost" disabled={busy}
                            onClick={() => run(() => api("/api/camera/lens/reset", "POST")).then(() => setLensMsg(t("Corrección quitada.")))}>
                      {t("Quitar")}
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
                <button onClick={() => run(() => api("/api/game/undo", "POST"))} disabled={busy || !game?.moves.length}>{t("↶ Deshacer jugada")}</button>
                <button onClick={() => run(() => api("/api/game/resync", "POST"))} disabled={busy}>{t("⟳ Re-sincronizar")}</button>
              </div>
              {clock && (
                <button onClick={() => run(() => api("/api/game/clock", "POST", { paused: clock.running }))} disabled={busy}>
                  {clock.running ? t("Pausar reloj") : t("Reanudar reloj")}
                </button>
              )}
              {last?.promotion_assumed && (
                <div className="promo">
                  <span>{t("Promoción: se asumió dama. Cambiar a:")}</span>
                  {[["r", t("Torre")], ["b", t("Alfil")], ["n", t("Caballo")]].map(([p, n]) => (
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
                <input placeholder={t("Jugada manual: Cf3, e4, O-O, e2e4")} value={manual} onChange={(e) => setManual(e.target.value)} />
                <button disabled={busy}>{t("Aplicar")}</button>
              </form>
              <label className={`switch ${status.engine.available ? "" : "off"}`} title={status.engine.available ? "" : t("Stockfish no está instalado")}>
                <input type="checkbox" checked={liveEval} disabled={busy || !status.engine.available}
                       onChange={(e) => run(() => api("/api/engine/live", "POST", { enabled: e.target.checked }))} />
                <span>{t("Evaluación en vivo (Stockfish)")}</span>
              </label>
              <div className="row end">
                <select value={result} onChange={(e) => setResult(e.target.value)}>
                  <option value="*">{t("Sin resultado")}</option>
                  <option value="1-0">{t("Ganan blancas")}</option>
                  <option value="0-1">{t("Ganan negras")}</option>
                  <option value="1/2-1/2">{t("Tablas")}</option>
                </select>
                <button className="danger" disabled={busy} onClick={() => run(() => api("/api/game/end", "POST", { result }))}>{t("Terminar partida")}</button>
              </div>
            </>
          )}
          {finished && game && (
            <>
              <p>
                <b>{resultText(game.result)}</b>
                {game.termination ? ` — ${tt(game.termination)}` : ""}
              </p>
              {game.ranked && (
                game.result === "*" ? <p className="muted small">{t("Partida ranked sin resultado: no cambia el ELO.")}</p>
                : rating ? (
                  <div className="ratingchg">
                    {(["white", "black"] as const).map((c) => (
                      <div key={c}>
                        <span className="muted small">{c === "white" ? "⚪" : "⚫"} {c === "white" ? tt(game.white) : tt(game.black)}</span>
                        <b>{rating[c].before} → {rating[c].after}</b>
                        <span className={`tag ${rating[c].delta >= 0 ? "good" : "danger"}`}>{fmtDelta(rating[c].delta)}</span>
                      </div>
                    ))}
                  </div>
                ) : null
              )}
              {game.analysis ? (
                <AccuracySummary analysis={game.analysis} white={tt(game.white)} black={tt(game.black)} />
              ) : status.engine.available && game.moves.length > 0 ? (
                <p className="muted small"><span className="spinner" /> {t("Analizando la partida con Stockfish…")}</p>
              ) : null}
              <div className="row">
                <button className="primary" onClick={() => run(() => api("/api/game/reset", "POST")).then(() => setError(null))}>{t("Nueva partida")}</button>
                <a className="btn" href={`/api/games/${game.id}/pgn`}>{t("Descargar PGN")}</a>
              </div>
            </>
          )}
          {error && <p className="err">{error}</p>}
          {error?.startsWith(t("Tablero desordenado")) && (
            <button className="ghost" disabled={busy}
                    onClick={() => run(() => api("/api/game/start", "POST", { ...startBody(), force: true })).then(() => setError(null))}>
              {t("Iniciar de todos modos")}
            </button>
          )}
          {status.warnings.map((w) => (
            <p key={w} className="warn">{tt(w)}</p>
          ))}
        </div>

        <div className="card">
          <h3>{t("Jugadas")}</h3>
          <MoveList moves={game?.moves ?? []} selected={last?.ply} analysis={game?.analysis} />
        </div>

        <div className="card logcard">
          <h3>{t("Registro")}</h3>
          <LogList log={game?.log ?? []} follow />
        </div>
      </section>
    </div>
  );
}
