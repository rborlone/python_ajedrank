// Configuración del tablero: clic sobre el borde (aprende su color) o marcar las 4 esquinas del área de juego.
import { useRef, useState } from "react";
import { api } from "./api";

type Pt = [number, number]; // coordenadas normalizadas 0..1 sobre la imagen
type Mode = "border" | "corners";

export default function BoardSetup({ onClose, onDone }: { onClose: () => void; onDone: (msg: string) => void }) {
  const [mode, setMode] = useState<Mode>("border");
  const [pts, setPts] = useState<Pt[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [imgOk, setImgOk] = useState(true);
  const [stamp, setStamp] = useState(() => Date.now());
  const box = useRef<HTMLDivElement>(null);
  const drag = useRef<number | null>(null);

  const norm = (e: { clientX: number; clientY: number }): Pt | null => {
    const r = box.current?.getBoundingClientRect();
    if (!r || !r.width) return null;
    return [Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), Math.min(1, Math.max(0, (e.clientY - r.top) / r.height))];
  };

  const run = async (fn: () => Promise<unknown>, msg: string) => {
    setBusy(true); setError(null);
    try { await fn(); onDone(msg); }
    catch (e) { setError(e instanceof Error ? e.message : String(e)); }
    finally { setBusy(false); }
  };

  const onClickImage = (e: React.MouseEvent) => {
    if (busy) return;
    const p = norm(e);
    if (!p) return;
    if (mode === "border") {
      run(() => api("/api/camera/board/color", "POST", { x: p[0], y: p[1] }), "Listo: aprendí el color del borde. Revisa en el panel de la cámara que la cuadrícula coincida con tu tablero.");
    } else if (pts.length < 4 && drag.current === null) {
      setPts([...pts, p]);
    }
  };

  // arrastrar una esquina ya puesta para ajustarla
  const onMove = (e: React.PointerEvent) => {
    if (drag.current === null) return;
    const p = norm(e);
    if (p) setPts((prev) => prev.map((q, i) => (i === drag.current ? p : q)));
  };

  const poly = pts.map(([x, y]) => `${x * 1000},${y * 562.5}`).join(" ");

  return (
    <div className="modal" role="dialog" aria-modal="true" aria-label="Configurar tablero" onClick={onClose}>
      <div className="modalbox" onClick={(e) => e.stopPropagation()}>
        <div className="row between">
          <h3>Configurar tablero</h3>
          <button className="ghost" onClick={onClose}>Cerrar</button>
        </div>
        <div className="seg">
          <button className={mode === "border" ? "on" : ""} onClick={() => { setMode("border"); setError(null); }}>Seleccionar el borde</button>
          <button className={mode === "corners" ? "on" : ""} onClick={() => { setMode("corners"); setError(null); }}>Marcar las esquinas</button>
        </div>
        <p className="muted small">
          {mode === "border"
            ? "Haz clic sobre el borde de color del tablero. El sistema aprende ese color y detecta el tablero solo, aunque lo muevas. Hace falta un borde de color vivo (rojo, azul, verde, amarillo…); con bordes negros, blancos o sin borde, marca las esquinas."
            : `Haz clic en las 4 esquinas del área de juego (las esquinas de las casillas, sin el marco). Puedes arrastrar los puntos para ajustarlos. ${pts.length}/4`}
        </p>
        <div
          ref={box}
          className="pick"
          onClick={onClickImage}
          onPointerMove={onMove}
          onPointerUp={() => { drag.current = null; }}
          onPointerLeave={() => { drag.current = null; }}
        >
          {imgOk ? (
            <img src={`/api/frame.jpg?view=clean&t=${stamp}`} alt="Cámara" draggable={false} onError={() => setImgOk(false)} />
          ) : (
            <div className="pickempty">Sin imagen de la cámara. Comprueba que esté conectada y encendida.</div>
          )}
          {mode === "corners" && imgOk && (
            <svg viewBox="0 0 1000 562.5" preserveAspectRatio="none">
              {pts.length > 1 && <polygon points={poly} fill="rgba(110,231,183,.18)" stroke="#6ee7b7" strokeWidth={2.5} vectorEffect="non-scaling-stroke" />}
              {pts.map(([x, y], i) => (
                <g key={i} onPointerDown={(e) => { e.stopPropagation(); (e.currentTarget as SVGGElement).setPointerCapture(e.pointerId); drag.current = i; }} style={{ cursor: "grab" }}>
                  <circle cx={x * 1000} cy={y * 562.5} r={11} fill="#6ee7b7" stroke="#0b0e14" strokeWidth={2} vectorEffect="non-scaling-stroke" />
                  <text x={x * 1000} y={y * 562.5} textAnchor="middle" dominantBaseline="central" fontSize={13} fontWeight={700} fill="#06241a">{i + 1}</text>
                </g>
              ))}
            </svg>
          )}
        </div>
        {error && <p className="err">{error}</p>}
        <div className="row between">
          <span className="row">
            <button className="ghost" disabled={busy} onClick={() => { setStamp(Date.now()); setImgOk(true); }}>Actualizar imagen</button>
            {mode === "corners" && <button className="ghost" disabled={busy || !pts.length} onClick={() => setPts([])}>Borrar puntos</button>}
          </span>
          <span className="row">
            <button className="ghost" disabled={busy} onClick={() => run(() => api("/api/camera/board/auto", "POST"), "Vuelto al modo automático (borde rojo).")}>
              Usar borde rojo (automático)
            </button>
            {mode === "corners" && (
              <button className="primary" disabled={busy || pts.length !== 4}
                      onClick={() => run(() => api("/api/camera/board", "POST", { corners: pts }), "Listo: se guardaron las esquinas. Revisa en el panel de la cámara que la cuadrícula coincida con tu tablero.")}>
                Guardar esquinas
              </button>
            )}
          </span>
        </div>
      </div>
    </div>
  );
}
