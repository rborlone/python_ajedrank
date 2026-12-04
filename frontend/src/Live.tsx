import { useState } from "react";
import Board from "./Board";
import { AccuracySummary, CameraPanel, EvalBar, LogList, MoveList, OpeningChip } from "./parts";
import { api, resultText, START_FEN, useAsync, type Game, type Status } from "./api";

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
          <div className="boardwrap">
            {liveEval && <EvalBar ev={evalNow} />}
            <Board fen={fen} lastMove={last?.uci} alertSquares={alert?.squares} flipped={flipped} />
          </div>
          {game && (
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
                <input placeholder="Blancas (opcional)" value={white} onChange={(e) => setWhite(e.target.value)} />
                <input placeholder="Negras (opcional)" value={black} onChange={(e) => setBlack(e.target.value)} />
              </div>
              <button className="primary" disabled={busy || !camOk} onClick={() => run(() => api("/api/game/start", "POST", { white, black }))}>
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
                    onClick={() => run(() => api("/api/game/start", "POST", { white, black, force: true })).then(() => setError(null))}>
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
