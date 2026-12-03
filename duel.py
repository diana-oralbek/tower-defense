from dataclasses import dataclass

from combat import DefenseResult, Tower, run_defense
from grid_graph import GridGraph
from policies import get_policy


@dataclass
class DuelResult:
    winner: str 
    reason: str
    side_a_policy: str
    side_b_policy: str
    pathfinder: str
    seed: int
    side_a: DefenseResult
    side_b: DefenseResult


def _clone_grid(grid: GridGraph) -> GridGraph:
    copied = GridGraph(grid.rows, grid.cols)
    copied.start = (grid.start[0], grid.start[1])
    copied.goal = (grid.goal[0], grid.goal[1])
    for r in range(grid.rows):
        for c in range(grid.cols):
            code = grid.get_cell(r, c)
            if (r, c) != copied.start and (r, c) != copied.goal:
                copied.set_cell(r, c, code)
    return copied


def _clone_towers(towers: list[Tower]) -> list[Tower]:
    result: list[Tower] = []
    for t in towers:
        result.append(
            Tower(
                tower_id=t.tower_id,
                pos=(t.pos[0], t.pos[1]),
                range_cells=t.range_cells,
                damage=t.damage,
                cooldown_ticks=t.cooldown_ticks,
                cooldown_left=0,
                damage_dealt=0,
                shots_fired=0,
            )
        )
    return result


def run_duel(
    grid: GridGraph,
    side_a_towers: list[Tower],
    side_b_towers: list[Tower],
    wave_script: list[tuple[int, str, int, float]],
    side_a_policy: str,
    side_b_policy: str,
    pathfinder: str = "astar",
    initial_lives: int = 10,
    max_shots_per_tick: int = 3,
    max_ticks: int = 300,
    seed: int = 42,
) -> DuelResult:
    policy_a_fn = get_policy(side_a_policy)
    policy_b_fn = get_policy(side_b_policy)

    grid_a = _clone_grid(grid)
    grid_b = _clone_grid(grid)

    towers_a = _clone_towers(side_a_towers)
    towers_b = _clone_towers(side_b_towers)

    res_a = run_defense(
        grid=grid_a,
        towers=towers_a,
        wave_script=wave_script,
        policy_fn=policy_a_fn,
        pathfinder=pathfinder,
        initial_lives=initial_lives,
        max_shots_per_tick=max_shots_per_tick,
        max_ticks=max_ticks,
        seed=seed,
    )

    res_b = run_defense(
        grid=grid_b,
        towers=towers_b,
        wave_script=wave_script,
        policy_fn=policy_b_fn,
        pathfinder=pathfinder,
        initial_lives=initial_lives,
        max_shots_per_tick=max_shots_per_tick,
        max_ticks=max_ticks,
        seed=seed,
    )

    if res_a.lives_left > res_b.lives_left:
        winner = "side_a"
        reason = "more_lives_left"
    elif res_b.lives_left > res_a.lives_left:
        winner = "side_b"
        reason = "more_lives_left"
    else:
        if res_a.kills > res_b.kills:
            winner = "side_a"
            reason = "more_kills_tiebreaker"
        elif res_b.kills > res_a.kills:
            winner = "side_b"
            reason = "more_kills_tiebreaker"
        else:
            winner = "draw"
            reason = "equal_lives_and_kills"

    return DuelResult(
        winner=winner,
        reason=reason,
        side_a_policy=side_a_policy,
        side_b_policy=side_b_policy,
        pathfinder=pathfinder,
        seed=seed,
        side_a=res_a,
        side_b=res_b,
    )