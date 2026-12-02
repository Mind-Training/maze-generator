# mazegen

`mazegen` es una librería Python para generar tableros del juego **maze** de forma automática.

## Instalación

### Con Poetry

```bash
poetry add ../mazegen
```

### Con pip (editable para desarrollo local)

```bash
pip install -e ../mazegen
```

## Uso rápido

```python
from mazegen import MazeGeneratorConfig, MazeBoardGenerator

config = MazeGeneratorConfig(
    size=10,
    word="CHATGPT",
    locale="es",
    board_id="maze-chatgpt-10x10",
    title="Maze - CHATGPT",
    seed=20,
)

generator = MazeBoardGenerator(config)
board = generator.generate()
print(board["board"]["metadata"])

# Para devolver el contenido directamente (sin clave "board")
flat_config = MazeGeneratorConfig(
    size=10,
    word="CHATGPT",
    locale="es",
    board_id="maze-chatgpt-10x10",
    title="Maze - CHATGPT",
    seed=20,
    wrap_in_board_key=False,
)
flat_board = MazeBoardGenerator(flat_config).generate()
print(flat_board["metadata"])
```

## API principal

### `MazeGeneratorConfig`

Dataclass de configuración del generador:

- `size`: tamaño del tablero (`size x size`)
- `word`: palabra objetivo
- `locale`: locale de metadata
- `board_id`: identificador del board
- `title`: título del board
- `min_extra_edges` / `max_extra_edges`: nivel de ambigüedad estructural
- `max_graph_attempts`: intentos máximos de generación de grafo
- `max_path_attempts_per_graph`: intentos de path hamiltoniano por grafo
- `seed`: semilla para reproducibilidad
- `wrap_in_board_key`: si `True` devuelve `{"board": {...}}`; si `False` devuelve directamente `{...}`

### `MazeBoardGenerator`

Clase principal para generar tableros:

```python
generator = MazeBoardGenerator(config)
board = generator.generate()
```

### `generate_maze_board(...)`

Función de conveniencia para generar un board sin crear explícitamente la clase:

```python
from mazegen import generate_maze_board

board = generate_maze_board(
    word="TESTING",
    size=6,
    locale="es",
    board_id="maze-TESTING-6x6",
    title="Maze - TESTING",
    seed=20,
    wrap_in_board_key=False,
)
```

## Compatibilidad con el script anterior

Se mantiene `app.py` como wrapper mínimo para ejecutar una generación local por consola, pero toda la lógica vive ahora en el paquete `mazegen`.

## Publicación

El workflow `.github/workflows/python-publish.yml` ejecuta las pruebas y construye wheel y sdist al subir a `main` o al ejecutarlo manualmente. Las distribuciones quedan en el artefacto `mazegen-dist` y se adjuntan al release de GitHub. Este flujo no publica en PyPI.

La versión de la API se fija por tag Git (por ejemplo, `v0.4.0`). `mazegen.__version__` y `pyproject.toml` comparten la misma versión.

## Calidad y generación acotada (0.4.0)

`MazeBoardGenerator.generate()` es responsable también del fallback: evita la recursión sobre tableros grandes, mezcla el recorrido mediante movimientos backbite y abre alternativas sólo después de probar unicidad en regiones de hasta 64 celdas. Los puentes entre regiones preservan la prueba global.

En tableros de al menos 4×4 con suficientes celdas vacías se exige un mínimo de decisiones contra celdas no visitadas y la próxima letra, además de limitar los tramos obligatorios y los pasos rectos. La colocación respeta `max_empty_run` también en el fallback. Los límites de paredes describen la búsqueda preferida; el fallback puede relajarlos para conservar unicidad y calidad. Los niveles diferenciados de dificultad del fallback siguen pendientes.

`route_choice_metrics(board)` devuelve `decision_steps` y `max_forced_run`. Para reproducir la muestra de 120 tableros de 8×8 con palabras de 10 y 11 letras:

```bash
python -m scripts.validate_generation output/maze-sample
```

La muestra escribe JSON y una galería HTML con recorridos opcionales, y comprueba la solución única con el solver independiente.
