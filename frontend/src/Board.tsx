// Tablero de ajedrez en SVG a partir de un FEN. Sin dependencias externas.
import { useRef, useState } from "react";
import { t } from "./i18n";
const SPRITES = `${import.meta.env.BASE_URL}pieces/`; // imágenes de las piezas: public/pieces/{w|b}{k|q|r|b|n|p}.svg

const S = 100; // tamaño de casilla en unidades del viewBox
const M = 26; // margen para coordenadas

function parseFen(fen: string): (string | null)[][] {
  const rows = fen.split(" ")[0].split("/");
  return rows.map((row) => {
    const out: (string | null)[] = [];
    for (const ch of row) {
      if (/\d/.test(ch)) for (let i = 0; i < Number(ch); i++) out.push(null);
      else out.push(ch);
    }
    return out;
  });
}

export interface Arrow { uci: string; color?: "green" | "red" | "blue" }
const ARROW_COLOR = { green: "#22c55e", red: "#ef4444", blue: "#3b82f6" };

interface Props {
  fen: string;
  lastMove?: string | null; // uci, p. ej. "e2e4"
  alertSquares?: string[];
  flipped?: boolean;
  arrow?: string | null; // uci de la jugada que se quiere señalar, p. ej. "g1f3"
  arrows?: Arrow[]; // varias flechas (p. ej. «mejor jugada» en verde)
  selected?: string | null; // casilla seleccionada (jugar con clics)
  targets?: string[]; // casillas a las que puede ir la pieza seleccionada
  checkSquare?: string | null; // casilla del rey en jaque
  onSquare?: (square: string) => void; // si se da, el tablero es clicable
  canDrag?: (square: string) => boolean; // ¿se puede arrastrar la pieza de esta casilla?
  onDragStart?: (square: string) => void; // al empezar a arrastrar (para mostrar los destinos)
  onMove?: (from: string, to: string) => void; // al soltar una pieza arrastrada en otra casilla
}

export default function Board({ fen, lastMove, alertSquares = [], flipped = false, arrow = null, arrows = [], selected = null, targets = [], checkSquare = null, onSquare, canDrag, onDragStart, onMove }: Props) {
  const grid = parseFen(fen);
  const svgRef = useRef<SVGSVGElement>(null);
  const [drag, setDrag] = useState<{ from: string; piece: string; x: number; y: number; moved: boolean } | null>(null);
  const pos = (r: number, c: number): [number, number] => {
    const rr = flipped ? 7 - r : r;
    const cc = flipped ? 7 - c : c;
    return [M + cc * S, rr * S];
  };
  const at = (e: React.PointerEvent): { x: number; y: number; sq: string | null } => {
    const svg = svgRef.current!;
    const pt = svg.createSVGPoint();
    pt.x = e.clientX;
    pt.y = e.clientY;
    const q = pt.matrixTransform(svg.getScreenCTM()!.inverse());
    const c = Math.floor((q.x - M) / S);
    const r = Math.floor(q.y / S);
    if (c < 0 || c > 7 || r < 0 || r > 7) return { x: q.x, y: q.y, sq: null };
    const cc = flipped ? 7 - c : c;
    const rr = flipped ? 7 - r : r;
    return { x: q.x, y: q.y, sq: String.fromCharCode(97 + cc) + (8 - rr) };
  };
  const pieceAt = (sq: string) => grid[8 - Number(sq[1])]?.[sq.charCodeAt(0) - 97] ?? null;
  const down = (e: React.PointerEvent<SVGRectElement>) => {
    const { x, y, sq } = at(e);
    if (!sq) return;
    const piece = pieceAt(sq);
    if (piece && canDrag?.(sq)) {
      e.currentTarget.setPointerCapture(e.pointerId);
      setDrag({ from: sq, piece, x, y, moved: false });
      onDragStart?.(sq);
    } else {
      onSquare?.(sq);
    }
  };
  const move = (e: React.PointerEvent) => {
    if (!drag) return;
    const { x, y } = at(e);
    setDrag({ ...drag, x, y, moved: drag.moved || Math.hypot(x - drag.x, y - drag.y) > 6 });
  };
  const up = (e: React.PointerEvent) => {
    if (!drag) return;
    const { sq } = at(e);
    const d = drag;
    setDrag(null);
    if (sq && sq !== d.from) onMove?.(d.from, sq); // soltada en otra casilla
    // soltada en su casilla: queda seleccionada y se puede terminar la jugada con un clic
  };
  const last = lastMove && lastMove.length >= 4 ? [lastMove.slice(0, 2), lastMove.slice(2, 4)] : [];

  const cells = [];
  const pieces = [];
  for (let r = 0; r < 8; r++) {
    for (let c = 0; c < 8; c++) {
      const [x, y] = pos(r, c);
      const light = (r + c) % 2 === 0;
      const name = String.fromCharCode(97 + c) + (8 - r);
      const isLast = last.includes(name);
      const isAlert = alertSquares.includes(name);
      cells.push(
        <g key={name}>
          <rect x={x} y={y} width={S} height={S} fill={light ? "url(#sqL)" : "url(#sqD)"} />
          {isLast && <rect x={x} y={y} width={S} height={S} fill="#7cf2c8" opacity={0.38} />}
          {name === checkSquare && <rect x={x} y={y} width={S} height={S} fill="#ef4444" opacity={0.5} />}
          {name === selected && <rect x={x} y={y} width={S} height={S} fill="#facc15" opacity={0.5} />}
          {isAlert && <rect x={x + 4} y={y + 4} width={S - 8} height={S - 8} fill="#ff2d2d" fillOpacity={0.25} stroke="#ff2d2d" strokeWidth={6} />}
        </g>,
      );
      const p = grid[r]?.[c];
      if (p && drag?.moved && name === drag.from) continue; // se dibuja bajo el puntero
      if (p) {
        const white = p === p.toUpperCase();
        pieces.push(<image key={`p${name}`} href={`${SPRITES}${white ? "w" : "b"}${p.toLowerCase()}.svg`} x={x - 4} y={y - 5} width={108} height={108} filter="url(#shadow)" />);
      }
    }
  }
  const hints = [];
  for (let r = 0; r < 8; r++) {
    for (let c = 0; c < 8; c++) {
      const [x, y] = pos(r, c);
      const name = String.fromCharCode(97 + c) + (8 - r);
      if (targets.includes(name)) {
        hints.push(grid[r]?.[c]
          ? <circle key={`h${name}`} cx={x + S / 2} cy={y + S / 2} r={46} fill="none" stroke="#22c55e" strokeWidth={8} opacity={0.75} />
          : <circle key={`h${name}`} cx={x + S / 2} cy={y + S / 2} r={16} fill="#22c55e" opacity={0.7} />);
      }
    }
  }
  const ctr = (sq: string): [number, number] => {
    const [x, y] = pos(8 - Number(sq[1]), sq.charCodeAt(0) - 97);
    return [x + S / 2, y + S / 2];
  };
  const arrowEls = [...(arrow ? [{ uci: arrow, color: "green" as const }] : []), ...arrows].filter((a) => a.uci.length >= 4).map((a, i) => {
    const c = a.color ?? "green";
    const [x1, y1] = ctr(a.uci.slice(0, 2));
    const [x2, y2] = ctr(a.uci.slice(2, 4));
    const len = Math.hypot(x2 - x1, y2 - y1) || 1;
    const ex = x2 - ((x2 - x1) / len) * 26;
    const ey = y2 - ((y2 - y1) / len) * 26;
    return <line key={`a${i}`} x1={x1} y1={y1} x2={ex} y2={ey} stroke={ARROW_COLOR[c]} strokeWidth={16} strokeLinecap="round" opacity={0.85} markerEnd={`url(#head-${c})`} />;
  });
  const labels = [];
  for (let i = 0; i < 8; i++) {
    const file = String.fromCharCode(97 + (flipped ? 7 - i : i));
    const rank = flipped ? i + 1 : 8 - i;
    labels.push(
      <text key={`f${i}`} x={M + i * S + S / 2} y={8 * S + 20} textAnchor="middle" fontSize={18} fill="currentColor" opacity={0.7}>{file}</text>,
      <text key={`r${i}`} x={M - 10} y={i * S + S / 2} textAnchor="middle" dominantBaseline="central" fontSize={18} fill="currentColor" opacity={0.7}>{rank}</text>,
    );
  }
  return (
    <svg ref={svgRef} viewBox={`0 0 ${M + 8 * S} ${8 * S + 28}`} className="board" role="img" aria-label={t("Tablero de ajedrez")}>
      <defs>
        <clipPath id="clip"><rect x={M} y={0} width={8 * S} height={8 * S} rx={10} /></clipPath>
        <linearGradient id="sqL" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#f1e8d2" /><stop offset="1" stopColor="#e3d5b4" /></linearGradient>
        <linearGradient id="sqD" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#7e9a8a" /><stop offset="1" stopColor="#69867a" /></linearGradient>
        <filter id="shadow" x="-30%" y="-30%" width="160%" height="170%"><feDropShadow dx="0" dy="3" stdDeviation="2.2" floodColor="#000" floodOpacity="0.35" /></filter>
      </defs>
      {(Object.keys(ARROW_COLOR) as (keyof typeof ARROW_COLOR)[]).map((c) => (
        <marker key={c} id={`head-${c}`} markerWidth="4" markerHeight="4" refX="2.2" refY="2" orient="auto"><path d="M0,0 L4,2 L0,4 z" fill={ARROW_COLOR[c]} /></marker>
      ))}
      <rect x={M - 4} y={-4} width={8 * S + 8} height={8 * S + 8} rx={10} fill="none" stroke="rgba(255,255,255,.08)" strokeWidth={2} />
      <g clipPath="url(#clip)">{cells}</g>
      {pieces}
      {hints}
      {arrowEls}
      {labels}
      {drag?.moved && (
        <image href={`${SPRITES}${drag.piece === drag.piece.toUpperCase() ? "w" : "b"}${drag.piece.toLowerCase()}.svg`}
               x={drag.x - 60} y={drag.y - 60} width={120} height={120} filter="url(#shadow)" pointerEvents="none" />
      )}
      {onSquare && (
        <rect x={M} y={0} width={8 * S} height={8 * S} fill="transparent" style={{ cursor: drag ? "grabbing" : "pointer", touchAction: "none" }}
              onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={() => setDrag(null)} />
      )}
    </svg>
  );
}
