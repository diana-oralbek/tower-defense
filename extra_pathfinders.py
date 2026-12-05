import time

from data_structures import ChainedHashTable, MinHeap
from pathfinders import SearchResult, _compute_path_cost, _idx, _manhattan, _reconstruct_path


def _blocked_result(t0: float) -> SearchResult:
    return SearchResult(False, [], float("inf"), [], 0, (time.perf_counter() - t0) * 1000.0, 0, 0)


def _finish(grid, start, goal, found, parent, visited_order, expanded, t0, heap_ops, collisions, cost=None) -> SearchResult:
    elapsed = (time.perf_counter() - t0) * 1000.0
    if not found:
        return SearchResult(False, [], float("inf"), visited_order, expanded, elapsed, heap_ops, collisions)
    path = _reconstruct_path(parent, start, goal, grid.cols)
    if cost is None:
        cost = _compute_path_cost(grid, path)
    return SearchResult(True, path, cost, visited_order, expanded, elapsed, heap_ops, collisions)


def dfs(grid, start: tuple[int, int], goal: tuple[int, int], record_visited: bool = True) -> SearchResult:
    t0 = time.perf_counter()
    if grid.is_blocked(start[0], start[1]) or grid.is_blocked(goal[0], goal[1]):
        return _blocked_result(t0)

    parent = [-1] * (grid.rows * grid.cols)
    visited = ChainedHashTable(capacity=16, max_load=0.75)
    visited_order: list[tuple[int, int]] = []
    goal_idx = _idx(goal, grid.cols)
    stack: list[tuple[tuple[int, int], int]] = [(start, -1)]
    expanded = 0
    found = False

    while stack:
        cell, from_idx = stack.pop()
        idx = _idx(cell, grid.cols)
        if visited.contains(idx):
            continue
        visited.put(idx, True)
        parent[idx] = from_idx
        expanded += 1
        if record_visited:
            visited_order.append(cell)
        if idx == goal_idx:
            found = True
            break
        neighbors = grid.get_neighbors(cell[0], cell[1])
        for i in range(len(neighbors) - 1, -1, -1):
            nxt = neighbors[i]
            if not visited.contains(_idx(nxt, grid.cols)):
                stack.append((nxt, idx))

    return _finish(grid, start, goal, found, parent, visited_order, expanded, t0, 0, visited.collisions)


def greedy_best_first(grid, start: tuple[int, int], goal: tuple[int, int], record_visited: bool = True) -> SearchResult:
    t0 = time.perf_counter()
    if grid.is_blocked(start[0], start[1]) or grid.is_blocked(goal[0], goal[1]):
        return _blocked_result(t0)

    parent = [-1] * (grid.rows * grid.cols)
    seen = ChainedHashTable(capacity=16, max_load=0.75)
    closed = ChainedHashTable(capacity=16, max_load=0.75)
    visited_order: list[tuple[int, int]] = []
    goal_idx = _idx(goal, grid.cols)
    heap = MinHeap()
    heap.push(_manhattan(start, goal), start)
    seen.put(_idx(start, grid.cols), True)
    expanded = 0
    found = False

    while not heap.is_empty():
        cell = heap.pop()
        idx = _idx(cell, grid.cols)
        if closed.contains(idx):
            continue
        closed.put(idx, True)
        expanded += 1
        if record_visited:
            visited_order.append(cell)
        if idx == goal_idx:
            found = True
            break
        for nxt in grid.get_neighbors(cell[0], cell[1]):
            nxt_idx = _idx(nxt, grid.cols)
            if seen.contains(nxt_idx):
                continue
            seen.put(nxt_idx, True)
            parent[nxt_idx] = idx
            heap.push(_manhattan(nxt, goal), nxt)

    return _finish(grid, start, goal, found, parent, visited_order, expanded, t0, heap.ops,
                   seen.collisions + closed.collisions)


def bellman_ford(grid, start: tuple[int, int], goal: tuple[int, int], record_visited: bool = True) -> SearchResult:
    t0 = time.perf_counter()
    if grid.is_blocked(start[0], start[1]) or grid.is_blocked(goal[0], goal[1]):
        return _blocked_result(t0)

    total = grid.rows * grid.cols
    inf = float("inf")
    dist = [inf] * total
    parent = [-1] * total
    reached = ChainedHashTable(capacity=16, max_load=0.75)
    visited_order: list[tuple[int, int]] = []
    start_idx = _idx(start, grid.cols)
    goal_idx = _idx(goal, grid.cols)
    dist[start_idx] = 0.0
    reached.put(start_idx, True)
    if record_visited:
        visited_order.append(start)

    open_cells: list[tuple[int, int]] = []
    for r in range(grid.rows):
        for c in range(grid.cols):
            if not grid.is_blocked(r, c):
                open_cells.append((r, c))

    expanded = 0
    for _ in range(len(open_cells) - 1):
        changed = False
        for cell in open_cells:
            u = _idx(cell, grid.cols)
            if dist[u] == inf:
                continue
            expanded += 1
            for nxt in grid.get_neighbors(cell[0], cell[1]):
                v = _idx(nxt, grid.cols)
                cand = dist[u] + grid.get_cost(nxt[0], nxt[1])
                if cand < dist[v]:
                    dist[v] = cand
                    parent[v] = u
                    changed = True
                    if not reached.contains(v):
                        reached.put(v, True)
                        if record_visited:
                            visited_order.append(nxt)
        if not changed:
            break

    found = dist[goal_idx] != inf
    cost = 0.0 if start_idx == goal_idx else dist[goal_idx]
    return _finish(grid, start, goal, found, parent, visited_order, expanded, t0, 0, reached.collisions, cost)
