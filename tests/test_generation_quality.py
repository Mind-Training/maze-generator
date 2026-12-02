import unittest
from math import ceil
from unittest.mock import patch

from mazegen import MazeBoardGenerator, MazeGeneratorConfig


def generate_board(config):
    return MazeBoardGenerator(
        MazeGeneratorConfig(
            size=None,
            rows=config["rows"],
            cols=config["cols"],
            word=config["word"],
            seed=config["seed"],
            wrap_in_board_key=False,
            wall_target=16,
            min_walls=6,
            max_walls=18,
            max_empty_run=max(
                14,
                ceil((config["rows"] * config["cols"] - 1) / (len(config["word"]) - 1))
                - 1,
            ),
            max_graph_attempts=20,
            max_path_attempts_per_graph=50,
        )
    ).generate()


class MazeGenerationQualityTests(unittest.TestCase):
    def test_randomized_fallback_varies_120_boards_and_preserves_unique_solution(self):
        from mazegen import MazeBoardGenerator
        from scripts.validate_generation import WORDS, inspect_board

        paths = set()
        with patch.object(
            MazeBoardGenerator, "_generate_candidate", side_effect=RuntimeError
        ):
            for batch in range(10):
                for index, word in enumerate(WORDS):
                    seed = batch * len(WORDS) + index
                    with self.subTest(seed=seed, word=word):
                        board = generate_board(
                            {"rows": 8, "cols": 8, "word": word, "seed": seed},
                        )
                        inspect_board(board)
                        paths.add(
                            tuple((c["row"], c["col"]) for c in board["solutionPath"])
                        )
        self.assertEqual(len(paths), 120)

    def test_randomized_fallback_is_reproducible(self):
        from mazegen import MazeBoardGenerator

        config = {"rows": 8, "cols": 8, "word": "COMPUTADORA", "seed": 7}
        with patch.object(
            MazeBoardGenerator, "_generate_candidate", side_effect=RuntimeError
        ):
            first = generate_board(config)
            second = generate_board(config)
        self.assertEqual(first, second)

    def test_replaces_successful_generation_when_route_is_a_corridor(self):
        from mazegen import MazeBoardGenerator
        from scripts.validate_generation import inspect_board

        snake = [
            {"row": row, "col": col}
            for row in range(8)
            for col in (range(8) if row % 2 == 0 else range(7, -1, -1))
        ]
        with patch.object(
            MazeBoardGenerator,
            "_generate_candidate",
            return_value={"solutionPath": snake},
        ):
            board = generate_board(
                {"rows": 8, "cols": 8, "word": "COMPUTADORA", "seed": 7},
            )
        inspect_board(board)

    def test_replaces_winding_corridor_even_when_it_has_many_turns(self):
        from mazegen import MazeBoardGenerator, MazeGeneratorConfig
        from mazegen.quality import _generate_randomized_candidate, route_choice_metrics
        from scripts.validate_generation import inspect_board

        generator = MazeBoardGenerator(
            MazeGeneratorConfig(size=8, word="ASTRONAUTA", seed=5)
        )
        with patch(
            "mazegen.quality._add_unique_shortcuts",
            side_effect=lambda gen, path, letters: gen._edges_from_path(path),
        ):
            corridor = _generate_randomized_candidate(generator)
        self.assertEqual(route_choice_metrics(corridor)["decision_steps"], 0)
        with patch.object(
            MazeBoardGenerator, "_generate_candidate", return_value=corridor
        ):
            board = generate_board(
                {"rows": 8, "cols": 8, "word": "ASTRONAUTA", "seed": 5},
            )
        inspect_board(board)

    def test_generates_fifty_by_fifty_with_a_four_letter_word(self):
        content = {"rows": 50, "cols": 50, "word": "HOLA", "seed": 3}
        board = generate_board(content)
        self.assertEqual(board["dimensions"], {"rows": 50, "cols": 50})
        path = [(cell["row"], cell["col"]) for cell in board["solutionPath"]]
        self.assertFalse(path[0][0] in (0, 49) and path[0][1] in (0, 49))
        self.assertEqual(len(path), 2500)
        self.assertEqual(len(set(path)), 2500)
        self.assertEqual(
            "".join(board["cells"][row][col].get("letter", "") for row, col in path),
            "HOLA",
        )
        path_indices = {cell: index for index, cell in enumerate(path)}
        shortcuts = set()
        for index, (row, col) in enumerate(path):
            cell = board["cells"][row][col]
            neighbors = set()
            for direction, dr, dc in (
                ("top", -1, 0),
                ("right", 0, 1),
                ("bottom", 1, 0),
                ("left", 0, -1),
            ):
                if not cell["walls"][direction]:
                    neighbors.add((row + dr, col + dc))
            required = set(
                path[max(0, index - 1) : index] + path[index + 1 : index + 2]
            )
            self.assertTrue(required <= neighbors)
            for neighbor in neighbors - required:
                shortcuts.add(tuple(sorted((index, path_indices[neighbor]))))
        self.assertTrue(shortcuts)
        # No shortcut may cross a proof-region boundary: the connecting path
        # edges remain bridges, preserving the regional uniqueness proof.
        for low, high in shortcuts:
            self.assertEqual(low // 64, high // 64)
        from mazegen.quality import route_choice_metrics

        metrics = route_choice_metrics(board)
        self.assertGreaterEqual(metrics["decision_steps"], 625)
        self.assertLessEqual(metrics["max_forced_run"], 50)
        self.assertTrue(board["cells"][path[0][0]][path[0][1]]["start"])

    def test_constructive_fallback_has_one_solution_with_real_branching(self):
        from mazegen import MazeBoardGenerator, MazeGeneratorConfig
        from mazegen.quality import _generate_randomized_board
        from mazegen.solver import count_solutions

        generator = MazeBoardGenerator(MazeGeneratorConfig(size=5, word="HOLA", seed=3))
        board = _generate_randomized_board(generator)["board"]
        cells, edges, letters = [], set(), {}
        for row in board["cells"]:
            for cell in row:
                position = (cell["row"], cell["col"])
                cells.append(position)
                if cell.get("letter"):
                    letters[position] = cell["letter"]
                for direction, dr, dc in (("right", 0, 1), ("bottom", 1, 0)):
                    if not cell["walls"][direction]:
                        edges.add((position, (position[0] + dr, position[1] + dc)))
        start = board["solutionPath"][0]
        self.assertGreater(len(edges), len(cells) - 1)
        self.assertEqual(
            count_solutions(
                cells, edges, (start["row"], start["col"]), letters, "HOLA"
            ),
            1,
        )

    def test_constructive_fallback_respects_exact_letter_spacing(self):
        generator = MazeBoardGenerator(
            MazeGeneratorConfig(
                size=8,
                word="MARAVILLAS",
                seed=3,
                max_empty_run=6,
            )
        )
        with patch.object(generator, "_generate_candidate", side_effect=RuntimeError):
            board = generator.generate()["board"]
        path = board["solutionPath"]
        positions = [
            i
            for i, cell in enumerate(path)
            if board["cells"][cell["row"]][cell["col"]].get("letter")
        ]
        self.assertEqual(positions, list(range(0, 64, 7)))

    def test_loose_spacing_limit_does_not_cluster_letters(self):
        from scripts.validate_generation import inspect_board

        for seed, word in ((49, "CHOCOLATES"), (50, "BIBLIOTECA")):
            with self.subTest(seed=seed):
                generator = MazeBoardGenerator(
                    MazeGeneratorConfig(
                        size=8,
                        word=word,
                        seed=seed,
                        max_empty_run=1000,
                        wrap_in_board_key=False,
                    )
                )
                with patch.object(
                    generator, "_generate_candidate", side_effect=RuntimeError
                ):
                    board = generator.generate()
                inspect_board(board)
