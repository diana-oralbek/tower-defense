# 🦕 Tower Duel — Algorithm Defense Simulator 🏰

A tower defense game for comparing pathfinding algorithms under equal conditions ⚔️🛡️  
Each side runs its own pathfinding algorithm so dinosaurs build routes through mazes, mud traps, and towers to reach the fortress while minimizing losses.

---

## ✨ Features

- **⚔️ Side-by-Side Comparison** — Run two pathfinding algorithms in parallel (**Azure Keep** vs **Burgundy Keep**) on deterministic seeded maps.
- **🪞 Mirrored (Synced) Mode** — Placing or removing a tower 🗼, wall 🧱, or mud tile 🟫 on one side automatically mirrors it to the other so both algorithms face the exact same layout.
- **🦖 Algorithm Scoring** — The winner is the better pathfinding algorithm, scored by:
  - 💥 Fortress HP dealt (`+10 pts / HP`)
  - 💀 Dinosaurs lost (`-4 pts / death`)
  - ⚡ First hit speed (`first arrival` bonus)
  - 🏆 Full fortress destruction & kill speed bonus
- **📊 Live Pathfinding Benchmark** — Compares expanded nodes, path cost, hops, heap operations, and runtime on the current map.
- **🧱 Custom Data Structures** — Implemented from scratch without `heapq`, `queue`, or `sorted()`:
  - `MinHeap` · `ArrayQueue` · `ChainedHashTable` · `merge_sort`

---

## 🧠 Algorithms & Policies

**Pathfinding (Dinosaurs 🦕 — `ArrayQueue`, `MinHeap`, `ChainedHashTable`):**  
`BFS` · `Dijkstra` · `A*` · `Greedy Best-First` · `DFS` · `Bellman-Ford`

**Tower Targeting (Towers 🛡️ — `MinHeap`, seeded LCG, ranked with `merge_sort`):**  
`First to fortress` · `Closest to tower` · `Lowest HP` · `Highest HP` · `Seeded random`

---

## 🚀 Quick Start

**Run the Web Simulator:**
```bash
python3 server.py
```
Open `http://127.0.0.1:8080` in your browser 🎮

**Run the CLI Benchmark & Policy Tournament:**
```bash
python3 benchmark.py
```

**Run Tests:**
```bash
python3 -m unittest discover -v
```

---

## 🗂️ Project Structure

- `server.py` & `web/` — Local HTTP server and canvas UI
- `game_controller.py` — Duel logic, mirrored sync, waves, and algorithm scoring
- `pathfinders.py` & `extra_pathfinders.py` — 6 grid pathfinding algorithms
- `data_structures.py` — Custom `MinHeap`, `ArrayQueue`, `ChainedHashTable`, `merge_sort`
- `grid_graph.py` — Grid map (`grass`, `mud ×5`, `wall`, `tower`)
- `policies.py` & `combat.py` — Tower targeting policies and damage ranking
- `benchmark.py` & `duel.py` — Offline pathfinder benchmarks and policy tournament
