"""Bounded constructive generation and route quality checks."""

import sys

# A route needs frequent turns as well as actual choices against unvisited
# cells. Merely reflecting a snake does not produce a varied puzzle.
MAX_PATH_STRAIGHTNESS = 0.65


def generate_quality_board(generator):
    if generator.rows * generator.cols >= sys.getrecursionlimit() // 2:
        return _generate_randomized_board(generator)
    try:
        board = generator._generate_candidate()
    except RuntimeError:
        return _generate_randomized_board(generator)
    content = board.get("board", board)
    path = [(cell["row"], cell["col"]) for cell in content["solutionPath"]]
    if min(generator.rows, generator.cols) >= 4 and (
        generator._path_straightness(path) > MAX_PATH_STRAIGHTNESS
        or not _has_meaningful_choices(content)
    ):
        return _generate_randomized_board(generator)
    return board


def route_choice_metrics(board):
    """Count choices against unvisited cells and the next required letter."""
    content = board.get("board", board)
    path = [(cell["row"], cell["col"]) for cell in content["solutionPath"]]
    seen, decisions, forced, longest = set(), 0, 0, 0
    next_letter = 0
    word = content["metadata"]["target"]
    for row, col in path[:-1]:
        seen.add((row, col))
        cell = content["cells"][row][col]
        next_letter += bool(cell.get("letter"))
        options = 0
        for side, dr, dc in (
            ("top", -1, 0),
            ("right", 0, 1),
            ("bottom", 1, 0),
            ("left", 0, -1),
        ):
            neighbor = row + dr, col + dc
            if cell["walls"][side] or neighbor in seen:
                continue
            glyph = content["cells"][neighbor[0]][neighbor[1]].get("letter")
            if glyph is None or (
                next_letter < len(word) and glyph == word[next_letter]
            ):
                options += 1
        if options > 1:
            decisions += 1
            forced = 0
        else:
            forced += 1
            longest = max(longest, forced)
    return {"decision_steps": decisions, "max_forced_run": longest}


def _has_meaningful_choices(board):
    content = board.get("board", board)
    rows = content["dimensions"]["rows"]
    cols = content["dimensions"]["cols"]
    if min(rows, cols) < 4:
        return True
    # Dense letter boards can legitimately force the next step through word
    # order alone. These thresholds target boards with ample empty cells.
    if len(content["metadata"]["target"]) * 2 > rows * cols:
        return True
    metrics = route_choice_metrics(content)
    return metrics["decision_steps"] >= rows * cols // 4 and metrics[
        "max_forced_run"
    ] <= max(6, min(rows, cols))


def _generate_randomized_board(generator):
    for _ in range(12):
        board = _generate_randomized_candidate(generator)
        if _has_meaningful_choices(board):
            return board
    raise RuntimeError("Could not construct a Maze with enough meaningful choices.")


def _generate_randomized_candidate(generator):
    """Randomize a spanning path, then add independently proven alternatives."""
    horizontal = generator.random.choice((True, False))
    outer, inner = (
        (generator.rows, generator.cols)
        if horizontal
        else (generator.cols, generator.rows)
    )
    path = []
    for band in range(outer):
        positions = range(inner) if band % 2 == 0 else range(inner - 1, -1, -1)
        path.extend(
            (band, offset) if horizontal else (offset, band) for offset in positions
        )
    # A backbite joins an endpoint to a nonconsecutive grid neighbor and
    # removes the adjacent path edge. Reversing that prefix leaves a spanning
    # path, but changes its shape rather than merely reflecting a snake.
    total = len(path)
    for _ in range(4):
        for _ in range(12 * total):
            if generator.random.choice((True, False)):
                path.reverse()
            indices = {cell: index for index, cell in enumerate(path)}
            neighbors = [
                cell for cell in generator._neighbors(path[0]) if indices[cell] > 1
            ]
            if neighbors:
                pivot = indices[generator.random.choice(neighbors)]
                path[:pivot] = reversed(path[:pivot])
        if (
            min(generator.rows, generator.cols) < 4
            or generator._path_straightness(path) <= MAX_PATH_STRAIGHTNESS
        ):
            break
    else:
        raise RuntimeError("Could not construct a sufficiently varied Maze path.")

    # Keep the existing non-corner start convention. Endpoint rotations preserve
    # the path and terminate even on 2x2, where every cell is a corner.
    def is_corner(cell):
        return cell[0] in (0, generator.rows - 1) and cell[1] in (0, generator.cols - 1)

    if total > 4:
        for _ in range(2 * total):
            if not is_corner(path[0]):
                break
            if not is_corner(path[-1]):
                path.reverse()
                break
            indices = {cell: index for index, cell in enumerate(path)}
            neighbors = [
                cell for cell in generator._neighbors(path[0]) if indices[cell] > 1
            ]
            pivot = indices[generator.random.choice(neighbors)]
            path[:pivot] = reversed(path[:pivot])
        else:
            raise RuntimeError("Could not construct a non-corner Maze start.")

    # Endpoint rotations can change the turn count; never emit a corridor even
    # if restoring the start convention undoes the quality check above.
    if (
        min(generator.rows, generator.cols) >= 4
        and generator._path_straightness(path) > MAX_PATH_STRAIGHTNESS
    ):
        raise RuntimeError("Could not construct a sufficiently varied Maze path.")

    letters = generator._build_letter_map(
        path, generator._choose_letter_indices(len(path), len(generator.word))
    )
    edges = _add_unique_shortcuts(generator, path, letters)
    return generator._build_board_json(edges, path, letters)


def _add_unique_shortcuts(generator, path, letters):
    """Open alternatives only after proving the full-cell solution stays unique.

    Proofs are restricted to at most 64 consecutive cells. The path edges
    between regions remain bridges, so regional uniqueness implies global
    uniqueness without recursive search across a large board.
    """
    from .solver import count_solutions

    edges = generator._edges_from_path(path)
    for offset in range(0, len(path), 64):
        region = path[offset : offset + 64]
        if len(region) < 3:
            continue
        positions = set(region)
        local_edges = generator._edges_from_path(region)
        # Artificial endpoint glyphs constrain the local proof to the entry
        # and exit bridges; they are never written to the actual board.
        local_letters = {cell: letters[cell] for cell in region[1:] if cell in letters}
        local_letters[region[0]] = "<"
        if offset + len(region) < len(path):
            local_letters[region[-1]] = ">"
        # Only an outgoing bridge forces the exit. In the final region the
        # solver must allow every endpoint carrying the last letter, including
        # repeated letters; pinning it would hide alternative full solutions.
        local_word = "<" + "".join(local_letters.get(cell, "") for cell in region[1:])
        candidates = [
            edge
            for edge in sorted(generator.grid_edges - edges, key=lambda e: sorted(e))
            if edge <= positions and path[0] not in edge
        ]
        generator.random.shuffle(candidates)
        for edge in candidates:
            local_edges.add(edge)
            if (
                count_solutions(
                    region,
                    local_edges,
                    region[0],
                    local_letters,
                    local_word,
                    budget=3000,
                )
                == 1
            ):
                edges.add(edge)
            else:
                local_edges.remove(edge)
    return edges
