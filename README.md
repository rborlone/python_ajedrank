# Ajedrank

Detecta con una cámara USB cenital las jugadas de una partida de ajedrez sobre un **tablero físico**,
las valida con las reglas del ajedrez y las muestra en una web en directo, con registro, alertas e historial.

Además, **sin necesidad de cámara**, permite jugar contra la CPU (Stockfish) y estudiar: tácticas, aperturas,
partidas clásicas, lecciones para aprender y un tablero de análisis que explica las jugadas.

## Cómo se ve

Partida con reloj que terminó por bandera (las blancas se quedaron sin tiempo) y el panel de la cámara con el tablero detectado:

![Partida con reloj terminada por tiempo agotado](docs/screenshots/reloj-tiempo-agotado.jpg)

![Panel de la cámara con el tablero detectado](docs/screenshots/camara-tablero.jpg)

Rediseño tipo app: menú lateral con las secciones (Jugar, Aprender, Mis partidas) y un **Inicio** con tu resumen,
el puzzle del día, partidas recientes, lecciones, ranking y novedades.

![Inicio](docs/screenshots/inicio.jpg)

![Contra otra persona](docs/screenshots/versus.jpg)

![Entrenamiento de tácticas](docs/screenshots/tacticas.jpg)

![Explorador de aperturas](docs/screenshots/aperturas.jpg)

En el celular el menú pasa a una barra inferior (Inicio, Jugar, Tácticas, Partidas y Menú):

![Versión para celular](docs/screenshots/movil.jpg)

## Qué hace

- **Diseño tipo app y responsive**: menú lateral en el computador y barra inferior en el celular; la web se puede
  abrir desde el teléfono (en la misma red, con `--host 0.0.0.0`; ojo: expone también la cámara y el historial).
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
- **Vs CPU** (sin cámara): juega en pantalla contra Stockfish con 7 niveles (Principiante ~800 a Máximo), con clic o
  arrastrando, y con deshacer y rendirse. Los niveles Principiante y Fácil usan poca profundidad y alguna jugada al azar
  (Stockfish no baja de ~1320 ELO); del nivel Club en adelante se usa la fuerza limitada real del motor. Las partidas
  se guardan en el historial marcadas como «Vs CPU» (nunca mueven el ELO), se pueden retomar tras reiniciar el
  servidor y se analizan solas al terminar. El historial distingue «Humano» y «Vs CPU» y se puede filtrar.
- **Contra otra persona** (sin cámara): en el **mismo PC** o **por internet**. Se desafía con un enlace, un código de
  6 letras o desde el **lobby** (partidas abiertas y jugadores en línea). Con reloj, tablas, abandono y **matches** al
  mejor de 3 o 5 (los colores se alternan). Las partidas se guardan en el historial («Mismo PC» / «Online»), se analizan
  y pueden ser **ranked** (mueven el ELO) cuando los dos son jugadores registrados.
- **Estudio** (sin cámara; el análisis y las explicaciones necesitan Stockfish):
  - **Tácticas**: 7.610 puzzles de Lichess (los más jugados de cada nivel, de 400 a 2800) con puntaje Elo propio por
    jugador, rachas y 43 temas en español (mate en 1, horquilla, clavada…). El puzzle se adapta a tu puntaje.
  - **Aperturas**: *explorador* del árbol de teoría (~3.800 líneas, con nombre y ECO), *repertorio* de 14 aperturas con
    ideas, plan, comentarios y trampas, y *entrenador* donde juegas la línea contra el libro y te avisa si te sales.
  - **Partidas clásicas**: 9 partidas comentadas (la Ópera, la Inmortal, Byrne–Fischer, Deep Blue–Kasparov…) con barra
    de evaluación, flecha de mejor jugada y explicación de cualquier jugada.
  - **Aprender ajedrez**: 13 lecciones para principiantes (piezas, peones, jaque mate, enroque, trampas…) con ejercicios
    en el tablero; el avance se guarda.
  - **Tablero de análisis**: juega cualquier posición o carga un PGN/FEN y explica en español por qué una jugada es
    buena o mala (material, mates, mejor alternativa).
- **Historial**: cada partida se guarda con una captura de cámara por jugada; se puede repetir paso a paso y exportar a PGN.

## Cómo funciona la visión

Un clasificador por casilla (vacía / pieza blanca / pieza negra) se entrena **al iniciar cada partida** con las
capturas de partidas anteriores más la posición inicial de ese momento, que se conoce con certeza. Después se elige
la jugada legal (`python-chess`) que mejor explica lo observado. Como se mira la *ocupación* de las casillas y no
los píxeles, rozar o torcer una pieza no cuenta como moverla.

## Requisitos

- Linux. Para el modo con cámara: cámara USB compatible con V4L2 (una cámara solo puede usarla un programa a la vez: cierra el navegador u otras apps que la tengan abierta).
- Python 3.11+ y Node 20+ con npm.
- Solo para el modo con cámara: un tablero con borde de color rojo, visto desde arriba y completo en la imagen.
- **Opcional**: [Stockfish](https://stockfishchess.org) para el análisis de partidas, jugar contra la CPU y las explicaciones del estudio. Debe estar en el `PATH`
  (Fedora: `sudo dnf install stockfish` · Debian/Ubuntu: `sudo apt install stockfish`). Sin él, la detección con cámara funciona igual, pero no hay análisis ni Vs CPU.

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

**Sin cámara**: en **Vs CPU** elige nivel, color y jugador y pulsa **Empezar partida**. En **Aprender** elige la sección;
si te registras en «Jugadores» puedes elegir «Estudiando como» para que el puntaje de tácticas y el avance de las
lecciones se guarden a tu nombre (como invitado también se guardan, juntos).

## Jugar con otra persona por internet

El otro jugador no necesita instalar nada: entra desde el navegador. Para que llegue hasta tu PC hace falta un túnel
(por ejemplo [Cloudflare Tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/do-more-with-tunnels/trycloudflare/) o ngrok):

```bash
cloudflared tunnel --url http://localhost:8000     # te da una dirección https://….trycloudflare.com
```

1. En **Contra otra persona → Online**, pega esa dirección en el aviso amarillo (así los enlaces salen con la dirección pública).
2. Crea el desafío y comparte el **enlace** o el **código**. También puedes abrirlo en el **lobby**, o desafiar a quien esté en línea.
3. Tu rival abre el enlace, escribe su nombre y acepta. Se juega en tiempo real (WebSocket), con reloj en el servidor.

**Seguridad.** Quien entra desde fuera de tu equipo (por el túnel o por la red) solo puede usar las partidas online: la cámara, el
historial, los jugadores, el estudio, las partidas contra la CPU y el borrado devuelven 403. Se reconoce por las cabeceras del
túnel o porque no entra por `localhost`. Cada jugador tiene una ficha secreta que solo conoce su navegador; el código y el
enlace son la «llave» de la partida. Los visitantes juegan como invitados; **jugar como un jugador registrado** (y por tanto
*ranked*) solo es posible desde tu equipo o por invitación directa a ese jugador (el enlace es la invitación). Cierra el túnel
cuando termines.

Límites: las partidas online en curso viven en la memoria del servidor (si lo reinicias se pierden las que no habían terminado);
las terminadas quedan en el historial. No hay cuentas ni contraseñas: no compartas el enlace con quien no quieras que juegue.

## Idiomas (español / inglés)

La interfaz está en **español** e **inglés**. El idioma se elige con el selector **ES | EN** (en el menú lateral, en la pantalla de inicio de sesión
y en la vista de visitante); por defecto se usa el del navegador y se recuerda la elección. También se traducen las lecciones, las partidas clásicas,
el repertorio, los nombres de las aperturas, los mensajes de error del servidor y los avisos de la cámara. En inglés las jugadas se escriben con
la notación inglesa (Nf3) y en español con la española (Cf3).

Para agregar o corregir textos:
- En el código el texto original es el español y se usa como clave: `t("Iniciar sesión")`, con variables `t("Hola, {name}", { name })`;
  lo que llega del servidor se traduce con `tt(mensaje)`. Una misma palabra con sentidos distintos se separa con contexto: `t("Inicio|jugadas")`.
- El inglés está en `frontend/src/en/*.ts` (cada archivo es un diccionario `"español": "English"`). Si falta una clave se muestra el español.
- `python3 frontend/scripts/check_i18n.py` avisa de los textos que aún no tienen traducción.
- Los contenidos largos van en `backend/app/data/*.en.json` (misma estructura que los `.json` en español) y el servidor elige uno según la cabecera `x-lang`.
- Para sumar otro idioma: agregarlo a `LANGS` en `frontend/src/i18n.ts`, crear sus diccionarios y sus `*.xx.json`.

## Cuentas con Google

Cada persona puede registrarse con su cuenta de Google. Tiene su **perfil** (nombre de usuario, foto, país y descripción),
su ELO, sus estadísticas y su historial, y puede jugar partidas **ranked** sin que nadie se haga pasar por ella. Mientras
no inicies sesión, desde tu propio equipo (`localhost`) todo sigue funcionando como antes, y los invitados pueden jugar
partidas amistosas por enlace.

Para activarlo hay que crear unas credenciales (gratis) en [Google Cloud Console](https://console.cloud.google.com/apis/credentials)
→ *Crear credenciales* → *ID de cliente de OAuth* → *Aplicación web*, con esta **URI de redirección autorizada**:
`https://TU-DIRECCION/auth/google/callback` (en pruebas locales, `http://localhost:8000/auth/google/callback`). Luego arranca el servidor con:

```bash
export GOOGLE_CLIENT_ID="…"  GOOGLE_CLIENT_SECRET="…"          # de Google Cloud Console (no los subas a git)
export AJEDRANK_PUBLIC_URL="https://TU-DIRECCION"                # la dirección pública, sin barra final
export AJEDRANK_HTTPS=1                                          # cookie de sesión solo por https (en producción)
./.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Otras variables: `AJEDRANK_ADMINS` (correos de administradores, separados por comas; el primer usuario registrado también lo es) y
`AJEDRANK_SECRET` (clave para firmar la sesión; si falta, se genera una y se guarda en `secret.key` junto a los datos).
`AJEDRANK_DEV_LOGIN=1` permite entrar con cualquier correo, **solo para desarrollo** y únicamente desde el propio equipo; no lo actives en un servidor público.

Se guarda solo lo necesario (identificador de Google, correo, foto, nombre de usuario, país y descripción). La cuenta se puede borrar desde
«Mi perfil»: desaparecen esos datos y las partidas quedan en el historial sin el nombre. Si ya tenías un jugador creado a mano (con su ELO),
puedes **reclamarlo** desde «Mi perfil» (solo desde el equipo del anfitrión o siendo administrador).

## Dónde se guardan los datos

Todo vive en `AJEDRANK_DATA` (por defecto `backend/data/games/`) y no se sube a git:

- **`ajedrank.db`** (SQLite, vía SQLAlchemy): las cuentas, las partidas (con jugadas, reloj, análisis y resultado), los jugadores
  registrados y el progreso de estudio (puntaje de tácticas y lecciones). El ELO no se guarda: se recalcula desde las partidas ranked.
- **`<id de partida>/snap_N.jpg`**: las capturas de la cámara de cada jugada (siguen siendo archivos).

Si vienes de una versión anterior, la primera vez que arranca el servidor **importa solo** los `game.json`, `players.json` y
`study.json` antiguos a la base de datos (y no los modifica ni los borra, por si quieres volver atrás). Para hacer una copia de
seguridad copia la carpeta completa; con el servidor apagado basta el archivo `ajedrank.db` (si está encendido, copia también
`ajedrank.db-wal`). Pasar a PostgreSQL más adelante solo exige cambiar la URL de conexión en `backend/app/db.py`.

## Datos de estudio

Los datos están en `backend/app/data/` (≈1 MB) y se regeneran con los scripts de `backend/tools/` (usa el venv):

| Script | Qué genera |
|---|---|
| `make_classics.py` | `classics.json`: partidas clásicas; valida que cada jugada sea legal y que los mates lo sean |
| `make_lessons.py` | `lessons.json`: lecciones; valida posiciones, respuestas aceptadas y los «mate en 1» |
| `make_repertoire.py` | `repertoire.json`: repertorio de aperturas y trampas; valida líneas y que las notas coincidan con su jugada |
| `build_puzzles.py` | `puzzles.csv`: muestra de la base de puzzles de Lichess (`zstd -dc lichess_db_puzzle.csv.zst \| python tools/build_puzzles.py > app/data/puzzles.csv`) |


Los textos de partidas, lecciones y repertorio están escritos a mano: si encuentras un dato o comentario erróneo, se
corrige en el script correspondiente y se regenera.

## Pruebas

`backend/tests/test_players.py` prueba jugadores y ELO, `backend/tests/test_versus.py` las partidas contra otra persona (reloj, tablas, matches, ranked), `backend/tests/test_db.py` la base de datos (importación de archivos antiguos, persistencia, escrituras simultáneas) y `backend/tests/test_accounts.py` las cuentas (login con un Google simulado, sesión, perfil, seguridad y partidas ranked entre cuentas), todos sin necesitar cámara ni datos. `backend/tests/` contiene además pruebas sintéticas (`run_synth.py`) y una validación con partidas reales
(`real_replay.py`). Ambas necesitan datos propios que no se incluyen por privacidad: una captura de la posición
inicial en `backend/samples/inicio2.jpg` y partidas guardadas en `backend/data/games/`.

## Créditos

- Base de aperturas: [lichess-org/chess-openings](https://github.com/lichess-org/chess-openings) (dominio público, CC0).
- Puzzles: [base de puzzles de Lichess](https://database.lichess.org/#puzzles) (CC0); muestra generada con
  `backend/tools/build_puzzles.py`. Partidas clásicas y lecciones: `backend/tools/make_classics.py`, `make_lessons.py`
  y `make_repertoire.py` generan y validan los datos de `backend/app/data/`.
- Reglas y notación: [python-chess](https://github.com/niklasf/python-chess) y [chess.js](https://github.com/jhlywa/chess.js) en la web.
