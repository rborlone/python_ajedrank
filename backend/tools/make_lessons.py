"""Genera app/data/lessons.json (lecciones para aprender ajedrés) y valida cada ejercicio."""
import json, sys
from pathlib import Path
import chess

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
I = lambda text, fen=None, arrows=None: {"type": "info", "text": text, **({"fen": fen} if fen else {}), **({"arrows": arrows} if arrows else {})}
T = lambda text, fen, accept=None, mate=False, hint="", ok="", **k: {"type": "task", "text": text, "fen": fen, "accept": accept or [], "mate": mate, "hint": hint, "success": ok, **k}

L = [
 dict(id="tablero", title="El tablero y las piezas", level="Principiante", minutes=5,
  summary="Cómo está armado el tablero, cómo se llaman las casillas y dónde empieza cada pieza.", steps=[
   I("El tablero tiene 64 casillas, 8 columnas (de la a a la h) y 8 filas (del 1 al 8), alternando claras y oscuras. Cada casilla tiene un nombre: la columna y la fila, como «e4».", START),
   I("Al empezar, cada bando tiene 16 piezas: un rey, una dama, dos torres, dos alfiles, dos caballos y ocho peones. Las blancas están abajo y mueven primero. La dama siempre empieza en su color: la dama blanca en casilla clara (d1), la negra en casilla oscura (d8).", START),
   I("Truco: el tablero siempre se coloca con una casilla clara en la esquina derecha de cada jugador.", START),
   T("Prueba: mueve el peón de e2 a e4 (arrástralo o haz clic en el peón y luego en la casilla).", START, ["e2e4"], hint="El peón está en la columna e, segunda fila.", ok="¡Bien! Esa es la jugada más común para abrir la partida."),
 ]),
 dict(id="notacion", title="Cómo se escriben las jugadas", level="Principiante", minutes=4,
  summary="La notación algebraica: así se leen las partidas de este apartado y de cualquier libro.", steps=[
   I("Cada jugada se escribe con la inicial de la pieza y la casilla de destino: C = caballo, A = alfil, T = torre, D = dama, R = rey. Los peones no llevan letra: «e4» es un peón que va a e4.", START, ["g1f3"]),
   I("Otros signos: «x» significa captura (Axe5), «+» jaque, «#» jaque mate, «O-O» enroque corto, «O-O-O» enroque largo, «=D» coronación en dama.", START),
   T("Prueba: juega «Cf3» (el caballo de g1 va a f3).", START, ["g1f3"], hint="El caballo blanco de la derecha, en g1.", ok="¡Correcto! Cf3 es una de las mejores jugadas de apertura."),
 ]),
 dict(id="torre", title="La torre", level="Principiante", minutes=3,
  summary="La torre se mueve en línea recta, por filas y columnas.", steps=[
   I("La torre se mueve en línea recta, tantas casillas como quiera, horizontal o verticalmente. No puede saltar sobre otras piezas.", "4k3/8/8/8/3R4/8/8/4K3 w - - 0 1"),
   T("Captura el peón negro con la torre.", "4k3/3p4/8/8/3R4/8/8/4K3 w - - 0 1", ["d4d7"], hint="Está en la misma columna que la torre.", ok="¡Capturado! La torre es más fuerte cuanto más abierto está el tablero."),
 ]),
 dict(id="alfil", title="El alfil", level="Principiante", minutes=3,
  summary="El alfil se mueve en diagonal y siempre se queda en casillas del mismo color.", steps=[
   I("El alfil se mueve en diagonal, tantas casillas como quiera. Como siempre va por diagonales, nunca cambia de color: hay un alfil de casillas claras y otro de oscuras.", "4k3/8/8/8/3B4/8/8/4K3 w - - 0 1"),
   T("Captura la torre negra con el alfil.", "4k3/5r2/8/8/8/1B6/8/4K3 w - - 0 1", ["b3f7"], hint="Está en la misma diagonal que el alfil.", ok="¡Muy bien! Un alfil (3 puntos) ganó una torre (5) y además dio jaque."),
 ]),
 dict(id="dama", title="La dama", level="Principiante", minutes=3,
  summary="La pieza más poderosa: combina torre y alfil.", steps=[
   I("La dama es la pieza más fuerte: se mueve como una torre y como un alfil a la vez, en línea recta o en diagonal. Vale 9 puntos, así que hay que cuidarla.", "4k3/8/8/8/3Q4/8/8/4K3 w - - 0 1"),
   T("Captura la torre negra con la dama.", "r3k3/8/8/8/8/8/8/Q3K3 w - - 0 1", ["a1a8"], hint="Mira la columna a.", ok="¡Perfecto! Además das jaque."),
 ]),
 dict(id="caballo", title="El caballo", level="Principiante", minutes=4,
  summary="El único que salta sobre las demás piezas; se mueve en «L».", steps=[
   I("El caballo se mueve en forma de L: dos casillas en una dirección y una en perpendicular. Es la única pieza que puede saltar sobre otras. Siempre cambia de color de casilla al moverse.", "4k3/8/8/8/3N4/8/8/4K3 w - - 0 1", ["d4b3", "d4b5", "d4c6", "d4e6", "d4f5", "d4f3", "d4e2", "d4c2"]),
   T("Captura la dama negra con el caballo.", "4k3/8/8/3q4/8/4N3/8/4K3 w - - 0 1", ["e3d5"], hint="Cuenta dos casillas hacia arriba y una a un lado.", ok="¡Gran captura! Un caballo (3 puntos) por una dama (9)."),
 ]),
 dict(id="rey", title="El rey", level="Principiante", minutes=3,
  summary="La pieza que no puede perderse: se mueve de a una casilla.", steps=[
   I("El rey se mueve una sola casilla en cualquier dirección. Es la pieza más importante: si lo atacan (jaque) y no puede escapar, pierdes. Un rey nunca puede moverse a una casilla atacada.", "4k3/8/8/8/3K4/8/8/8 w - - 0 1"),
   T("El rey está en jaque por la dama negra. ¡Captúrala!", "4k3/8/8/8/8/8/3q4/4K3 w - - 0 1", ["e1d2"], hint="La dama está pegada al rey y no tiene protección.", ok="¡Bien! Capturar a quien da jaque es una de las tres formas de salir de un jaque."),
 ]),
 dict(id="peones", title="Los peones", level="Principiante", minutes=6,
  summary="Los peones avanzan, capturan en diagonal, coronan y tienen una captura especial.", steps=[
   I("El peón avanza una casilla (o dos la primera vez que se mueve) pero captura en diagonal, un paso hacia adelante. No puede retroceder ni capturar de frente.", "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1", ["e2e3", "e2e4"]),
   T("Captura el peón negro con tu peón.", "4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1", ["e4d5"], hint="Los peones capturan en diagonal.", ok="¡Eso es! Captura en diagonal."),
   I("Si un peón llega a la última fila, se convierte (corona) en dama, torre, alfil o caballo. Casi siempre se elige dama.", "8/4P3/8/8/8/k7/8/4K3 w - - 0 1"),
   T("Corona el peón (elige dama).", "8/4P3/8/8/8/k7/8/4K3 w - - 0 1", ["e7e8q"], hint="Mueve el peón a e8 y elige dama.", ok="¡Nueva dama! Un peón que corona cambia la partida."),
   I("Captura al paso: si un peón rival avanza dos casillas y queda al lado de tu peón, puedes capturarlo como si hubiera avanzado una sola. Solo vale en la jugada inmediata.", "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1"),
   T("Captura al paso el peón de d5.", "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1", ["e5d6"], hint="Tu peón va a d6, la casilla por la que pasó el peón rival.", ok="¡Excelente! La captura al paso es la regla que más se olvida."),
 ]),
 dict(id="jaque", title="Jaque y jaque mate", level="Principiante", minutes=6,
  summary="Cómo se defiende un jaque y cómo se gana una partida.", steps=[
   I("Cuando un rey es atacado, se dice «jaque» y hay que resolverlo inmediatamente. Hay tres maneras: mover el rey, capturar la pieza que da jaque o interponer una pieza en medio.", "4r1k1/8/8/8/R7/8/8/4K3 w - - 0 1", ["e8e1"]),
   T("Estás en jaque por la torre. Interpón tu torre en e4.", "4r1k1/8/8/8/R7/8/8/4K3 w - - 0 1", ["a4e4"], hint="Pon la torre entre la torre negra y tu rey.", ok="¡Bien! Ahora tu torre está protegida por el rey."),
   I("Si un rey está en jaque y no puede evitarlo con ninguna de las tres formas, es jaque mate y la partida termina. Un clásico: el mate del pasillo, cuando el rey está encerrado por sus propios peones."),
   T("Da jaque mate en una jugada.", "6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1", mate=True, hint="Lleva la torre a la última fila.", ok="¡Jaque mate! Los peones del propio rey le quitan las casillas de escape."),
 ]),
 dict(id="enroque", title="El enroque", level="Principiante", minutes=3,
  summary="El movimiento especial que protege al rey y activa la torre.", steps=[
   I("El enroque mueve el rey dos casillas hacia una torre y la torre salta al otro lado. Se hace en una sola jugada: sirve para poner el rey a salvo y activar la torre. Condiciones: ni el rey ni la torre se han movido, no hay piezas en medio, y el rey no está en jaque ni pasa por una casilla atacada.", "r3k2r/pppq1ppp/2np1n2/2b1p3/2B1P3/2NP1N2/PPP2PPP/R1BQK2R w KQkq - 0 1"),
   T("Enroca corto (mueve el rey dos casillas hacia la torre de la derecha).", "r3k2r/pppq1ppp/2np1n2/2b1p3/2B1P3/2NP1N2/PPP2PPP/R1BQK2R w KQkq - 0 1", ["e1g1"], hint="Mueve el rey de e1 a g1.", ok="¡Enroque! Rey seguro y torre lista."),
 ]),
 dict(id="valor", title="Cuánto vale cada pieza", level="Principiante", minutes=3,
  summary="Los puntos de cada pieza para decidir si un cambio conviene.", steps=[
   I("Para decidir si un cambio conviene, se les asigna un valor: peón 1, caballo 3, alfil 3, torre 5, dama 9. El rey no tiene valor: no se puede cambiar. Cambiar dos torres por una dama (10 vs 9) suele ser buen negocio."),
   T("Tienes dos capturas posibles. Haz la que gana más valor.", "3q2k1/8/8/8/n2R4/8/8/4K3 w - - 0 1", ["d4d8"], hint="Una de las dos piezas negras vale mucho más que la otra.", ok="¡Correcto! Ganaste una dama (9) en vez de un caballo (3)."),
 ]),
 dict(id="apertura", title="Principios de apertura", level="Principiante", minutes=4,
  summary="Tres reglas simples para empezar bien una partida.", steps=[
   I("Al empezar, sigue tres ideas: 1) controla el centro con peones (e4, d4), 2) desarrolla caballos y alfiles antes de mover la dama, 3) enroca pronto para proteger al rey.", START, ["e2e4", "d2d4"]),
   T("Controla el centro: avanza un peón central dos casillas (e4 o d4).", START, ["e2e4", "d2d4"], hint="Los peones de las columnas d y e.", ok="¡Bien! Con ese peón controlas casillas del centro y liberas tus piezas."),
 ]),
 dict(id="trampas", title="Mate del pastor y trampas", level="Principiante", minutes=4,
  summary="El mate más rápido y cómo evitarlo.", steps=[
   I("El mate del pastor intenta dar mate en 4 jugadas: dama y alfil atacan juntos el punto débil f7 (f2 si juegas con negras). Casi siempre se evita desarrollando bien las piezas y protegiendo f7.", "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4", ["h5f7"]),
   T("Las negras cayeron en la trampa. Da jaque mate en una jugada.", "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4", mate=True, hint="Dama y alfil atacan f7.", ok="¡Mate del pastor! Para evitarlo, protege f7 o cierra la diagonal con ...Cf6 y ...g6 a tiempo."),
   T("Un mate básico: da mate con la dama y el rey.", "7k/5Q2/6K1/8/8/8/8/8 w - - 0 1", mate=True, hint="La dama protegida por el rey lo acorrala.", ok="¡Mate! Dama y rey juntos son imbatibles contra un rey solo."),
 ]),
]

for l in L:
    for i, st in enumerate(l["steps"]):
        where = f"{l['id']}#{i+1}"
        fen = st.get("fen")
        if st["type"] == "info":
            if fen:
                chess.Board(fen)
            for a in st.get("arrows", []):
                chess.Move.from_uci(a)
            continue
        b = chess.Board(fen)
        assert b.is_valid(), f"{where}: posición no válida"
        for u in st["accept"]:
            assert chess.Move.from_uci(u) in b.legal_moves, f"{where}: {u} no es legal"
        if st["mate"]:
            mates = []
            for m in b.legal_moves:
                c = b.copy(); c.push(m)
                if c.is_checkmate(): mates.append(m.uci())
            assert mates, f"{where}: no hay mate en 1"
            print(f"  {where}: mates en 1 = {mates}")
        else:
            assert st["accept"], f"{where}: sin respuesta aceptada"
print(f"{len(L)} lecciones, {sum(len(l['steps']) for l in L)} pasos: todo válido")
Path(__file__).resolve().parent.parent.joinpath("app/data/lessons.json").write_text(json.dumps(L, ensure_ascii=False, indent=1), encoding="utf-8")
