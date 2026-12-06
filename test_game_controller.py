import json
import threading
import unittest
import urllib.request

import game_controller as gc
from grid_graph import EMPTY, TOWER, WALL, GridGraph


def corridor_game(rows: list[str], wave: str = "balanced") -> gc.DuelGame:
    game = gc.DuelGame("mud_trap", wave, seed=1)
    game.base_grid = gc.grid_from_rows(rows)
    for side in ("a", "b"):
        game.boards[side] = gc.Board(side, game.base_grid, "first_in_range", "astar", 1)
    return game


class TestPlacementRules(unittest.TestCase):
    def test_tower_on_grass_costs_gold_and_blocks_cell(self) -> None:
        g = gc.DuelGame("open_field", seed=3)
        a = g.boards["a"]
        self.assertEqual(g.place("a", "tower", 0, 0), "ok")
        self.assertEqual(a.gold, gc.STARTING_GOLD - gc.BUILD_COSTS["tower"])
        self.assertEqual(a.grid.get_cell(0, 0), TOWER)
        self.assertEqual(len(a.towers), 1)
        self.assertEqual(g.boards["b"].grid.get_cell(0, 0), EMPTY)

    def test_rejects_bad_cells(self) -> None:
        g = gc.DuelGame("open_field", seed=3)
        st, gl = g.base_grid.start, g.base_grid.goal
        self.assertEqual(g.place("a", "tower", *st), "start_or_goal")
        self.assertEqual(g.place("a", "wall", *gl), "start_or_goal")
        self.assertEqual(g.place("a", "tower", 1, 6), "not_grass")
        self.assertEqual(g.place("a", "tower", 2, 12), "not_grass")
        self.assertEqual(g.place("a", "tower", -1, 0), "out_of_bounds")
        self.assertEqual(g.place("a", "laser", 0, 0), "unknown_kind")
        self.assertEqual(g.boards["a"].gold, gc.STARTING_GOLD)

    def test_budget_and_limits(self) -> None:
        g = gc.DuelGame("open_field", seed=3)
        placed = 0
        for c in range(0, 16, 2):
            if g.place("a", "tower", 0, c) == "ok":
                placed += 1
        self.assertEqual(placed, gc.BUILD_LIMITS["tower"])
        self.assertEqual(g.place("a", "tower", 9, 0), "limit")
        self.assertEqual(g.place("a", "mud", 9, 0), "ok")
        self.assertEqual(g.place("a", "mud", 9, 2), "ok")
        self.assertEqual(g.place("a", "mud", 9, 4), "ok")
        self.assertEqual(g.boards["a"].gold, 0)
        self.assertEqual(g.place("a", "wall", 9, 6), "no_gold")

    def test_remove_refunds_only_during_setup(self) -> None:
        g = gc.DuelGame("open_field", seed=3)
        g.place("a", "tower", 0, 0)
        self.assertEqual(g.remove("a", 0, 0), "ok")
        self.assertEqual(g.boards["a"].gold, gc.STARTING_GOLD)
        self.assertEqual(g.boards["a"].grid.get_cell(0, 0), EMPTY)
        self.assertEqual(g.remove("a", 0, 0), "nothing_to_remove")
        self.assertEqual(g.remove("a", 1, 6), "nothing_to_remove")
        g.place("a", "tower", 0, 0)
        g.start()
        self.assertEqual(g.remove("a", 0, 0), "not_setup")

    def test_mirrored_map_syncs_place_remove_and_checks_both_boards(self) -> None:
        g = gc.DuelGame("mirrored", seed=42, pathfinder_a="astar", pathfinder_b="bfs")
        self.assertTrue(g.is_mirrored())
        # Find an empty grass cell away from start/goal
        r, c = 0, 0
        while g.base_grid.get_cell(r, c) != EMPTY or (r, c) in (g.base_grid.start, g.base_grid.goal):
            c += 1
        # Place on right board -> mirrors automatically to left board
        self.assertEqual(g.place("b", "tower", r, c), "ok")
        self.assertEqual(g.boards["a"].grid.get_cell(r, c), TOWER)
        self.assertEqual(g.boards["b"].grid.get_cell(r, c), TOWER)
        self.assertEqual(len(g.boards["a"].towers), 1)
        self.assertEqual(len(g.boards["b"].towers), 1)
        self.assertEqual(g.boards["a"].gold, gc.STARTING_GOLD - gc.BUILD_COSTS["tower"])
        self.assertEqual(g.boards["b"].gold, gc.STARTING_GOLD - gc.BUILD_COSTS["tower"])
        # Algorithms remain independent
        self.assertEqual(g.boards["a"].pathfinder, "astar")
        self.assertEqual(g.boards["b"].pathfinder, "bfs")

        # Remove on left board -> removes from both and refunds both
        self.assertEqual(g.remove("a", r, c), "ok")
        self.assertEqual(g.boards["a"].grid.get_cell(r, c), EMPTY)
        self.assertEqual(g.boards["b"].grid.get_cell(r, c), EMPTY)
        self.assertEqual(g.boards["a"].gold, gc.STARTING_GOLD)
        self.assertEqual(g.boards["b"].gold, gc.STARTING_GOLD)

        # Mid-battle: if an enemy occupies a cell on board A, placing on board B is rejected
        g.start()
        g.step(3)
        enemy_pos = g.boards["a"].live_enemies()[0].pos
        if enemy_pos not in {e.pos for e in g.boards["b"].live_enemies()}:
            self.assertEqual(g.check_placement("b", "wall", *enemy_pos), "occupied_by_enemy")
            self.assertEqual(g.place("b", "wall", *enemy_pos), "occupied_by_enemy")
            self.assertEqual(g.boards["a"].grid.get_cell(*enemy_pos), EMPTY)
            self.assertEqual(g.boards["b"].grid.get_cell(*enemy_pos), EMPTY)


class TestGoalSealing(unittest.TestCase):
    ROWS = [
        "......",
        "S.#..G",
        "..#...",
    ]

    def test_wall_or_tower_that_seals_goal_is_rejected(self) -> None:
        g = corridor_game(self.ROWS)
        a = g.boards["a"]
        self.assertEqual(g.place("a", "wall", 0, 2), "seals_goal")
        self.assertEqual(g.place("a", "tower", 0, 2), "seals_goal")
        self.assertEqual(a.grid.get_cell(0, 2), EMPTY)
        self.assertEqual(a.gold, gc.STARTING_GOLD)
        self.assertEqual(g.place("a", "mud", 0, 2), "ok")

    def test_route_stays_reachable_after_many_random_builds(self) -> None:
        g = gc.DuelGame("seeded", seed=99)
        a = g.boards["a"]
        state = 12345
        for _ in range(300):
            state = (1103515245 * state + 12345) & 0x7FFFFFFF
            r, c = state % gc.ROWS, (state // 7) % gc.COLS
            g.place("a", "wall" if state % 2 else "tower", r, c)
            self.assertTrue(a.route().found)

    def test_unreachable_map_cannot_start(self) -> None:
        g = gc.DuelGame("sealed_goal", seed=1)
        self.assertFalse(g.goal_reachable())
        self.assertEqual(g.start(), "goal_unreachable")
        g.step(10)
        self.assertEqual(g.phase, "setup")
        self.assertEqual(g.tick, 0)
        for row in gc.benchmark_board(g.base_grid):
            self.assertFalse(row["found"])


class TestLiveRerouting(unittest.TestCase):
    ROWS = [
        "..........",
        "S........G",
        "..........",
    ]

    def test_mid_wave_tower_reroutes_live_enemies(self) -> None:
        g = corridor_game(self.ROWS)
        g.start()
        g.step(2)
        a = g.boards["a"]
        enemy = a.live_enemies()[0]
        ahead = enemy.path[enemy.path_index + 2]
        self.assertEqual(g.place("a", "tower", *ahead), "ok")
        self.assertNotIn(ahead, enemy.path[enemy.path_index:])
        self.assertEqual(enemy.path[0], enemy.pos)
        self.assertTrue(any(e.kind == "ROUTE" for e in g.log))

    def test_cannot_build_on_enemy_or_trap_it(self) -> None:
        rows = [
            "#.#######",
            "S.......G",
            "#.#######",
        ]
        g = corridor_game(rows)
        g.start()
        g.step(3)
        a = g.boards["a"]
        enemy = a.live_enemies()[0]
        self.assertNotEqual(enemy.pos, a.grid.start)
        self.assertEqual(g.place("a", "tower", *enemy.pos), "occupied_by_enemy")
        g.step(2)
        r, c = enemy.pos
        self.assertIn(g.place("a", "wall", r, c + 1), ("traps_enemy", "seals_goal"))
        self.assertEqual(a.grid.get_cell(r, c + 1), EMPTY)

    def test_slow_enemy_keeps_progress_when_others_spawn(self) -> None:
        g = corridor_game(self.ROWS)
        g.script = [(0, "slow", 999, 0.5)] + [(t, f"x{t}", 999, 0.0) for t in range(1, 30)]
        g.wave_starts = [0]
        g.start()
        g.step(20)
        slow = [e for e in g.boards["a"].enemies if e.enemy_id == "slow"][0]
        self.assertTrue(slow.reached_goal)


class TestMudAndRace(unittest.TestCase):
    def _trip(self, rows: list[str], pathfinder: str = "astar") -> int:
        g = corridor_game(rows)
        for side in ("a", "b"):
            g.boards[side].pathfinder = pathfinder
        g.script = [(0, "x", 999, 1.0)]
        g.wave_starts = [0]
        g.start()
        g.step(200)
        return g.boards["a"].first_arrival

    def test_mud_slows_movement_by_its_cost(self) -> None:
        grass = self._trip(["S........G"])
        mud = self._trip(["S~~~~~~~~G"])
        self.assertEqual(grass, 9)
        self.assertEqual(mud, 8 * 5 + 1)

    def test_each_side_uses_its_own_pathfinder(self) -> None:
        g = gc.DuelGame("mud_trap", seed=1, pathfinder_a="bfs", pathfinder_b="astar")
        self.assertEqual(g.boards["a"].route().cost, 56.0)
        self.assertEqual(g.boards["b"].route().cost, 20.0)
        self.assertEqual(g.set_pathfinder("a", "dijkstra"), "ok")
        self.assertEqual(g.boards["a"].route().cost, 20.0)
        g.start()
        self.assertEqual(g.set_pathfinder("a", "bfs"), "not_setup")

    def test_weighted_search_wins_the_race_through_mud(self) -> None:
        g = gc.DuelGame("mud_trap", "balanced", 1, pathfinder_a="bfs", pathfinder_b="astar")
        g.step(3000)
        bfs_board, astar_board = g.boards["a"], g.boards["b"]
        self.assertLess(astar_board.first_arrival, bfs_board.first_arrival)
        self.assertTrue(any(e.kind == "RACE" for e in g.log))

    def test_enemy_json_progress_is_normalised(self) -> None:
        g = corridor_game(["S~~~~G"])
        g.start()
        g.step(3)
        e = g.to_json()["boards"]["a"]["enemies"][0]
        self.assertTrue(0.0 <= e["p"] <= 1.0)
        self.assertTrue(e["mud"])
        self.assertEqual(e["path"][0], [e["r"], e["c"]])


class TestDuel(unittest.TestCase):
    def _play(self, seed: int) -> dict:
        g = gc.DuelGame("seeded", "balanced", seed, "astar", "first_in_range", "seeded_random")
        for side, cells in {"a": [(3, 5), (6, 9), (4, 12)], "b": [(5, 4), (3, 8), (6, 13)]}.items():
            for r, c in cells:
                g.place(side, "tower", r, c)
        g.step(40)
        g.place("a", "tower", 2, 2)
        g.step(1000)
        s = g.to_json()
        return {k: s[k] for k in ("tick", "winner", "reason")} | {
            side: (s["boards"][side]["lives"], s["boards"][side]["kills"]) for side in ("a", "b")
        }

    def test_seed_replay_is_deterministic(self) -> None:
        self.assertEqual(self._play(42069), self._play(42069))

    def test_match_finishes_with_duel_winner_rule(self) -> None:
        g = gc.DuelGame("open_field", "swarm", 5)
        g.step(2000)
        self.assertEqual(g.phase, "over")
        a, b = g.boards["a"], g.boards["b"]
        sa, sb = a.algo_score()["total"], b.algo_score()["total"]
        if sa != sb:
            self.assertEqual(g.winner, "a" if sa > sb else "b")
        else:
            self.assertEqual(g.winner, "draw")
        for board in (a, b):
            if board.lives > 0:
                self.assertEqual(board.kills + board.leaks, len(g.script))

    def test_algo_victory_rewards_dinos_and_faster_kill(self) -> None:
        g = gc.DuelGame("mud_trap", "balanced", 1, pathfinder_a="bfs", pathfinder_b="astar")
        g.step(3000)
        self.assertEqual(g.phase, "over")
        self.assertEqual(g.winner, "b")
        self.assertEqual(g.reason, "faster_fortress_kill")
        self.assertLess(g.boards["b"].fall_tick, g.boards["a"].fall_tick)
        self.assertGreater(g.boards["b"].algo_score()["total"], g.boards["a"].algo_score()["total"])

    def test_algo_score_weights_and_draw(self) -> None:
        g = gc.DuelGame("open_field", "balanced", 11, pathfinder_a="astar", pathfinder_b="astar")
        g.step(2000)
        self.assertEqual(g.winner, "draw")
        self.assertEqual(g.reason, "equal_algo_score")

        g2 = gc.DuelGame("open_field", "balanced", 11, pathfinder_a="astar", pathfinder_b="astar")
        # Side A has strong defense (hurts its own dinos), Side B has no towers (dinos win easily)
        for r, c in [(3, 14), (5, 14), (6, 12)]:
            g2.place("a", "tower", r, c)
        g2.step(2000)
        self.assertEqual(g2.winner, "b")
        self.assertGreater(g2.boards["b"].algo_score()["total"], g2.boards["a"].algo_score()["total"])

    def test_leaderboard_is_sorted_by_damage(self) -> None:
        g = gc.DuelGame("open_field", "balanced", 8)
        for side in ("a", "b"):
            for r, c in [(3, 8), (5, 11), (6, 6)]:
                g.place(side, "tower", r, c)
        g.step(2000)
        dmg = [row["dmg"] for row in g.leaderboard()]
        self.assertEqual(dmg, sorted(dmg, reverse=True))
        self.assertGreater(dmg[0], 0)

    def test_mud_trap_bfs_vs_weighted(self) -> None:
        g = gc.DuelGame("mud_trap", seed=1)
        rows = {r["algo"]: r for r in gc.benchmark_board(g.base_grid)}
        self.assertGreater(rows["bfs"]["cost"], rows["dijkstra"]["cost"])
        self.assertEqual(rows["dijkstra"]["cost"], rows["astar"]["cost"])
        self.assertLess(rows["astar"]["expanded"], rows["dijkstra"]["expanded"])
        self.assertLess(rows["bfs"]["hops"], rows["dijkstra"]["hops"])


class TestExtraPathfinders(unittest.TestCase):
    def _valid(self, grid, path) -> None:
        self.assertEqual(path[0], grid.start)
        self.assertEqual(path[-1], grid.goal)
        for (r0, c0), (r1, c1) in zip(path, path[1:]):
            self.assertEqual(abs(r0 - r1) + abs(c0 - c1), 1)
            self.assertFalse(grid.is_blocked(r1, c1))

    def test_paths_are_valid_on_every_map(self) -> None:
        for map_id in ("seeded", "mud_trap", "open_field"):
            grid = gc.DuelGame(map_id, seed=42069).base_grid
            for key, fn in gc.PATHFINDERS.items():
                res = fn(grid, grid.start, grid.goal)
                self.assertTrue(res.found, (map_id, key))
                self._valid(grid, res.path)
                self.assertEqual(res.cost, sum(grid.get_cost(r, c) for r, c in res.path[1:]))

    def test_bellman_ford_matches_dijkstra(self) -> None:
        for map_id in ("seeded", "mud_trap", "open_field"):
            grid = gc.DuelGame(map_id, seed=7).base_grid
            bf = gc.PATHFINDERS["bellman_ford"](grid, grid.start, grid.goal)
            dj = gc.PATHFINDERS["dijkstra"](grid, grid.start, grid.goal)
            self.assertEqual(bf.cost, dj.cost)
            self.assertGreater(bf.nodes_expanded, dj.nodes_expanded)

    def test_greedy_is_fast_but_not_optimal_in_mud(self) -> None:
        grid = gc.DuelGame("mud_trap", seed=1).base_grid
        greedy = gc.PATHFINDERS["greedy"](grid, grid.start, grid.goal)
        astar = gc.PATHFINDERS["astar"](grid, grid.start, grid.goal)
        self.assertLess(greedy.nodes_expanded, astar.nodes_expanded)
        self.assertGreater(greedy.cost, astar.cost)

    def test_dfs_finds_a_path_but_not_the_shortest(self) -> None:
        grid = gc.DuelGame("open_field", seed=1).base_grid
        d = gc.PATHFINDERS["dfs"](grid, grid.start, grid.goal)
        b = gc.PATHFINDERS["bfs"](grid, grid.start, grid.goal)
        self.assertGreater(len(d.path), len(b.path))

    def test_unreachable_and_start_equals_goal(self) -> None:
        grid = gc.DuelGame("sealed_goal", seed=1).base_grid
        for key in ("greedy", "dfs", "bellman_ford"):
            fn = gc.PATHFINDERS[key]
            res = fn(grid, grid.start, grid.goal)
            self.assertFalse(res.found)
            self.assertEqual(res.path, [])
            same = fn(grid, grid.start, grid.start)
            self.assertTrue(same.found)
            self.assertEqual(same.path, [grid.start])
            self.assertEqual(same.cost, 0.0)


class TestServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        import server
        cls.server_mod = server
        cls.httpd = server.make_server(port=0)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def call(self, route: str, body=None):
        url = f"http://127.0.0.1:{self.port}/api/{route}"
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(url, data=data, method="GET" if body is None else "POST")
        try:
            with urllib.request.urlopen(req) as res:
                return res.status, json.load(res)
        except urllib.error.HTTPError as err:
            return err.code, json.load(err)

    def test_full_match_over_http(self) -> None:
        status, cfg = self.call("config")
        self.assertEqual(status, 200)
        self.assertEqual(len(cfg["policies"]), 5)
        status, st = self.call("new", {"map": "open_field", "wave": "balanced", "seed": 11})
        self.assertEqual((status, st["phase"]), (200, "setup"))
        status, chk = self.call("check", {"side": "a", "kind": "tower", "r": 0, "c": 0})
        self.assertTrue(chk["ok"])
        status, st = self.call("place", {"side": "a", "kind": "tower", "r": 0, "c": 0})
        self.assertTrue(st["result"]["ok"])
        self.assertEqual(st["boards"]["a"]["gold"], gc.STARTING_GOLD - 3)
        status, st = self.call("place", {"side": "b", "kind": "tower", "r": 1, "c": 6})
        self.assertEqual(st["result"]["reason"], "not_grass")
        status, st = self.call("step", {"n": 5})
        self.assertEqual((st["phase"], st["tick"]), ("battle", 5))
        status, st = self.call("step", {"n": 500})
        status, st = self.call("step", {"n": 500})
        self.assertEqual(st["phase"], "over")
        self.assertIn(st["winner"], ("a", "b", "draw"))
        status, bench = self.call("benchmark", {"side": "a"})
        self.assertEqual([r["algo"] for r in bench["rows"]], ["bfs", "dijkstra", "astar", "greedy", "dfs", "bellman_ford"])

    def test_mirrored_mode_over_http(self) -> None:
        status, cfg = self.call("config")
        self.assertEqual(status, 200)
        self.assertIn("mirrored", [m["id"] for m in cfg["maps"]])
        status, st = self.call("new", {"map": "mirrored", "wave": "balanced", "seed": 42})
        self.assertEqual(status, 200)
        self.assertTrue(st["mirrored"])
        r, c = 0, 0
        while st["boards"]["a"]["cells"][r][c] != ".":
            c += 1
        status, st = self.call("place", {"side": "b", "kind": "tower", "r": r, "c": c})
        self.assertTrue(st["result"]["ok"])
        self.assertEqual(st["boards"]["a"]["counts"]["tower"], 1)
        self.assertEqual(st["boards"]["b"]["counts"]["tower"], 1)

    def test_bad_requests(self) -> None:
        status, _ = self.call("new", {"map": "nope"})
        self.assertEqual(status, 400)
        status, _ = self.call("place", {"side": "z", "kind": "tower", "r": 0, "c": 0})
        self.assertEqual(status, 400)
        status, _ = self.call("nope", {})
        self.assertEqual(status, 404)

    def test_static_files_and_traversal(self) -> None:
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/") as res:
            self.assertIn(b"TOWER DUEL", res.read())
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(f"http://127.0.0.1:{self.port}/../server.py")


if __name__ == "__main__":
    unittest.main()
