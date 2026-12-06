import time
from dataclasses import dataclass

from combat import Enemy, Tower, rank_towers_by_damage
from grid_graph import EMPTY, MUD, TOWER, WALL, GridGraph
from extra_pathfinders import bellman_ford, dfs, greedy_best_first
from pathfinders import astar, bfs, dijkstra
from policies import get_policy

ROWS = 10
COLS = 18

STARTING_GOLD = 24
INITIAL_LIVES = 20
BUILD_COSTS = {"tower": 3, "mud": 2, "wall": 1}
BUILD_LIMITS = {"tower": 6, "mud": 4, "wall": 6}
BUILD_CODES = {"tower": TOWER, "mud": MUD, "wall": WALL}
TOWER_RANGE = 2.5
TOWER_DAMAGE = 3
TOWER_COOLDOWN = 2
MAX_SHOTS_PER_TICK = 6
LOG_LIMIT = 80

SCORE_FORTRESS_HP = 10
SCORE_DINO_DEATH = -4
SCORE_FIRST_HIT_CAP = 120
SCORE_DESTROY_BONUS = 150
SCORE_KILL_SPEED_CAP = 400

PATHFINDERS = {"bfs": bfs, "dijkstra": dijkstra, "astar": astar,
               "greedy": greedy_best_first, "dfs": dfs, "bellman_ford": bellman_ford}
PATHFINDER_LABELS = {"bfs": "BFS", "dijkstra": "Dijkstra", "astar": "A*",
                     "greedy": "Greedy", "dfs": "DFS", "bellman_ford": "Bellman-Ford"}

POLICIES = [
    ("first_in_range", "First to fortress"),
    ("closest_to_tower", "Closest to tower"),
    ("weakest_hp", "Lowest HP"),
    ("strongest_hp", "Highest HP"),
    ("seeded_random", "Seeded random"),
]

SIDE_NAMES = {"a": "AZURE KEEP", "b": "BURGUNDY KEEP"}

REASONS = {
    "ok": "VALID CELL · CLICK TO BUILD",
    "out_of_bounds": "OUTSIDE THE BOARD",
    "start_or_goal": "SPAWN / FORTRESS CELL",
    "not_grass": "CELL BLOCKED · CHOOSE GRASS",
    "occupied_by_enemy": "ENEMY ON THIS CELL",
    "no_gold": "NOT ENOUGH GOLD",
    "limit": "NONE LEFT OF THIS KIND",
    "seals_goal": "WOULD SEAL THE FORTRESS",
    "traps_enemy": "WOULD TRAP AN ENEMY",
    "unknown_kind": "UNKNOWN BUILD TYPE",
    "game_over": "MATCH IS OVER",
    "not_setup": "ONLY BEFORE THE WAVE",
    "nothing_to_remove": "NOTHING YOU BUILT HERE",
}


FIXED_MAPS = {
    "mud_trap": [
        "..................",
        "..................",
        "..................",
        "....~~~~~~~~~~....",
        ".G..~~~~~~~~~~...S",
        "....~~~~~~~~~~....",
        "..................",
        "..................",
        "..................",
        "..................",
    ],
    "open_field": [
        "..................",
        "......#...........",
        "......#.....~~....",
        "......#.....~~....",
        ".G.......#........",
        ".........#.......S",
        "...~~....#........",
        "............#.....",
        "............#.....",
        "..................",
    ],
    "sealed_goal": [
        "..................",
        "..................",
        "..................",
        ".#......~~........",
        "#G#.....~~........",
        ".#...............S",
        "..................",
        "........#.........",
        "........#.........",
        "..................",
    ],
}

MAP_LABELS = [
    ("seeded", "Seeded maze"),
    ("mirrored", "Mirrored (synced)"),
    ("mud_trap", "Mud trap"),
    ("open_field", "Open field"),
    ("sealed_goal", "Sealed goal (edge case)"),
]

DEFAULT_START = (5, 17)
DEFAULT_GOAL = (4, 1)


def grid_from_rows(rows: list[str]) -> GridGraph:
    grid = GridGraph(len(rows), len(rows[0]))
    start = None
    goal = None
    for r, line in enumerate(rows):
        for c, ch in enumerate(line):
            if ch == "S":
                start = (r, c)
            elif ch == "G":
                goal = (r, c)
    if start is None or goal is None:
        raise ValueError("map needs one S and one G")
    grid.start = start
    grid.goal = goal
    for r, line in enumerate(rows):
        for c, ch in enumerate(line):
            if ch == "#":
                grid.set_cell(r, c, WALL)
            elif ch == "~":
                grid.set_cell(r, c, MUD)
    return grid


def build_map(map_id: str, seed: int) -> tuple[GridGraph, int]:
    if map_id in FIXED_MAPS:
        return grid_from_rows(FIXED_MAPS[map_id]), seed
    if map_id not in ("seeded", "mirrored"):
        raise ValueError("unknown map")
    map_seed = seed
    for _ in range(200):
        grid = GridGraph(ROWS, COLS)
        grid.start = DEFAULT_START
        grid.goal = DEFAULT_GOAL
        grid.generate_random_maze(wall_prob=0.13, mud_prob=0.10, seed=map_seed)
        if bfs(grid, grid.start, grid.goal, record_visited=False).found:
            return grid, map_seed
        map_seed += 1
    raise RuntimeError("could not generate a reachable maze")


def clone_grid(grid: GridGraph) -> GridGraph:
    copy = GridGraph(grid.rows, grid.cols)
    copy.start = grid.start
    copy.goal = grid.goal
    for r in range(grid.rows):
        for c in range(grid.cols):
            if (r, c) != grid.start and (r, c) != grid.goal:
                copy.set_cell(r, c, grid.get_cell(r, c))
    return copy


WAVE_COUNT = 8
WAVE_GAP = 22

WAVE_LABELS = [
    ("balanced", "Balanced"),
    ("swarm", "Swarm"),
    ("tanks", "Tanks"),
]


def build_wave_script(wave_id: str) -> tuple[list[tuple[int, str, int, float]], list[int]]:
    script: list[tuple[int, str, int, float]] = []
    starts: list[int] = []
    n = 0
    for w in range(WAVE_COUNT):
        base = w * WAVE_GAP
        starts.append(base)
        if wave_id == "balanced":
            count, hp, spacing = 3 + w // 2, 6 + 3 * w, 3
            speeds = [0.8, 1.0, 0.6]
        elif wave_id == "swarm":
            count, hp, spacing = 5 + w, 4 + 2 * w, 2
            speeds = [1.0]
        elif wave_id == "tanks":
            count, hp, spacing = 1 + w // 2, 16 + 7 * w, 5
            speeds = [0.5, 0.6]
        else:
            raise ValueError("unknown wave preset")
        for i in range(count):
            n += 1
            script.append((base + i * spacing, f"Dino #{n}", hp, speeds[i % len(speeds)]))
    return script, starts


@dataclass
class LogEntry:
    tick: int
    side: str
    kind: str
    who: str
    text: str
    detail: str


class Board:

    def __init__(self, side: str, base_grid: GridGraph, policy: str, pathfinder: str, seed: int) -> None:
        self.side = side
        self.grid = clone_grid(base_grid)
        self.policy = policy
        self.pathfinder = pathfinder
        self.rng_state = [seed & 0xFFFFFFFF]
        self.gold = STARTING_GOLD
        self.counts = {"tower": 0, "mud": 0, "wall": 0}
        self.built: dict[tuple[int, int], str] = {}
        self.towers: list[Tower] = []
        self.enemies: list[Enemy] = []
        self.lives = INITIAL_LIVES
        self.kills = 0
        self.leaks = 0
        self.spawned = 0
        self.spawn_tick: dict[str, int] = {}
        self.first_arrival = None
        self.fall_tick: int | None = None
        self.trip_total = 0
        self.finished = False
        self.last_shots: list[dict] = []
        self._route_cache = None
        self._tower_seq = 0

    def compute_path(self, start: tuple[int, int]) -> list[tuple[int, int]]:
        res = PATHFINDERS[self.pathfinder](self.grid, start, self.grid.goal, record_visited=False)
        return res.path if res.found else []

    def route(self):
        if self._route_cache is None:
            self._route_cache = PATHFINDERS[self.pathfinder](self.grid, self.grid.start, self.grid.goal, record_visited=True)
        return self._route_cache

    def live_enemies(self) -> list[Enemy]:
        return [e for e in self.enemies if e.alive and not e.reached_goal]

    def reroute(self) -> int:
        changed = 0
        for e in self.live_enemies():
            new_path = self.compute_path(e.pos)
            old_rest = e.path[e.path_index:] if e.path else []
            if new_path != old_rest:
                changed += 1
            e.path = new_path
            e.path_index = 0
        return changed

    def check_placement(self, kind: str, r: int, c: int) -> str:
        if kind not in BUILD_COSTS:
            return "unknown_kind"
        if self.finished:
            return "game_over"
        if not (0 <= r < self.grid.rows and 0 <= c < self.grid.cols):
            return "out_of_bounds"
        if (r, c) == self.grid.start or (r, c) == self.grid.goal:
            return "start_or_goal"
        if self.grid.get_cell(r, c) != EMPTY:
            return "not_grass"
        if self.counts[kind] >= BUILD_LIMITS[kind]:
            return "limit"
        if self.gold < BUILD_COSTS[kind]:
            return "no_gold"
        live = self.live_enemies()
        blocking = kind in ("tower", "wall")
        if blocking:
            for e in live:
                if e.pos == (r, c):
                    return "occupied_by_enemy"
            return self._sealing_check(r, c, live)
        return "ok"

    def _sealing_check(self, r: int, c: int, live: list[Enemy]) -> str:
        self.grid.set_cell(r, c, WALL)
        try:
            if not bfs(self.grid, self.grid.start, self.grid.goal, record_visited=False).found:
                return "seals_goal"
            for e in live:
                if not bfs(self.grid, e.pos, self.grid.goal, record_visited=False).found:
                    return "traps_enemy"
            return "ok"
        finally:
            self.grid.set_cell(r, c, EMPTY)

    def place(self, kind: str, r: int, c: int) -> tuple[str, int]:
        reason = self.check_placement(kind, r, c)
        if reason != "ok":
            return reason, 0
        self.grid.set_cell(r, c, BUILD_CODES[kind])
        self.gold -= BUILD_COSTS[kind]
        self.counts[kind] += 1
        self.built[(r, c)] = kind
        if kind == "tower":
            self._tower_seq += 1
            self.towers.append(
                Tower(
                    tower_id=f"{self.side.upper()}-{self._tower_seq:02d}",
                    pos=(r, c),
                    range_cells=TOWER_RANGE,
                    damage=TOWER_DAMAGE,
                    cooldown_ticks=TOWER_COOLDOWN,
                )
            )
        self._route_cache = None
        return "ok", self.reroute()

    def remove(self, r: int, c: int) -> str:
        kind = self.built.get((r, c))
        if kind is None:
            return "nothing_to_remove"
        self.grid.set_cell(r, c, EMPTY)
        self.gold += BUILD_COSTS[kind]
        self.counts[kind] -= 1
        del self.built[(r, c)]
        if kind == "tower":
            self.towers = [t for t in self.towers if t.pos != (r, c)]
        self._route_cache = None
        return "ok"

    def step(self, tick: int, script: list[tuple[int, str, int, float]], log) -> None:
        if self.finished:
            self.last_shots = []
            return
        self.last_shots = []

        for spawn_tick, enemy_id, hp, speed in script:
            if spawn_tick == tick:
                self.enemies.append(
                    Enemy(enemy_id=enemy_id, pos=self.grid.start, hp=hp, max_hp=hp,
                          speed_cells_per_tick=speed, path=self.compute_path(self.grid.start))
                )
                self.spawned += 1
                self.spawn_tick[enemy_id] = tick

        for e in self.live_enemies():
            if not e.path or len(e.path) <= 1:
                e.path = self.compute_path(e.pos)
                e.path_index = 0
            if not e.path or len(e.path) <= 1:
                continue
            e.progress += e.speed_cells_per_tick
            while e.path_index + 1 < len(e.path):
                nxt = e.path[e.path_index + 1]
                need = self.grid.get_cost(nxt[0], nxt[1])
                if e.progress < need:
                    break
                e.progress -= need
                e.path_index += 1
                e.pos = nxt
                if e.pos == self.grid.goal:
                    e.reached_goal = True
                    e.alive = False
                    e.progress = 0.0
                    self.leaks += 1
                    self.lives -= 1
                    trip = tick + 1 - self.spawn_tick.get(e.enemy_id, tick)
                    self.trip_total += trip
                    if self.first_arrival is None:
                        self.first_arrival = tick + 1
                    log(tick, self.side, "LEAK", "FORT", e.enemy_id, f"-1 LIFE · {trip}T")
                    break

        if self.lives <= 0:
            self.lives = 0
            self.fall_tick = tick + 1
            self.finished = True
            log(tick, self.side, "FALL", "SYS", f"Fortress destroyed T{self.fall_tick}", "")
            return

        active = self.live_enemies()
        ready = []
        for t in self.towers:
            if t.cooldown_left > 0:
                t.cooldown_left -= 1
            if t.cooldown_left == 0:
                ready.append(t)

        assignments = get_policy(self.policy)(tick, ready, active, self.grid, self.rng_state)
        shots = 0
        for tower, target in assignments:
            if shots >= MAX_SHOTS_PER_TICK:
                break
            if tower.cooldown_left > 0 or not target.alive:
                continue
            dr = tower.pos[0] - target.pos[0]
            dc = tower.pos[1] - target.pos[1]
            if dr * dr + dc * dc > tower.range_cells * tower.range_cells:
                continue
            dealt = min(tower.damage, target.hp)
            target.hp -= dealt
            tower.damage_dealt += dealt
            tower.shots_fired += 1
            tower.cooldown_left = tower.cooldown_ticks
            shots += 1
            killed = target.hp <= 0
            if killed:
                target.alive = False
                self.kills += 1
            self.last_shots.append({
                "tower": tower.tower_id, "tr": tower.pos[0], "tc": tower.pos[1],
                "enemy": target.enemy_id, "er": target.pos[0], "ec": target.pos[1],
                "nr": self._next_and_frac(target)[0][0], "nc": self._next_and_frac(target)[0][1],
                "p": round(self._next_and_frac(target)[1], 3), "dmg": dealt, "killed": killed,
            })
            if killed:
                log(tick, self.side, "KILL", tower.tower_id, target.enemy_id, "+1 KILL")
            else:
                log(tick, self.side, "HIT", tower.tower_id, target.enemy_id, f"-{dealt} HP")

        if self.spawned == len(script) and not self.live_enemies():
            self.finished = True

    def _next_and_frac(self, e: Enemy) -> tuple[tuple[int, int], float]:
        if e.path and e.path_index + 1 < len(e.path):
            nxt = e.path[e.path_index + 1]
            need = self.grid.get_cost(nxt[0], nxt[1])
            return nxt, min(1.0, e.progress / need)
        return e.pos, 0.0

    def set_pathfinder(self, pathfinder: str) -> None:
        if pathfinder not in PATHFINDERS:
            raise ValueError("unknown pathfinder")
        self.pathfinder = pathfinder
        self._route_cache = None
        self.reroute()

    def remaining(self, script_len: int) -> int:
        return (script_len - self.spawned) + len(self.live_enemies())

    def cells(self) -> list[str]:
        chars = {EMPTY: ".", WALL: "#", MUD: "~", TOWER: "T"}
        rows = []
        for r in range(self.grid.rows):
            rows.append("".join(chars[self.grid.get_cell(r, c)] for c in range(self.grid.cols)))
        return rows

    def _enemy_json(self, e: Enemy) -> dict:
        (nr, nc), frac = self._next_and_frac(e)
        return {"id": e.enemy_id, "r": e.pos[0], "c": e.pos[1], "nr": nr, "nc": nc,
                "p": round(frac, 3), "hp": e.hp, "max": e.max_hp, "speed": e.speed_cells_per_tick,
                "mud": self.grid.get_cell(nr, nc) == MUD,
                "path": [list(p) for p in (e.path[e.path_index:] if e.path else [])]}

    def algo_score(self) -> dict:
        fortress_dmg = INITIAL_LIVES - self.lives
        dmg_pts = fortress_dmg * SCORE_FORTRESS_HP
        deaths = self.kills
        death_pts = deaths * SCORE_DINO_DEATH
        first_hit_pts = max(0, SCORE_FIRST_HIT_CAP - self.first_arrival) if self.first_arrival is not None else 0
        destroyed = self.lives == 0
        destroy_pts = (
            SCORE_DESTROY_BONUS + max(0, SCORE_KILL_SPEED_CAP - self.fall_tick)
            if (destroyed and self.fall_tick is not None)
            else 0
        )
        total = dmg_pts + death_pts + first_hit_pts + destroy_pts
        return {
            "total": total,
            "fortress_dmg": fortress_dmg,
            "dmg_pts": dmg_pts,
            "deaths": deaths,
            "death_pts": death_pts,
            "first_arrival": self.first_arrival,
            "first_hit_pts": first_hit_pts,
            "destroyed": destroyed,
            "fall_tick": self.fall_tick,
            "destroy_pts": destroy_pts,
        }

    def to_json(self, script_len: int) -> dict:
        route = self.route()
        return {
            "side": self.side,
            "name": SIDE_NAMES[self.side],
            "policy": self.policy,
            "lives": self.lives,
            "kills": self.kills,
            "leaks": self.leaks,
            "gold": self.gold,
            "counts": dict(self.counts),
            "finished": self.finished,
            "remaining": self.remaining(script_len),
            "cells": self.cells(),
            "towers": [
                {"id": t.tower_id, "r": t.pos[0], "c": t.pos[1], "cd": t.cooldown_left,
                 "dmg": t.damage_dealt, "shots": t.shots_fired, "range": t.range_cells}
                for t in self.towers
            ],
            "enemies": [self._enemy_json(e) for e in self.live_enemies()],
            "pathfinder": self.pathfinder,
            "first_arrival": self.first_arrival,
            "fall_tick": self.fall_tick,
            "score": self.algo_score(),
            "avg_trip": round(self.trip_total / self.leaks, 1) if self.leaks else None,
            "shots": self.last_shots,
            "route": {
                "found": route.found,
                "path": [list(p) for p in route.path],
                "visited": [list(p) for p in route.visited_order],
                "cost": None if not route.found else route.cost,
                "expanded": route.nodes_expanded,
            },
        }


class DuelGame:

    def __init__(self, map_id: str = "seeded", wave_id: str = "balanced", seed: int = 42069,
                 pathfinder: str = "astar", policy_a: str = "first_in_range", policy_b: str = "weakest_hp",
                 pathfinder_a: str | None = None, pathfinder_b: str | None = None) -> None:
        pathfinder_a = pathfinder_a or pathfinder
        pathfinder_b = pathfinder_b or pathfinder
        for pf in (pathfinder_a, pathfinder_b):
            if pf not in PATHFINDERS:
                raise ValueError("unknown pathfinder")
        for p in (policy_a, policy_b):
            get_policy(p)
        self.map_id = map_id
        self.wave_id = wave_id
        self.seed = seed
        self.base_grid, self.map_seed = build_map(map_id, seed)
        self.script, self.wave_starts = build_wave_script(wave_id)
        self.boards = {
            "a": Board("a", self.base_grid, policy_a, pathfinder_a, seed),
            "b": Board("b", self.base_grid, policy_b, pathfinder_b, seed),
        }
        self.tick = 0
        self.phase = "setup"
        self.log: list[LogEntry] = []
        self.winner = None
        self.reason = None

    def _log(self, tick: int, side: str, kind: str, who: str, text: str, detail: str) -> None:
        self.log.append(LogEntry(tick, side, kind, who, text, detail))
        if len(self.log) > LOG_LIMIT:
            self.log = self.log[-LOG_LIMIT:]

    def is_mirrored(self) -> bool:
        return self.map_id == "mirrored"

    def _other_side(self, side: str) -> str:
        return "b" if side == "a" else "a"

    def goal_reachable(self) -> bool:
        return bfs(self.base_grid, self.base_grid.start, self.base_grid.goal, record_visited=False).found

    def set_policy(self, side: str, policy: str) -> None:
        get_policy(policy)
        self.boards[side].policy = policy

    def set_pathfinder(self, side: str, pathfinder: str) -> str:
        if self.phase != "setup":
            return "not_setup"
        self.boards[side].set_pathfinder(pathfinder)
        return "ok"

    def check_placement(self, side: str, kind: str, r: int, c: int) -> str:
        if self.phase == "over":
            return "game_over"
        reason = self.boards[side].check_placement(kind, r, c)
        if reason != "ok" or not self.is_mirrored():
            return reason
        return self.boards[self._other_side(side)].check_placement(kind, r, c)

    def place(self, side: str, kind: str, r: int, c: int) -> str:
        if self.phase == "over":
            return "game_over"
        if self.is_mirrored():
            reason = self.check_placement(side, kind, r, c)
            if reason != "ok":
                if self.phase == "battle":
                    self._log(self.tick, side, "DENY", side.upper(), REASONS[reason], f"({r},{c})")
                return reason
            targets = (side, self._other_side(side))
        else:
            targets = (side,)

        last_reason = "ok"
        for s in targets:
            board = self.boards[s]
            reason, rerouted = board.place(kind, r, c)
            last_reason = reason
            if reason == "ok":
                self._log(self.tick, s, "BUILD", s.upper(), f"{kind.upper()} at ({r},{c})", f"-{BUILD_COSTS[kind]}G")
                if self.phase == "battle" and rerouted:
                    self._log(self.tick, s, "ROUTE", "SYS", f"{rerouted} enemies re-routed", "")
            elif self.phase == "battle":
                self._log(self.tick, s, "DENY", s.upper(), REASONS[reason], f"({r},{c})")
        return last_reason

    def remove(self, side: str, r: int, c: int) -> str:
        if self.phase != "setup":
            return "not_setup"
        if not self.is_mirrored():
            return self.boards[side].remove(r, c)
        reason = self.boards[side].remove(r, c)
        if reason == "ok":
            self.boards[self._other_side(side)].remove(r, c)
        return reason

    def start(self) -> str:
        if self.phase != "setup":
            return "ok"
        if not self.goal_reachable():
            return "goal_unreachable"
        self.phase = "battle"
        self._log(0, "", "WAVE", "SYS", "Battle begins", "")
        for side in ("a", "b"):
            b = self.boards[side]
            r = b.route()
            self._log(0, side, "ROUTE", PATHFINDER_LABELS[b.pathfinder], f"{r.nodes_expanded} cells explored", f"COST {r.cost:g}")
        return "ok"

    def step(self, n: int = 1) -> None:
        if self.phase == "setup":
            if self.start() != "ok":
                return
        for _ in range(n):
            if self.phase != "battle":
                return
            if self.tick in self.wave_starts:
                w = self.wave_starts.index(self.tick) + 1
                count = sum(1 for s in self.script if self.wave_starts[w - 1] <= s[0] < (self.wave_starts[w] if w < len(self.wave_starts) else 10 ** 9))
                self._log(self.tick, "", "WAVE", "SYS", f"Wave {w:02d}: {count} enemies", "")
            for side in ("a", "b"):
                self.boards[side].step(self.tick, self.script, self._log)
            self.tick += 1
            if self.boards["a"].finished and self.boards["b"].finished:
                self._finish()

    def _finish(self) -> None:
        a = self.boards["a"]
        b = self.boards["b"]
        sa = a.algo_score()
        sb = b.algo_score()
        if sa["total"] != sb["total"]:
            self.winner = "a" if sa["total"] > sb["total"] else "b"
            if sa["destroyed"] != sb["destroyed"]:
                self.reason = "fortress_destroyed"
            elif sa["destroyed"] and sb["destroyed"] and a.fall_tick != b.fall_tick:
                self.reason = "faster_fortress_kill"
            else:
                self.reason = "higher_algo_score"
        else:
            self.winner = "draw"
            self.reason = "equal_algo_score"
        self.phase = "over"
        arrivals = []
        for bd in (a, b):
            arrivals.append(f"{PATHFINDER_LABELS[bd.pathfinder]} " + (f"T{bd.first_arrival}" if bd.first_arrival else "none"))
        self._log(self.tick, "", "RACE", "SYS", "1st arrival: " + " vs ".join(arrivals), "")
        if self.winner == "draw":
            label = "DRAW"
        else:
            win_bd = self.boards[self.winner]
            label = f"{PATHFINDER_LABELS[win_bd.pathfinder]} ({SIDE_NAMES[self.winner].split()[0]}) VICTORY"
        self._log(self.tick, "", "END", "SYS", label, f"{sa['total']} : {sb['total']} PTS")

    def current_wave(self) -> int:
        w = 0
        for i, s in enumerate(self.wave_starts):
            if self.tick >= s:
                w = i + 1
        return max(w, 1) if self.phase != "setup" else 0

    def leaderboard(self) -> list[dict]:
        towers = self.boards["a"].towers + self.boards["b"].towers
        ranked = rank_towers_by_damage(towers)
        return [{"id": t.tower_id, "side": t.tower_id[0].lower(), "dmg": t.damage_dealt, "shots": t.shots_fired}
                for t in ranked]

    def to_json(self) -> dict:
        n = len(self.script)
        return {
            "map": self.map_id,
            "mirrored": self.is_mirrored(),
            "map_seed": self.map_seed,
            "wave_preset": self.wave_id,
            "seed": self.seed,
            "phase": self.phase,
            "tick": self.tick,
            "wave": self.current_wave(),
            "waves": WAVE_COUNT,
            "total_enemies": n,
            "start": list(self.base_grid.start),
            "goal": list(self.base_grid.goal),
            "rows": self.base_grid.rows,
            "cols": self.base_grid.cols,
            "goal_reachable": self.goal_reachable(),
            "winner": self.winner,
            "reason": self.reason,
            "boards": {s: self.boards[s].to_json(n) for s in ("a", "b")},
            "leaderboard": self.leaderboard(),
            "log": [{"tick": e.tick, "side": e.side, "kind": e.kind, "who": e.who, "text": e.text, "detail": e.detail}
                    for e in self.log[-40:]],
        }


def benchmark_board(grid: GridGraph, repeats: int = 5) -> list[dict]:
    rows = []
    for key in PATHFINDERS:
        times = []
        res = None
        for _ in range(repeats):
            t0 = time.perf_counter()
            res = PATHFINDERS[key](grid, grid.start, grid.goal, record_visited=False)
            times.append((time.perf_counter() - t0) * 1000.0)
        times.sort()
        rows.append({
            "algo": key,
            "label": PATHFINDER_LABELS[key],
            "found": res.found,
            "cost": res.cost if res.found else None,
            "hops": len(res.path) - 1 if res.found else None,
            "expanded": res.nodes_expanded,
            "heap_ops": res.heap_ops,
            "collisions": res.hash_collisions,
            "ms": round(times[len(times) // 2], 3),
        })
    return rows
