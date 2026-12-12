import { useCallback, useEffect, useRef, useState } from "react";
import PlayBoard from "./PlayBoard";
import Icon from "./icons";
import { ClockFace } from "./parts";
import { api, clockText, resultText, useAsync, vsTokens, type Color, type MatchState } from "./api";

/** Estado de una partida en tiempo real (WebSocket; si se corta, reintenta y mientras tanto consulta cada 2 s). */
export function useMatch(id: string, token: string | null) {
  const [s, setS] = useState<MatchState | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [recvAt, setRecvAt] = useState(0);
  const apply = useCallback((st: MatchState) => { setS(st); setRecvAt(performance.now()); setErr(null); }, []);
  const tokenQ = token ? `?token=${encodeURIComponent(token)}` : "";

  useEffect(() => {
    let ws: WebSocket | null = null, timer: number | undefined, poll: number | undefined, closed = false, retry = 0;
    const connect = () => {
      const proto = location.protocol === "https:" ? "wss" : "ws";
      ws = new WebSocket(`${proto}://${location.host}/api/online/ws/${encodeURIComponent(id)}${tokenQ}`);
      ws.onmessage = (e) => {
        const d = JSON.parse(e.data);
        if (d.error) setErr(d.error); else { retry = 0; apply(d as MatchState); }
      };
      ws.onclose = () => { if (!closed) timer = window.setTimeout(connect, Math.min(5000, 500 * 2 ** retry++)); };
    };
    connect();
    poll = window.setInterval(() => {
      if (ws?.readyState === WebSocket.OPEN) return;
      api<MatchState>(`/api/online/${encodeURIComponent(id)}${tokenQ}`).then(apply).catch((e) => setErr(String(e.message ?? e)));
    }, 2000);
    return () => { closed = true; clearTimeout(timer); clearInterval(poll); ws?.close(); };
  }, [id, tokenQ, apply]);

  return { s, err, recvAt, apply };
}

function useNow(active: boolean) {
  const [, setN] = useState(0);
  useEffect(() => {
    if (!active) return;
    const t = window.setInterval(() => setN((n) => n + 1), 200);
    return () => clearInterval(t);
  }, [active]);
  return performance.now();
}

function copy(text: string) { void navigator.clipboard?.writeText(text); }

export default function Match({ id, publicBase, go, onOpenGame, onBack }: {
  id: string; publicBase: string; go: (hash: string) => void; onOpenGame?: (id: string) => void; onBack: () => void;
}) {
  const token = vsTokens.get(id);
  const { s, err, recvAt, apply } = useMatch(id, token);
  const { busy, error, run, setError } = useAsync();
  const [flip, setFlip] = useState(false);
  const live = !!s?.clock?.running;
  const now = useNow(live);
  const lastOver = useRef(false);
  useEffect(() => { if (s?.over && !lastOver.current) setError(null); lastOver.current = !!s?.over; }, [s?.over, setError]);

  if (err && !s) return <div className="card"><p className="err">{err}</p><button onClick={onBack}>Volver</button></div>;
  if (!s) return <p className="muted">Conectando con la partida…</p>;

  const post = (what: string, body: object = {}) => run(() => api<MatchState>(`/api/online/${id}/${what}`, "POST", { token, ...body }));
  const act = (what: string, body: object = {}) => { void post(what, body).then((st) => st && apply(st)); };
  const mine = s.you && s.you !== "both" ? s.you : null;
  const local = s.you === "both";
  const baseBottom: Color = local ? "white" : (mine ?? "white");
  const bottom: Color = flip ? (baseBottom === "white" ? "black" : "white") : baseBottom;
  const top: Color = bottom === "white" ? "black" : "white";
  const goNext = () => { void post("next").then((st) => { if (st && token) { vsTokens.set(st.id, token); go(`#/versus/m/${st.id}`); } }); };
  const playing = s.status === "active" && !s.over;
  const myTurn = playing && (local || mine === s.turn);
  const ms = (c: Color): number | null => {
    if (!s.clock) return null;
    const base = c === "white" ? s.clock.white_ms : s.clock.black_ms;
    return Math.max(0, base - (s.clock.running && s.clock.turn === c ? now - recvAt : 0));
  };
  const face = (c: Color) => {
    const p = s.players[c];
    const name = p?.name ?? "Esperando rival…";
    const clk = s.clock ? <ClockFace color={c} name={name} ms={ms(c)} active={!!s.clock.running && s.clock.turn === c} /> : null;
    return clk ?? <div className="pstrip"><span className="who"><i className={`dot ${c}`} />{name}</span>{playing && s.turn === c && <span className="tag good">su turno</span>}</div>;
  };
  const link = `${publicBase}/#/versus/join/${s.code}`;

  // ---- sala de espera
  if (s.status === "open") {
    return (
      <div className="card waiting">
        <h3>Esperando a tu rival</h3>
        <p className="muted">Comparte el enlace o el código. La partida empieza cuando alguien acepte.</p>
        <div className="codebig" aria-label="Código de la partida">{s.code}</div>
        <div className="row wrap">
          <input readOnly value={link} onFocus={(e) => e.target.select()} aria-label="Enlace de la partida" style={{ flex: 1, minWidth: 220 }} />
          <button onClick={() => copy(link)}><Icon name="copy" size={16} /> Copiar enlace</button>
          <button onClick={() => copy(s.code)}>Copiar código</button>
        </div>
        <p className="muted small">
          Juegas con {s.host_color === "white" ? "blancas" : "negras"} · {clockText(s.clock_cfg)} · {s.ranked ? "ranked" : "amistosa"}
          {s.series.best_of > 1 && ` · mejor de ${s.series.best_of}`}{s.public && " · visible en el lobby"}{s.to && " · desafío directo"}
        </p>
        {error && <p className="err">{error}</p>}
        <div className="row">
          <button onClick={() => { void post("cancel").then((st) => { if (st) onBack(); }); }} disabled={busy}>Cancelar desafío</button>
          <button className="ghost" onClick={onBack}>Seguir navegando</button>
        </div>
      </div>
    );
  }
  if (s.status === "cancelled") {
    return <div className="card"><p>Esta partida fue cancelada.</p><button onClick={onBack}>Volver</button></div>;
  }

  const rows: { n: number; w?: MatchState["moves"][0]; b?: MatchState["moves"][0] }[] = [];
  for (const m of s.moves) {
    if (m.color === "white") rows.push({ n: rows.length + 1, w: m });
    else if (rows.length && !rows[rows.length - 1].b) rows[rows.length - 1].b = m;
    else rows.push({ n: rows.length + 1, b: m });
  }
  const winnerName = s.result === "1-0" ? s.players.white?.name : s.result === "0-1" ? s.players.black?.name : null;
  const headline = s.over
    ? s.result === "1/2-1/2" ? `Tablas (${s.termination})` : `Ganó ${winnerName} (${s.termination})`
    : myTurn ? (local ? `Juegan las ${s.turn === "white" ? "blancas" : "negras"}` : "Tu turno") : mine ? "Turno del rival" : `Juegan las ${s.turn === "white" ? "blancas" : "negras"}`;
  const offer = s.draw_offer;
  const offerForMe = offer && (local || mine === (offer === "white" ? "black" : "white"));
  const sr = s.series;
  const nextLabel = sr.over ? "Revancha (nuevo match)" : `Siguiente partida (${sr.game + 1}/${sr.best_of})`;
  const ranksNote = s.ranked && s.over && !!s.moves.length;

  return (
    <div className="match">
      <div className="card">
        <div className="row between">
          <b>{headline}</b>
          <span className="muted small">
            {s.mode === "local" ? "Mismo PC" : `Código ${s.code}`} · {clockText(s.clock_cfg)}{s.ranked && <span className="tag ranked">ranked</span>}
          </span>
        </div>
        {sr.best_of > 1 && (
          <div className="seriesbar" aria-label="Marcador del match">
            <span>{sr.host}</span><span className="muted small">Match al mejor de {sr.best_of} · partida {sr.game}</span><span>{sr.guest ?? "—"}: {sr.score.guest}</span>
          </div>
        )}
        {face(top)}
        <PlayBoard fen={s.fen} flipped={bottom === "black"} enabled={myTurn && !busy} lastMove={s.last_uci}
          onMove={myTurn ? (uci) => act("move", { uci }) : undefined} />
        {face(bottom)}
        {error && <p className="err" role="alert">{error}</p>}
      </div>
      <div className="card side">
        <h3>Jugadas</h3>
        <div className="movelist">
          {rows.length === 0 ? <p className="muted small">Aún no hay jugadas.</p> : rows.map((r) => (
            <div key={r.n} className="mrow"><span className="muted">{r.n}.</span><span>{r.w?.san_es ?? "…"}</span><span>{r.b?.san_es ?? ""}</span></div>
          ))}
        </div>
        {offer && playing && (
          <div className="offer" role="status">
            {offerForMe ? (
              <>
                <b>{local ? `Las ${offer === "white" ? "blancas ofrecen" : "negras ofrecen"} tablas` : "Tu rival ofrece tablas"}</b>
                <div className="row">
                  <button className="primary" disabled={busy} onClick={() => act("draw", { action: "accept" })}>Aceptar</button>
                  <button disabled={busy} onClick={() => act("draw", { action: "decline" })}>Rechazar</button>
                </div>
              </>
            ) : <span className="muted small">Ofreciste tablas. Esperando respuesta…</span>}
          </div>
        )}
        {playing && token && (
          <div className="row wrap">
            {local ? (
              (["white", "black"] as Color[]).map((c) => (
                <span key={c} className="row">
                  <button disabled={busy} onClick={() => act("draw", { color: c })}>Tablas ({c === "white" ? "B" : "N"})</button>
                  <button disabled={busy} onClick={() => window.confirm(`¿Rinden las ${c === "white" ? "blancas" : "negras"}?`) && act("resign", { color: c })}>Rendir ({c === "white" ? "B" : "N"})</button>
                </span>
              ))
            ) : (
              <>
                <button disabled={busy || !!offer} onClick={() => act("draw")}>Ofrecer tablas</button>
                <button disabled={busy} onClick={() => window.confirm("¿Seguro que quieres rendirte?") && act("resign")}>Rendirse</button>
              </>
            )}
            {s.can_abort && <button className="ghost" disabled={busy} onClick={() => window.confirm("La partida se cancela y no se guarda. ¿Seguro?") && act("abort")}>Cancelar partida</button>}
          </div>
        )}
        {s.over && (
          <div className="overbox">
            <b>{headline}</b>
            <span className="muted small">{resultText(s.result)}{ranksNote && " · el ELO ya se actualizó"}</span>
            <div className="row wrap">
              {token && (s.next_id
                ? <button className="primary" onClick={goNext}>Ir a la siguiente partida</button>
                : <button className="primary" disabled={busy} onClick={goNext}>{nextLabel}</button>)}
              {s.moves.length > 0 && onOpenGame && <button onClick={() => onOpenGame(s.id)}>Ver y analizar</button>}
              <button className="ghost" onClick={onBack}>Salir</button>
            </div>
          </div>
        )}
        {!token && <p className="muted small">Estás mirando esta partida.</p>}
        <div className="row"><button className="ghost" onClick={() => setFlip((f) => !f)} title="Girar el tablero">⇅ Girar tablero</button></div>
      </div>
    </div>
  );
}
