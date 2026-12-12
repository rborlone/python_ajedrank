import { useCallback, useEffect, useRef, useState } from "react";
import Cpu from "./Cpu";
import Dashboard from "./Dashboard";
import History from "./History";
import Icon from "./icons";
import Live from "./Live";
import Players from "./Players";
import Study from "./Study";
import { PAGES, STUDY_PAGES, type PageKey } from "./pages";
import { api, useLive, type LogEntry, type PlayerRow } from "./api";

/** Pitido corto con WebAudio (requiere haber interactuado con la página antes). */
function useBeep(enabled: boolean) {
  const ctx = useRef<AudioContext | null>(null);
  return useCallback(() => {
    if (!enabled) return;
    try {
      ctx.current ??= new AudioContext();
      const c = ctx.current;
      for (const [i, f] of [880, 660].entries()) {
        const o = c.createOscillator();
        const g = c.createGain();
        o.frequency.value = f;
        g.gain.value = 0.15;
        o.connect(g).connect(c.destination);
        o.start(c.currentTime + i * 0.2);
        o.stop(c.currentTime + i * 0.2 + 0.16);
      }
    } catch {
      /* sin audio disponible */
    }
  }, [enabled]);
}

const KEYS = PAGES.map((p) => p.key);
const fromHash = (): PageKey => {
  const k = location.hash.replace(/^#\//, "") as PageKey;
  return KEYS.includes(k) ? k : "inicio";
};

export default function App() {
  const [page, setPage] = useState<PageKey>(fromHash);
  const [drawer, setDrawer] = useState(false);
  const [playerId, setPlayerId] = useState<string | null>(null); // perfil abierto en «Jugadores»
  const [openId, setOpenId] = useState<string | null>(null); // partida abierta en «Historial»
  const [analysisFen, setAnalysisFen] = useState<string | null>(null);
  const [me, setMe] = useState(() => localStorage.getItem("studyPlayer") || "");
  const [roster, setRoster] = useState<PlayerRow[]>([]);
  const [sound, setSound] = useState(() => localStorage.getItem("sound") !== "off");
  const [theme, setTheme] = useState<"dark" | "light">(() => (document.documentElement.dataset.theme === "light" ? "light" : "dark"));
  const toggleTheme = () => {
    const t = theme === "dark" ? "light" : "dark";
    setTheme(t);
    document.documentElement.dataset.theme = t;
    localStorage.setItem("theme", t);
  };
  const beep = useBeep(sound);
  const onAlert = useCallback((e: LogEntry) => { if (e.severity !== "info") beep(); }, [beep]);
  const { status, game, connected } = useLive(onAlert);

  useEffect(() => {
    const h = () => { setPage(fromHash()); setDrawer(false); window.scrollTo(0, 0); };
    window.addEventListener("hashchange", h);
    return () => window.removeEventListener("hashchange", h);
  }, []);
  const loadRoster = useCallback(() => {
    api<{ players: PlayerRow[] }>("/api/players").then((r) => setRoster(r.players)).catch(() => undefined);
  }, []);
  useEffect(loadRoster, [loadRoster, page]);
  const who = roster.some((p) => p.id === me) ? me : "";

  const go = (k: PageKey) => {
    setDrawer(false);
    setAnalysisFen(null);
    if (k === "partidas") setOpenId(null);
    if (k === "jugadores") setPlayerId(null);
    if (location.hash !== `#/${k}`) location.hash = `#/${k}`; else window.scrollTo(0, 0);
  };
  const openGame = (id: string) => { setOpenId(id); location.hash = "#/partidas"; };
  const analyze = (fen: string) => { setAnalysisFen(fen); location.hash = "#/analisis"; };

  const alert = status?.tracker?.alert;
  const info = PAGES.find((p) => p.key === page)!;
  const playing = status?.mode === "playing";
  useEffect(() => {
    document.title = alert ? `⚠ ${alert.message.slice(0, 40)} — Ajedrank` : page === "inicio" ? "Ajedrank" : `${info.title} — Ajedrank`;
  }, [alert, page, info.title]);

  const groups = [...new Set(PAGES.map((p) => p.group))];
  const item = (k: PageKey) => {
    const p = PAGES.find((x) => x.key === k)!;
    return (
      <button key={k} className={`navitem ${page === k ? "on" : ""}`} onClick={() => go(k)} aria-current={page === k ? "page" : undefined}>
        <Icon name={p.icon} />
        <span>{p.label}</span>
        {k === "camara" && playing && <span className="livedot" title="Partida en curso" />}
      </button>
    );
  };

  return (
    <div className="shell">
      {drawer && <div className="scrim" onClick={() => setDrawer(false)} />}
      <aside className={`sidebar ${drawer ? "open" : ""}`}>
        <button className="brand" onClick={() => go("inicio")} aria-label="Ir al inicio">
          <img className="logo" src={`${import.meta.env.BASE_URL}pieces/wn.svg`} alt="" /><span>Ajedrank</span>
        </button>
        {groups.map((g) => (
          <div key={g || "top"} className="navgroup">
            {g && <div className="navtitle">{g}</div>}
            {PAGES.filter((p) => p.group === g).map((p) => item(p.key))}
          </div>
        ))}
        <div className="sidefoot">
          <label className="who">
            <span className="navtitle">Jugador</span>
            <select value={who} onChange={(e) => { setMe(e.target.value); localStorage.setItem("studyPlayer", e.target.value); }} aria-label="Jugador activo">
              <option value="">Invitado</option>
              {roster.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </label>
          <div className="row between">
            <span className={`conn ${connected ? "up" : "down"}`}>{connected ? "conectado" : "sin conexión"}</span>
            <div className="row">
              <button className="ghost iconbtn" title={sound ? "Sonido de alertas activado" : "Sonido de alertas silenciado"} aria-label="Sonido de alertas" aria-pressed={sound}
                      onClick={() => { const v = !sound; setSound(v); localStorage.setItem("sound", v ? "on" : "off"); }}>
                <Icon name={sound ? "bell" : "bellOff"} size={18} />
              </button>
              <button className="ghost iconbtn" title={theme === "dark" ? "Cambiar a tema claro" : "Cambiar a tema oscuro"} aria-label="Cambiar tema" onClick={toggleTheme}>
                <Icon name={theme === "dark" ? "sun" : "moon"} size={18} />
              </button>
            </div>
          </div>
        </div>
      </aside>

      <div className="content">
        <header className="topbar">
          <button className="ghost iconbtn" onClick={() => setDrawer(true)} aria-label="Abrir menú"><Icon name="menu" /></button>
          <button className="brand small" onClick={() => go("inicio")}><img className="logo" src={`${import.meta.env.BASE_URL}pieces/wn.svg`} alt="" /><span>Ajedrank</span></button>
          <span className={`conn ${connected ? "up" : "down"}`}>{connected ? "conectado" : "sin conexión"}</span>
        </header>
        <main>
          {page !== "inicio" && (
            <div className="pagehead"><h2>{info.title}</h2>{info.desc && <p>{info.desc}</p>}</div>
          )}
          {page === "inicio" ? <Dashboard player={who} players={roster} status={status} go={go} openGame={openGame} />
            : page === "camara" ? <Live status={status} game={game} connected={connected} />
            : page === "cpu" ? <Cpu />
            : page === "partidas" ? <History openId={openId} setOpenId={setOpenId} />
            : page === "jugadores" ? <Players openId={playerId} setOpenId={setPlayerId} onOpenGame={openGame} />
            : (STUDY_PAGES as readonly string[]).includes(page) ? <Study page={page} player={who} fen={analysisFen} onAnalyze={analyze} />
            : null}
        </main>
      </div>

      <nav className="tabbar" aria-label="Navegación principal">
        {(["inicio", "cpu", "tacticas", "partidas"] as PageKey[]).map((k) => {
          const p = PAGES.find((x) => x.key === k)!;
          const short = { inicio: "Inicio", cpu: "Jugar", tacticas: "Tácticas", partidas: "Partidas" }[k as "inicio"];
          return <button key={k} className={page === k ? "on" : ""} onClick={() => go(k)}><Icon name={p.icon} /><span>{short}</span></button>;
        })}
        <button onClick={() => setDrawer(true)}><Icon name="menu" /><span>Menú</span></button>
      </nav>
    </div>
  );
}
