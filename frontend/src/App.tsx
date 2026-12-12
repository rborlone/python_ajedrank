import { useCallback, useEffect, useRef, useState } from "react";
import History from "./History";
import Cpu from "./Cpu";
import Live from "./Live";
import Players from "./Players";
import Study from "./Study";
import { useLive, type LogEntry } from "./api";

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

export default function App() {
  const [tab, setTab] = useState<"live" | "cpu" | "study" | "history" | "players">("live");
  const [playerId, setPlayerId] = useState<string | null>(null);
  const [openId, setOpenId] = useState<string | null>(null);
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

  const alert = status?.tracker?.alert;
  useEffect(() => {
    document.title = alert ? `⚠ ${alert.message.slice(0, 40)} — Ajedrank` : "Ajedrank";
  }, [alert]);

  return (
    <div className="app">
      <header>
        <h1><img className="logo" src={`${import.meta.env.BASE_URL}pieces/wn.svg`} alt="" />Ajedrank</h1>
        <nav>
          <button className={tab === "live" ? "on" : ""} onClick={() => setTab("live")}>En vivo</button>
          <button className={tab === "cpu" ? "on" : ""} onClick={() => setTab("cpu")}>Vs CPU</button>
          <button className={tab === "study" ? "on" : ""} onClick={() => setTab("study")}>Estudio</button>
          <button className={tab === "history" ? "on" : ""} onClick={() => { setTab("history"); setOpenId(null); }}>Partidas</button>
          <button className={tab === "players" ? "on" : ""} onClick={() => { setTab("players"); setPlayerId(null); }}>Jugadores</button>
        </nav>
        <div className="row">
          <button
            className="ghost themebtn"
            title={sound ? "Sonido de alertas activado" : "Sonido de alertas silenciado"}
            aria-label="Sonido de alertas"
            aria-pressed={sound}
            onClick={() => { const v = !sound; setSound(v); localStorage.setItem("sound", v ? "on" : "off"); }}
          >
            {sound ? (
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9" /><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" /></svg>
            ) : (
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M8.7 3A6 6 0 0 1 18 8c0 2.6.4 4.6.9 6" /><path d="M17 17H3s3-2 3-9c0-.9.2-1.7.5-2.4" /><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" /><path d="m2 2 20 20" /></svg>
            )}
          </button>
          <button className="ghost themebtn" title={theme === "dark" ? "Cambiar a tema claro" : "Cambiar a tema oscuro"} aria-label="Cambiar tema" onClick={toggleTheme}>
            {theme === "dark" ? (
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></svg>
            ) : (
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" /></svg>
            )}
          </button>
          <span className={`conn ${connected ? "up" : "down"}`}>{connected ? "conectado" : "sin conexión"}</span>
        </div>
      </header>
      <main>
        {tab === "live" ? <Live status={status} game={game} connected={connected} />
          : tab === "cpu" ? <Cpu />
          : tab === "study" ? <Study />
          : tab === "history" ? <History openId={openId} setOpenId={setOpenId} />
          : <Players openId={playerId} setOpenId={setPlayerId} onOpenGame={(id) => { setOpenId(id); setTab("history"); }} />}
      </main>
    </div>
  );
}
