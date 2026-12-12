"""Genera app/data/repertoire.json (aperturas populares con ideas, planes y trampas) y valida cada línea."""
import json, sys
from pathlib import Path
import chess

# Las notas se escriben como "4.c3" (jugada de las blancas) o "4...Nf6" (de las negras) y el script comprueba que coincidan.
R = [
 dict(id="italiana", name="Apertura Italiana (Giuoco Piano)", eco="C50", side="white", level="Principiante", style="Posicional / táctico",
  summary="Una de las aperturas más antiguas: las blancas desarrollan rápido y apuntan el alfil a f7.",
  moves="e4 e5 Nf3 Nc6 Bc4 Bc5 c3 Nf6 d3 d6 O-O O-O",
  ideas=["Apunta el alfil de c4 al punto débil f7.", "c3 prepara d4 para ocupar el centro.", "Con d3 se juega tranquilo (Giuoco Pianissimo): desarrollo y maniobras con el caballo a e3 o g5."],
  plan="Desarrolla las piezas, enroca corto y luego prepara el avance d4 o maniobra con Cbd2–f1–g3. Evita cambios innecesarios si quieres mantener tensión.",
  notes={"3.Bc4":"El alfil apunta a f7, el peón más débil del bando negro al inicio.", "4.c3":"Prepara d4 para ocupar el centro con peones.", "5.d3":"Variante tranquila: asegura e4 y mantiene la estructura flexible."},
  traps=[dict(name="Mate de Légal", moves="e4 e5 Nf3 d6 Bc4 Bg4 Nc3 g6 Nxe5 Bxd1 Bxf7+ Ke7 Nd5#", text="Si las negras capturan la dama en d1, vienen Axf7+ y Cd5#. Es una trampa antigua: ¡no captures sin mirar!"),
         dict(name="Ataque del Hígado Frito", moves="e4 e5 Nf3 Nc6 Bc4 Nf6 Ng5 d5 exd5 Nxd5 Nxf7 Kxf7 Qf3+ Ke6 Nc3", text="En la Defensa de los Dos Caballos, 5...Cxd5? permite el sacrificio en f7. El rey negro queda expuesto en el centro y las blancas atacan con fuerza.")]),
 dict(id="espanola", name="Apertura Española (Ruy López)", eco="C60", side="white", level="Intermedio", style="Posicional",
  summary="La apertura más estudiada del ajedrez de élite: presiona el caballo que defiende e5 y busca ventaja pequeña pero duradera.",
  moves="e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1 b5 Bb3 d6 c3 O-O h3",
  ideas=["El alfil presiona a Cc6, que defiende al peón e5.", "Si el caballo de c6 desaparece, el peón de e5 queda sin defensa (aunque las negras tienen recursos para evitarlo).", "Se prepara c3 y d4 con un centro fuerte."],
  plan="Mantén el alfil con Ab3, juega c3 y d4. Si las negras responden bien, la ventaja es mínima pero el juego es agradable y las negras tienen que defender con cuidado.",
  notes={"3.Bb5":"El alfil presiona el caballo que defiende e5, buscando debilitar el centro negro.", "4.Ba4":"El alfil se retira pero mantiene la clavada latente.", "5.O-O":"Las blancas enrocan; si Cxe4, Te1 y d4 recuperan el peón.", "9.h3":"Evita la clavada Ag4 antes de seguir con d4."},
  traps=[dict(name="Trampa del Arca de Noé", moves="e4 e5 Nf3 Nc6 Bb5 a6 Ba4 d6 d4 b5 Bb3 Nxd4 Nxd4 exd4 Qxd4 c5 Qd5 Be6 Qc6+ Bd7 Qd5 c4", text="Las negras atrapan al alfil de b3 con sus peones c y b. El alfil no tiene escapatoria y se pierde.")]),
 dict(id="escocesa", name="Apertura Escocesa", eco="C45", side="white", level="Principiante", style="Abierto / táctico",
  summary="Las blancas abren el centro de inmediato con d4. Juego directo y de buenas posibilidades.",
  moves="e4 e5 Nf3 Nc6 d4 exd4 Nxd4 Nf6 Nxc6 bxc6 e5 Qe7 Qe2 Nd5 c4 Ba6",
  ideas=["Abre el centro rápido: d4 desde la tercera jugada.", "Las piezas blancas se activan y el caballo de d4 domina el centro.", "Se evita la complejidad teórica de la Española."],
  plan="Tras abrir el centro, busca actividad: desarrolla las piezas, enroca, y ataca los peones débiles de c6/c7 que quedan tras los cambios.",
  notes={"3.d4":"Las blancas abren el centro de inmediato.", "5.Nxc6":"Cambia el caballo para dañar la estructura de peones negra.", "6.e5":"Ataca el caballo de f6 y gana espacio."}, traps=[]),
 dict(id="evans", name="Gambito Evans", eco="C51", side="white", level="Intermedio", style="Táctico",
  summary="Las blancas ofrecen el peón b para ganar tiempo y construir un gran centro. Es el gambito de la «Siempreviva».",
  moves="e4 e5 Nf3 Nc6 Bc4 Bc5 b4 Bxb4 c3 Ba5 d4 exd4 O-O",
  ideas=["El peón b4 se entrega para desviar al alfil negro.", "Con c3 y d4 las blancas dominan el centro.", "Se gana tiempo de desarrollo a cambio del peón."],
  plan="Tras O-O, sigue con Db3, e5 o Ag5. Busca ataques directos al rey negro mientras tiene piezas sin desarrollar.",
  notes={"4.b4":"El gambito Evans: un peón a cambio de tiempo y centro.", "6.d4":"Las blancas ocupan el centro; las negras tienen peón extra pero poca coordinación."}, traps=[]),
 dict(id="gambito-rey", name="Gambito de Rey", eco="C30", side="white", level="Intermedio", style="Táctico / romántico",
  summary="Las blancas ofrecen el peón f para abrir la columna y atacar. Muy popular en el siglo XIX (como la Inmortal).",
  moves="e4 e5 f4 exf4 Nf3 g5 h4 g4 Ne5",
  ideas=["Entrega el peón f para abrir la columna f y desarrollarse rápido.", "Ataque directo al rey negro.", "Pocos jugadores de élite lo usan hoy, pero es muy buena escuela táctica."],
  plan="Ocupa el centro con d4, desarrolla piezas con tiempo y ataca. Si no tienes un buen ataque, estás en problemas por el rey expuesto.",
  notes={"2.f4":"El gambito de rey: las blancas dan el peón f para abrir líneas.", "5.Ne5":"El Gambito Kieseritzky: el caballo ataca g4 y aprovecha el avance del peón h."}, traps=[]),
 dict(id="siciliana", name="Defensa Siciliana (Najdorf)", eco="B90", side="black", level="Avanzado", style="Contraataque",
  summary="La respuesta más combativa a 1.e4: las negras asimetrizan el juego y buscan ganar. La Najdorf es su variante más popular.",
  moves="e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6 Be3 e5 Nb3 Be6 f3 Be7 Qd2 O-O",
  ideas=["Con c5 las negras no dejan que las blancas controlen el centro.", "a6 evita Cb5/Ab5 y prepara b5.", "El juego se vuelve asimétrico: las blancas atacan al rey y las negras al flanco de dama."],
  plan="Desarrolla piezas, enroca y contraataca en el flanco de dama (…b5, …Tc8). Si las blancas enrocan largo, cada bando ataca el rey del otro.",
  notes={"1...c5":"Las negras eligen un camino asimétrico para pelear por la victoria.", "5...a6":"La Najdorf: quita la casilla b5 al caballo y las blancas.", "6.Be3":"El Ataque Inglés: las blancas preparan f3, Dd2 y g4."}, traps=[]),
 dict(id="francesa", name="Defensa Francesa", eco="C11", side="black", level="Intermedio", style="Posicional",
  summary="Sólida y estratégica: las negras construyen una cadena de peones y contraatacan el centro con …c5.",
  moves="e4 e6 d4 d5 Nc3 Nf6 Bg5 Be7 e5 Nfd7 Bxe7 Qxe7 f4 O-O Nf3 c5",
  ideas=["…d5 desafía el centro blanco de inmediato.", "El alfil de c8 queda encerrado detrás de e6: es el 'alfil malo'.", "Las negras atacan la cadena de peones blanca con …c5 y …f6."],
  plan="Contraataca con …c5 y …f6. Cuida de no dejar el alfil de c8 sin actividad: intenta cambiarlo o activarlo por a6 o b5.",
  notes={"1...e6":"Prepara …d5 apoyado por el peón de e6.", "3.Nc3":"Las blancas defienden el peón de e4; las negras pueden clavar con …Ab4.", "5.e5":"Las blancas ganan espacio, pero las negras atacarán la cadena de peones."}, traps=[]),
 dict(id="caro-kann", name="Defensa Caro-Kann", eco="B19", side="black", level="Principiante", style="Sólido",
  summary="Muy sólida: las negras desarrollan su alfil de casillas blancas antes de cerrar la estructura con …e6.",
  moves="e4 c6 d4 d5 Nc3 dxe4 Nxe4 Bf5 Ng3 Bg6 h4 h6 Nf3 Nd7 h5 Bh7 Bd3 Bxd3 Qxd3 e6",
  ideas=["Con …c6 se prepara …d5 sin encerrar el alfil.", "El alfil sale a f5 o g4 antes de …e6.", "Estructura de peones sana y pocas debilidades."],
  plan="Desarrolla con …Cf6 y …e6, cambia el alfil de casillas blancas si es posible, y enroca. Juego tranquilo pero con contraataque en el centro con …c5.",
  notes={"1...c6":"Prepara …d5 sin encerrar al alfil de casillas blancas.", "4.Nxe4":"Las blancas recuperan el peón y dominan el centro.", "4...Bf5":"El alfil sale antes de jugar …e6."},
  traps=[dict(name="Cuidado: Cxe6 (Deep Blue – Kasparov)", moves="e4 c6 d4 d5 Nc3 dxe4 Nxe4 Nd7 Ng5 Ngf6 Bd3 e6 N1f3 h6 Nxe6", text="Con ...h6? las blancas sacrifican en e6 y destruyen la defensa del rey negro. Así ganó Deep Blue la partida 6 de 1997. Conviene conocer la teoría de esta variante.")]),
 dict(id="escandinava", name="Defensa Escandinava", eco="B01", side="black", level="Principiante", style="Directo",
  summary="Las negras atacan el peón e4 desde el primer movimiento. Sencilla de aprender y poco teórica.",
  moves="e4 d5 exd5 Qxd5 Nc3 Qa5 d4 Nf6 Nf3 c6 Bc4 Bf5 Bd2 e6",
  ideas=["Sacan la dama temprano pero con tiempo ganado.", "La dama se retira a a5 sin riesgo.", "Se construye una posición sólida con …c6 y …e6."],
  plan="Desarrolla Cf6, Af5 y …e6, y enroca. No saques la dama a lugares donde pueda ser atacada con tiempo.",
  notes={"1...d5":"Las negras atacan el peón e4 de inmediato.", "3...Qa5":"La dama se retira a a5, fuera del alcance de las piezas blancas, y presiona al caballo de c3."}, traps=[]),
 dict(id="gambito-dama", name="Gambito de Dama", eco="D35", side="white", level="Principiante", style="Posicional",
  summary="El clásico para quien juega 1.d4: las blancas ofrecen un peón para dominar el centro. En realidad el peón se puede recuperar.",
  moves="d4 d5 c4 e6 Nc3 Nf6 Bg5 Be7 e3 O-O Nf3 Nbd7 Rc1 c6 Bd3 dxc4 Bxc4 Nd5",
  ideas=["c4 ataca el peón de d5 para abrir el centro.", "Las blancas controlan el centro y los espacios.", "Si las negras aceptan el gambito, las blancas recuperan el peón con Axc4."],
  plan="Desarrolla Cc3, Cf3, Ag5, enroca y juega Tc1 y Ad3. Es una apertura estratégica: se juega con planes más que con trucos.",
  notes={"2.c4":"El Gambito de Dama: ataca el peón de d5.", "4.Bg5":"Clava el caballo de f6 contra la dama y presiona d5.", "7.Rc1":"La torre a c1 para presionar la columna c."},
  traps=[dict(name="La Trampa del Elefante", moves="d4 d5 c4 e6 Nc3 Nf6 Bg5 Nbd7 cxd5 exd5 Nxd5 Nxd5 Bxd8 Bb4+ Qd2 Bxd2+ Kxd2 Kxd8", text="Si las blancas toman en d5 con el caballo, las negras responden Cxd5 y, tras Axd8, Ab4+ gana una pieza. ¡No captures si la dama queda expuesta!")]),
 dict(id="londres", name="Sistema Londres", eco="D02", side="white", level="Principiante", style="Sistemático",
  summary="Un sistema fácil de aprender: las blancas siempre juegan las mismas jugadas, sin necesidad de mucha teoría.",
  moves="d4 d5 Bf4 Nf6 e3 c5 c3 Nc6 Nd2 e6 Ngf3 Bd6 Bg3 O-O Bd3",
  ideas=["El alfil sale antes que e3 para no encerrarlo.", "Las piezas se colocan de la misma forma contra casi todo.", "Estructura sólida y plan claro."],
  plan="Juega Ad3, Cbd2, Cgf3 y enroca. Luego busca el avance e4 (en el momento adecuado) o c4 si las negras lo permiten.",
  notes={"2.Bf4":"El alfil sale antes de e3: esa es la idea principal del Londres.", "3.e3":"Cierra la diagonal pero asegura el centro."}, traps=[]),
 dict(id="india-rey", name="Defensa India de Rey", eco="E97", side="black", level="Avanzado", style="Contraataque",
  summary="Las negras dejan que las blancas ocupen el centro y lo atacan después con piezas y peones. Muy dinámica.",
  moves="d4 Nf6 c4 g6 Nc3 Bg7 e4 d6 Nf3 O-O Be2 e5 O-O Nc6 d5 Ne7",
  ideas=["Fianchetto del alfil de rey para presionar el centro.", "Se ataca el centro con …e5 y …c5.", "Después del cierre del centro, las negras atacan en el flanco de rey con …f5 y …g5."],
  plan="Tras d5, juega …Ce7 y luego …f5 con ataque al flanco de rey. Las blancas atacan en el flanco de dama con c5.",
  notes={"3...Bg7":"El fianchetto: el alfil presiona el centro desde lejos.", "4.e4":"Las blancas tienen un centro grande de peones en e4 y d4.", "6...e5":"Las negras atacan el centro."}, traps=[]),
 dict(id="nimzoindia", name="Defensa Nimzoindia", eco="E32", side="black", level="Avanzado", style="Posicional",
  summary="Una de las defensas más respetadas contra 1.d4: las negras clavan el caballo de c3 para controlar e4.",
  moves="d4 Nf6 c4 e6 Nc3 Bb4 e3 O-O Bd3 d5 Nf3 c5 O-O Nc6 a3 Bxc3 bxc3 dxc4 Bxc4 Qc7",
  ideas=["La clavada Ab4 impide e4.", "Se cede la pareja de alfiles a cambio de dañar la estructura de peones.", "Las negras atacan los peones blancos doblados."],
  plan="Cambia el alfil por el caballo para crear peones doblados en c, y luego presiona sobre c4 y c3.",
  notes={"3...Bb4":"La clavada Nimzoindia: controla e4 sin comprometer el centro.", "8.a3":"Las blancas obligan al alfil a decidir: cambiar o retirarse."}, traps=[]),
 dict(id="inglesa", name="Apertura Inglesa", eco="A22", side="white", level="Intermedio", style="Flexible",
  summary="Una apertura flexible: las blancas controlan el centro desde el flanco con c4 y deciden el plan más tarde.",
  moves="c4 e5 Nc3 Nf6 Nf3 Nc6 g3 d5 cxd5 Nxd5 Bg2 Nb6 O-O Be7",
  ideas=["c4 controla d5 desde un costado.", "El alfil en g2 presiona el centro.", "Es como una Siciliana con colores cambiados."],
  plan="Juega con piezas, no solo con peones: coloca el alfil en g2, enroca, y busca romper en d3–d4 en el momento correcto.",
  notes={"1.c4":"Controla d5 y mantiene abiertas las opciones de las blancas.", "4.g3":"Prepara el fianchetto del alfil de rey."}, traps=[]),
]

out = []
for o in R:
    b = chess.Board()
    sans = o["moves"].split()
    labels = {}
    for i, s in enumerate(sans, 1):
        try:
            b.push_san(s)
        except ValueError:
            sys.exit(f"{o['id']}: jugada ilegal #{i} {s}")
        n = (i + 1) // 2
        labels[f"{n}.{s}" if i % 2 else f"{n}...{s}"] = i
    notes = {}
    for k, txt in o["notes"].items():
        if k not in labels:
            sys.exit(f"{o['id']}: la nota '{k}' no coincide con la línea ({', '.join(labels)})")
        notes[labels[k]] = txt
    for t in o["traps"]:
        tb = chess.Board()
        for j, s in enumerate(t["moves"].split(), 1):
            try:
                tb.push_san(s)
            except ValueError:
                sys.exit(f"{o['id']}: trampa '{t['name']}' ilegal en #{j} {s}")
        if t["moves"].endswith("#"):
            assert tb.is_checkmate(), f"{o['id']}: la trampa {t['name']} no termina en mate"
    out.append({**o, "notes": notes})
    print(f"ok {o['id']:14} {len(sans):2} jugadas, {len(o['traps'])} trampas")
Path(__file__).resolve().parent.parent.joinpath("app/data/repertoire.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
