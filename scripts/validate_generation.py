"""Generate and independently validate a reproducible 120-board Maze sample.

Run with ``python -m scripts.validate_generation OUTPUT_DIRECTORY``. Writes JSON and an HTML
gallery with optional solution overlays; has no application or database dependencies.
"""

import json
import sys
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

from mazegen import MazeBoardGenerator, MazeGeneratorConfig
from mazegen import quality as maze_generator
from mazegen.solver import count_solutions

WORDS = (
    "MARAVILLAS",
    "CHOCOLATES",
    "BIBLIOTECA",
    "AVENTURERO",
    "PRIMAVERAS",
    "ASTRONAUTA",
    "COMPUTADORA",
    "NATURALEZA",
    "BICICLETAS",
    "HELICOPTERO",
    "LABERINTOS",
    "PENSAMIENTO",
)


def inspect_board(board):
    cells, edges, letters = [], set(), {}
    branching = 0
    for row in board["cells"]:
        for cell in row:
            pos = (cell["row"], cell["col"])
            cells.append(pos)
            if cell.get("letter"):
                letters[pos] = cell["letter"]
            branching += sum(not wall for wall in cell["walls"].values()) >= 3
            for direction, dr, dc in (("right", 0, 1), ("bottom", 1, 0)):
                if not cell["walls"][direction]:
                    edges.add(frozenset((pos, (pos[0] + dr, pos[1] + dc))))
    path = [(cell["row"], cell["col"]) for cell in board["solutionPath"]]
    assert len(path) == len(set(path)) == 64
    assert all(frozenset(pair) in edges for pair in zip(path, path[1:]))
    assert "".join(letters.get(pos, "") for pos in path) == board["metadata"]["target"]
    assert path[0] not in ((0, 0), (0, 7), (7, 0), (7, 7))
    assert (
        count_solutions(cells, edges, path[0], letters, board["metadata"]["target"])
        == 1
    )
    straightness = MazeBoardGenerator._path_straightness(None, path)
    assert straightness <= 0.65, straightness
    assert branching >= 6, branching
    choices = maze_generator.route_choice_metrics(board)
    assert choices["decision_steps"] >= 16, choices
    assert choices["max_forced_run"] <= 8, choices
    return {"straightness": straightness, "branching_cells": branching, **choices}


def board_svg(board):
    parts = ['<svg viewBox="0 0 256 256" role="img" aria-label="Laberinto">']
    path = board["solutionPath"]
    points = " ".join(f'{c["col"] * 32 + 16},{c["row"] * 32 + 16}' for c in path)
    parts.append(
        f'<polyline class="solution" points="{points}" fill="none" stroke="#a8d7bf" stroke-width="9" stroke-linejoin="round"/>'
    )
    for row in board["cells"]:
        for cell in row:
            x, y = cell["col"] * 32, cell["row"] * 32
            if cell.get("start"):
                parts.append(f'<circle cx="{x+16}" cy="{y+16}" r="13" fill="#fbe39c"/>')
            for side, coords in (
                ("top", (x, y, x + 32, y)),
                ("left", (x, y, x, y + 32)),
                ("bottom", (x, y + 32, x + 32, y + 32)),
                ("right", (x + 32, y, x + 32, y + 32)),
            ):
                if cell["walls"][side]:
                    a, b, c, d = coords
                    parts.append(
                        f'<line x1="{a}" y1="{b}" x2="{c}" y2="{d}" stroke="#273b48" stroke-width="2"/>'
                    )
            if cell.get("letter"):
                parts.append(
                    f'<text x="{x+16}" y="{y+21}" text-anchor="middle" font-size="15" fill="#152a36">{cell["letter"]}</text>'
                )
    return "".join(parts) + "</svg>"


def main(output):
    output.mkdir(parents=True, exist_ok=True)
    records, fingerprints, fallback_count = [], set(), 0
    original = maze_generator._generate_randomized_board

    def tracked_generate(generator):
        nonlocal fallback_count
        fallback_count += 1
        return original(generator)

    started = perf_counter()
    with patch.object(maze_generator, "_generate_randomized_board", tracked_generate):
        for batch in range(10):
            for index, word in enumerate(WORDS):
                seed = batch * len(WORDS) + index
                assert len(word) in (10, 11)
                before = perf_counter()
                board = MazeBoardGenerator(
                    MazeGeneratorConfig(
                        size=None,
                        rows=8,
                        cols=8,
                        word=word,
                        seed=seed,
                        wall_target=16,
                        min_walls=6,
                        max_walls=18,
                        max_empty_run=14,
                        max_graph_attempts=20,
                        max_path_attempts_per_graph=50,
                        wrap_in_board_key=False,
                    )
                ).generate()
                metrics = inspect_board(board)
                fingerprints.add(
                    tuple((c["row"], c["col"]) for c in board["solutionPath"])
                )
                records.append(
                    {
                        "seed": seed,
                        "word": word,
                        "seconds": perf_counter() - before,
                        **metrics,
                        "board": board,
                    }
                )
            print(f"Validated {len(records)}/120 boards", flush=True)
    summary = {
        "boards": len(records),
        "unique_paths": len(fingerprints),
        "fallback_boards": fallback_count,
        "seconds": perf_counter() - started,
        "max_straightness": max(r["straightness"] for r in records),
        "min_branching_cells": min(r["branching_cells"] for r in records),
        "min_decision_steps": min(r["decision_steps"] for r in records),
        "max_forced_run": max(r["max_forced_run"] for r in records),
        "words": list(WORDS),
    }
    (output / "boards.json").write_text(
        json.dumps(
            {"summary": summary, "records": records}, ensure_ascii=False, indent=2
        )
    )
    cards = "".join(
        f'<article><h2>{r["word"]} · seed {r["seed"]}</h2>'
        f'{board_svg(r["board"])}<p>{r["decision_steps"]} decisiones · '
        f'tramo obligado máximo: {r["max_forced_run"]} pasos</p></article>'
        for r in records
    )
    (output / "gallery.html").write_text(
        '<!doctype html><html lang="es"><meta charset="utf-8"><title>Maze · 120 tableros 8×8</title>'
        "<style>body{font-family:system-ui;background:#f3f5f4;color:#203640;margin:32px}"
        "h1{font-size:28px}label{display:block;margin:20px 0}"
        "main{display:grid;grid-template-columns:repeat(auto-fit,minmax(270px,1fr));gap:20px}"
        "article{background:white;padding:16px;border-radius:12px}h2{font-size:15px}p{font-size:12px}"
        "svg{width:100%;font-family:system-ui}.solution{display:none}body.show .solution{display:block}</style>"
        "<h1>120 laberintos · 8×8</h1><p>12 palabras de 10 y 11 letras · 10 semillas por palabra · "
        "solución única verificada en cada tablero</p>"
        '<label><input type="checkbox" '
        "onchange=\"document.body.classList.toggle('show',this.checked)\"> Mostrar recorridos solución</label>"
        f"<main>{cards}</main></html>"
    )
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
