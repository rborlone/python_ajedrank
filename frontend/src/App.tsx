import { useCallback, useEffect, useRef, useState } from "react";
import History from "./History";
import Live from "./Live";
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
  const [tab, setTab] = useState<"live" | "history">("live");
  const [openId, setOpenId] = useState<string | null>(null);
  const [sound, setSound] = useState(() => localStorage.getItem("sound") !== "off");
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
        <h1>♞ Ajedrank</h1>
        <nav>
          <button className={tab === "live" ? "on" : ""} onClick={() => setTab("live")}>En vivo</button>
          <button className={tab === "history" ? "on" : ""} onClick={() => { setTab("history"); setOpenId(null); }}>Partidas</button>
        </nav>
        <div className="row">
          <button
            className="ghost"
            title="Sonido en las alertas"
            onClick={() => { const v = !sound; setSound(v); localStorage.setItem("sound", v ? "on" : "off"); }}
          >
            {sound ? "🔔" : "🔕"}
          </button>
          <span className={`conn ${connected ? "up" : "down"}`}>{connected ? "conectado" : "sin conexión"}</span>
        </div>
      </header>
      <main>
        {tab === "live" ? <Live status={status} game={game} connected={connected} /> : <History openId={openId} setOpenId={setOpenId} />}
      </main>
    </div>
  );
}
