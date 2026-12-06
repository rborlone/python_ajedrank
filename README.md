# Ajedrank

Detecta con una cámara USB cenital las jugadas de una partida de ajedrez sobre un **tablero físico**,
las valida con las reglas del ajedrez y las muestra en una web en directo, con registro, alertas e historial.

## Cómo se ve

Partida con reloj que terminó por bandera (las blancas se quedaron sin tiempo) y el panel de la cámara con el tablero detectado:

![Partida con reloj terminada por tiempo agotado](docs/screenshots/reloj-tiempo-agotado.jpg)

![Panel de la cámara con el tablero detectado](docs/screenshots/camara-tablero.jpg)

## Qué hace

- **Detección automática del tablero** por su borde rojo, y orientación automática (las blancas quedan abajo).
- **Seguimiento en directo**: detecta cada jugada, sabe a quién le toca y avisa de turno incorrecto,
  movimientos imposibles, jaque no resuelto o captura de pieza propia. La alerta se limpia sola al corregir.
- **Reconocimiento de aperturas** (código ECO y nombre en español) con la base pública de Lichess.
- **Análisis con Stockfish** (opcional): clasifica cada jugada (imprecisión, error, error grave), calcula la precisión
  de cada jugador, dibuja el gráfico de ventaja y señala con una flecha la mejor jugada. Se ejecuta solo al terminar
  la partida; en partidas antiguas, con el botón «Analizar». La evaluación en vivo es un interruptor (apagado por defecto).
- **Reloj de ajedrez**: ritmo base + incremento (de 1+0 a 60+0 o personalizado), que cambia de turno solo al
  detectar cada jugada. La partida termina por tiempo agotado y se puede pausar el reloj. Los tiempos de cada jugada
  se guardan y salen en el PGN.
- **Jugadores, ELO y ranked**: lista de jugadores (pestaña «Jugadores») con clasificación, victorias/tablas/derrotas,
  racha y precisión media; cada perfil muestra la evolución del ELO, enfrentamientos directos y aperturas. Las partidas
  marcadas como **ranked** (entre dos jugadores registrados) mueven el ELO (inicio 1200, K=32, K=16 desde 2000); las
  demás son amistosas y solo cuentan en las estadísticas. El ELO no se guarda: se recalcula desde las partidas.
- **Historial**: cada partida se guarda con una captura de cámara por jugada; se puede repetir paso a paso y exportar a PGN.

## Cómo funciona la visión

Un clasificador por casilla (vacía / pieza blanca / pieza negra) se entrena **al iniciar cada partida** con las
capturas de partidas anteriores más la posición inicial de ese momento, que se conoce con certeza. Después se elige
la jugada legal (`python-chess`) que mejor explica lo observado. Como se mira la *ocupación* de las casillas y no
los píxeles, rozar o torcer una pieza no cuenta como moverla.

## Requisitos

- Linux con cámara USB compatible con V4L2 (una cámara solo puede usarla un programa a la vez: cierra el navegador u otras apps que la tengan abierta).
- Python 3.11+ y Node 20+ con npm.
- Un tablero con borde de color rojo, visto desde arriba y completo en la imagen.
- **Opcional**: [Stockfish](https://stockfishchess.org) para el análisis de partidas. Debe estar en el `PATH`
  (Fedora: `sudo dnf install stockfish` · Debian/Ubuntu: `sudo apt install stockfish`). Sin él, todo funciona salvo el análisis.

## Puesta en marcha desde cero

```bash
git clone https://github.com/rborlone/python_ajedrank.git
cd python_ajedrank

# 1. Backend: entorno virtual y dependencias
cd backend
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt

# 2. Frontend: dependencias y compilación (el backend sirve el resultado)
cd ../frontend
npm install
npm run build

# 3. Arrancar (desde backend/)
cd ../backend
./.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Abre <http://127.0.0.1:8000>. Para comprobar la cámara antes de empezar, la web muestra la imagen en directo;
si hay varias cámaras se elige en la propia web. Para dejarlo corriendo en segundo plano:
`setsid nohup ./.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 > ajedrank.log 2>&1 &`.

Variables de entorno opcionales: `CAMERA_INDEX` (cámara a usar; por defecto se prefiere una externa),
`AJEDRANK_DATA` (carpeta donde se guardan las partidas, por defecto `backend/data/games`) y
`STOCKFISH_PATH` (ruta de Stockfish si no está en el `PATH`).

Para desarrollar el frontend con recarga en caliente: `npm run dev` en `frontend/` (proxy a `:8000`, web en <http://localhost:5173>).

## Uso

1. Coloca las piezas en la posición inicial y retira las manos del tablero.
2. Elige los jugadores (o déjalos como invitados) y, si quieres que puntúe, marca **Partida ranked**. Elige el **Reloj** (o «Sin reloj») y pulsa **Iniciar partida**. La primera calibración tarda unos segundos.
3. Juega. Si una jugada se detecta mal, puedes **deshacer**, **indicarla a mano** o **re-sincronizar**.

Al terminar la partida se analiza con Stockfish (si está instalado); en **Historial** puedes repetirla jugada a jugada con la evaluación.

La primera partida usa solo la posición inicial para entrenar; el reconocimiento mejora a medida que juegas más.

## Pruebas

`backend/tests/test_players.py` prueba jugadores y ELO sin necesitar cámara ni datos. `backend/tests/` contiene además pruebas sintéticas (`run_synth.py`) y una validación con partidas reales
(`real_replay.py`). Ambas necesitan datos propios que no se incluyen por privacidad: una captura de la posición
inicial en `backend/samples/inicio2.jpg` y partidas guardadas en `backend/data/games/`.

## Créditos

- Base de aperturas: [lichess-org/chess-openings](https://github.com/lichess-org/chess-openings) (dominio público, CC0).
- Reglas y notación: [python-chess](https://github.com/niklasf/python-chess).
