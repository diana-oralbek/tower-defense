from data_structures import MinHeap


def _dist_sq(a: tuple[int, int], b: tuple[int, int]) -> float:
    dr = float(a[0] - b[0])
    dc = float(a[1] - b[1])
    return dr * dr + dc * dc


def _remaining_path_len(enemy, grid) -> int:
    if enemy.path and enemy.path_index < len(enemy.path):
        return len(enemy.path) - 1 - enemy.path_index
    dr = enemy.pos[0] - grid.goal[0]
    if dr < 0:
        dr = -dr
    dc = enemy.pos[1] - grid.goal[1]
    if dc < 0:
        dc = -dc
    return dr + dc


def _enemies_in_range(tower, active_enemies: list) -> list:
    r_sq = tower.range_cells * tower.range_cells
    in_range = []
    for enemy in active_enemies:
        if enemy.alive and not enemy.reached_goal:
            if _dist_sq(tower.pos, enemy.pos) <= r_sq:
                in_range.append(enemy)
    return in_range


def _next_rng_int(rng_state: list[int]) -> int:
    state = (1664525 * (rng_state[0] & 0xFFFFFFFF) + 1013904223) & 0xFFFFFFFF
    rng_state[0] = state
    return state


def policy_first_in_range(tick: int, ready_towers: list, active_enemies: list, grid, rng_state: list[int]) -> list[tuple]:
    del tick, rng_state
    result: list[tuple] = []
    for tower in ready_towers:
        candidates = _enemies_in_range(tower, active_enemies)
        if not candidates:
            continue
        heap = MinHeap()
        for enemy in candidates:
            rem = _remaining_path_len(enemy, grid)
            heap.push(float(rem), enemy)
        best_enemy = heap.pop()
        result.append((tower, best_enemy))
    return result


def policy_closest_to_tower(tick: int, ready_towers: list, active_enemies: list, grid, rng_state: list[int]) -> list[tuple]:
    del tick, grid, rng_state
    result: list[tuple] = []
    for tower in ready_towers:
        candidates = _enemies_in_range(tower, active_enemies)
        if not candidates:
            continue
        heap = MinHeap()
        for enemy in candidates:
            d_sq = _dist_sq(tower.pos, enemy.pos)
            heap.push(d_sq, enemy)
        best_enemy = heap.pop()
        result.append((tower, best_enemy))
    return result


def policy_strongest_hp(tick: int, ready_towers: list, active_enemies: list, grid, rng_state: list[int]) -> list[tuple]:
    del tick, grid, rng_state
    result: list[tuple] = []
    for tower in ready_towers:
        candidates = _enemies_in_range(tower, active_enemies)
        if not candidates:
            continue
        heap = MinHeap()
        for enemy in candidates:
            heap.push(float(-enemy.hp), enemy)
        best_enemy = heap.pop()
        result.append((tower, best_enemy))
    return result


def policy_weakest_hp(tick: int, ready_towers: list, active_enemies: list, grid, rng_state: list[int]) -> list[tuple]:
    del tick, grid, rng_state
    result: list[tuple] = []
    for tower in ready_towers:
        candidates = _enemies_in_range(tower, active_enemies)
        if not candidates:
            continue
        heap = MinHeap()
        for enemy in candidates:
            heap.push(float(enemy.hp), enemy)
        best_enemy = heap.pop()
        result.append((tower, best_enemy))
    return result


def policy_seeded_random(tick: int, ready_towers: list, active_enemies: list, grid, rng_state: list[int]) -> list[tuple]:
    del tick, grid
    result: list[tuple] = []
    for tower in ready_towers:
        candidates = _enemies_in_range(tower, active_enemies)
        if not candidates:
            continue
        idx = _next_rng_int(rng_state) % len(candidates)
        result.append((tower, candidates[idx]))
    return result


POLICY_REGISTRY = {
    "first_in_range": policy_first_in_range,
    "closest_to_tower": policy_closest_to_tower,
    "strongest_hp": policy_strongest_hp,
    "weakest_hp": policy_weakest_hp,
    "seeded_random": policy_seeded_random,
}


def get_policy(name: str):
    key = name.lower()
    if key == "first_in_range":
        return policy_first_in_range
    if key == "closest_to_tower":
        return policy_closest_to_tower
    if key == "strongest_hp":
        return policy_strongest_hp
    if key == "weakest_hp":
        return policy_weakest_hp
    if key == "seeded_random":
        return policy_seeded_random
    raise ValueError("Unknown targeting policy")