import Analysis from "./Analysis";
import Classics from "./Classics";
import Learn from "./Learn";
import Openings from "./Openings";
import Puzzles from "./Puzzles";
import type { PageKey } from "./pages";

/** Sección de estudio que corresponde a la página elegida en el menú. */
function Inner({ page, player, fen, onAnalyze }: { page: PageKey; player: string; fen: string | null; onAnalyze: (fen: string) => void }) {
  switch (page) {
    case "tacticas": return <Puzzles player={player} />;
    case "aperturas": return <Openings onAnalyze={onAnalyze} />;
    case "clasicas": return <Classics onAnalyze={onAnalyze} />;
    case "lecciones": return <Learn player={player} />;
    case "analisis": return <Analysis initialFen={fen} />;
    default: return null;
  }
}

export default function Study(props: { page: PageKey; player: string; fen: string | null; onAnalyze: (fen: string) => void }) {
  return <div className="study"><Inner {...props} /></div>;
}
