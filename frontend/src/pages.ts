import type { IconName } from "./icons";
import { t } from "./i18n";
export type PageKey = "inicio" | "camara" | "cpu" | "versus" | "tacticas" | "aperturas" | "clasicas" | "lecciones" | "analisis" | "partidas" | "jugadores" | "perfil" | "login";

export interface PageInfo { key: PageKey; label: string; icon: IconName; group: string; title: string; desc: string }

export const PAGES: PageInfo[] = [
  { key: "inicio", label: t("Inicio"), icon: "home", group: "", title: t("Inicio"), desc: "" },
  { key: "camara", label: t("Partida con cámara"), icon: "camera", group: t("Jugar"), title: t("Partida con cámara"), desc: t("Juega en un tablero físico: la cámara detecta cada jugada y la valida.") },
  { key: "cpu", label: t("Contra la CPU"), icon: "bot", group: t("Jugar"), title: t("Contra la CPU"), desc: t("Juega en pantalla contra Stockfish, desde principiante hasta máximo.") },
  { key: "versus", label: t("Contra otra persona"), icon: "swords", group: t("Jugar"), title: t("Contra otra persona"), desc: t("Juega con alguien en este mismo PC o por internet: desafía por enlace, código o desde el lobby.") },
  { key: "tacticas", label: t("Tácticas"), icon: "target", group: t("Aprender"), title: t("Tácticas"), desc: t("Resuelve puzzles de mate, horquillas y clavadas. Tu puntaje sube cuando aciertas.") },
  { key: "aperturas", label: t("Aperturas"), icon: "book", group: t("Aprender"), title: t("Aperturas"), desc: t("Explora la teoría, aprende las ideas de cada apertura y practica las líneas.") },
  { key: "clasicas", label: t("Partidas clásicas"), icon: "trophy", group: t("Aprender"), title: t("Partidas clásicas"), desc: t("Repasa partidas famosas jugada a jugada, con comentarios y evaluación.") },
  { key: "lecciones", label: t("Lecciones"), icon: "cap", group: t("Aprender"), title: t("Aprender ajedrez"), desc: t("Lecciones cortas para principiantes, con ejercicios en el tablero.") },
  { key: "analisis", label: t("Tablero de análisis"), icon: "activity", group: t("Aprender"), title: t("Tablero de análisis"), desc: t("Juega cualquier posición y pregunta por qué una jugada es buena o mala.") },
  { key: "partidas", label: t("Historial"), icon: "history", group: t("Mis partidas"), title: t("Historial de partidas"), desc: t("Todas tus partidas: repásalas, analízalas y expórtalas a PGN.") },
  { key: "perfil", label: t("Mi perfil"), icon: "user", group: t("Mis partidas"), title: t("Mi perfil"), desc: t("Tu cuenta, tu ELO y tus estadísticas.") },
  { key: "jugadores", label: t("Jugadores"), icon: "users", group: t("Mis partidas"), title: t("Jugadores y ranking"), desc: t("Clasificación, ELO y estadísticas de cada jugador.") },
];

export const STUDY_PAGES = ["tacticas", "aperturas", "clasicas", "lecciones", "analisis"] as const;

/** Novedades de Ajedrank (fechas de los commits). */
export const NEWS: { date: string; title: string; text: string }[] = [
  { date: "2026-12-12", title: t("Juega contra otra persona"), text: t("En el mismo PC o por internet: desafía con un enlace, un código o desde el lobby, con reloj y matches de varias partidas.") },
  { date: "2026-12-11", title: t("Nuevo diseño con menú lateral"), text: t("Inicio con tu resumen, menú a la izquierda y barra inferior en el celular.") },
  { date: "2026-12-11", title: t("Aperturas: explorador, repertorio y entrenador"), text: t("Recorre el árbol de teoría, aprende 14 aperturas con sus trampas y practica las líneas.") },
  { date: "2026-12-11", title: t("Estudio: tácticas, clásicas y lecciones"), text: t("7.610 puzzles, 9 partidas clásicas comentadas, 13 lecciones y un tablero que explica tus jugadas.") },
  { date: "2026-12-11", title: t("Juega contra la CPU"), text: t("7 niveles, con clic o arrastrando. Tus partidas quedan guardadas y se analizan solas.") },
  { date: "2026-12-05", title: t("Jugadores, ELO y partidas ranked"), text: t("Clasificación, perfiles con la evolución del ELO y estadísticas de cada jugador.") },
  { date: "2026-12-04", title: t("Reloj de ajedrez"), text: t("Ritmo base + incremento con bandera, pausa y tiempos por jugada guardados en el PGN.") },
];
