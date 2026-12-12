import { useCallback, useEffect, useRef, useState } from "react";
import Cpu from "./Cpu";
import Dashboard from "./Dashboard";
import History from "./History";
import Icon from "./icons";
import Live from "./Live";
import Players from "./Players";
import Study from "./Study";
import Versus from "./Versus";
import Perfil, { Avatar, LoginScreen } from "./Perfil";
import { goLogin, returnTo, useAuth } from "./auth";
import { PAGES, STUDY_PAGES, type PageKey } from "./pages";
import LangSwitch from "./LangSwitch";
import { t, tt } from "./i18n";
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

const KEYS: PageKey[] = [...PAGES.map((p) => p.key), "login"];
const parseHash = (): { key: PageKey; sub: string } => {
  const [k, ...rest] = location.hash.replace(/^#\//, "").split("/");
  return { key: KEYS.includes(k as PageKey) ? (k as PageKey) : "inicio", sub: rest.join("/") };
};
const fromHash = (): PageKey => parseHash().key;
const goHash = (h: string) => { if (location.hash !== h) location.hash = h; };

export default function App() {
  const [page, setPage] = useState<PageKey>(fromHash);
  const [sub, setSub] = useState(() => parseHash().sub);
  const [remote, setRemote] = useState<boolean | null>(null); // ¿entra desde fuera de este equipo (túnel o red)?
  const [incoming, setIncoming] = useState(0);
  const auth = useAuth();
  const [drawer, setDrawer] = useState(false);
  const [acct, setAcct] = useState(false); // menú de la cuenta en celular y tablet
  const [playerId, setPlayerId] = useState<string | null>(null); // perfil abierto en «Jugadores»
  const [openId, setOpenId] = useState<string | null>(null); // partida abierta en «Historial»
  const [analysisFen, setAnalysisFen] = useState<string | null>(null);
  const [me, setMe] = useState(() => localStorage.getItem("studyPlayer") || "");
  const [roster, setRoster] = useState<PlayerRow[]>([]);
  const [sound, setSound] = useState(() => localStorage.getItem("sound") !== "off");
  const [theme, setTheme] = useState<"dark" | "light">(() => (document.documentElement.dataset.theme === "light" ? "light" : "dark"));
  const toggleTheme = () => {
    const nt = theme === "dark" ? "light" : "dark";
    setTheme(nt);
    document.documentElement.dataset.theme = nt;
    localStorage.setItem("theme", nt);
  };
  const beep = useBeep(sound);
  const onAlert = useCallback((e: LogEntry) => { if (e.severity !== "info") beep(); }, [beep]);
  const { status, game, connected } = useLive(onAlert, remote === false); // quien entra desde fuera no ve la cámara

  useEffect(() => {
    const h = () => { const r = parseHash(); setPage(r.key); setSub(r.sub); setDrawer(false); window.scrollTo(0, 0); setAcct(false); };
    window.addEventListener("hashchange", h);
    return () => window.removeEventListener("hashchange", h);
  }, []);
  useEffect(() => { api<{ remote: boolean }>("/api/online/whoami").then((r) => setRemote(r.remote)).catch(() => setRemote(false)); }, []);
  const loadRoster = useCallback(() => {
    if (remote !== false) return;
    api<{ players: PlayerRow[] }>("/api/players").then((r) => setRoster(r.players)).catch(() => undefined);
  }, [remote]);
  useEffect(loadRoster, [loadRoster, page]);
  const who = auth.user ? auth.user.player_id : roster.some((p) => p.id === me) ? me : "";

  const go = (k: PageKey) => {
    setDrawer(false);
    setAnalysisFen(null);
    if (k === "partidas") setOpenId(null);
    if (k === "jugadores") setPlayerId(null);
    if (location.hash !== `#/${k}`) location.hash = `#/${k}`; else window.scrollTo(0, 0);
  };
  const openGame = (id: string) => { setOpenId(id); location.hash = "#/partidas"; };
  const meRow = roster.find((p) => p.id === who) ?? (auth.user ? ({ id: auth.user.player_id, name: auth.user.username } as PlayerRow) : null);
  const analyze = (fen: string) => { setAnalysisFen(fen); location.hash = "#/analisis"; };

  // desafíos que te hacen: se consulta el lobby cada 6 s (también sirve para aparecer «en línea»)
  const prevIncoming = useRef(0);
  useEffect(() => {
    if (remote !== false || !who) { setIncoming(0); return; }
    const name = roster.find((p) => p.id === who)?.name ?? "";
    const tick = () => api<{ incoming: unknown[] }>(`/api/online/lobby?name=${encodeURIComponent(name)}&player_id=${who}`)
      .then((r) => setIncoming(r.incoming.length)).catch(() => undefined);
    void tick();
    const iv = window.setInterval(tick, 6000);
    return () => clearInterval(iv);
  }, [remote, who, roster]);
  useEffect(() => { if (incoming > prevIncoming.current) beep(); prevIncoming.current = incoming; }, [incoming, beep]);

  const alert = status?.tracker?.alert;
  const info = PAGES.find((p) => p.key === page) ?? PAGES[0];
  const playing = status?.mode === "playing";
  useEffect(() => {
    document.title = alert ? `⚠ ${tt(alert.message).slice(0, 40)} — Ajedrank` : page === "inicio" ? "Ajedrank" : `${info.title} — Ajedrank`;
  }, [alert, page, info.title]);

  const groups = [...new Set(PAGES.map((p) => p.group))];
  const item = (k: PageKey) => {
    const p = PAGES.find((x) => x.key === k)!;
    return (
      <button key={k} className={`navitem ${page === k ? "on" : ""}`} onClick={() => (k === "perfil" && !auth.user ? goLogin() : go(k))} aria-current={page === k ? "page" : undefined}>
        {k === "perfil" && auth.user ? <Avatar user={auth.user} size={20} /> : <Icon name={p.icon} />}
        <span>{k === "perfil" ? (auth.user ? auth.user.username : t("Iniciar sesión")) : p.label}</span>
        {k === "camara" && playing && <span className="livedot" title={t("Partida en curso")} />}
        {k === "versus" && incoming > 0 && <span className="badge" title={t("Te han desafiado")}>{incoming}</span>}
      </button>
    );
  };

  if (remote === null) return <p className="muted" style={{ padding: 24 }}>{t("Cargando…")}</p>;
  if (page === "login") {
    return <LoginScreen auth={auth} remote={remote} onGuest={() => { const r = returnTo(); if (r === "/") goHash(remote ? "#/versus" : "#/inicio"); else location.href = r; }} />;
  }
  if (remote) {
    // Visitante desde fuera de este equipo (por el túnel): solo puede jugar partidas online.
    return (
      <div className="content remoteshell">
        <header className="topbar" style={{ display: "flex" }}>
          <button className="brand small" onClick={() => goHash("#/versus")}><img className="logo" src={`${import.meta.env.BASE_URL}pieces/wn.svg`} alt="" /><span>Ajedrank</span></button>
          <span className="row">
            <button className={page !== "perfil" ? "on" : "ghost"} onClick={() => goHash("#/versus")}>{t("Jugar")}</button>
            <button className={page === "perfil" ? "on" : "ghost"} onClick={() => (auth.user ? goHash("#/perfil") : goLogin())}>
              {auth.user ? <><Avatar user={auth.user} size={20} /> {auth.user.username}</> : t("Iniciar sesión")}
            </button>
            {auth.user && <button className="ghost" onClick={() => void auth.logout()}>{t("Cerrar sesión")}</button>}
            <LangSwitch />
          </span>
        </header>
        <main>
          {page === "perfil" ? <Perfil auth={auth} remote roster={[]} onChanged={() => undefined} /> : (
            <>
              <div className="pagehead"><h2>{t("Jugar online")}</h2><p>{t("Acepta un desafío con un código o enlace, o abre una partida en el lobby.")}</p></div>
              {!auth.user && auth.ready && (auth.auth.google || auth.auth.dev) && (
                <p className="notice"><span>{t("Entra con tu cuenta para jugar partidas")} <b>ranked</b> {t("y tener tu perfil y tu ELO. También puedes jugar como invitado.")}</span>
                  <button className="primary" onClick={goLogin}>{t("Iniciar sesión")}</button></p>
              )}
              <Versus remote me={meRow} players={[]} sub={page === "versus" ? sub : ""} go={goHash} />
            </>
          )}
        </main>
      </div>
    );
  }

  const toolbar = (
    <div className="toolbar">
      <span className={`conn ${connected ? "up" : "down"}`} title={connected ? t("conectado") : t("sin conexión")}><span className="conntxt">{connected ? t("conectado") : t("sin conexión")}</span></span>
      <button className="ghost iconbtn" title={sound ? t("Sonido de alertas activado") : t("Sonido de alertas silenciado")} aria-label={t("Sonido de alertas")} aria-pressed={sound}
              onClick={() => { const v = !sound; setSound(v); localStorage.setItem("sound", v ? "on" : "off"); }}>
        <Icon name={sound ? "bell" : "bellOff"} size={18} />
      </button>
      <button className="ghost iconbtn" title={theme === "dark" ? t("Cambiar a tema claro") : t("Cambiar a tema oscuro")} aria-label={t("Cambiar tema")} onClick={toggleTheme}>
        <Icon name={theme === "dark" ? "sun" : "moon"} size={18} />
      </button>
      <LangSwitch />
    </div>
  );

  return (
    <div className="shell">
      {drawer && <div className="scrim" onClick={() => setDrawer(false)} />}
      <aside className={`sidebar ${drawer ? "open" : ""}`}>
        <button className="brand" onClick={() => go("inicio")} aria-label={t("Ir al inicio")}>
          <img className="logo" src={`${import.meta.env.BASE_URL}pieces/wn.svg`} alt="" /><span>Ajedrank</span>
        </button>
        {groups.map((g) => (
          <div key={g || "top"} className="navgroup">
            {g && <div className="navtitle">{g}</div>}
            {PAGES.filter((p) => p.group === g).map((p) => item(p.key))}
          </div>
        ))}
        <div className="sidefoot">
          {auth.user ? (
            <div className="acct">
              <button className="acctuser" onClick={() => go("perfil")} title={t("Ver mi perfil")}>
                <Avatar user={auth.user} size={32} />
                <span><b>{auth.user.username}</b><small>{t("Jugando con tu cuenta")}</small></span>
              </button>
              <button className="logoutbtn" onClick={() => void auth.logout()}><Icon name="logout" size={16} /> {t("Cerrar sesión")}</button>
            </div>
          ) : (
            <div className="acct">
              {(auth.auth.google || auth.auth.dev) && (
                <button className="primary loginbtn" onClick={goLogin}><Icon name="user" size={18} /> {t("Iniciar sesión")}</button>
              )}
              <label className="whoami">
                <span className="navtitle">{t("Jugador")}</span>
                <select value={who} onChange={(e) => { setMe(e.target.value); localStorage.setItem("studyPlayer", e.target.value); }} aria-label={t("Jugador activo")}>
                  <option value="">{t("Invitado")}</option>
                  {roster.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                </select>
              </label>
            </div>
          )}
        </div>
      </aside>

      <div className="content">
        <div className="deskbar">{toolbar}</div>
        <header className="topbar">
          <button className="ghost iconbtn" onClick={() => setDrawer(true)} aria-label={t("Abrir menú")}><Icon name="menu" /></button>
          <button className="brand small" style={{ marginRight: "auto" }} onClick={() => go("inicio")}><img className="logo" src={`${import.meta.env.BASE_URL}pieces/wn.svg`} alt="" /><span>Ajedrank</span></button>
          <div className="acctwrap">
            <button className="ghost iconbtn acctbtn" onClick={() => setAcct(!acct)} aria-label={auth.user ? t("Mi perfil") : t("Iniciar sesión")} aria-expanded={acct} aria-haspopup="menu">
              {auth.user ? <Avatar user={auth.user} size={30} /> : <Icon name="user" size={22} />}
              <span className={`statusdot ${connected ? "up" : "down"}`} title={connected ? t("conectado") : t("sin conexión")} />
            </button>
            {acct && (
              <>
                <div className="acctscrim" onClick={() => setAcct(false)} />
                <div className="acctmenu" role="menu">
                  {auth.user ? (
                    <button role="menuitem" className="acctuser" onClick={() => { setAcct(false); go("perfil"); }}>
                      <Avatar user={auth.user} size={36} />
                      <span><b>{auth.user.username}</b><small>{t("Mi perfil")}</small></span>
                    </button>
                  ) : (auth.auth.google || auth.auth.dev) ? (
                    <button role="menuitem" className="primary loginbtn" onClick={() => { setAcct(false); goLogin(); }}><Icon name="user" size={18} /> {t("Iniciar sesión")}</button>
                  ) : null}
                  <div className="acctrow"><span className={`conn ${connected ? "up" : "down"}`}>{connected ? t("conectado") : t("sin conexión")}</span></div>
                  <button role="menuitem" className="acctrow" aria-pressed={sound} onClick={() => { const v = !sound; setSound(v); localStorage.setItem("sound", v ? "on" : "off"); }}>
                    <Icon name={sound ? "bell" : "bellOff"} size={18} /> <span>{sound ? t("Sonido de alertas activado") : t("Sonido de alertas silenciado")}</span>
                  </button>
                  <button role="menuitem" className="acctrow" onClick={toggleTheme}>
                    <Icon name={theme === "dark" ? "sun" : "moon"} size={18} /> <span>{theme === "dark" ? t("Cambiar a tema claro") : t("Cambiar a tema oscuro")}</span>
                  </button>
                  <div className="acctrow"><span>{t("Idioma")}</span><LangSwitch /></div>
                  {auth.user && <button role="menuitem" className="logoutbtn" onClick={() => { setAcct(false); void auth.logout(); }}><Icon name="logout" size={16} /> {t("Cerrar sesión")}</button>}
                </div>
              </>
            )}
          </div>
        </header>
        <main>
          {page !== "inicio" && (
            <div className="pagehead"><h2>{info.title}</h2>{info.desc && <p>{info.desc}</p>}</div>
          )}
          {page === "inicio" ? <Dashboard player={who} players={roster} status={status} go={go} openGame={openGame} />
            : page === "camara" ? <Live status={status} game={game} connected={connected} />
            : page === "cpu" ? <Cpu />
            : page === "versus" ? <Versus remote={false} me={meRow} players={roster} sub={sub} go={goHash} onOpenGame={openGame} />
            : page === "partidas" ? <History openId={openId} setOpenId={setOpenId} />
            : page === "perfil" ? <Perfil auth={auth} remote={false} roster={roster} onOpenGame={openGame} onChanged={loadRoster} />
            : page === "jugadores" ? <Players openId={playerId} setOpenId={setPlayerId} onOpenGame={openGame} />
            : (STUDY_PAGES as readonly string[]).includes(page) ? <Study page={page} player={who} fen={analysisFen} onAnalyze={analyze} />
            : null}
        </main>
      </div>

      <nav className="tabbar" aria-label={t("Navegación principal")}>
        {(["inicio", "cpu", "tacticas", "partidas"] as PageKey[]).map((k) => {
          const p = PAGES.find((x) => x.key === k)!;
          const short = { inicio: t("Inicio"), cpu: t("Jugar"), tacticas: t("Tácticas"), partidas: t("Partidas") }[k as "inicio"];
          return <button key={k} className={page === k ? "on" : ""} onClick={() => go(k)}><Icon name={p.icon} /><span>{short}</span></button>;
        })}
        <button onClick={() => setDrawer(true)}><Icon name="menu" /><span>{t("Menú")}</span></button>
      </nav>
    </div>
  );
}
