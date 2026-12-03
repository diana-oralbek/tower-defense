from dataclasses import dataclass

from data_structures import ChainedHashTable, merge_sort
from grid_graph import TOWER
from pathfinders import astar, bfs, dijkstra


@dataclass
class Tower:
    tower_id: str
    pos: tuple[int, int]
    range_cells: float = 2.5
    damage: int = 2
    cooldown_ticks: int = 2
    cooldown_left: int = 0
    damage_dealt: int = 0
    shots_fired: int = 0


@dataclass
class Enemy:
    enemy_id: str
    pos: tuple[int, int]
    hp: int
    max_hp: int
    speed_cells_per_tick: float = 1.0
    path: list[tuple[int, int]] | None = None
    path_index: int = 0
    progress: float = 0.0
    alive: bool = True
    reached_goal: bool = False


@dataclass
class ShotEvent:
    tick: int
    tower_id: str
    enemy_id: str
    damage: int
    hp_before: int
    hp_after: int
    killed: bool


@dataclass
class DefenseResult:
    won: bool
    lives_left: int
    kills: int
    leaks: int
    shots_fired: int
    total_damage: int
    ticks_elapsed: int
    events: list[ShotEvent]
    tower_ranking: list[Tower]
    enemies_by_id: ChainedHashTable
    towers_by_id: ChainedHashTable


def _distance_sq(a: tuple[int, int], b: tuple[int, int]) -> float:
    dr = float(a[0] - b[0])
    dc = float(a[1] - b[1])
    return dr * dr + dc * dc


def _compute_path(grid, start: tuple[int, int], goal: tuple[int, int], algorithm: str) -> list[tuple[int, int]]:
    algo = algorithm.lower()
    if algo == "bfs":
        res = bfs(grid, start, goal, record_visited=False)
    elif algo == "dijkstra":
        res = dijkstra(grid, start, goal, record_visited=False)
    elif algo == "astar" or algo == "a*":
        res = astar(grid, start, goal, record_visited=False)
    else:
        raise ValueError("Unsupported pathfinder algorithm")
    if not res.found:
        return []
    return res.path


def _refresh_enemy_paths(grid, enemies: list[Enemy], algorithm: str) -> None:
    for enemy in enemies:
        if not enemy.alive or enemy.reached_goal:
            continue
        new_path = _compute_path(grid, enemy.pos, grid.goal, algorithm)
        enemy.path = new_path
        enemy.path_index = 0
        enemy.progress = 0.0


def rank_towers_by_damage(towers: list[Tower]) -> list[Tower]:
    
    return merge_sort(towers, lambda a, b: a.damage_dealt > b.damage_dealt)


def run_defense(
    grid,
    towers: list[Tower],
    wave_script: list[tuple[int, str, int, float]],
    policy_fn,
    pathfinder: str = "astar",
    initial_lives: int = 10,
    max_shots_per_tick: int = 3,
    max_ticks: int = 300,
    seed: int = 42,
) -> DefenseResult:

    lives = initial_lives
    kills = 0
    leaks = 0
    shots_fired = 0
    total_damage = 0
    events: list[ShotEvent] = []

    towers_by_id = ChainedHashTable(capacity=16, max_load=0.75)
    for t in towers:
        t.cooldown_left = 0
        t.damage_dealt = 0
        t.shots_fired = 0
        towers_by_id.put(t.tower_id, t)
        if not grid.is_blocked(t.pos[0], t.pos[1]) and t.pos != grid.start and t.pos != grid.goal:
            grid.set_cell(t.pos[0], t.pos[1], TOWER)

    enemies_by_id = ChainedHashTable(capacity=32, max_load=0.75)
    spawned_enemies: list[Enemy] = []
    rng_state = [seed & 0xFFFFFFFF]


    _refresh_enemy_paths(grid, spawned_enemies, pathfinder)

    ticks_elapsed = 0
    for tick in range(max_ticks):
        ticks_elapsed = tick + 1

        spawned_this_tick = False
        for spawn_tick, enemy_id, hp, speed in wave_script:
            if spawn_tick == tick:
                path = _compute_path(grid, grid.start, grid.goal, pathfinder)
                enemy = Enemy(
                    enemy_id=enemy_id,
                    pos=grid.start,
                    hp=hp,
                    max_hp=hp,
                    speed_cells_per_tick=speed,
                    path=path,
                    path_index=0,
                    progress=0.0,
                    alive=True,
                    reached_goal=False,
                )
                spawned_enemies.append(enemy)
                enemies_by_id.put(enemy_id, enemy)
                spawned_this_tick = True

        if spawned_this_tick:
            _refresh_enemy_paths(grid, spawned_enemies, pathfinder)

        for enemy in spawned_enemies:
            if not enemy.alive or enemy.reached_goal:
                continue
            if enemy.pos == grid.goal:
                enemy.reached_goal = True
                enemy.alive = False
                leaks += 1
                lives -= 1
                continue

            if not enemy.path or len(enemy.path) <= 1:
                enemy.path = _compute_path(grid, enemy.pos, grid.goal, pathfinder)
                enemy.path_index = 0
                enemy.progress = 0.0

            if enemy.path and len(enemy.path) > 1:
                enemy.progress += enemy.speed_cells_per_tick
                while enemy.progress >= 1.0 and enemy.path_index + 1 < len(enemy.path):
                    enemy.progress -= 1.0
                    enemy.path_index += 1
                    enemy.pos = enemy.path[enemy.path_index]
                    if enemy.pos == grid.goal:
                        enemy.reached_goal = True
                        enemy.alive = False
                        leaks += 1
                        lives -= 1
                        break

        if lives <= 0:
            lives = 0
            break

        active_enemies: list[Enemy] = []
        for enemy in spawned_enemies:
            if enemy.alive and not enemy.reached_goal:
                active_enemies.append(enemy)

        ready_towers: list[Tower] = []
        for t in towers:
            if t.cooldown_left > 0:
                t.cooldown_left -= 1
            if t.cooldown_left == 0:
                ready_towers.append(t)

        assignments = policy_fn(tick, ready_towers, active_enemies, grid, rng_state)

        shots_this_tick = 0
        for tower, target in assignments:
            if shots_this_tick >= max_shots_per_tick:
                break
            if tower.cooldown_left > 0:
                continue
            if not target.alive or target.reached_goal:
                continue

            range_sq = tower.range_cells * tower.range_cells
            if _distance_sq(tower.pos, target.pos) > range_sq:
                continue

            hp_before = target.hp
            dealt = tower.damage
            if dealt > target.hp:
                dealt = target.hp
            target.hp -= dealt
            hp_after = target.hp

            tower.damage_dealt += dealt
            tower.shots_fired += 1
            tower.cooldown_left = tower.cooldown_ticks

            total_damage += dealt
            shots_fired += 1
            shots_this_tick += 1

            killed = False
            if target.hp <= 0:
                target.hp = 0
                target.alive = False
                killed = True
                kills += 1

            events.append(
                ShotEvent(
                    tick=tick,
                    tower_id=tower.tower_id,
                    enemy_id=target.enemy_id,
                    damage=dealt,
                    hp_before=hp_before,
                    hp_after=hp_after,
                    killed=killed,
                )
            )

        all_spawned = len(spawned_enemies) == len(wave_script)
        any_active = False
        for enemy in spawned_enemies:
            if enemy.alive and not enemy.reached_goal:
                any_active = True
                break
        if all_spawned and not any_active:
            break

    ranking = rank_towers_by_damage(towers)
    won = lives > 0

    return DefenseResult(
        won=won,
        lives_left=lives,
        kills=kills,
        leaks=leaks,
        shots_fired=shots_fired,
        total_damage=total_damage,
        ticks_elapsed=ticks_elapsed,
        events=events,
        tower_ranking=ranking,
        enemies_by_id=enemies_by_id,
        towers_by_id=towers_by_id,
    )