import { useEffect, useState } from "react";
import { Chess } from "chess.js";
import Board from "./Board";
import Icon from "./icons";
import { NEWS, type PageKey } from "./pages";
import { getLang, t, tt } from "./i18n";
import { api, resultText, type GameSummary, type PlayerRow, type Status } from "./api";

interface Puzzle { id: string; fen: string; moves: string[]; rating: number; themes: string[] }
interface Profile { rating: number; solved: number; failed: number; streak: number; best_streak: number }
interface Lesson { id: string; title: string; level: string; minutes: number; summary: string; steps: unknown[] }
type Progress = Record<string, { step: number; done: boolean }>;

const fmtDay = (iso: string) => {
  const d = new Date(iso);
  const days = Math.floor((Date.now() - d.getTime()) / 86400000);
  return days <= 0 ? t("hoy") : days === 1 ? t("ayer") : d.toLocaleDateString(getLang(), { day: "numeric", month: "short" });
};
const newsDay = (s: string) => new Date(s + "T12:00:00").toLocaleDateString(getLang(), { day: "numeric", month: "short" });

function Stat({ icon, label, value, hint }: { icon: Parameters<typeof Icon>[0]["name"]; label: string; value: string | number; hint?: string }) {
  return (
    <div className="kpi">
      <span className="kpi-ico"><Icon name={icon} size={18} /></span>
      <div><div className="kpi-v">{value}</div><div className="kpi-l">{label}</div>{hint && <div className="kpi-h">{hint}</div>}</div>
    </div>
  );
}

export default function Dashboard({ player, players, status, go, openGame }: {
  player: string; players: PlayerRow[]; status: Status | null; go: (k: PageKey) => void; openGame: (id: string) => void;
}) {
  const [games, setGames] = useState<GameSummary[] | null>(null);
  const [daily, setDaily] = useState<Puzzle | null>(null);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [lessons, setLessons] = useState<Lesson[]>([]);
  const [progress, setProgress] = useState<Progress>({});
  const q = player ? `?player=${encodeURIComponent(player)}` : "";

  useEffect(() => { api<{ games: GameSummary[] }>("/api/games").then((r) => setGames(r.games)).catch(() => setGames([])); }, []);
  useEffect(() => { api<Puzzle>("/api/study/puzzles/daily").then(setDaily).catch(() => setDaily(null)); }, []);
  useEffect(() => { api<Profile>(`/api/study/profile${q}`).then(setProfile).catch(() => setProfile(null)); }, [q]);
  useEffect(() => {
    api<{ lessons: Lesson[]; progress: Progress }>(`/api/study/lessons${q}`).then((r) => { setLessons(r.lessons); setProgress(r.progress); }).catch(() => undefined);
  }, [q]);

  const me = players.find((p) => p.id === player);
  const recent = (games ?? []).filter((g) => !g.live).slice(0, 5);
  const total = games?.length ?? 0;
  const vsCpu = (games ?? []).filter((g) => g.vs === "cpu").length;
  const doneLessons = lessons.filter((l) => progress[l.id]?.done).length;
  const nextLesson = lessons.find((l) => !progress[l.id]?.done);
  const started = nextLesson ? progress[nextLesson.id] : undefined;

  // Puzzle del día: el lado que juega es el contrario al que movió primero (el movimiento 0 lo hace el rival).
  let dailyFen = daily?.fen ?? "", turnLabel = "";
  if (daily) {
    try { const c = new Chess(daily.fen); const m = daily.moves[0]; c.move({ from: m.slice(0, 2), to: m.slice(2, 4), promotion: m[4] }); dailyFen = c.fen(); turnLabel = c.turn() === "w" ? "w" : "b"; } catch { /* usa la posición original */ }
  }
  const flip = turnLabel === "b";

  return (
    <div className="dash">
      <section className="hero">
        <div>
          <h2>{me ? t("Hola, {name}", { name: me.name }) : t("Bienvenido a Ajedrank")}</h2>
          <p>{status?.mode === "playing" ? t("Tienes una partida con cámara en curso.") : t("Juega, resuelve tácticas y aprende ajedrez. Todo en un solo lugar.")}</p>
          <div className="row wrap">
            {status?.mode === "playing"
              ? <button className="primary" onClick={() => go("camara")}><Icon name="camera" size={18} /> {t("Volver a la partida")}</button>
              : <button className="primary" onClick={() => go("cpu")}><Icon name="play" size={18} /> {t("Jugar contra la CPU")}</button>}
            <button onClick={() => go("camara")}><Icon name="camera" size={18} /> {t("Partida con cámara")}</button>
            <button onClick={() => go("tacticas")}><Icon name="target" size={18} /> {t("Tácticas")}</button>
          </div>
        </div>
      </section>

      <section className="kpis">
        <Stat icon="trophy" label="ELO" value={me ? me.rating : "—"} hint={me ? t("máx. {n}", { n: me.peak }) : t("elige un jugador")} />
        <Stat icon="target" label={t("Puntaje de tácticas")} value={profile?.rating ?? "—"} hint={profile ? t("{n} resueltos", { n: profile.solved }) : undefined} />
        <Stat icon="flame" label={t("Racha de tácticas")} value={profile?.streak ?? 0} hint={profile ? t("mejor: {n}", { n: profile.best_streak }) : undefined} />
        <Stat icon="history" label={t("Partidas guardadas")} value={total} hint={t("{n} contra la CPU", { n: vsCpu })} />
      </section>

      <div className="dashgrid">
        <section className="card daily">
          <h3>{t("Puzzle del día")}</h3>
          {daily ? (
            <div className="dailybox">
              <div className="miniboard"><Board fen={dailyFen} flipped={flip} /></div>
              <div className="dailyinfo">
                <div className="tag">{turnLabel === "w" ? t("Juegan las blancas") : t("Juegan las negras")}</div>
                <p className="muted small">{t("Dificultad {n}. Encuentra la mejor jugada.", { n: daily.rating })}</p>
                <button className="primary" onClick={() => go("tacticas")}>{t("Resolver")} <Icon name="arrow" size={16} /></button>
              </div>
            </div>
          ) : <p className="muted">{t("No hay puzzle disponible.")}</p>}
        </section>

        <section className="card">
          <div className="row between"><h3>{t("Partidas recientes")}</h3><button className="link" onClick={() => go("partidas")}>{t("Ver todas")}</button></div>
          {games === null ? <p className="muted">{t("Cargando…")}</p> : recent.length === 0 ? (
            <div className="empty"><p className="muted">{t("Aún no hay partidas guardadas.")}</p><button onClick={() => go("cpu")}>{t("Jugar la primera")}</button></div>
          ) : (
            <ul className="mini">
              {recent.map((g) => (
                <li key={g.id}><button className="gamerow" onClick={() => openGame(g.id)}>
                  <span className="who"><b>{tt(g.white)}</b> <span className="muted">vs</span> <b>{tt(g.black)}</b></span>
                  <span className="muted small">{g.vs === "cpu" ? t("Vs CPU") : t("Cámara")} · {t("{n} jug.", { n: g.moves })} · {fmtDay(g.started_at)}</span>
                  <span className="tag">{g.result === "*" ? t("en curso") : resultText(g.result)}</span>
                </button></li>
              ))}
            </ul>
          )}
        </section>

        <section className="card">
          <div className="row between"><h3>{t("Sigue aprendiendo")}</h3><button className="link" onClick={() => go("lecciones")}>{t("Lecciones")}</button></div>
          {nextLesson ? (
            <div className="lessonnext">
              <b>{tt(nextLesson.title)}</b>
              <span className="muted small">{tt(nextLesson.level)} · {t("{n} min", { n: nextLesson.minutes })}</span>
              <p className="muted small">{tt(nextLesson.summary)}</p>
              <div className="bar"><i style={{ width: `${started ? Math.min(100, (started.step / nextLesson.steps.length) * 100) : 0}%` }} /></div>
              <button className="primary" onClick={() => go("lecciones")}>{started ? t("Continuar") : t("Empezar")} <Icon name="arrow" size={16} /></button>
            </div>
          ) : <p className="muted">{lessons.length ? t("¡Completaste todas las lecciones!") : t("Cargando…")}</p>}
          {lessons.length > 0 && <p className="muted small">{t("{done} de {total} lecciones completadas", { done: doneLessons, total: lessons.length })}</p>}
          <div className="shortcuts">
            <button onClick={() => go("aperturas")}><Icon name="book" size={16} /> {t("Aperturas")}</button>
            <button onClick={() => go("clasicas")}><Icon name="trophy" size={16} /> {t("Clásicas")}</button>
            <button onClick={() => go("analisis")}><Icon name="activity" size={16} /> {t("Análisis")}</button>
          </div>
        </section>

        <section className="card">
          <div className="row between"><h3>{t("Ranking")}</h3><button className="link" onClick={() => go("jugadores")}>{t("Ver jugadores")}</button></div>
          {players.length === 0 ? <p className="muted">{t("Registra jugadores para ver la clasificación.")}</p> : (
            <ol className="rank">
              {[...players].sort((a, b) => b.rating - a.rating).slice(0, 5).map((p, i) => (
                <li key={p.id} className={p.id === player ? "me" : ""}><span className="pos">{i + 1}</span><span>{p.name}</span><b>{p.rating}</b></li>
              ))}
            </ol>
          )}
        </section>

        <section className="card news">
          <h3>{t("Novedades")}</h3>
          <ul>
            {NEWS.map((n) => (
              <li key={n.title}><span className="nd">{newsDay(n.date)}</span><div><b>{n.title}</b><p className="muted small">{n.text}</p></div></li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  );
}
