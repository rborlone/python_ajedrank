/** Notación inglesa (Nf3) -> española (Cf3), igual que en el resto de la app. */
const MAP: Record<string, string> = { K: "R", Q: "D", R: "T", B: "A", N: "C" };
export function toEs(san: string): string {
  const t = san.replace(/=([QRBN])/, (_, p) => "=" + MAP[p]);
  return /^[KQRBN]/.test(t) ? MAP[t[0]] + t.slice(1) : t;
}
