import { useCallback, useEffect, useState } from "react";
import { api, fmtDelta, resultText, useAsync, type Color, type PlayerDetail, type PlayerRow } from "./api";

function fmtDate(iso: string | null): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleDateString("es-CL", { dateStyle: "medium" });
}

function Streak({ n }: { n: number }) {
  if (!n) return <span className="muted">—</span>;
  return <span className={`tag ${n > 0 ? "good" : "danger"}`}>{n > 0 ? `${n}V` : `${-n}D`}</span>;
}

export default function Players({ openId, setOpenId, onOpenGame }: {
  openId: string | null; setOpenId: (id: string | null) => void; onOpenGame: (gameId: string) => void;
}) {
  return openId ? <Profile id={openId} onBack={() => setOpenId(null)} onOpenGame={onOpenGame} onOpenPlayer={setOpenId} /> : <Ranking onOpen={setOpenId} />;
}

function Ranking({ onOpen }: { onOpen: (id: string) => void }) {
  const [rows, setRows] = useState<PlayerRow[] | null>(null);
  const [start, setStart] = useState(1200);
  const [name, setName] = useState("");
  const { busy, error, run } = useAsync();
  const load = useCallback(() => {
    api<{ players: PlayerRow[]; start_rating: number }>("/api/players").then((r) => { setRows(r.players); setStart(r.start_rating); });
  }, []);
  useEffect(load, [load]);

  const add = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    if (await run(() => api("/api/players", "POST", { name }))) { setName(""); load(); }
  };

  return (
    <div className="card">
      <div className="row between">
        <h3>Clasificación</h3>
        <span className="muted small">ELO inicial {start} · solo puntúan las partidas ranked</span>
      </div>
      <form className="row" onSubmit={add}>
        <input placeholder="Nuevo jugador" value={name} maxLength={30} onChange={(e) => setName(e.target.value)} aria-label="Nombre del nuevo jugador" />
        <button className="primary" disabled={busy || !name.trim()}>Añadir jugador</button>
      </form>
      {error && <p className="err">{error}</p>}
      {!rows ? <p className="muted">Cargando…</p> : !rows.length ? (
        <p className="muted">Todavía no hay jugadores. Añade al menos dos para jugar una partida ranked.</p>
      ) : (
        <table className="games">
          <thead>
            <tr><th>#</th><th>Jugador</th><th>ELO</th><th>Partidas</th><th>V · T · D</th><th>% victorias</th><th>Racha</th><th>Última</th></tr>
          </thead>
          <tbody>
            {rows.map((p, i) => (
              <tr key={p.id} className="clickable" onClick={() => onOpen(p.id)}>
                <td className="muted">{p.ranked ? i + 1 : "—"}</td>
                <td><b>{p.name}</b></td>
                <td><span className="elo">{p.rating}</span>{!p.ranked && <span className="muted small"> sin clasificar</span>}</td>
                <td>{p.games}{p.ranked ? <span className="muted small"> ({p.ranked} ranked)</span> : null}</td>
                <td>{p.wins} · {p.draws} · {p.losses}</td>
                <td>{p.win_rate === null ? <span className="muted">—</span> : `${p.win_rate}%`}</td>
                <td><Streak n={p.streak} /></td>
                <td className="muted">{fmtDate(p.last_played)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

/** Evolución del ELO: una línea con un punto por partida ranked. */
function EloChart({ points, start }: { points: PlayerDetail["history"]; start: number }) {
  if (!points.length) return <p className="muted small">Aún no hay partidas ranked.</p>;
  const vals = [start, ...points.map((h) => h.after)];
  const lo = Math.min(...vals), hi = Math.max(...vals);
  const pad = Math.max(10, (hi - lo) * 0.15);
  const W = 600, H = 150, X0 = 38, X1 = W - 10, Y0 = 10, Y1 = H - 14;
  const x = (i: number) => X0 + (vals.length === 1 ? 0 : (i / (vals.length - 1)) * (X1 - X0));
  const y = (v: number) => Y1 - ((v - (lo - pad)) / (hi - lo + 2 * pad)) * (Y1 - Y0);
  const path = vals.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  return (
    <svg className="elochart" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Evolución del ELO">
      <line x1={X0} x2={X1} y1={y(start)} y2={y(start)} className="base" />
      {[start, hi, lo].reduce<number[]>((shown, v) => (shown.every((o) => Math.abs(y(o) - y(v)) > 14) ? [...shown, v] : shown), []).map((v) => (
        <text key={v} x={X0 - 6} y={y(v) + 4} textAnchor="end">{Math.round(v)}</text>
      ))}
      <path d={path} className="line" />
      {vals.slice(1).map((v, i) => {
        const h = points[i];
        return (
          <circle key={h.game_id} cx={x(i + 1)} cy={y(v)} r="4" className={h.score === 1 ? "win" : h.score === 0 ? "loss" : "draw"}>
            <title>{`${fmtDate(h.date)} · vs ${h.opponent} · ${Math.round(v)} (${fmtDelta(h.after - h.before)})`}</title>
          </circle>
        );
      })}
    </svg>
  );
}

/** Perfil de un jugador. Con `path` se lee de otra dirección (p. ej. «mi perfil»); con `own` no se muestran renombrar ni borrar. */
export function Profile({ id, path, own = false, onBack, onOpenGame, onOpenPlayer }: {
  id: string; path?: string; own?: boolean; onBack?: () => void; onOpenGame?: (id: string) => void; onOpenPlayer?: (id: string) => void;
}) {
  const [d, setD] = useState<PlayerDetail | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [newName, setNewName] = useState<string | null>(null);
  const { busy, error, run } = useAsync();
  const load = useCallback(() => {
    api<PlayerDetail>(path ?? `/api/players/${id}`).then(setD).catch((e) => setErr(String(e.message ?? e)));
  }, [id, path]);
  useEffect(load, [load]);

  if (err) return <div className="card"><p className="err">{err}</p>{onBack && <button onClick={onBack}>← Volver</button>}</div>;
  if (!d) return <p className="muted">Cargando…</p>;
  const p = d.player;
  const colorTxt = (c: Color) => (c === "white" ? "⚪ Blancas" : "⚫ Negras");
  const rename = async () => {
    if (newName === null) return;
    if (await run(() => api(`/api/players/${id}`, "PATCH", { name: newName }))) { setNewName(null); load(); }
  };
  const remove = async () => {
    if (!confirm(`¿Borrar a ${p.name}?`)) return;
    if (await run(() => api(`/api/players/${id}`, "DELETE"))) onBack?.();
  };

  return (
    <div className="profile">
      {!own && <div className="row between">
        {onBack && <button className="ghost" onClick={onBack}>← Jugadores</button>}
        <span className="row">
          {newName === null ? (
            <button className="ghost" onClick={() => setNewName(p.name)}>Renombrar</button>
          ) : (
            <>
              <input value={newName} maxLength={30} onChange={(e) => setNewName(e.target.value)} aria-label="Nuevo nombre" />
              <button disabled={busy} onClick={rename}>Guardar</button>
              <button className="ghost" onClick={() => setNewName(null)}>Cancelar</button>
            </>
          )}
          {p.games === 0 && <button className="danger" disabled={busy} onClick={remove}>Borrar</button>}
        </span>
      </div>}
      {error && <p className="err">{error}</p>}

      <div className="card">
        <div className="row between wrap">
          <h2 className="pname">{p.name}</h2>
          <div className="bigelo"><span className="elo">{p.rating}</span><span className="muted small">ELO · máx. {p.peak}</span></div>
        </div>
        <div className="stats">
          <div><b>{p.games}</b><span>partidas</span></div>
          <div><b>{p.wins}</b><span>victorias</span></div>
          <div><b>{p.draws}</b><span>tablas</span></div>
          <div><b>{p.losses}</b><span>derrotas</span></div>
          <div><b>{p.win_rate === null ? "—" : `${p.win_rate}%`}</b><span>victorias</span></div>
          <div><b><Streak n={p.streak} /></b><span>racha</span></div>
          <div><b>{p.accuracy === null ? "—" : p.accuracy.toFixed(0)}</b><span>precisión media</span></div>
        </div>
        <p className="muted small">
          {colorTxt("white")}: {d.by_color.white.wins} victorias en {d.by_color.white.games} · {colorTxt("black")}: {d.by_color.black.wins} victorias en {d.by_color.black.games}
        </p>
      </div>

      <div className="card">
        <h3>Evolución del ELO</h3>
        <EloChart points={d.history} start={1200} />
      </div>

      <div className="grid2 top">
        <div className="card">
          <h3>Enfrentamientos</h3>
          {d.versus.length ? (
            <table className="mini">
              <tbody>
                {d.versus.map((v) => (
                  <tr key={v.id} className={onOpenPlayer ? "clickable" : ""} onClick={() => onOpenPlayer?.(v.id)}>
                    <td>vs <b>{v.name}</b></td><td className="muted">{v.wins}V · {v.draws}T · {v.losses}D</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : <p className="muted small">Sin partidas contra otros jugadores registrados.</p>}
        </div>
        <div className="card">
          <h3>Aperturas</h3>
          {d.openings.length ? (
            <table className="mini">
              <tbody>
                {d.openings.map((o) => (
                  <tr key={o.name}>
                    <td><span className="eco">{o.eco}</span> {o.name}</td>
                    <td className="muted">{o.games} {o.games === 1 ? "partida" : "partidas"}{o.decided ? ` · ${Math.round((100 * o.score) / o.decided)}%` : ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : <p className="muted small">Sin aperturas reconocidas todavía.</p>}
        </div>
      </div>

      <div className="card">
        <h3>Últimas partidas</h3>
        {d.recent.length ? (
          <table className="games">
            <tbody>
              {d.recent.map((g) => (
                <tr key={g.id} className={onOpenGame ? "clickable" : ""} onClick={() => onOpenGame?.(g.id)}>
                  <td>{fmtDate(g.started_at)}</td>
                  <td>{colorTxt(g.color)}</td>
                  <td>vs {g.opponent}</td>
                  <td>{g.opening ? <><span className="eco">{g.opening.eco}</span> {g.opening.name}</> : <span className="muted">—</span>}</td>
                  <td>{resultText(g.result)}</td>
                  <td>{g.ranked ? <span className="tag ranked">Ranked{g.delta !== null ? ` ${fmtDelta(g.delta)}` : ""}</span> : <span className="muted small">amistosa</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : <p className="muted small">Todavía no ha jugado.</p>}
      </div>
    </div>
  );
}
