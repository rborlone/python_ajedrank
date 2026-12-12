"""Genera app/data/classics.json (partidas clásicas, dominio público) y valida cada jugada."""
import json, sys
from pathlib import Path
import chess

G = [
 dict(id="opera", title="La Partida de la Ópera", white="Paul Morphy", black="Duque de Brunswick y Conde Isouard", year=1858,
  event="Exhibición en la Ópera de París", result="1-0", level="Principiante",
  summary="Morphy juega contra dos aficionados mientras escucha la ópera. Es el mejor ejemplo de desarrollo rápido: cada jugada suma una pieza al ataque y termina con un sacrificio de dama y mate.",
  lessons=["Desarrolla las piezas antes de atacar.", "No gastes jugadas con la misma pieza en la apertura.", "Un sacrificio vale la pena si lleva a mate."],
  moves="e4 e5 Nf3 d6 d4 Bg4 dxe5 Bxf3 Qxf3 dxe5 Bc4 Nf6 Qb3 Qe7 Nc3 c6 Bg5 b5 Nxb5 cxb5 Bxb5+ Nbd7 O-O-O Rd8 Rxd7 Rxd7 Rd1 Qe6 Bxd7+ Nxd7 Qb8+ Nxb8 Rd8#",
  notes={13:"Morphy amenaza a la vez Dxb7 y Axf7+: dos amenazas con una sola jugada.", 17:"Alfil clavando al caballo de f6 contra la dama de e7.",
         18:"Las negras intentan echar al alfil con b5, pero siguen sin desarrollar sus piezas.", 19:"Sacrificio de caballo para abrir la columna b y las diagonales.",
         23:"Enroque largo: la torre de d1 entra en juego y todas las piezas blancas participan.", 25:"Sacrificio de torre: gana tiempo y deja clavado al caballo.",
         31:"¡Sacrificio de dama! Obliga a capturar y deja el rey negro sin escape.", 33:"Mate con la torre. Todas las piezas blancas intervinieron en el ataque."}),
 dict(id="inmortal", title="La Partida Inmortal", white="Adolf Anderssen", black="Lionel Kieseritzky", year=1851,
  event="Partida amistosa, Londres", result="1-0", level="Intermedio",
  summary="Anderssen sacrifica un alfil, las dos torres y la dama para dar mate con las piezas menores que le quedan. Es el símbolo del ajedrez romántico: la iniciativa y el ataque valen más que el material.",
  lessons=["El material no lo es todo: el tiempo y la actividad pueden valer más.", "Las piezas menores coordinadas pueden dar mate sin ayuda.", "Un rey sin enrocar en el centro es un blanco."],
  moves="e4 e5 f4 exf4 Bc4 Qh4+ Kf1 b5 Bxb5 Nf6 Nf3 Qh6 d3 Nh5 Nh4 Qg5 Nf5 c6 g4 Nf6 Rg1 cxb5 h4 Qg6 h5 Qg5 Qf3 Ng8 Bxf4 Qf6 Nc3 Bc5 Nd5 Qxb2 Bd6 Bxg1 e5 Qxa1+ Ke2 Na6 Nxg7+ Kd8 Qf6+ Nxf6 Be7#",
  notes={3:"El Gambito de Rey: las blancas ofrecen un peón para abrir la columna f y atacar.", 7:"Las blancas pierden el enroque, pero ganan tiempo con el ataque.",
         23:"Anderssen ignora que sus torres están amenazadas y sigue atacando.", 35:"Sacrificio de caballo de d5: ataca la dama y deja ideas de mate.",
         36:"Las negras toman material; no ven que su rey está en peligro.", 37:"El alfil se sacrifica otra vez... las negras ya tienen una torre de ventaja.",
         43:"¡Sacrificio de dama! Obliga a capturar y deja al rey sin casillas.", 45:"Mate con alfil y caballo, con casi todo el resto de piezas fuera del tablero."}),
 dict(id="siempreviva", title="La Siempreviva", white="Adolf Anderssen", black="Jean Dufresne", year=1852,
  event="Partida amistosa, Berlín", result="1-0", level="Intermedio",
  summary="Anderssen sacrifica una torre, luego la dama y termina con un mate elegante usando las piezas menores. Se la llama así porque su belleza no se marchita.",
  lessons=["Con buena actividad, las piezas valen más que el material.", "Las clavadas y las columnas abiertas son munición para el ataque.", "Calcula hasta el final antes de sacrificar."],
  moves="e4 e5 Nf3 Nc6 Bc4 Bc5 b4 Bxb4 c3 Ba5 d4 exd4 O-O d3 Qb3 Qf6 e5 Qg6 Re1 Nge7 Ba3 b5 Qxb5 Rb8 Qa4 Bb6 Nbd2 Bb7 Ne4 Qf5 Bxd3 Qh5 Nf6+ gxf6 exf6 Rg8 Rad1 Qxf3 Rxe7+ Nxe7 Qxd7+ Kxd7 Bf5+ Ke8 Bd7+ Kf8 Bxe7#",
  notes={7:"El Gambito Evans: las blancas dan un peón (b4) para ganar tiempo y controlar el centro.", 15:"Las blancas sacrifican otro peón para mantener la iniciativa.",
         33:"Nf6+: el caballo se sacrifica para abrir el rey negro.", 37:"Torre y dama atacan; la dama negra captura en f3, pero eso no salva al rey.",
         39:"Primer sacrificio importante: la torre abre la defensa.", 41:"Sacrificio de dama: destruye la última defensa del rey negro.", 47:"Mate con alfil: la partida termina con tres piezas menores."}),
 dict(id="siglo", title="La Partida del Siglo", white="Donald Byrne", black="Robert (Bobby) Fischer", year=1956,
  event="Memorial Rosenwald, Nueva York", result="0-1", level="Avanzado",
  summary="Fischer, con 13 años, sacrifica su dama por una red de mate con alfil, torre y caballos. Un sacrificio que el rival no podía rechazar y que el joven vio hasta el final.",
  lessons=["Un sacrificio de dama puede ser correcto si deja piezas muy activas.", "Los jaques repetidos con el caballo pueden ganar tiempo.", "Calcula con precisión antes de entregar material."],
  moves="Nf3 Nf6 c4 g6 Nc3 Bg7 d4 O-O Bf4 d5 Qb3 dxc4 Qxc4 c6 e4 Nbd7 Rd1 Nb6 Qc5 Bg4 Bg5 Na4 Qa3 Nxc3 bxc3 Nxe4 Bxe7 Qb6 Bc4 Nxc3 Bc5 Rfe8+ Kf1 Be6 Bxb6 Bxc4+ Kg1 Ne2+ Kf1 Nxd4+ Kg1 Ne2+ Kf1 Nc3+ Kg1 axb6 Qb4 Ra4 Qxb6 Nxd1 h3 Rxa2 Kh2 Nxf2 Re1 Rxe1 Qd8+ Bf8 Nxe1 Bd5 Nf3 Ne4 Qb8 b5 h4 h5 Ne5 Kg7 Kg1 Bc5+ Kf1 Ng3+ Ke1 Bb4+ Kd1 Bb3+ Kc1 Ne2+ Kb1 Nc3+ Kc1 Rc2#",
  notes={22:"Con esta jugada Fischer empieza una combinación profunda: abre la columna e y ataca.", 23:"Intercambia caballos para abrir líneas hacia el rey blanco.",
         34:"Retirada con ataque descubierto: la torre y el alfil quedan listos.", 36:"Fischer deja la dama en b6 sin protección: el sacrificio comienza.",
         37:"Byrne captura la dama. A cambio, Fischer obtiene dos torres... y un ataque imparable.", 47:"Jaque a la descubierta y de caballo: la red se cierra.",
         81:"Mate de torre en c2, con el rey blanco encerrado por sus propias piezas."}),
 dict(id="kasparov-topalov", title="La Inmortal de Kasparov", white="Garry Kasparov", black="Veselin Topalov", year=1999,
  event="Torneo Hoogovens, Wijk aan Zee", result="1-0", level="Avanzado",
  summary="Kasparov sacrifica una torre en d4 y lanza un ataque de 20 jugadas en el que el rey negro cruza todo el tablero. Es considerada una de las mejores partidas del ajedrez moderno.",
  lessons=["Un sacrificio de calidad (torre por peón) puede dejar un ataque ganador.", "Mantén el rey rival en el tablero abierto: sin refugio no hay defensa.", "Calcula líneas largas y forzadas."],
  moves="e4 d6 d4 Nf6 Nc3 g6 Be3 Bg7 Qd2 c6 f3 b5 Nge2 Nbd7 Bh6 Bxh6 Qxh6 Bb7 a3 e5 O-O-O Qe7 Kb1 a6 Nc1 O-O-O Nb3 exd4 Rxd4 c5 Rd1 Nb6 g3 Kb8 Na5 Ba8 Bh3 d5 Qf4+ Ka7 Rhe1 d4 Nd5 Nbxd5 exd5 Qd6 Rxd4 cxd4 Re7+ Kb6 Qxd4+ Kxa5 b4+ Ka4 Qc3 Qxd5 Ra7 Bb7 Rxb7 Qc4 Qxf6 Kxa3 Qxa6+ Kxb4 c3+ Kxc3 Qa1+ Kd2 Qb2+ Kd1 Bf1 Rd2 Rd7 Rxd7 Bxc4 bxc4 Qxh8 Rd3 Qa8 c3 Qa4+ Ke1 f4 f5 Kc1 Rd2 Qa7",
  notes={47:"El sacrificio de torre en d4: el centro negro se abre y el rey queda expuesto.", 49:"Jaque con la torre: el rey negro empieza a huir.",
         51:"Dama blanca con jaque: obliga al rey negro a avanzar aún más.", 57:"Kasparov mantiene el ataque con tempo.", 79:"El rey negro, ya en d1, no puede escapar.",
         87:"Las blancas ganan material y se imponen en el final."}),
 dict(id="fischer-spassky-6", title="Fischer – Spassky, partida 6", white="Robert (Bobby) Fischer", black="Boris Spassky", year=1972,
  event="Campeonato del Mundo, Reikiavik", result="1-0", level="Avanzado",
  summary="Fischer juega 1.c4, algo inusual en él, y gana con un juego posicional limpio. Spassky, el campeón, aplaudió al final: muchos la consideran la partida más pura del match.",
  lessons=["Una buena posición se gana con planes simples y claros.", "El avance de peones en el momento justo gana espacio.", "El ataque al rey llega después de dominar el centro."],
  moves="c4 e6 Nf3 d5 d4 Nf6 Nc3 Be7 Bg5 O-O e3 h6 Bh4 b6 cxd5 Nxd5 Bxe7 Qxe7 Nxd5 exd5 Rc1 Be6 Qa4 c5 Qa3 Rc8 Bb5 a6 dxc5 bxc5 O-O Ra7 Be2 Nd7 Nd4 Qf8 Nxe6 fxe6 e4 d4 f4 Qe7 e5 Rb8 Bc4 Kh8 Qh3 Nf8 b3 a5 f5 exf5 Rxf5 Nh7 Rcf1 Qd8 Qg3 Re7 h4 Rbb7 e6 Rbc7 Qe5 Qe8 a4 Qd8 R1f2 Qe8 R2f3 Qd8 Bd3 Qe8 Qe4 Nf6 Rxf6 gxf6 Rxf6 Kg8 Bc4 Kh8 Qf4",
  notes={1:"1.c4: la Apertura Inglesa. Fischer jugaba casi siempre 1.e4, y esta sorpresa descolocó a Spassky.", 21:"Se intercambian piezas y el juego se vuelve posicional.",
         41:"Fischer cambia el alfil de e6 por el caballo y deja peones débiles a las negras.", 49:"Avance de peón e4–e5: gana espacio y abre el ataque al rey.",
         57:"Con f5 las blancas abren las columnas contra el rey negro.", 71:"La dama blanca vuelve al centro con una amenaza clara.", 81:"Las negras abandonaron: el material y la posición ya eran decisivos."}),
 dict(id="reti-tartakower", title="Miniatura de Réti", white="Richard Réti", black="Savielly Tartakower", year=1910,
  event="Partida de torneo, Viena", result="1-0", level="Principiante",
  summary="Una de las miniaturas más famosas: Réti sacrifica la dama con jaque en d8, y tras Rxd8, el jaque doble y el mate de alfil terminan la partida en 11 jugadas.",
  lessons=["Los jaques dobles obligan al rey a moverse: no se pueden bloquear.", "Antes de capturar, revisa si el rival tiene un jaque descubierto.", "Un sacrificio de dama puede ser la jugada más fuerte."],
  moves="e4 c6 d4 d5 Nc3 dxe4 Nxe4 Nf6 Qd3 e5 dxe5 Qa5+ Bd2 Qxe5 O-O-O Nxe4 Qd8+ Kxd8 Bg5+ Kc7 Bd8#",
  notes={15:"Enroque largo: la torre queda en la columna d, apuntando al rey negro.", 17:"Dxd8+: ¡sacrificio de dama con jaque! El rey negro está obligado a capturar.",
         19:"Axg5+ es jaque doble (alfil y torre a la vez): solo puede mover el rey.", 21:"Mate con el alfil en d8: el rey está encerrado por sus propias piezas."}),
 dict(id="deep-blue", title="Deep Blue – Kasparov, partida 6", white="Deep Blue", black="Garry Kasparov", year=1997,
  event="Match Kasparov – Deep Blue, Nueva York", result="1-0", level="Intermedio",
  summary="La partida decisiva del match de 1997: por primera vez un computador derrota a un campeón del mundo en un match. Kasparov, con negras, cayó en un sacrificio de caballo ya conocido en la teoría de la Caro-Kann.",
  lessons=["Conoce la teoría de tu apertura: una mala jugada en la apertura puede decidir la partida.", "Un sacrificio de caballo en e6 destruye la estructura de peones.", "Los motores calculan sin cansarse: la preparación humana importa."],
  moves="e4 c6 d4 d5 Nc3 dxe4 Nxe4 Nd7 Ng5 Ngf6 Bd3 e6 N1f3 h6 Nxe6 Qe7 O-O fxe6 Bg6+ Kd8 Bf4 b5 a4 Bb7 Re1 Nd5 Bg3 Kc8 axb5 cxb5 Qd3 Bc6 Bf5 exf5 Rxe7 Bxe7 c4",
  notes={15:"Nxe6 es el sacrificio de caballo clave: destruye la protección del rey negro.", 21:"Bg6+: con jaque, el rey negro tiene que ir a d8 y pierde el enroque.",
         37:"Kasparov abandonó: las blancas amenazan más material y un ataque decisivo."}),
 dict(id="legal", title="El Mate de Légal", white="Légal de Kermeur", black="Saint Brie", year=1750,
  event="Partida en el Café de la Régence, París", result="1-0", level="Principiante",
  summary="Un truco clásico de apertura: las blancas dejan la dama en el aire, pero si la toman, un mate con piezas menores termina la partida en 7 jugadas. Ideal para aprender a no ser demasiado codicioso.",
  lessons=["No captures una pieza sin mirar qué amenaza deja.", "Un mate con caballo y alfil es posible con pocas piezas.", "Las trampas de apertura existen: ¡cuidado con las capturas 'gratis'!"],
  moves="e4 e5 Nf3 d6 Bc4 Bg4 Nc3 g6 Nxe5 Bxd1 Bxf7+ Ke7 Nd5#",
  notes={9:"Las blancas sacrifican el caballo y, en vez de salvar la dama, dejan que la capturen.", 11:"Si el alfil negro captura la dama (Axd1), vienen Axf7+ y Cd5# (mate de Légal).",
         13:"Mate con caballo: el alfil de f7 y el caballo de d5 atrapan al rey en e7."}),
]

NOTES = {
 "opera": {13:"Dama b3: amenaza a la vez Dxb7 y Axf7+. Dos amenazas con una sola jugada.", 17:"Alfil g5: clava el caballo de f6 contra la dama de e7.",
  18:"Las negras intentan echar al alfil con b5, pero siguen sin desarrollar sus piezas.", 19:"Sacrificio de caballo en b5 para abrir líneas contra el rey negro.",
  23:"Enroque largo: la torre llega a la columna d y todas las piezas blancas participan.", 25:"Sacrificio de torre en d7: gana tiempo y mantiene la clavada.",
  31:"¡Sacrificio de dama! Obliga a capturar y prepara el mate.", 33:"Mate con la torre. Todas las piezas blancas intervinieron en el ataque."},
 "inmortal": {3:"Gambito de Rey: las blancas ofrecen un peón para abrir la columna f y atacar.", 7:"Las blancas pierden el enroque, pero ganan tiempo con el ataque.",
  19:"g4 ataca el caballo de h5 y lo obliga a retirarse.", 33:"El caballo llega a d5 con amenazas sobre c7 y f6.", 34:"Las negras toman un peón y amenazan la torre de a1. Parece que ganan.",
  35:"Alfil a d6: Anderssen deja sus dos torres sin defensa y sigue atacando.", 37:"El peón de e5 controla d6 y f6: será clave en la red de mate final.",
  38:"Las negras capturan la segunda torre con jaque. Tienen dos torres de ventaja... pero su rey está atrapado.", 43:"¡Sacrificio de dama! Obliga a capturar y deja al rey sin casillas.",
  45:"Mate con alfil y caballos: las blancas ganan con tres piezas menores."},
 "siempreviva": {7:"Gambito Evans: las blancas dan un peón (b4) para ganar tiempo y controlar el centro.", 15:"Dama b3: ataca f7 y b7 a la vez.", 17:"e5 ataca la dama y abre la diagonal del alfil de a3.",
  33:"Sacrificio de caballo con jaque: abre el rey negro.", 38:"Las negras capturan el caballo de f3, pero ya es tarde: Anderssen tiene una combinación.",
  39:"Sacrificio de torre con jaque: elimina al defensor.", 41:"¡Sacrificio de dama! Destruye la última defensa del rey negro.", 47:"Mate con alfil: Anderssen termina sin la dama ni las torres."},
 "siglo": {22:"Na4: ataca la dama blanca y empieza la combinación de Fischer.", 26:"Fischer toma un peón y deja pendiente el alfil de g5: Byrne cree que gana material.",
  34:"¡Be6!! Fischer ofrece la dama. Si Byrne la toma, viene Axc4+ con un ataque imparable.", 35:"Byrne acepta y se lleva la dama.", 36:"Jaque con ataque: caballo, alfil y torre negros trabajan juntos.",
  46:"A cambio de la dama, Fischer tiene torre, alfil y peón, y su ataque sigue.", 82:"Mate de torre en c2: el rey blanco queda encerrado por sus propias piezas."},
 "kasparov-topalov": {47:"Rxd4!! Sacrificio de torre: abre el rey negro y lanza un ataque de más de 20 jugadas.", 49:"Jaque con la torre: el rey negro empieza a huir.",
  51:"Dama blanca con jaque: arrastra al rey negro todavía más lejos.", 57:"Ra7: otra torre entra al ataque.", 71:"Alfil a f1: una jugada tranquila y muy precisa que cierra las salidas del rey negro.",
  87:"Las blancas ganan material; el rey negro estaba demasiado expuesto."},
 "fischer-spassky-6": {1:"1.c4: la Apertura Inglesa. Fischer casi siempre jugaba 1.e4; esta sorpresa descolocó a Spassky.", 37:"Fischer cambia el caballo por el alfil de e6 y daña la estructura de peones negra.",
  39:"El avance e4 toma el centro.", 43:"e5: gana espacio y limita a las piezas negras.", 51:"f5: abre columnas hacia el rey negro.", 61:"e6: el peón avanza y rompe la defensa.",
  75:"Sacrificio de calidad: la torre se entrega para romper la protección del rey.", 81:"Spassky abandonó y aplaudió: la posición ya era ganadora."},
 "reti-tartakower": {15:"Enroque largo: la torre queda en la columna d, apuntando al rey negro.", 17:"¡Sacrificio de dama con jaque! El rey negro está obligado a capturar.",
  19:"Jaque doble (alfil y torre a la vez): solo puede mover el rey.", 21:"Mate con el alfil en d8: el rey está encerrado por sus propias piezas."},
 "deep-blue": {15:"Nxe6: sacrificio de caballo que destruye la protección del rey negro.", 19:"Alfil g6 con jaque: el rey negro debe ir a d8 y pierde el enroque.",
  37:"Kasparov abandonó: las blancas ganan material y mantienen un ataque decisivo."},
 "legal": {9:"Nxe5: las blancas ignoran la amenaza a su dama. Si la capturan, vienen Axf7+ y Cd5#.", 11:"Axf7+: jaque que obliga al rey a ir a e7.", 13:"Mate de Légal: alfil y caballo atrapan al rey en e7."},
}
for g in G:
    g["notes"] = NOTES[g["id"]]
G[1]["summary"] = G[1]["summary"].replace("sacrifica un alfil, las dos torres y la dama", "sacrifica las dos torres y la dama")
G[2]["summary"] = "Anderssen sacrifica un caballo, una torre y la dama, y termina con un mate de alfil. Se la llama así porque su belleza no se marchita."
G[4]["lessons"][0] = "Un sacrificio de torre por ataque puede ser ganador si el rey rival queda expuesto."
out = []
for g in G:
    b = chess.Board()
    san_list = g["moves"].split()
    for i, s in enumerate(san_list, 1):
        try:
            b.push_san(s)
        except ValueError:
            sys.exit(f"{g['id']}: jugada ilegal #{i} {s}")
    res = {"1-0": "1-0", "0-1": "0-1"}.get(g["result"])
    if g["moves"].endswith("#"):
        assert b.is_checkmate() and ("1-0" if not b.turn else "0-1") == g["result"], f"{g['id']}: el mate no coincide"
    for k in g["notes"]:
        if int(k) > len(san_list):
            sys.exit(f"{g['id']}: nota en la jugada {k} (hay {len(san_list)})")
    out.append(g)
    print(f"ok {g['id']:18} {len(san_list):3} jugadas", "mate" if b.is_checkmate() else "")
Path(__file__).resolve().parent.parent.joinpath("app/data/classics.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
