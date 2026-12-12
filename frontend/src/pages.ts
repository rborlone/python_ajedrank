import type { IconName } from "./icons";

export type PageKey = "inicio" | "camara" | "cpu" | "versus" | "tacticas" | "aperturas" | "clasicas" | "lecciones" | "analisis" | "partidas" | "jugadores" | "perfil" | "login";

export interface PageInfo { key: PageKey; label: string; icon: IconName; group: string; title: string; desc: string }

export const PAGES: PageInfo[] = [
  { key: "inicio", label: "Inicio", icon: "home", group: "", title: "Inicio", desc: "" },
  { key: "camara", label: "Partida con cámara", icon: "camera", group: "Jugar", title: "Partida con cámara", desc: "Juega en un tablero físico: la cámara detecta cada jugada y la valida." },
  { key: "cpu", label: "Contra la CPU", icon: "bot", group: "Jugar", title: "Contra la CPU", desc: "Juega en pantalla contra Stockfish, desde principiante hasta máximo." },
  { key: "versus", label: "Contra otra persona", icon: "swords", group: "Jugar", title: "Contra otra persona", desc: "Juega con alguien en este mismo PC o por internet: desafía por enlace, código o desde el lobby." },
  { key: "tacticas", label: "Tácticas", icon: "target", group: "Aprender", title: "Tácticas", desc: "Resuelve puzzles de mate, horquillas y clavadas. Tu puntaje sube cuando aciertas." },
  { key: "aperturas", label: "Aperturas", icon: "book", group: "Aprender", title: "Aperturas", desc: "Explora la teoría, aprende las ideas de cada apertura y practica las líneas." },
  { key: "clasicas", label: "Partidas clásicas", icon: "trophy", group: "Aprender", title: "Partidas clásicas", desc: "Repasa partidas famosas jugada a jugada, con comentarios y evaluación." },
  { key: "lecciones", label: "Lecciones", icon: "cap", group: "Aprender", title: "Aprender ajedrez", desc: "Lecciones cortas para principiantes, con ejercicios en el tablero." },
  { key: "analisis", label: "Tablero de análisis", icon: "activity", group: "Aprender", title: "Tablero de análisis", desc: "Juega cualquier posición y pregunta por qué una jugada es buena o mala." },
  { key: "partidas", label: "Historial", icon: "history", group: "Mis partidas", title: "Historial de partidas", desc: "Todas tus partidas: repásalas, analízalas y expórtalas a PGN." },
  { key: "perfil", label: "Mi perfil", icon: "user", group: "Mis partidas", title: "Mi perfil", desc: "Tu cuenta, tu ELO y tus estadísticas." },
  { key: "jugadores", label: "Jugadores", icon: "users", group: "Mis partidas", title: "Jugadores y ranking", desc: "Clasificación, ELO y estadísticas de cada jugador." },
];

export const STUDY_PAGES = ["tacticas", "aperturas", "clasicas", "lecciones", "analisis"] as const;

/** Novedades de Ajedrank (fechas de los commits). */
export const NEWS: { date: string; title: string; text: string }[] = [
  { date: "2026-12-12", title: "Juega contra otra persona", text: "En el mismo PC o por internet: desafía con un enlace, un código o desde el lobby, con reloj y matches de varias partidas." },
  { date: "2026-12-11", title: "Nuevo diseño con menú lateral", text: "Inicio con tu resumen, menú a la izquierda y barra inferior en el celular." },
  { date: "2026-12-11", title: "Aperturas: explorador, repertorio y entrenador", text: "Recorre el árbol de teoría, aprende 14 aperturas con sus trampas y practica las líneas." },
  { date: "2026-12-11", title: "Estudio: tácticas, clásicas y lecciones", text: "7.610 puzzles, 9 partidas clásicas comentadas, 13 lecciones y un tablero que explica tus jugadas." },
  { date: "2026-12-11", title: "Juega contra la CPU", text: "7 niveles, con clic o arrastrando. Tus partidas quedan guardadas y se analizan solas." },
  { date: "2026-12-05", title: "Jugadores, ELO y partidas ranked", text: "Clasificación, perfiles con la evolución del ELO y estadísticas de cada jugador." },
  { date: "2026-12-04", title: "Reloj de ajedrez", text: "Ritmo base + incremento con bandera, pausa y tiempos por jugada guardados en el PGN." },
];
