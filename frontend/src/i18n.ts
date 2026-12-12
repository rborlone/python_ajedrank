/**
 * Traducciones. El texto original está en español y SE USA COMO CLAVE: t("Iniciar sesión").
 * El inglés vive en `en/*.ts` (cada archivo exporta `default` un Record<string,string>); si falta una clave se muestra el español.
 * Una misma palabra con sentidos distintos se separa con contexto: t("Inicio|jugadas") se ve «Inicio» en español.
 * Variables: t("Juegas como {name}", { name }). Los textos que llegan del servidor (errores, alertas) pasan por tt().
 */
export type Lang = "es" | "en";
export const LANGS: { code: Lang; label: string; short: string }[] = [
  { code: "es", label: "Español", short: "ES" },
  { code: "en", label: "English", short: "EN" },
];

const files = import.meta.glob<{ default: Record<string, string> }>("./en/*.ts", { eager: true });
const EN: Record<string, string> = Object.assign({}, ...Object.values(files).map((m) => m.default));

// Claves con {variables} (p. ej. mensajes del servidor): se comparan como patrones.
const PATTERNS: { re: RegExp; keys: string[]; out: string }[] = Object.entries(EN)
  .filter(([k]) => /\{\w+\}/.test(k))
  .map(([k, v]) => {
    const keys: string[] = [];
    const src = k.replace(/[.*+?^$()|[\]\\]/g, "\\$&").replace(/\{(\w+)\}/g, (_, n) => { keys.push(n); return "(.+?)"; });
    return { re: new RegExp(`^${src}$`, "s"), keys, out: v };
  });

const detect = (): Lang => {
  const saved = localStorage.getItem("lang");
  if (saved === "es" || saved === "en") return saved;
  return navigator.language?.toLowerCase().startsWith("es") ? "es" : "en";
};
let current: Lang = detect();
document.documentElement.lang = current;

export const getLang = (): Lang => current;
/** Cambia el idioma y recarga la vista (las páginas se redibujan con los textos nuevos). */
export function setLang(l: Lang) {
  if (l === current) return;
  localStorage.setItem("lang", l);
  location.reload();
}

const fill = (s: string, vars?: Record<string, string | number>) =>
  vars ? s.replace(/\{(\w+)\}/g, (m, n) => (n in vars ? String(vars[n]) : m)) : s;

/** Traduce un texto escrito en español. */
export function t(es: string, vars?: Record<string, string | number>): string {
  const base = es.split("|")[0]; // «Inicio|jugadas»: lo que va tras | solo distingue el contexto en inglés
  const out = current === "en" ? EN[es] ?? base : base;
  return fill(out, vars);
}

/** Traduce un texto que viene del servidor (en español), incluidos los que llevan números o casillas. */
export function tt(es: string | null | undefined): string {
  if (!es || current === "es") return es ?? "";
  if (EN[es]) return EN[es];
  for (const p of PATTERNS) {
    const m = p.re.exec(es);
    if (m) return fill(p.out, Object.fromEntries(p.keys.map((k, i) => [k, tt(m[i + 1])])));
  }
  return es;
}

/** Jugada en la notación del idioma: Cf3 en español, Nf3 en inglés. */
export const sanOf = (san: string, sanEs?: string | null) => (current === "en" ? san : sanEs ?? san);

/** En inglés, descarga del servidor los nombres de aperturas (español -> original). Si falla (p. ej. visitante remoto) se ignora. */
export async function loadServerNames(): Promise<void> {
  if (current !== "en") return;
  try {
    const r = await fetch("/api/i18n/openings");
    if (r.ok) for (const [es, en] of Object.entries((await r.json()) as Record<string, string>)) if (!(es in EN)) EN[es] = en;
  } catch { /* sin red: se queda en español */ }
}
