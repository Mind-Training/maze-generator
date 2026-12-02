"""mazegen package public API."""

from .core import generate_maze_board
from .maze_board import MazeBoardGenerator, MazeGeneratorConfig
from .quality import route_choice_metrics

MazeGenerator = MazeBoardGenerator

__all__ = [
    "MazeGeneratorConfig",
    "MazeBoardGenerator",
    "MazeGenerator",
    "generate_maze_board",
    "route_choice_metrics",
]

__version__ = "0.4.0"
