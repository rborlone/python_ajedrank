import { useEffect, useMemo, useState } from "react";
import { Chess } from "chess.js";
import Board, { type Arrow } from "./Board";
import { t } from "./i18n";

const PROMO: Record<string, string> = { q: t("Dama"), r: t("Torre"), b: t("Alfil"), n: t("Caballo") };

/** Tablero jugable: valida las jugadas con chess.js (clic o arrastre) y avisa con la jugada en formato uci. */
export default function PlayBoard({
  fen, flipped = false, enabled = true, lastMove = null, arrows = [], marks = [], onMove,
}: {
  fen: string; flipped?: boolean; enabled?: boolean; lastMove?: string | null; arrows?: Arrow[]; marks?: string[];
  onMove?: (uci: string) => void;
}) {
  const [sel, setSel] = useState<string | null>(null);
  const [promo, setPromo] = useState<{ from: string; to: string; opts: string[] } | null>(null);
  useEffect(() => { setSel(null); setPromo(null); }, [fen]);

  const { legal, checkSquare } = useMemo(() => {
    const c = new Chess(fen);
    const legal: Record<string, string[]> = {};
    for (const m of c.moves({ verbose: true })) (legal[m.from] ??= []).push(m.to + (m.promotion ?? ""));
    let checkSquare: string | null = null;
    if (c.isCheck()) {
      for (const row of c.board()) for (const p of row) if (p && p.type === "k" && p.color === c.turn()) checkSquare = p.square;
    }
    return { legal, checkSquare };
  }, [fen]);

  const active = enabled && !!onMove;
  const tryMove = (from: string, to: string): boolean => {
    const opts = (legal[from] ?? []).filter((t) => t.startsWith(to));
    if (!opts.length) return false;
    if (opts[0].length === 3) setPromo({ from, to, opts });
    else onMove?.(from + to);
    return true;
  };
  const click = (sq: string) => {
    if (!active) return;
    if (sel && tryMove(sel, sq)) return;
    setSel(legal[sq] ? sq : null);
  };
  const targets = sel ? [...new Set((legal[sel] ?? []).map((t) => t.slice(0, 2)))] : [];

  return (
    <>
      <Board
        fen={fen} flipped={flipped} lastMove={lastMove} arrows={arrows} alertSquares={marks} selected={sel} targets={targets} checkSquare={checkSquare}
        onSquare={active ? click : undefined}
        canDrag={(sq) => active && !!legal[sq]}
        onDragStart={setSel}
        onMove={(from, to) => { if (!tryMove(from, to)) setSel(null); }}
      />
      {promo && (
        <div className="row wrap">
          <span className="muted">{t("Coronar en:")}</span>
          {promo.opts.map((o) => <button key={o} onClick={() => { setPromo(null); onMove?.(promo.from + o); }}>{PROMO[o[2]] ?? o[2]}</button>)}
          <button className="ghost" onClick={() => setPromo(null)}>{t("Cancelar")}</button>
        </div>
      )}
    </>
  );
}
