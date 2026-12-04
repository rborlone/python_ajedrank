# Ajedrank

Detecta con una cámara USB cenital las jugadas de una partida de ajedrez sobre un **tablero físico**,
las valida con las reglas del ajedrez y las muestra en una web en directo, con registro, alertas e historial.

## Qué hace

- **Detección automática del tablero** por su borde rojo, y orientación automática (las blancas quedan abajo).
- **Seguimiento en directo**: detecta cada jugada, sabe a quién le toca y avisa de turno incorrecto,
  movimientos imposibles, jaque no resuelto o captura de pieza propia. La alerta se limpia sola al corregir.
- **Reconocimiento de aperturas** (código ECO y nombre en español) con la base pública de Lichess.
- **Historial**: cada partida se guarda con una captura de cámara por jugada; se puede repetir paso a paso y exportar a PGN.

## Cómo funciona la visión

Un clasificador por casilla (vacía / pieza blanca / pieza negra) se entrena **al iniciar cada partida** con las
capturas de partidas anteriores más la posición inicial de ese momento, que se conoce con certeza. Después se elige
la jugada legal (`python-chess`) que mejor explica lo observado. Como se mira la *ocupación* de las casillas y no
los píxeles, rozar o torcer una pieza no cuenta como moverla.

## Requisitos

- Linux con cámara USB compatible con V4L2, Python 3.11+ y Node 20+.
- Un tablero con borde de color rojo, visto desde arriba y completo en la imagen.

## Puesta en marcha

```bash
# Backend
cd backend
python -m venv .venv && ./.venv/bin/pip install -r requirements.txt

# Frontend (se compila y el backend lo sirve)
cd ../frontend && npm install && npm run build

# Arrancar (http://127.0.0.1:8000)
cd ../backend && ./.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Variables de entorno opcionales: `CAMERA_INDEX` (cámara a usar; por defecto se prefiere una externa) y
`AJEDRANK_DATA` (carpeta donde se guardan las partidas, por defecto `backend/data/games`).

Para desarrollar el frontend con recarga en caliente: `npm run dev` en `frontend/` (proxy a `:8000`).

## Uso

1. Coloca las piezas en la posición inicial y retira las manos del tablero.
2. Pulsa **Iniciar partida**. La primera calibración tarda unos segundos.
3. Juega. Si una jugada se detecta mal, puedes **deshacer**, **indicarla a mano** o **re-sincronizar**.

La primera partida usa solo la posición inicial para entrenar; el reconocimiento mejora a medida que juegas más.

## Pruebas

`backend/tests/` contiene pruebas sintéticas (`run_synth.py`) y una validación con partidas reales
(`real_replay.py`). Ambas necesitan datos propios que no se incluyen por privacidad: una captura de la posición
inicial en `backend/samples/inicio2.jpg` y partidas guardadas en `backend/data/games/`.

## Créditos

- Base de aperturas: [lichess-org/chess-openings](https://github.com/lichess-org/chess-openings) (dominio público, CC0).
- Reglas y notación: [python-chess](https://github.com/niklasf/python-chess).
