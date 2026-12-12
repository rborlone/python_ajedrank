import { getLang } from "./i18n";

/** Notación inglesa (Nf3) -> española (Cf3), igual que en el resto de la app. */
const MAP: Record<string, string> = { K: "R", Q: "D", R: "T", B: "A", N: "C" };
export function toEs(san: string): string {
  if (getLang() === "en") return san;
  const t = san.replace(/=([QRBN])/, (_, p) => "=" + MAP[p]);
  return /^[KQRBN]/.test(t) ? MAP[t[0]] + t.slice(1) : t;
}

const MAP_EN: Record<string, string> = { R: "K", D: "Q", T: "R", A: "B", C: "N" };
/** Notación española (Cf3) -> inglesa (Nf3). */
export function fromEs(san: string): string {
  const x = san.replace(/=([RDTAC])/, (_, p) => "=" + MAP_EN[p]);
  return /^[RDTAC]/.test(x) ? MAP_EN[x[0]] + x.slice(1) : x;
}
/** Jugada en español tal como la da el servidor, en la notación del idioma actual. */
export const sanLocal = (sanEs: string): string => (getLang() === "en" ? fromEs(sanEs) : sanEs);
