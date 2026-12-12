"""Recorta la base de puzzles de Lichess (CC0) a una muestra para la app.

Uso:  zstd -dc lichess_db_puzzle.csv.zst | python tools/build_puzzles.py > app/data/puzzles.csv
Elige los más jugados y mejor valorados de cada franja de 100 puntos de dificultad.
"""
import csv, heapq, sys

PER_BAND = int(sys.argv[1]) if len(sys.argv) > 1 else 330
bands: dict[int, list] = {}
n = 0
for r in csv.DictReader(sys.stdin):
    n += 1
    try:
        rating, dev, pop, plays = int(r["Rating"]), int(r["RatingDeviation"]), int(r["Popularity"]), int(r["NbPlays"])
    except (ValueError, TypeError):
        continue
    if dev > 90 or pop < 90 or plays < 400 or rating < 400 or rating > 2800:
        continue
    band = rating // 100
    h = bands.setdefault(band, [])
    item = (plays, r["PuzzleId"], r["FEN"], r["Moves"], rating, r["Themes"])
    if len(h) < PER_BAND:
        heapq.heappush(h, item)
    elif item > h[0]:
        heapq.heapreplace(h, item)
w = csv.writer(sys.stdout, lineterminator="\n")
w.writerow(["id", "fen", "moves", "rating", "themes"])
for b in sorted(bands):
    for plays, pid, fen, moves, rating, themes in sorted(bands[b], key=lambda x: x[4]):
        w.writerow([pid, fen, moves, rating, themes])
print(f"leídos {n}, elegidos {sum(len(v) for v in bands.values())}", file=sys.stderr)
