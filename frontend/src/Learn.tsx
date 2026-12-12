import { useEffect, useState } from "react";
import { Chess } from "chess.js";
import Board from "./Board";
import PlayBoard from "./PlayBoard";
import { api, START_FEN } from "./api";
import { t } from "./i18n";

interface Step { type: "info" | "task"; text: string; fen?: string; arrows?: string[]; accept?: string[]; mate?: boolean; hint?: string; success?: string }
interface Lesson { id: string; title: string; level: string; minutes: number; summary: string; steps: Step[] }
type Progress = Record<string, { step: number; done: boolean }>;

export default function Learn({ player }: { player: string }) {
  const [lessons, setLessons] = useState<Lesson[] | null>(null);
  const [progress, setProgress] = useState<Progress>({});
  const [open, setOpen] = useState<string | null>(null);
  const load = () => api<{ lessons: Lesson[]; progress: Progress }>(`/api/study/lessons?player=${encodeURIComponent(player)}`)
    .then((r) => { setLessons(r.lessons); setProgress(r.progress); }).catch(() => setLessons([]));
  useEffect(() => { void load(); }, [player]); // eslint-disable-line react-hooks/exhaustive-deps

  const lesson = lessons?.find((l) => l.id === open);
  if (lesson) return <LessonView lesson={lesson} player={player} start={progress[lesson.id]?.done ? 0 : Math.min(progress[lesson.id]?.step ?? 0, lesson.steps.length - 1)}
                                 onBack={() => { setOpen(null); void load(); }} />;
  if (!lessons) return <p className="muted">{t("Cargando…")}</p>;
  const done = lessons.filter((l) => progress[l.id]?.done).length;
  return (
    <>
      <p className="muted">{t("Lecciones completadas:")} <b>{done}</b> {t("de")} {lessons.length}. {t("Hazlas en orden: cada una se apoya en la anterior.")}</p>
      <div className="studygrid">
        {lessons.map((l, i) => {
          const p = progress[l.id];
          const pct = p?.done ? 100 : Math.round(((p?.step ?? 0) / l.steps.length) * 100);
          return (
            <button key={l.id} className="card studycard" onClick={() => setOpen(l.id)}>
              <div className="row between"><span className="tag">{i + 1}. {l.level}</span><span className="muted small">{l.minutes} {t("min")}</span></div>
              <h3>{l.title}{p?.done ? " ✓" : ""}</h3>
              <p className="muted small">{l.summary}</p>
              <div className="bar"><div style={{ width: `${pct}%` }} /></div>
            </button>
          );
        })}
      </div>
    </>
  );
}

function LessonView({ lesson, player, start, onBack }: { lesson: Lesson; player: string; start: number; onBack: () => void }) {
  const [i, setI] = useState(start);
  const step = lesson.steps[i];
  const [fen, setFen] = useState(step.fen ?? START_FEN);
  const [result, setResult] = useState<"ok" | "bad" | null>(null);
  const [last, setLast] = useState<string | null>(null);
  const [hint, setHint] = useState(false);
  const isLast = i === lesson.steps.length - 1;
  useEffect(() => { setFen(step.fen ?? START_FEN); setResult(null); setLast(null); setHint(false); }, [i, step]);

  const save = (n: number, done: boolean) => { void api(`/api/study/lessons/${lesson.id}/progress`, "POST", { player: player || null, step: n, done }).catch(() => undefined); };
  const advance = () => { if (isLast) { save(lesson.steps.length, true); onBack(); } else { save(i + 1, false); setI(i + 1); } };

  const onMove = (uci: string) => {
    const c = new Chess(fen);
    try { c.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] }); } catch { return; }
    const ok = step.mate ? c.isCheckmate() : !!step.accept?.includes(uci);
    if (ok) { setFen(c.fen()); setLast(uci); setResult("ok"); }
    else { setResult("bad"); setLast(null); window.setTimeout(() => setResult(null), 1400); }
  };

  const target = step.type === "task" && step.accept?.length ? step.accept[0].slice(0, 2) : null;
  return (
    <div className="live">
      <div className="card boardcard">
        <div className="row between wrap">
          <button className="ghost" onClick={onBack}>{t("← Lecciones")}</button>
          <span className="muted small">{t("Paso {a} de {b}", { a: i + 1, b: lesson.steps.length })}</span>
        </div>
        <div className="bar"><div style={{ width: `${((i + (result === "ok" || step.type === "info" ? 1 : 0)) / lesson.steps.length) * 100}%` }} /></div>
        <div className="boardwrap">
          {step.type === "task"
            ? <PlayBoard fen={fen} enabled={result !== "ok"} lastMove={last} marks={hint && target && !step.mate ? [target] : []} onMove={onMove} />
            : <Board fen={fen} arrows={(step.arrows ?? []).map((uci) => ({ uci }))} />}
        </div>
      </div>
      <div className="card">
        <h3>{lesson.title}</h3>
        <p className="lesson">{step.text}</p>
        {step.type === "task" && result === "ok" && <div className="explain ok"><b>{t("¡Bien hecho!")}</b><p>{step.success}</p></div>}
        {step.type === "task" && result === "bad" && <div className="explain bad"><b>{t("Esa no es.")}</b><p>{step.mate ? t("Eso no es jaque mate. Busca una jugada que deje al rey sin salida.") : step.hint || t("Inténtalo otra vez.")}</p></div>}
        <div className="row wrap">
          {i > 0 && <button className="ghost" onClick={() => setI(i - 1)}>{t("Anterior")}</button>}
          {step.type === "task" && result !== "ok" && step.hint && <button onClick={() => setHint(true)}>{t("Pista")}</button>}
          {(step.type === "info" || result === "ok") && <button className="primary" onClick={advance}>{isLast ? t("Terminar lección") : t("Continuar")}</button>}
          {step.type === "task" && result !== "ok" && <button className="ghost" onClick={advance}>{t("Saltar")}</button>}
        </div>
        {hint && step.hint && <p className="muted">💡 {step.hint}</p>}
      </div>
    </div>
  );
}
