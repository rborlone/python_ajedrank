import { t, tt } from "./i18n";
import { useCallback, useEffect, useState } from "react";
import Icon from "./icons";
import Match from "./Match";
import { api, clockText, useAsync, vsTokens, type Lobby, type LobbyEntry, type MatchState, type PlayerRow } from "./api";

const CLOCKS: { v: string; label: string }[] = [
  { v: "", label: t("Sin reloj") }, { v: "1+0", label: t("1+0 · Bala") }, { v: "3+2", label: t("3+2 · Blitz") }, { v: "5+0", label: t("5+0 · Blitz") },
  { v: "10+0", label: t("10+0 · Rápida") }, { v: "15+10", label: t("15+10 · Rápida") }, { v: "30+0", label: t("30+0 · Clásica") },
];
const parseClock = (v: string) => (v ? { minutes: Number(v.split("+")[0]), increment: Number(v.split("+")[1]) } : null);
const isLocalHost = (h: string) => ["localhost", "127.0.0.1", "[::1]"].includes(h);

/** Dirección pública que se pone en los enlaces (la del túnel); si ya se entra por una pública, esa misma. */
function usePublicBase() {
  const [v, setV] = useState(() => localStorage.getItem("publicUrl") || "");
  const set = (x: string) => { const c = x.trim().replace(/\/+$/, ""); setV(c); localStorage.setItem("publicUrl", c); };
  const base = !isLocalHost(location.hostname) ? location.origin : v || location.origin;
  return { base, saved: v, set, needsTunnel: isLocalHost(location.hostname) && !v };
}

export default function Versus({ remote, me, players, sub, go, onOpenGame }: {
  remote: boolean; me: PlayerRow | null; players: PlayerRow[]; sub: string; go: (hash: string) => void; onOpenGame?: (id: string) => void;
}) {
  const pub = usePublicBase();
  const parts = sub.split("/").filter(Boolean);
  const back = () => go("#/versus");
  if (parts[0] === "m" && parts[1]) return <Match id={parts[1]} publicBase={pub.base} go={go} onOpenGame={onOpenGame} onBack={back} />;
  if (parts[0] === "join" && parts[1]) return <Join code={parts[1]} remote={remote} me={me} go={go} />;
  return <Home remote={remote} me={me} players={players} go={go} pub={pub} />;
}

// --------------------------------------------------------------------------- //
/** Valor que solo cambia cuando dejas de escribir (para no anunciar «A», «An», «Ana» como jugadores en línea). */
function useDebounced<T>(v: T, ms = 900): T {
  const [d, setD] = useState(v);
  useEffect(() => { const t = window.setTimeout(() => setD(v), ms); return () => clearTimeout(t); }, [v, ms]);
  return d;
}

function useGuestName() {
  const [n, setN] = useState(() => localStorage.getItem("guestName") || "");
  return [n, (x: string) => { setN(x); localStorage.setItem("guestName", x); }] as const;
}

function Join({ code, remote, me, go }: { code: string; remote: boolean; me: PlayerRow | null; go: (hash: string) => void }) {
  const [info, setInfo] = useState<LobbyEntry | null>(null);
  const [missing, setMissing] = useState<string | null>(null);
  const [guest, setGuest] = useGuestName();
  const { busy, error, run } = useAsync();
  useEffect(() => {
    api<LobbyEntry>(`/api/online/code/${encodeURIComponent(code)}`).then((i) => {
      setInfo(i);
      const t = vsTokens.get(i.id);
      if (t && i.status !== "cancelled") go(`#/versus/m/${i.id}`); // ya participas: vuelve a tu partida
    }).catch((e) => setMissing(tt(String(e.message ?? e))));
  }, [code, go]);

  if (missing) return <div className="card"><p className="err">{missing}</p><button onClick={() => go("#/versus")}>{t("Volver")}</button></div>;
  if (!info) return <p className="muted">{t("Buscando la partida…")}</p>;
  const invited = info.to?.startsWith("p:") ? info.to.slice(2) : null; // invitado como un jugador registrado concreto
  const asPlayer = invited ?? (me ? me.id : null);
  const myColor = info.host_color === "white" ? "black" : "white";
  const open = info.status === "open";
  const join = () => run(() => api<{ token: string; state: MatchState }>(`/api/online/${info.id}/join`, "POST", { name: guest, player_id: asPlayer }))
    .then((r) => { if (r) { vsTokens.set(r.state.id, r.token); go(`#/versus/m/${r.state.id}`); } });
  return (
    <div className="card" style={{ maxWidth: 560, margin: "0 auto" }}>
      <h3>{t("Te desafían a una partida")}</h3>
      <p>{t("{name} te invita a jugar", { name: info.host })}{info.ranked && <span className="tag ranked">ranked</span>}</p>
      <ul className="facts">
        <li>{myColor === "white" ? t("Juegas con blancas") : t("Juegas con negras")}</li>
        <li>{t("Reloj: {clock}", { clock: clockText(info.clock) })}</li>
        {info.best_of > 1 && <li>{t("Match al mejor de {n} partidas (se alternan los colores)", { n: info.best_of })}</li>}
        <li>{info.ranked ? t("Cuenta para el ELO") : t("Partida amistosa, no mueve el ELO")}</li>
      </ul>
      {!open ? <p className="warn">{info.status === "active" ? t("Esta partida ya empezó con otro jugador.") : t("Este desafío ya no está disponible.")}</p> : (
        <>
          {asPlayer ? <p className="muted">{invited ? t("Jugarás como el jugador invitado.") : t("Jugarás como {name}.", { name: me?.name ?? "" })}</p> : (
            <label className="pickcol">{t("Tu nombre")}
              <input value={guest} maxLength={24} onChange={(e) => setGuest(e.target.value)} placeholder={t("Cómo te verá tu rival")} />
            </label>
          )}
          {error && <p className="err" role="alert">{tt(error)}</p>}
          <button className="primary" onClick={join} disabled={busy || (!asPlayer && !guest.trim())}>{t("Aceptar y jugar")}</button>
        </>
      )}
      {!remote && <button className="ghost" onClick={() => go("#/versus")}>{t("Volver")}</button>}
    </div>
  );
}

// --------------------------------------------------------------------------- //
type Rival = "link" | "lobby" | "online" | "registered";

function Home({ remote, me, players, go, pub }: {
  remote: boolean; me: PlayerRow | null; players: PlayerRow[]; go: (hash: string) => void; pub: ReturnType<typeof usePublicBase>;
}) {
  const [mode, setMode] = useState<"online" | "local">(() => (remote ? "online" : (localStorage.getItem("vsMode") as "online" | "local") || "local"));
  const [guest, setGuest] = useGuestName();
  const [color, setColor] = useState("random");
  const [clock, setClock] = useState(() => localStorage.getItem("vsClock") ?? "5+0");
  const [bestOf, setBestOf] = useState(1);
  const [ranked, setRanked] = useState(false);
  const [rival, setRival] = useState<Rival>("link");
  const [rivalKey, setRivalKey] = useState("");
  const [whiteId, setWhiteId] = useState(me?.id ?? "");
  const [blackId, setBlackId] = useState("");
  const [whiteName, setWhiteName] = useState("");
  const [blackName, setBlackName] = useState("");
  const [code, setCode] = useState("");
  const [lobby, setLobby] = useState<Lobby | null>(null);
  const { busy, error, run } = useAsync();

  const myName = me?.name ?? guest.trim();
  const lobbyName = useDebounced(me ? me.name : guest.trim());
  const refresh = useCallback(() => {
    const q = `name=${encodeURIComponent(lobbyName)}${me ? `&player_id=${me.id}` : ""}`;
    api<Lobby>(`/api/online/lobby?${q}`).then(setLobby).catch(() => undefined);
  }, [me, lobbyName]);
  useEffect(() => {
    if (mode !== "online" && !remote) return;
    refresh();
    const t = window.setInterval(refresh, 3000);
    return () => clearInterval(t);
  }, [refresh, mode, remote]);
  useEffect(() => { if (!whiteId && me) setWhiteId(me.id); }, [me, whiteId]);

  const rankedPossible = mode === "local" ? !!whiteId && !!blackId && whiteId !== blackId
    : !!me && (rival === "registered" ? !!rivalKey && rivalKey !== `p:${me.id}` : rival === "online" ? rivalKey.startsWith("p:") && rivalKey !== `p:${me.id}` : true);
  useEffect(() => { if (!rankedPossible) setRanked(false); }, [rankedPossible]);

  const create = () => {
    localStorage.setItem("vsMode", mode);
    localStorage.setItem("vsClock", clock);
    const pName = (id: string, typed: string, fallback: string) => players.find((p) => p.id === id)?.name ?? (typed.trim() || fallback);
    const body = mode === "local"
      ? { mode, name: pName(whiteId, whiteName, "Blancas"), player_id: whiteId || null, opponent_name: pName(blackId, blackName, "Negras"), opponent_id: blackId || null, clock: parseClock(clock), ranked, best_of: bestOf }
      : { mode, name: myName, player_id: me?.id ?? null, color, clock: parseClock(clock), ranked, best_of: bestOf, public: rival === "lobby", to: rival === "online" || rival === "registered" ? rivalKey || null : null };
    void run(() => api<{ token: string; state: MatchState }>("/api/online/new", "POST", body)).then((r) => {
      if (r) { vsTokens.set(r.state.id, r.token); go(`#/versus/m/${r.state.id}`); }
    });
  };
  const canCreate = mode === "local" ? true : !!myName && (rival !== "online" && rival !== "registered" || !!rivalKey);
  const challenge = (key: string) => { setMode("online"); setRival("online"); setRivalKey(key); window.scrollTo({ top: 0, behavior: "smooth" }); };

  const entry = (e: LobbyEntry, kind: "mine" | "incoming" | "open" | "active") => (
    <li key={e.id} className="lobbyrow">
      <div>
        <b>{kind === "active" ? (e.guest ? t("{a} vs {b}", { a: e.host, b: e.guest }) : e.host) : e.host}</b>
        <span className="muted small"> · {clockText(e.clock)}{e.best_of > 1 ? ` · ${t("mejor de {n}", { n: e.best_of })}` : ""}{kind !== "active" && ` · ${e.host_color === "white" ? t("juegas con negras") : t("juegas con blancas")}`}</span>
        {e.ranked && <span className="tag ranked">ranked</span>}
      </div>
      <div className="row">
        {kind === "mine" && <><span className="muted small">{t("código {code}", { code: e.code })}</span><button onClick={() => go(`#/versus/m/${e.id}`)}>{t("Abrir")}</button></>}
        {kind === "active" && <button onClick={() => go(`#/versus/m/${e.id}`)}>{t("Volver")}</button>}
        {(kind === "incoming" || kind === "open") && <button className="primary" onClick={() => go(`#/versus/join/${e.code}`)}>{kind === "incoming" ? t("Ver desafío") : t("Aceptar")}</button>}
      </div>
    </li>
  );

  const pubWarn = mode === "online" && !remote && pub.needsTunnel;
  const noOne = lobby && !lobby.incoming.length && !lobby.open.length && !lobby.mine.length && !lobby.active.length;
  return (
    <div className="vsgrid">
      <section className="card">
        <h3>{t("Nueva partida")}</h3>
        {!remote && (
          <div className="seg" role="tablist" aria-label={t("Dónde se juega")}>
            <button className={mode === "local" ? "on" : ""} onClick={() => setMode("local")}>{t("En este PC")}</button>
            <button className={mode === "online" ? "on" : ""} onClick={() => setMode("online")}>{t("Online")}</button>
          </div>
        )}
        {mode === "local" ? (
          <div className="grid2">
            <label className="pickcol"><span><i className="dot white" /> {t("Blancas")}</span>
              <select value={whiteId} onChange={(e) => setWhiteId(e.target.value)}>
                <option value="">{t("Invitado")}</option>{players.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
              {!whiteId && <input value={whiteName} maxLength={24} onChange={(e) => setWhiteName(e.target.value)} placeholder={t("Nombre (opcional)")} />}
            </label>
            <label className="pickcol"><span><i className="dot black" /> {t("Negras")}</span>
              <select value={blackId} onChange={(e) => setBlackId(e.target.value)}>
                <option value="">{t("Invitado")}</option>{players.filter((p) => p.id !== whiteId).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
              {!blackId && <input value={blackName} maxLength={24} onChange={(e) => setBlackName(e.target.value)} placeholder={t("Nombre (opcional)")} />}
            </label>
          </div>
        ) : (
          <>
            {me ? <p className="muted small">{t("Juegas como {name}.", { name: me.name })}</p> : (
              <label className="pickcol">{t("Tu nombre")}
                <input value={guest} maxLength={24} onChange={(e) => setGuest(e.target.value)} placeholder={t("Cómo te verá tu rival")} />
              </label>
            )}
            <div className="grid2">
              <label className="pickcol">{t("Tu color")}
                <select value={color} onChange={(e) => setColor(e.target.value)}><option value="random">{t("Al azar")}</option><option value="white">{t("Blancas")}</option><option value="black">{t("Negras")}</option></select>
              </label>
              <label className="pickcol">{t("Rival")}
                <select value={rival} onChange={(e) => { setRival(e.target.value as Rival); setRivalKey(""); }}>
                  <option value="link">{t("Quien tenga el enlace")}</option>
                  <option value="lobby">{t("Cualquiera (abierta en el lobby)")}</option>
                  <option value="online">{t("Un jugador en línea")}</option>
                  {!remote && <option value="registered">{t("Un jugador registrado (por enlace)")}</option>}
                </select>
              </label>
            </div>
            {rival === "online" && (
              <label className="pickcol">{t("Jugador en línea")}
                <select value={rivalKey} onChange={(e) => setRivalKey(e.target.value)}>
                  <option value="">{t("Elige…")}</option>{(lobby?.players ?? []).map((p) => <option key={p.key} value={p.key}>{p.name}{p.registered ? ` ${t("(registrado)")}` : ""}</option>)}
                </select>
                {lobby && !lobby.players.length && <span className="muted small">{t("Nadie más está en línea ahora. Usa un enlace o abre la partida en el lobby.")}</span>}
              </label>
            )}
            {rival === "registered" && (
              <label className="pickcol">{t("Jugador registrado")}
                <select value={rivalKey} onChange={(e) => setRivalKey(e.target.value)}>
                  <option value="">{t("Elige…")}</option>{players.filter((p) => p.id !== me?.id).map((p) => <option key={p.id} value={`p:${p.id}`}>{p.name}</option>)}
                </select>
                <span className="muted small">{t("El enlace de la partida es su invitación: quien lo abra jugará como ese jugador.")}</span>
              </label>
            )}
          </>
        )}
        <div className="grid2">
          <label className="pickcol">{t("Reloj")}
            <select value={clock} onChange={(e) => setClock(e.target.value)}>{CLOCKS.map((c) => <option key={c.v} value={c.v}>{c.label}</option>)}</select>
          </label>
          <label className="pickcol">{t("Duración")}
            <select value={bestOf} onChange={(e) => setBestOf(Number(e.target.value))}>
              <option value={1}>{t("Una partida")}</option><option value={3}>{t("Match al mejor de 3")}</option><option value={5}>{t("Match al mejor de 5")}</option>
            </select>
          </label>
        </div>
        <label className={`switch ${rankedPossible ? "" : "off"}`} title={rankedPossible ? "" : mode === "local" ? t("Elige dos jugadores registrados distintos") : t("Inicia sesión (o elige tu jugador) y desafía a alguien con cuenta")}>
          <input type="checkbox" checked={ranked} disabled={!rankedPossible} onChange={(e) => setRanked(e.target.checked)} /> {t("Partida ranked (mueve el ELO)")}
        </label>
        {pubWarn && (
          <div className="notice">
            <b>{t("Para jugar con alguien fuera de tu casa")}</b> {t("abre un túnel y pega aquí su dirección pública, así los enlaces que compartas funcionan:")}
            <code>cloudflared tunnel --url http://localhost:8000</code>
            <input placeholder="https://algo.trycloudflare.com" onBlur={(e) => e.target.value && pub.set(e.target.value)} aria-label={t("Dirección pública del túnel")} />
          </div>
        )}
        {error && <p className="err" role="alert">{tt(error)}</p>}
        <button className="primary" onClick={create} disabled={busy || !canCreate}>
          <Icon name="swords" size={18} /> {mode === "local" ? t("Empezar partida") : rival === "lobby" ? t("Abrir en el lobby") : rival === "link" ? t("Crear enlace de desafío") : t("Enviar desafío")}
        </button>
      </section>

      <div className="vscol">
        <section className="card">
          <h3>{t("Unirme con un código")}</h3>
          <div className="row">
            <input value={code} onChange={(e) => setCode(e.target.value.toUpperCase())} maxLength={6} placeholder="ABC123" aria-label={t("Código de la partida")} style={{ flex: 1, textTransform: "uppercase", letterSpacing: ".15em" }}
                   onKeyDown={(e) => { if (e.key === "Enter" && code.trim()) go(`#/versus/join/${code.trim()}`); }} />
            <button className="primary" disabled={code.trim().length < 4} onClick={() => go(`#/versus/join/${code.trim()}`)}>{t("Buscar")}</button>
          </div>
        </section>

        {(mode === "online" || remote) && (
          <section className="card">
            <div className="row between"><h3>{t("Lobby")}</h3><span className="muted small">{lobby ? t("{n} en línea", { n: lobby.players.length + 1 }) : ""}</span></div>
            {!myName && <p className="muted small">{t("Escribe tu nombre para aparecer en línea y recibir desafíos.")}</p>}
            {lobby?.incoming.length ? <><h4>{t("Te desafían")}</h4><ul className="lobbylist">{lobby.incoming.map((e) => entry(e, "incoming"))}</ul></> : null}
            {lobby?.active.length ? <><h4>{t("Tus partidas en curso")}</h4><ul className="lobbylist">{lobby.active.map((e) => entry(e, "active"))}</ul></> : null}
            {lobby?.mine.length ? <><h4>{t("Tus desafíos abiertos")}</h4><ul className="lobbylist">{lobby.mine.map((e) => entry(e, "mine"))}</ul></> : null}
            <h4>{t("Partidas abiertas")}</h4>
            {lobby?.open.length ? <ul className="lobbylist">{lobby.open.map((e) => entry(e, "open"))}</ul> : <p className="muted small">{t("Nadie ha abierto una partida pública. Abre una tú.")}</p>}
            <h4>{t("Jugadores en línea")}</h4>
            {lobby?.players.length ? (
              <ul className="lobbylist">
                {lobby.players.map((p) => (
                  <li key={p.key} className="lobbyrow"><span><i className="presence" /> {p.name}{p.registered && <span className="tag hum">{t("registrado")}</span>}</span>
                    <button disabled={!myName} onClick={() => challenge(p.key)}>{t("Desafiar")}</button></li>
                ))}
              </ul>
            ) : <p className="muted small">{noOne ? t("No hay nadie más conectado.") : t("Nadie más está en línea.")}</p>}
          </section>
        )}
      </div>
    </div>
  );
}
