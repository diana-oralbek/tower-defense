import time
from dataclasses import dataclass

from data_structures import ArrayQueue, ChainedHashTable, MinHeap


@dataclass
class SearchResult:
    found: bool
    path: list[tuple[int, int]]
    cost: float
    visited_order: list[tuple[int, int]]
    nodes_expanded: int
    runtime_ms: float
    heap_ops: int
    hash_collisions: int


def _idx(cell: tuple[int, int], cols: int) -> int:
    return cell[0] * cols + cell[1]


def _reconstruct_path(
    parent: list[int],
    start: tuple[int, int],
    goal: tuple[int, int],
    cols: int,
) -> list[tuple[int, int]]:
    goal_idx = _idx(goal, cols)
    start_idx = _idx(start, cols)
    if start_idx == goal_idx:
        return [start]

    rev_indices: list[int] = []
    curr = goal_idx
    while curr != -1:
        rev_indices.append(curr)
        if curr == start_idx:
            break
        curr = parent[curr]

    if not rev_indices or rev_indices[-1] != start_idx:
        return []

    path: list[tuple[int, int]] = []
    i = len(rev_indices) - 1
    while i >= 0:
        idx = rev_indices[i]
        path.append((idx // cols, idx % cols))
        i -= 1
    return path


def _compute_path_cost(grid, path: list[tuple[int, int]]) -> float:
    if not path:
        return float("inf")
    if len(path) == 1:
        return 0.0
    total = 0.0
    for i in range(1, len(path)):
        r, c = path[i]
        total += float(grid.get_cost(r, c))
    return total


def _manhattan(a: tuple[int, int], b: tuple[int, int]) -> float:
    dr = a[0] - b[0]
    if dr < 0:
        dr = -dr
    dc = a[1] - b[1]
    if dc < 0:
        dc = -dc
    return float(dr + dc)


def bfs(grid, start: tuple[int, int], goal: tuple[int, int], record_visited: bool = True) -> SearchResult:
    t0 = time.perf_counter()

    visited_order: list[tuple[int, int]] = []
    nodes_expanded = 0

    if grid.is_blocked(start[0], start[1]) or grid.is_blocked(goal[0], goal[1]):
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return SearchResult(
            found=False,
            path=[],
            cost=float("inf"),
            visited_order=visited_order,
            nodes_expanded=0,
            runtime_ms=elapsed_ms,
            heap_ops=0,
            hash_collisions=0,
        )

    total_cells = grid.rows * grid.cols
    parent: list[int] = [-1] * total_cells
    visited = ChainedHashTable(capacity=16, max_load=0.75)
    queue = ArrayQueue(capacity=1024)

    start_idx = _idx(start, grid.cols)
    goal_idx = _idx(goal, grid.cols)

    visited.put(start_idx, True)
    queue.enqueue(start)
    if record_visited:
        visited_order.append(start)

    found = False
    while not queue.is_empty():
        curr = queue.dequeue()
        curr_idx = _idx(curr, grid.cols)
        nodes_expanded += 1

        if curr_idx == goal_idx:
            found = True
            break

        for nxt in grid.get_neighbors(curr[0], curr[1]):
            nxt_idx = _idx(nxt, grid.cols)
            if not visited.contains(nxt_idx):
                visited.put(nxt_idx, True)
                parent[nxt_idx] = curr_idx
                if record_visited:
                    visited_order.append(nxt)
                queue.enqueue(nxt)

    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    if not found:
        return SearchResult(
            found=False,
            path=[],
            cost=float("inf"),
            visited_order=visited_order,
            nodes_expanded=nodes_expanded,
            runtime_ms=elapsed_ms,
            heap_ops=0,
            hash_collisions=visited.collisions,
        )

    path = _reconstruct_path(parent, start, goal, grid.cols)
    cost = _compute_path_cost(grid, path)

    return SearchResult(
        found=True,
        path=path,
        cost=cost,
        visited_order=visited_order,
        nodes_expanded=nodes_expanded,
        runtime_ms=elapsed_ms,
        heap_ops=0,
        hash_collisions=visited.collisions,
    )


def dijkstra(grid, start: tuple[int, int], goal: tuple[int, int], record_visited: bool = True) -> SearchResult:
    t0 = time.perf_counter()

    visited_order: list[tuple[int, int]] = []
    nodes_expanded = 0

    if grid.is_blocked(start[0], start[1]) or grid.is_blocked(goal[0], goal[1]):
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return SearchResult(
            found=False,
            path=[],
            cost=float("inf"),
            visited_order=visited_order,
            nodes_expanded=0,
            runtime_ms=elapsed_ms,
            heap_ops=0,
            hash_collisions=0,
        )

    total_cells = grid.rows * grid.cols
    g_cost: list[float] = [float("inf")] * total_cells
    closed = ChainedHashTable(capacity=16, max_load=0.75)
    parent: list[int] = [-1] * total_cells
    heap = MinHeap()

    start_idx = _idx(start, grid.cols)
    goal_idx = _idx(goal, grid.cols)

    g_cost[start_idx] = 0.0
    heap.push(0.0, start)

    found = False
    while not heap.is_empty():
        curr_g = None
        curr = heap.pop()
        curr_idx = _idx(curr, grid.cols)

        if closed.contains(curr_idx):
            continue

        closed.put(curr_idx, True)
        if record_visited:
            visited_order.append(curr)
        nodes_expanded += 1

        if curr_idx == goal_idx:
            found = True
            break

        curr_g = g_cost[curr_idx]
        for nxt in grid.get_neighbors(curr[0], curr[1]):
            nxt_idx = _idx(nxt, grid.cols)
            if closed.contains(nxt_idx):
                continue
            step_cost = float(grid.get_cost(nxt[0], nxt[1]))
            cand_g = curr_g + step_cost
            if cand_g < g_cost[nxt_idx]:
                g_cost[nxt_idx] = cand_g
                parent[nxt_idx] = curr_idx
                heap.push(cand_g, nxt)

    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    if not found:
        return SearchResult(
            found=False,
            path=[],
            cost=float("inf"),
            visited_order=visited_order,
            nodes_expanded=nodes_expanded,
            runtime_ms=elapsed_ms,
            heap_ops=heap.ops,
            hash_collisions=closed.collisions,
        )

    path = _reconstruct_path(parent, start, goal, grid.cols)
    final_cost = 0.0 if start_idx == goal_idx else g_cost[goal_idx]

    return SearchResult(
        found=True,
        path=path,
        cost=final_cost,
        visited_order=visited_order,
        nodes_expanded=nodes_expanded,
        runtime_ms=elapsed_ms,
        heap_ops=heap.ops,
        hash_collisions=closed.collisions,
    )


def astar(grid, start: tuple[int, int], goal: tuple[int, int], record_visited: bool = True) -> SearchResult:
    t0 = time.perf_counter()

    visited_order: list[tuple[int, int]] = []
    nodes_expanded = 0

    if grid.is_blocked(start[0], start[1]) or grid.is_blocked(goal[0], goal[1]):
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return SearchResult(
            found=False,
            path=[],
            cost=float("inf"),
            visited_order=visited_order,
            nodes_expanded=0,
            runtime_ms=elapsed_ms,
            heap_ops=0,
            hash_collisions=0,
        )

    total_cells = grid.rows * grid.cols
    g_cost: list[float] = [float("inf")] * total_cells
    closed = ChainedHashTable(capacity=16, max_load=0.75)
    parent: list[int] = [-1] * total_cells
    heap = MinHeap()

    start_idx = _idx(start, grid.cols)
    goal_idx = _idx(goal, grid.cols)

    g_cost[start_idx] = 0.0
    heap.push(_manhattan(start, goal), start)

    found = False
    while not heap.is_empty():
        curr = heap.pop()
        curr_idx = _idx(curr, grid.cols)

        if closed.contains(curr_idx):
            continue

        closed.put(curr_idx, True)
        if record_visited:
            visited_order.append(curr)
        nodes_expanded += 1

        if curr_idx == goal_idx:
            found = True
            break

        curr_g = g_cost[curr_idx]
        for nxt in grid.get_neighbors(curr[0], curr[1]):
            nxt_idx = _idx(nxt, grid.cols)
            if closed.contains(nxt_idx):
                continue
            step_cost = float(grid.get_cost(nxt[0], nxt[1]))
            cand_g = curr_g + step_cost
            if cand_g < g_cost[nxt_idx]:
                g_cost[nxt_idx] = cand_g
                parent[nxt_idx] = curr_idx
                f_score = cand_g + _manhattan(nxt, goal)
                heap.push(f_score, nxt)

    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    if not found:
        return SearchResult(
            found=False,
            path=[],
            cost=float("inf"),
            visited_order=visited_order,
            nodes_expanded=nodes_expanded,
            runtime_ms=elapsed_ms,
            heap_ops=heap.ops,
            hash_collisions=closed.collisions,
        )

    path = _reconstruct_path(parent, start, goal, grid.cols)
    final_cost = 0.0 if start_idx == goal_idx else g_cost[goal_idx]

    return SearchResult(
        found=True,
        path=path,
        cost=final_cost,
        visited_order=visited_order,
        nodes_expanded=nodes_expanded,
        runtime_ms=elapsed_ms,
        heap_ops=heap.ops,
        hash_collisions=closed.collisions,
    )