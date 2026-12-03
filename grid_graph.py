EMPTY = 0
WALL = 1
MUD = 2
TOWER = 3

COST_EMPTY = 1
COST_MUD = 5


class GridGraph:
    def __init__(self, rows: int, cols: int) -> None:
        if rows < 1 or cols < 1:
            raise ValueError("rows and cols must be >= 1")
        self.rows: int = rows
        self.cols: int = cols
        self._cells: list[int] = [EMPTY] * (rows * cols)
        self.start: tuple[int, int] = (0, 0)
        self.goal: tuple[int, int] = (rows - 1, cols - 1)

    def _in_bounds(self, r: int, c: int) -> bool:
        return 0 <= r < self.rows and 0 <= c < self.cols

    def _idx(self, r: int, c: int) -> int:
        return r * self.cols + c

    def get_cell(self, r: int, c: int) -> int:
        if not self._in_bounds(r, c):
            raise IndexError("cell coordinates out of bounds")
        return self._cells[self._idx(r, c)]

    def set_cell(self, r: int, c: int, code: int) -> None:
        if not self._in_bounds(r, c):
            raise IndexError("cell coordinates out of bounds")
        if code not in (EMPTY, WALL, MUD, TOWER):
            raise ValueError("invalid cell code")
        if (r, c) == self.start or (r, c) == self.goal:
            raise ValueError("cannot overwrite start or goal cell")
        self._cells[self._idx(r, c)] = code

    def is_blocked(self, r: int, c: int) -> bool:
        if not self._in_bounds(r, c):
            return True
        code = self._cells[self._idx(r, c)]
        return code == WALL or code == TOWER

    def get_cost(self, r: int, c: int) -> int:
        if not self._in_bounds(r, c):
            raise IndexError("cell coordinates out of bounds")
        code = self._cells[self._idx(r, c)]
        if code == MUD:
            return COST_MUD
        return COST_EMPTY

    def get_neighbors(self, r: int, c: int) -> list[tuple[int, int]]:
        """up, right, down, left."""
        if not self._in_bounds(r, c):
            raise IndexError("cell coordinates out of bounds")
        directions = [(-1, 0), (0, 1), (1, 0), (0, -1)]
        neighbors: list[tuple[int, int]] = []
        for dr, dc in directions:
            nr = r + dr
            nc = c + dc
            if self._in_bounds(nr, nc) and not self.is_blocked(nr, nc):
                neighbors.append((nr, nc))
        return neighbors

    def generate_random_maze(self, wall_prob: float, mud_prob: float, seed: int = 0) -> None:
        state = seed & 0xFFFFFFFF

        def next_float() -> float:
            nonlocal state
            state = (1664525 * state + 1013904223) & 0xFFFFFFFF
            return state / 4294967296.0

        for r in range(self.rows):
            for c in range(self.cols):
                if (r, c) == self.start or (r, c) == self.goal:
                    self._cells[self._idx(r, c)] = EMPTY
                    continue
                val = next_float()
                if val < wall_prob:
                    self._cells[self._idx(r, c)] = WALL
                elif val < wall_prob + mud_prob:
                    self._cells[self._idx(r, c)] = MUD
                else:
                    self._cells[self._idx(r, c)] = EMPTY