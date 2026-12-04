// Tablero de ajedrez en SVG a partir de un FEN. Sin dependencias externas.
const GLYPH: Record<string, string> = { k: "♚", q: "♛", r: "♜", b: "♝", n: "♞", p: "♟" };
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

interface Props {
  fen: string;
  lastMove?: string | null; // uci, p. ej. "e2e4"
  alertSquares?: string[];
  flipped?: boolean;
  arrow?: string | null; // uci de la jugada que se quiere señalar, p. ej. "g1f3"
}

export default function Board({ fen, lastMove, alertSquares = [], flipped = false, arrow = null }: Props) {
  const grid = parseFen(fen);
  const pos = (r: number, c: number): [number, number] => {
    const rr = flipped ? 7 - r : r;
    const cc = flipped ? 7 - c : c;
    return [M + cc * S, rr * S];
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
          {isAlert && <rect x={x + 4} y={y + 4} width={S - 8} height={S - 8} fill="#ff2d2d" fillOpacity={0.25} stroke="#ff2d2d" strokeWidth={6} />}
        </g>,
      );
      const p = grid[r]?.[c];
      if (p) {
        const white = p === p.toUpperCase();
        pieces.push(
          <text
            key={`p${name}`}
            x={x + S / 2}
            y={y + S / 2 + 4}
            fontSize={82} filter="url(#shadow)"
            textAnchor="middle"
            dominantBaseline="central"
            fill={white ? "#ffffff" : "#141414"}
            stroke={white ? "#1a1a1a" : "#f2f2f2"}
            strokeWidth={white ? 3 : 1.5}
            paintOrder="stroke"
            fontFamily="'DejaVu Sans','Noto Sans Symbols 2','Segoe UI Symbol',sans-serif"
          >
            {GLYPH[p.toLowerCase()] + "︎"}
          </text>,
        );
      }
    }
  }
  let arrowEl = null;
  if (arrow && arrow.length >= 4) {
    const ctr = (sq: string): [number, number] => {
      const [x, y] = pos(8 - Number(sq[1]), sq.charCodeAt(0) - 97);
      return [x + S / 2, y + S / 2];
    };
    const [x1, y1] = ctr(arrow.slice(0, 2));
    const [x2, y2] = ctr(arrow.slice(2, 4));
    const len = Math.hypot(x2 - x1, y2 - y1) || 1;
    const ex = x2 - ((x2 - x1) / len) * 26;
    const ey = y2 - ((y2 - y1) / len) * 26;
    arrowEl = <line x1={x1} y1={y1} x2={ex} y2={ey} stroke="#22c55e" strokeWidth={16} strokeLinecap="round" opacity={0.85} markerEnd="url(#head)" />;
  }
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
    <svg viewBox={`0 0 ${M + 8 * S} ${8 * S + 28}`} className="board" role="img" aria-label="Tablero de ajedrez">
      <defs>
        <clipPath id="clip"><rect x={M} y={0} width={8 * S} height={8 * S} rx={10} /></clipPath>
        <linearGradient id="sqL" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#f1e8d2" /><stop offset="1" stopColor="#e3d5b4" /></linearGradient>
        <linearGradient id="sqD" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#7e9a8a" /><stop offset="1" stopColor="#69867a" /></linearGradient>
        <filter id="shadow" x="-30%" y="-30%" width="160%" height="170%"><feDropShadow dx="0" dy="4" stdDeviation="3.5" floodColor="#000" floodOpacity="0.45" /></filter>
      </defs>
      <marker id="head" markerWidth="4" markerHeight="4" refX="2.2" refY="2" orient="auto"><path d="M0,0 L4,2 L0,4 z" fill="#22c55e" /></marker>
      <rect x={M - 4} y={-4} width={8 * S + 8} height={8 * S + 8} rx={10} fill="none" stroke="rgba(255,255,255,.08)" strokeWidth={2} />
      <g clipPath="url(#clip)">{cells}</g>
      {pieces}
      {arrowEl}
      {labels}
    </svg>
  );
}
