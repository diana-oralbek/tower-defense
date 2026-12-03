import ast
import random
import unittest

from combat import Tower, run_defense
from data_structures import ArrayQueue, ChainedHashTable, MinHeap, merge_sort
from duel import run_duel
from grid_graph import EMPTY, MUD, TOWER, WALL, GridGraph
from pathfinders import astar, bfs, dijkstra
from policies import get_policy


class TestDataStructures(unittest.TestCase):
    def test_min_heap_random_1000_ops(self) -> None:
        rng = random.Random(2026)
        heap = MinHeap()
        reference: list[tuple[int, int, str]] = []
        seq = 0

        self.assertTrue(heap.is_empty())
        self.assertEqual(len(heap), 0)
        with self.assertRaises(IndexError):
            heap.pop()
        with self.assertRaises(IndexError):
            heap.peek()

        for i in range(1000):
            if heap.is_empty() or rng.random() < 0.65:
                prio = rng.randint(-50, 50)
                label = f"item_{i}"
                heap.push(prio, label)
                reference.append((prio, seq, label))
                seq += 1
            else:
                popped = heap.pop()
                reference.sort(key=lambda x: (x[0], x[1]))
                _, _, expected_label = reference.pop(0)
                self.assertEqual(popped, expected_label)

        reference.sort(key=lambda x: (x[0], x[1]))
        while not heap.is_empty():
            popped = heap.pop()
            _, _, expected_label = reference.pop(0)
            self.assertEqual(popped, expected_label)

        self.assertGreaterEqual(heap.ops, 1000)

    def test_array_queue_wrap_and_resize(self) -> None:
        q = ArrayQueue(capacity=4)
        with self.assertRaises(IndexError):
            q.dequeue()

        q.enqueue("a")
        q.enqueue("b")
        q.enqueue("c")
        self.assertEqual(q.dequeue(), "a")
        self.assertEqual(q.dequeue(), "b")

        q.enqueue("d")
        q.enqueue("e")
        q.enqueue("f")
        q.enqueue("g")
        self.assertEqual(q.snapshot(), ["c", "d", "e", "f", "g"])
        self.assertGreaterEqual(q.capacity, 8)
        self.assertEqual(q.dequeue(), "c")
        self.assertEqual(q.peek(), "d")

    def test_chained_hash_table(self) -> None:
        ht = ChainedHashTable(capacity=4, max_load=0.75)
        for i in range(20):
            ht.put(f"key_{i}", i * 10)
            ht.put(i, f"val_{i}")

        self.assertEqual(len(ht), 40)
        self.assertEqual(ht.get("key_5"), 50)
        self.assertEqual(ht.get(7), "val_7")
        self.assertTrue(ht.contains("key_5"))
        self.assertFalse(ht.contains("missing"))

        ht.put("key_5", 999)
        self.assertEqual(ht.get("key_5"), 999)
        self.assertTrue(ht.remove("key_5"))
        self.assertFalse(ht.contains("key_5"))
        self.assertGreater(ht.capacity, 4)

    def test_merge_sort_stability(self) -> None:
        pairs = [(2, "first"), (1, "only_one"), (2, "second"), (0, "zero"), (2, "third")]
        sorted_pairs = merge_sort(pairs, lambda a, b: a[0] < b[0])
        self.assertEqual(
            sorted_pairs,
            [(0, "zero"), (1, "only_one"), (2, "first"), (2, "second"), (2, "third")],
        )

        self.assertEqual(pairs[0], (2, "first"))


class TestGridAndPathfinders(unittest.TestCase):
    def test_grid_start_goal_protection_and_costs(self) -> None:
        g = GridGraph(4, 4)
        self.assertEqual(g.start, (0, 0))
        self.assertEqual(g.goal, (3, 3))
        with self.assertRaises(ValueError):
            g.set_cell(0, 0, WALL)
        with self.assertRaises(ValueError):
            g.set_cell(3, 3, TOWER)

        g.set_cell(1, 1, MUD)
        g.set_cell(1, 2, WALL)
        self.assertEqual(g.get_cost(1, 1), 5)
        self.assertTrue(g.is_blocked(1, 2))

    def test_mud_trap_bfs_vs_dijkstra_vs_astar(self) -> None:
        g = GridGraph(3, 5)
        g.start = (1, 0)
        g.goal = (1, 4)

        for c in (1, 2, 3):
            g.set_cell(1, c, MUD)

        res_bfs = bfs(g, g.start, g.goal)
        res_dij = dijkstra(g, g.start, g.goal)
        res_ast = astar(g, g.start, g.goal)

        self.assertTrue(res_bfs.found and res_dij.found and res_ast.found)

        self.assertEqual(len(res_bfs.path) - 1, 4)
        self.assertEqual(res_bfs.cost, 16.0)

        self.assertLess(res_dij.cost, res_bfs.cost)
        self.assertEqual(res_dij.cost, res_ast.cost)
        self.assertLessEqual(res_ast.nodes_expanded, res_dij.nodes_expanded)

    def test_unreachable_and_start_equals_goal(self) -> None:
        g = GridGraph(3, 3)
        g.start = (0, 0)
        g.goal = (2, 2)
        g.set_cell(1, 2, WALL)
        g.set_cell(2, 1, WALL)

        no_path = astar(g, g.start, g.goal)
        self.assertFalse(no_path.found)
        self.assertEqual(no_path.path, [])
        self.assertEqual(no_path.cost, float("inf"))

        same = bfs(g, (1, 1), (1, 1))
        self.assertTrue(same.found)
        self.assertEqual(same.path, [(1, 1)])
        self.assertEqual(same.cost, 0.0)


class TestCombatDuelAndRules(unittest.TestCase):
    def test_duel_determinism_and_winner(self) -> None:
        g = GridGraph(6, 6)
        g.start = (0, 0)
        g.goal = (5, 5)
        towers_a = [Tower("A1", (1, 1), range_cells=2.5, damage=4, cooldown_ticks=1)]
        towers_b = [Tower("B1", (4, 4), range_cells=1.5, damage=1, cooldown_ticks=3)]
        wave = [(0, "E1", 6, 1.0), (2, "E2", 6, 1.0)]

        d1 = run_duel(g, towers_a, towers_b, wave, "strongest_hp", "weakest_hp", seed=77)
        d2 = run_duel(g, towers_a, towers_b, wave, "strongest_hp", "weakest_hp", seed=77)

        self.assertEqual(d1.winner, d2.winner)
        self.assertEqual(d1.side_a.kills, d2.side_a.kills)
        self.assertEqual(d1.side_b.kills, d2.side_b.kills)
        self.assertEqual(d1.winner, "side_a")


        for name in ["first_in_range", "closest_to_tower", "strongest_hp", "weakest_hp", "seeded_random"]:
            fn = get_policy(name)
            r = run_defense(GridGraph(5, 5), [Tower("T", (2, 2))], [(0, "X", 3, 1.0)], fn, seed=12)
            self.assertGreaterEqual(r.kills, 0)

    def test_core_files_no_banned_imports_or_builtins(self) -> None:
        core_files = [
            "data_structures.py",
            "grid_graph.py",
            "pathfinders.py",
            "combat.py",
            "policies.py",
            "duel.py",
        ]
        banned_modules = {"heapq", "queue", "collections", "networkx", "json", "http", "random"}
        banned_calls = {"sorted", "dict", "set"}

        for filename in core_files:
            with open(filename, "r", encoding="utf-8") as f:
                tree = ast.parse(f.read(), filename=filename)

            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        root_mod = alias.name.split(".")[0]
                        self.assertIn(root_mod, {"time", "dataclasses"}, f"Banned import in {filename}: {alias.name}")
                        self.assertNotIn(root_mod, banned_modules)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    root_mod = node.module.split(".")[0]
                    self.assertIn(
                        root_mod,
                        {"time", "dataclasses", "data_structures", "grid_graph", "pathfinders", "combat", "policies"},
                        f"Banned import-from in {filename}: {node.module}",
                    )
                    self.assertNotIn(root_mod, banned_modules)
                elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    self.assertNotIn(node.func.id, banned_calls, f"Banned call {node.func.id}() in {filename}")
                elif isinstance(node, ast.Attribute) and node.attr == "sort":
                    self.fail(f"Banned .sort() method call in {filename}")


if __name__ == "__main__":
    unittest.main()