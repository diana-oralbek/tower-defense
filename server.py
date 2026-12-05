import argparse
import json
import mimetypes
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

import game_controller as gc

WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")


class GameSession:

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.game = gc.DuelGame(pathfinder_a="astar", pathfinder_b="bfs")

    def handle(self, route: str, body: dict) -> tuple[int, dict]:
        with self.lock:
            if route == "config":
                return 200, config_payload()
            if route == "state":
                return 200, self.game.to_json()
            if route == "new":
                try:
                    self.game = gc.DuelGame(
                        map_id=body.get("map", "seeded"),
                        wave_id=body.get("wave", "balanced"),
                        seed=int(body.get("seed", 42069)),
                        pathfinder=body.get("pathfinder", "astar"),
                        pathfinder_a=body.get("pathfinder_a"),
                        pathfinder_b=body.get("pathfinder_b"),
                        policy_a=body.get("policy_a", "first_in_range"),
                        policy_b=body.get("policy_b", "weakest_hp"),
                    )
                except (ValueError, TypeError) as exc:
                    return 400, {"error": str(exc)}
                return 200, self.game.to_json()
            if route == "check":
                side, kind, r, c = _cell_args(body)
                reason = self.game.boards[side].check_placement(kind, r, c)
                if self.game.phase == "over":
                    reason = "game_over"
                return 200, {"ok": reason == "ok", "reason": reason, "message": gc.REASONS.get(reason, reason)}
            if route == "place":
                side, kind, r, c = _cell_args(body)
                reason = self.game.place(side, kind, r, c)
                return 200, _with_result(self.game, reason)
            if route == "remove":
                side, _, r, c = _cell_args(body)
                reason = self.game.remove(side, r, c)
                return 200, _with_result(self.game, reason)
            if route == "policy":
                side = _side(body)
                try:
                    self.game.set_policy(side, body.get("policy", ""))
                except ValueError as exc:
                    return 400, {"error": str(exc)}
                return 200, self.game.to_json()
            if route == "pathfinder":
                side = _side(body)
                try:
                    reason = self.game.set_pathfinder(side, body.get("pathfinder", ""))
                except ValueError as exc:
                    return 400, {"error": str(exc)}
                return 200, _with_result(self.game, reason)
            if route == "start":
                reason = self.game.start()
                return 200, _with_result(self.game, reason)
            if route == "step":
                n = max(1, min(int(body.get("n", 1)), 500))
                if self.game.phase == "setup":
                    reason = self.game.start()
                    if reason != "ok":
                        return 200, _with_result(self.game, reason)
                self.game.step(n)
                return 200, self.game.to_json()
            if route == "benchmark":
                side = body.get("side", "a")
                grid = self.game.boards[side].grid if side in ("a", "b") else self.game.base_grid
                return 200, {"rows": gc.benchmark_board(grid)}
        return 404, {"error": "unknown endpoint"}


def _side(body: dict) -> str:
    side = body.get("side", "a")
    if side not in ("a", "b"):
        raise ValueError("side must be 'a' or 'b'")
    return side


def _cell_args(body: dict) -> tuple[str, str, int, int]:
    return _side(body), body.get("kind", "tower"), int(body.get("r", -1)), int(body.get("c", -1))


def _with_result(game: gc.DuelGame, reason: str) -> dict:
    state = game.to_json()
    state["result"] = {"ok": reason == "ok", "reason": reason,
                       "message": gc.REASONS.get(reason, "GOAL UNREACHABLE · PICK ANOTHER MAP" if reason == "goal_unreachable" else reason)}
    return state


def config_payload() -> dict:
    return {
        "pathfinders": [{"id": k, "label": v} for k, v in gc.PATHFINDER_LABELS.items()],
        "policies": [{"id": k, "label": v} for k, v in gc.POLICIES],
        "maps": [{"id": k, "label": v} for k, v in gc.MAP_LABELS],
        "waves": [{"id": k, "label": v} for k, v in gc.WAVE_LABELS],
        "costs": gc.BUILD_COSTS,
        "limits": gc.BUILD_LIMITS,
        "gold": gc.STARTING_GOLD,
        "lives": gc.INITIAL_LIVES,
        "mud_cost": 5,
        "tower_range": gc.TOWER_RANGE,
    }


SESSION = GameSession()


class Handler(BaseHTTPRequestHandler):
    server_version = "TowerDuel/1.0"

    def log_message(self, fmt, *args):
        pass

    def _send_json(self, status: int, payload: dict) -> None:
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _api(self, route: str, body: dict) -> None:
        try:
            status, payload = SESSION.handle(route, body)
        except (ValueError, KeyError, TypeError) as exc:
            status, payload = 400, {"error": str(exc)}
        self._send_json(status, payload)

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path.startswith("/api/"):
            self._api(path[5:], {})
            return
        self._serve_static(path)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if not path.startswith("/api/"):
            self._send_json(404, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw.decode("utf-8") or "{}")
        except json.JSONDecodeError:
            self._send_json(400, {"error": "invalid JSON"})
            return
        self._api(path[5:], body if isinstance(body, dict) else {})

    def _serve_static(self, path: str) -> None:
        if path in ("", "/"):
            path = "/index.html"
        full = os.path.normpath(os.path.join(WEB_DIR, path.lstrip("/")))
        if not full.startswith(WEB_DIR + os.sep) or not os.path.isfile(full):
            self.send_error(404)
            return
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        with open(full, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)


def make_server(port: int = 8080, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), Handler)


def main() -> None:
    parser = argparse.ArgumentParser(description="Tower Duel local server")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    httpd = make_server(args.port)
    print(f"Tower Duel running at http://127.0.0.1:{args.port}  (Ctrl+C to stop)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
