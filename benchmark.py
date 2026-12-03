import time
from dataclasses import dataclass

from combat import Tower
from duel import run_duel
from grid_graph import GridGraph, MUD, WALL
from pathfinders import astar, bfs, dijkstra


@dataclass
class PathfinderBenchmarkRow:
    grid_size: str
    nodes: int
    algo: str
    found: bool
    cost: float
    nodes_expanded: int
    heap_ops: int
    hash_collisions: int
    runtime_ms: float


@dataclass
class TournamentMatchRow:
    policy_a: str
    policy_b: str
    winner: str
    reason: str
    lives_a: int
    kills_a: int
    lives_b: int
    kills_b: int


def benchmark_pathfinders(
    sizes: list[tuple[int, int]] | None = None,
    wall_prob: float = 0.15,
    mud_prob: float = 0.20,
    seed: int = 101,
) -> list[PathfinderBenchmarkRow]:
    
    if sizes is None:
        sizes = [(8, 8), (16, 16), (24, 24), (32, 32)]

    rows: list[PathfinderBenchmarkRow] = []
    algos = [
        ("bfs", bfs),
        ("dijkstra", dijkstra),
        ("astar", astar),
    ]

    for idx, (r_cnt, c_cnt) in enumerate(sizes):
        grid = GridGraph(r_cnt, c_cnt)
        grid.generate_random_maze(wall_prob=wall_prob, mud_prob=mud_prob, seed=seed + idx)
        start = grid.start
        goal = grid.goal

        for algo_name, solver_fn in algos:
            t0 = time.perf_counter()
            res = solver_fn(grid, start, goal, record_visited=False)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0

            rows.append(
                PathfinderBenchmarkRow(
                    grid_size=f"{r_cnt}x{c_cnt}",
                    nodes=r_cnt * c_cnt,
                    algo=algo_name,
                    found=res.found,
                    cost=res.cost,
                    nodes_expanded=res.nodes_expanded,
                    heap_ops=res.heap_ops,
                    hash_collisions=res.hash_collisions,
                    runtime_ms=elapsed_ms,
                )
            )

    return rows


def run_policy_tournament(
    policies: list[str] | None = None,
    pathfinder: str = "astar",
    seed: int = 2026,
) -> list[TournamentMatchRow]:

    if policies is None:
        policies = [
            "first_in_range",
            "closest_to_tower",
            "strongest_hp",
            "weakest_hp",
            "seeded_random",
        ]

    grid = GridGraph(10, 10)
    grid.start = (0, 0)
    grid.goal = (9, 9)

    mud_cells = [(1, 2), (1, 3), (2, 2), (4, 4), (4, 5), (5, 4), (7, 6), (7, 7)]
    for r, c in mud_cells:
        grid.set_cell(r, c, MUD)

    wall_cells = [(2, 4), (3, 4), (6, 2), (6, 3)]
    for r, c in wall_cells:
        grid.set_cell(r, c, WALL)

    base_towers = [
        Tower(tower_id="T1", pos=(1, 1), range_cells=3.0, damage=3, cooldown_ticks=1),
        Tower(tower_id="T2", pos=(3, 3), range_cells=3.0, damage=4, cooldown_ticks=2),
        Tower(tower_id="T3", pos=(6, 6), range_cells=3.0, damage=3, cooldown_ticks=1),
    ]

    wave_script = [
        (0, "E1", 12, 0.8),
        (2, "E2", 16, 0.8),
        (4, "E3", 10, 1.0),
        (6, "E4", 20, 0.7),
        (8, "E5", 14, 0.8),
        (10, "E6", 18, 0.8),
    ]

    results: list[TournamentMatchRow] = []
    for i in range(len(policies)):
        for j in range(len(policies)):
            if i == j:
                continue
            pa = policies[i]
            pb = policies[j]
            duel_res = run_duel(
                grid=grid,
                side_a_towers=base_towers,
                side_b_towers=base_towers,
                wave_script=wave_script,
                side_a_policy=pa,
                side_b_policy=pb,
                pathfinder=pathfinder,
                initial_lives=5,
                max_shots_per_tick=3,
                max_ticks=120,
                seed=seed,
            )
            results.append(
                TournamentMatchRow(
                    policy_a=pa,
                    policy_b=pb,
                    winner=duel_res.winner,
                    reason=duel_res.reason,
                    lives_a=duel_res.side_a.lives_left,
                    kills_a=duel_res.side_a.kills,
                    lives_b=duel_res.side_b.lives_left,
                    kills_b=duel_res.side_b.kills,
                )
            )

    return results


def print_benchmark_report() -> None:
    path_rows = benchmark_pathfinders()
    print("=== PATHFINDER BENCHMARK ===")
    for row in path_rows:
        print(
            f"{row.grid_size:7s} | {row.algo:8s} | found={str(row.found):5s} | "
            f"cost={row.cost:6.1f} | expanded={row.nodes_expanded:4d} | "
            f"heap_ops={row.heap_ops:4d} | time={row.runtime_ms:.3f} ms"
        )

    print("\n=== POLICY TOURNAMENT ===")
    tour_rows = run_policy_tournament()
    for m in tour_rows:
        print(
            f"{m.policy_a:17s} vs {m.policy_b:17s} -> winner={m.winner:6s} ({m.reason}) | "
            f"A: lives={m.lives_a}, kills={m.kills_a} | B: lives={m.lives_b}, kills={m.kills_b}"
        )


if __name__ == "__main__":
    print_benchmark_report()