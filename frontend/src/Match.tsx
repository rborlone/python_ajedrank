import { sanOf, t, tt } from "./i18n";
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

const san = (m: MatchState["moves"][0]) => sanOf((m as { san?: string }).san ?? m.san_es, m.san_es);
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

  if (err && !s) return <div className="card"><p className="err">{tt(err)}</p><button onClick={onBack}>{t("Volver")}</button></div>;
  if (!s) return <p className="muted">{t("Conectando con la partida…")}</p>;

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
    const name = p?.name ?? t("Esperando rival…");
    const clk = s.clock ? <ClockFace color={c} name={name} ms={ms(c)} active={!!s.clock.running && s.clock.turn === c} /> : null;
    return clk ?? <div className="pstrip"><span className="who"><i className={`dot ${c}`} />{name}</span>{playing && s.turn === c && <span className="tag good">{t("su turno")}</span>}</div>;
  };
  const link = `${publicBase}/#/versus/join/${s.code}`;

  // ---- sala de espera
  if (s.status === "open") {
    return (
      <div className="card waiting">
        <h3>{t("Esperando a tu rival")}</h3>
        <p className="muted">{t("Comparte el enlace o el código. La partida empieza cuando alguien acepte.")}</p>
        <div className="codebig" aria-label={t("Código de la partida")}>{s.code}</div>
        <div className="row wrap">
          <input readOnly value={link} onFocus={(e) => e.target.select()} aria-label={t("Enlace de la partida")} style={{ flex: 1, minWidth: 220 }} />
          <button onClick={() => copy(link)}><Icon name="copy" size={16} /> {t("Copiar enlace")}</button>
          <button onClick={() => copy(s.code)}>{t("Copiar código")}</button>
        </div>
        <p className="muted small">
          {s.host_color === "white" ? t("Juegas con blancas") : t("Juegas con negras")} · {clockText(s.clock_cfg)} · {s.ranked ? "ranked" : t("amistosa")}
          {s.series.best_of > 1 && ` · ${t("mejor de {n}", { n: s.series.best_of })}`}{s.public && ` · ${t("visible en el lobby")}`}{s.to && ` · ${t("desafío directo")}`}
        </p>
        {error && <p className="err">{tt(error)}</p>}
        <div className="row">
          <button onClick={() => { void post("cancel").then((st) => { if (st) onBack(); }); }} disabled={busy}>{t("Cancelar desafío")}</button>
          <button className="ghost" onClick={onBack}>{t("Seguir navegando")}</button>
        </div>
      </div>
    );
  }
  if (s.status === "cancelled") {
    return <div className="card"><p>{t("Esta partida fue cancelada.")}</p><button onClick={onBack}>{t("Volver")}</button></div>;
  }

  const rows: { n: number; w?: MatchState["moves"][0]; b?: MatchState["moves"][0] }[] = [];
  for (const m of s.moves) {
    if (m.color === "white") rows.push({ n: rows.length + 1, w: m });
    else if (rows.length && !rows[rows.length - 1].b) rows[rows.length - 1].b = m;
    else rows.push({ n: rows.length + 1, b: m });
  }
  const winnerName = s.result === "1-0" ? s.players.white?.name : s.result === "0-1" ? s.players.black?.name : null;
  const headline = s.over
    ? s.result === "1/2-1/2" ? t("Tablas ({reason})", { reason: tt(s.termination) }) : t("Ganó {name} ({reason})", { name: winnerName ?? "", reason: tt(s.termination) })
    : myTurn ? (local ? (s.turn === "white" ? t("Juegan las blancas") : t("Juegan las negras")) : t("Tu turno")) : mine ? t("Turno del rival") : s.turn === "white" ? t("Juegan las blancas") : t("Juegan las negras");
  const offer = s.draw_offer;
  const offerForMe = offer && (local || mine === (offer === "white" ? "black" : "white"));
  const sr = s.series;
  const nextLabel = sr.over ? t("Revancha (nuevo match)") : t("Siguiente partida ({n}/{total})", { n: sr.game + 1, total: sr.best_of });
  const ranksNote = s.ranked && s.over && !!s.moves.length;

  return (
    <div className="match">
      <div className="card">
        <div className="row between">
          <b>{headline}</b>
          <span className="muted small">
            {s.mode === "local" ? t("Mismo PC") : t("Código {code}", { code: s.code })} · {clockText(s.clock_cfg)}{s.ranked && <span className="tag ranked">ranked</span>}
          </span>
        </div>
        {sr.best_of > 1 && (
          <div className="seriesbar" aria-label={t("Marcador del match")}>
            <span>{sr.host}</span><span className="muted small">{t("Match al mejor de {n} · partida {game}", { n: sr.best_of, game: sr.game })}</span><span>{sr.guest ?? "—"}: {sr.score.guest}</span>
          </div>
        )}
        {face(top)}
        <PlayBoard fen={s.fen} flipped={bottom === "black"} enabled={myTurn && !busy} lastMove={s.last_uci}
          onMove={myTurn ? (uci) => act("move", { uci }) : undefined} />
        {face(bottom)}
        {error && <p className="err" role="alert">{tt(error)}</p>}
      </div>
      <div className="card side">
        <h3>{t("Jugadas")}</h3>
        <div className="movelist">
          {rows.length === 0 ? <p className="muted small">{t("Aún no hay jugadas.")}</p> : rows.map((r) => (
            <div key={r.n} className="mrow"><span className="muted">{r.n}.</span><span>{r.w ? san(r.w) : "…"}</span><span>{r.b ? san(r.b) : ""}</span></div>
          ))}
        </div>
        {offer && playing && (
          <div className="offer" role="status">
            {offerForMe ? (
              <>
                <b>{local ? (offer === "white" ? t("Las blancas ofrecen tablas") : t("Las negras ofrecen tablas")) : t("Tu rival ofrece tablas")}</b>
                <div className="row">
                  <button className="primary" disabled={busy} onClick={() => act("draw", { action: "accept" })}>{t("Aceptar")}</button>
                  <button disabled={busy} onClick={() => act("draw", { action: "decline" })}>{t("Rechazar")}</button>
                </div>
              </>
            ) : <span className="muted small">{t("Ofreciste tablas. Esperando respuesta…")}</span>}
          </div>
        )}
        {playing && token && (
          <div className="row wrap">
            {local ? (
              (["white", "black"] as Color[]).map((c) => (
                <span key={c} className="row">
                  <button disabled={busy} onClick={() => act("draw", { color: c })}>{t("Tablas")} ({c === "white" ? t("B") : t("N")})</button>
                  <button disabled={busy} onClick={() => window.confirm(c === "white" ? t("¿Rinden las blancas?") : t("¿Rinden las negras?")) && act("resign", { color: c })}>{t("Rendir")} ({c === "white" ? t("B") : t("N")})</button>
                </span>
              ))
            ) : (
              <>
                <button disabled={busy || !!offer} onClick={() => act("draw")}>{t("Ofrecer tablas")}</button>
                <button disabled={busy} onClick={() => window.confirm(t("¿Seguro que quieres rendirte?")) && act("resign")}>{t("Rendirse")}</button>
              </>
            )}
            {s.can_abort && <button className="ghost" disabled={busy} onClick={() => window.confirm(t("La partida se cancela y no se guarda. ¿Seguro?")) && act("abort")}>{t("Cancelar partida")}</button>}
          </div>
        )}
        {s.over && (
          <div className="overbox">
            <b>{headline}</b>
            <span className="muted small">{tt(resultText(s.result))}{ranksNote && ` · ${t("el ELO ya se actualizó")}`}</span>
            <div className="row wrap">
              {token && (s.next_id
                ? <button className="primary" onClick={goNext}>{t("Ir a la siguiente partida")}</button>
                : <button className="primary" disabled={busy} onClick={goNext}>{nextLabel}</button>)}
              {s.moves.length > 0 && onOpenGame && <button onClick={() => onOpenGame(s.id)}>{t("Ver y analizar")}</button>}
              <button className="ghost" onClick={onBack}>{t("Salir")}</button>
            </div>
          </div>
        )}
        {!token && <p className="muted small">{t("Estás mirando esta partida.")}</p>}
        <div className="row"><button className="ghost" onClick={() => setFlip((f) => !f)} title={t("Girar el tablero")}>⇅ {t("Girar tablero")}</button></div>
      </div>
    </div>
  );
}
