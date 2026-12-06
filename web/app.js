"use strict";

const BOARD_W = 676, BOARD_H = 380;
const AREA = { x: 14, y: 10, w: 648, h: 360 };
const BASE_TICK_MS = 320;
const SPEEDS = [0.5, 1, 2, 4];
const SIDE = {
  a: { color: "#91B5FA", deep: "#769EE3", bar: "#8FB4F9", label: "AZURE", mirrored: false },
  b: { color: "#ED93A4", deep: "#B76C83", bar: "#D794A5", label: "BURGUNDY", mirrored: true },
};
const GRASS = ["#273D31", "#293E30", "#2B4133", "#293F32"];
const KINDS = ["tower", "mud", "wall"];
const ROUTE_MS = { cell: 10, path: 34, hold: 400 };
const PF_LABEL = { bfs: "BFS", dijkstra: "DIJKSTRA", astar: "A*", greedy: "GREEDY", dfs: "DFS", bellman_ford: "BELLMAN-FORD" };

const S = {
  cfg: null,
  state: null,
  prev: null,
  running: false,
  inflight: false,
  speedIdx: 1,
  animStart: 0,
  lastStepAt: 0,
  sel: { a: "tower", b: null },
  activeSide: "a",
  hover: { a: null, b: null },
  checkCache: new Map(),
  fx: [],
  show: { explored: true, path: true, ranges: true },
  lastDuel: null,
  benchKey: "",
  benchSide: "a",
  routeAnim: { a: null, b: null },
  wasPlanning: false,
  toastTimer: 0,
};

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const pad = (n, w) => String(n).padStart(w, "0");
const tickMs = () => BASE_TICK_MS / SPEEDS[S.speedIdx];

async function api(route, body) {
  const opt = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const res = await fetch(`/api/${route}`, opt);
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || res.statusText);
  return data;
}

function recordLastDuel(next) {
  if (next.phase === "over" && next.winner) {
    S.lastDuel = {
      winner: next.winner,
      algo: next.winner === "draw" ? null : PF_LABEL[next.boards[next.winner].pathfinder],
      a: next.boards.a.score.total,
      b: next.boards.b.score.total,
    };
  }
}

function setState(next) {
  S.prev = S.state;
  S.state = next;
  S.checkCache.clear();
  recordLastDuel(next);
  renderHud();
  maybeBenchmark();
}

const SPRITES = {
  tower: {
    px: [
      "s.ss..ss.s",
      "ssssssssss",
      ".bbbbbbbb.",
      ".bccccccb.",
      ".bcwwwwcb.",
      ".bcwggwcb.",
      ".bccccccb.",
      ".bbbbbbbb.",
      "..bccccb..",
      "..bcsscb..",
      "..bccccb..",
      "..bccccb..",
      "..bcsscb..",
      "..bccccb..",
      ".abbbbbba.",
      "aaaaaaaaaa",
    ],
    pal: { a: "#2D3631", b: "#828675", c: "#5d625c", w: "#1a1f1c", g: "#EBCA76" },
  },
  dino: {
    px: [
      "..........oooo..",
      ".........oGGGGo.",
      ".........oGeGGGo",
      ".........oGGGGGo",
      "o........oGGGmo.",
      "oo......oGGGGo..",
      "oGo...ooGGGGGGo.",
      ".oGooGGGGGGGo...",
      "..oGGGGGGGGGo...",
      "...oGGddddGo....",
      "....oGGooGGo....",
      ".....oo..oo.....",
    ],
    pal: { o: "#1b2a17", G: "#6FA05A", d: "#9DC77F", e: "#111111", m: "#2b3a24" },
  },
  castle: {
    px: [
      ".......f........",
      ".......fss......",
      ".......fs.......",
      ".......f........",
      "bb.bb..bb..bb.bb",
      "bbbbbbbbbbbbbbbb",
      ".bccccccccccccb.",
      ".bcsscccccsscb..",
      ".bcsscccccsscb..",
      ".bccccccccccccb.",
      ".bccccwwwwccccb.",
      ".bcccwwwwwwcccb.",
      ".bcccwwwwwwcccb.",
      "aaaaaaaaaaaaaaaa",
    ],
    pal: { a: "#2D3631", b: "#9a9d8a", c: "#646B5E", w: "#1a1f1c", f: "#5b4a33" },
  },
};

function drawSprite(ctx, sprite, x, y, scale, side, flip = false, tint = null) {
  const rows = sprite.px;
  const w = rows[0].length;
  for (let r = 0; r < rows.length; r++) {
    for (let c = 0; c < w; c++) {
      const ch = rows[r][flip ? w - 1 - c : c];
      if (ch === ".") continue;
      let col = ch === "s" ? SIDE[side].color : (tint && tint[ch]) || sprite.pal[ch];
      if (!col) continue;
      ctx.fillStyle = col;
      ctx.fillRect(Math.round(x + c * scale), Math.round(y + r * scale), Math.ceil(scale), Math.ceil(scale));
    }
  }
}

const DINO_TINTS = {
  fast: { G: "#7fb35f", d: "#b5d98f" },
  tank: { G: "#7a6aa8", d: "#a89bd0", o: "#1f1a2e" },
  hurt: { G: "#b0744f", d: "#d9a27a" },
};

function geom() {
  const st = S.state;
  const rows = st ? st.rows : 10, cols = st ? st.cols : 18;
  const t = Math.floor(Math.min(AREA.w / cols, AREA.h / rows));
  const ox = AREA.x + Math.floor((AREA.w - t * cols) / 2);
  const oy = AREA.y + Math.floor((AREA.h - t * rows) / 2);
  return { t, ox, oy, rows, cols };
}
function cellXY(side, r, c) {
  const g = geom();
  const dc = SIDE[side].mirrored ? g.cols - 1 - c : c;
  return [g.ox + dc * g.t, g.oy + r * g.t];
}
function pixelToCell(side, px, py) {
  const g = geom();
  let c = Math.floor((px - g.ox) / g.t);
  const r = Math.floor((py - g.oy) / g.t);
  if (r < 0 || r >= g.rows || c < 0 || c >= g.cols) return null;
  if (SIDE[side].mirrored) c = g.cols - 1 - c;
  return { r, c };
}
const hash = (r, c) => ((r * 73856093) ^ (c * 19349663)) >>> 0;

function startRouteAnim(side, fast = false) {
  const r = S.state.boards[side].route;
  const k = (fast ? 0.35 : 1) / SPEEDS[S.speedIdx];
  S.routeAnim[side] = {
    t0: performance.now(), visited: r.visited, path: r.path, cost: r.cost, expanded: r.expanded,
    found: r.found, algo: PF_LABEL[S.state.boards[side].pathfinder], cell: ROUTE_MS.cell * k, pathMs: ROUTE_MS.path * k, hold: ROUTE_MS.hold * k,
  };
}
function animProgress(a, now) {
  const el = now - a.t0;
  const vN = Math.min(a.visited.length, Math.floor(el / a.cell));
  const tPath = el - a.visited.length * a.cell;
  const pN = tPath < 0 ? 0 : Math.min(a.path.length, Math.floor(tPath / a.pathMs) + 1);
  return { vN, pN, searching: tPath < 0, done: tPath >= a.path.length * a.pathMs + a.hold };
}
function routeAnimating(now = performance.now()) {
  return ["a", "b"].some((s) => S.routeAnim[s] && !animProgress(S.routeAnim[s], now).done);
}

function drawBoard(side, now) {
  const cv = $(`#board-${side}`);
  const ctx = cv.getContext("2d");
  ctx.imageSmoothingEnabled = false;
  ctx.clearRect(0, 0, BOARD_W, BOARD_H);

  ctx.fillStyle = "#303937"; ctx.fillRect(0, 0, BOARD_W, BOARD_H);
  ctx.strokeStyle = "#60665B"; ctx.lineWidth = 2; ctx.strokeRect(1, 1, BOARD_W - 2, BOARD_H - 2);
  ctx.fillStyle = "#111C1B"; ctx.fillRect(8, 5, 660, 370);
  ctx.fillStyle = "#91917B";
  for (const [x, y] of [[3, 3], [667, 3], [3, 371], [667, 371]]) ctx.fillRect(x, y, 6, 6);

  const st = S.state;
  if (!st) return;
  const b = st.boards[side];
  const g = geom();
  const T = g.t;

  let visitedList = b.route.visited, pathList = b.route.path;
  const frontier = new Set();
  const anim = S.routeAnim[side];
  let ap = null;
  if (st.phase === "setup") { visitedList = []; pathList = []; }
  else if (anim) {
    ap = animProgress(anim, now);
    if (ap.done) S.routeAnim[side] = null;
    else {
      visitedList = anim.visited.slice(0, ap.vN);
      pathList = anim.path.slice(0, ap.pN);
      if (ap.searching) for (const [r, c] of anim.visited.slice(Math.max(0, ap.vN - 7), ap.vN)) frontier.add(r * 1000 + c);
    }
  }
  const animating = ap && !ap.done;
  const explored = new Set(), onPath = new Set();
  if (S.show.explored || animating) for (const [r, c] of visitedList) explored.add(r * 1000 + c);
  if (S.show.path || animating) for (const [r, c] of pathList) onPath.add(r * 1000 + c);

  for (let r = 0; r < g.rows; r++) {
    for (let c = 0; c < g.cols; c++) {
      const [x, y] = cellXY(side, r, c);
      const ch = b.cells[r][c];
      const k = r * 1000 + c;
      const h = hash(r, c);
      tile(ctx, x, y, T, GRASS[h % 4], "#344B39");
      if (h % 5 === 0) { ctx.fillStyle = "#39543B"; ctx.fillRect(x + 9, y + 23, 3, 5); ctx.fillRect(x + 12, y + 25, 4, 2); }
      if (explored.has(k) && ch !== "#" && ch !== "T") {
        if (frontier.has(k)) tile(ctx, x, y, T, "#5E9C98", "#9BD6CF");
        else tile(ctx, x, y, T, "#3E6265", "#557879");
        ctx.fillStyle = "#77999B"; ctx.fillRect(x + 3, y + 3, 3, 3);
      }
      if (ch === "~") {
        ctx.globalAlpha = onPath.has(k) ? 0.75 : 1;
        tile(ctx, x, y, T, "#66533A", "#7C6546");
        ctx.globalAlpha = 1;
        ctx.fillStyle = "#7C6648"; ctx.fillRect(x + 6, y + 9, 12, 4);
        ctx.fillStyle = "#4E422E"; ctx.fillRect(x + 20, y + 23, 8, 4);
      }
      if (onPath.has(k)) {
        ctx.globalAlpha = ch === "~" ? 0.55 : 1;
        tile(ctx, x, y, T, "#294F97", "#4570B5");
        ctx.globalAlpha = 1;
        ctx.fillStyle = "#799EE6"; ctx.fillRect(x + T / 2 - 3, y + T / 2 - 3, 5, 5);
      }
      if (ch === "#") drawWall(ctx, x, y, T);
    }
  }

  {
    const [x, y] = cellXY(side, st.start[0], st.start[1]);
    const pulse = 0.5 + 0.5 * Math.sin(now / 300);
    ctx.fillStyle = "#1a1425"; ctx.fillRect(x + 4, y + 4, T - 8, T - 8);
    ctx.strokeStyle = `rgba(190,140,255,${0.5 + 0.4 * pulse})`; ctx.lineWidth = 2; ctx.strokeRect(x + 5, y + 5, T - 10, T - 10);
    ctx.fillStyle = `rgba(190,140,255,${0.25 + 0.3 * pulse})`; ctx.fillRect(x + 11, y + 11, T - 22, T - 22);
    label(ctx, "SPAWN", x + T / 2, y - 3, "#c9b3f5", 8, "center");
  }

  {
    const [x, y] = cellXY(side, st.goal[0], st.goal[1]);
    tile(ctx, x, y, T, "#1E2C2A", "#66726A");
    drawSprite(ctx, SPRITES.castle, x + T / 2 - 24, y + T - 42, 3, side, SIDE[side].mirrored);
    const frac = Math.max(0, b.lives / S.cfg.lives);
    ctx.fillStyle = "#18251D"; ctx.fillRect(x - 6, y + T + 1, T + 12, 6);
    ctx.fillStyle = frac > 0.35 ? SIDE[side].deep : "#E9AA76"; ctx.fillRect(x - 5, y + T + 2, (T + 10) * frac, 4);
  }

  if (S.show.path && !animating && st.phase === "battle") {
    ctx.save();
    ctx.strokeStyle = SIDE[side].color; ctx.globalAlpha = 0.45; ctx.lineWidth = 2; ctx.setLineDash([3, 4]);
    for (const e of b.enemies) {
      if (!e.path || e.path.length < 2) continue;
      ctx.beginPath();
      e.path.forEach(([r, c], i) => {
        const [x, y] = cellXY(side, r, c);
        if (i === 0) ctx.moveTo(x + T / 2, y + T / 2); else ctx.lineTo(x + T / 2, y + T / 2);
      });
      ctx.stroke();
    }
    ctx.restore();
  }

  const hov = S.hover[side];
  for (const t of b.towers) {
    const isHover = hov && hov.r === t.r && hov.c === t.c;
    if (!S.show.ranges && !isHover) continue;
    ring(ctx, side, t.r, t.c, t.range, isHover ? 0.85 : 0.28);
  }

  for (const t of b.towers) {
    const [x, y] = cellXY(side, t.r, t.c);
    ctx.fillStyle = "#283337"; ctx.fillRect(x + 3, y + 5, 30, 27);
    ctx.strokeStyle = SIDE[side].deep; ctx.lineWidth = 1; ctx.strokeRect(x + 3.5, y + 5.5, 29, 26);
    drawSprite(ctx, SPRITES.tower, x + 8, y - 4, 2, side);
    if (t.cd === 0) { ctx.fillStyle = "#EBCA76"; ctx.fillRect(x + 29, y + 23, 3, 3); }
  }

  const t01 = Math.min(1, (now - S.animStart) / tickMs());
  const prevMap = new Map();
  if (S.prev && S.prev.boards) for (const e of S.prev.boards[side].enemies) prevMap.set(e.id, e);
  const drawn = [];
  for (const e of b.enemies) {
    const [fr, fc] = interpEnemy(prevMap.get(e.id), e, t01);
    drawn.push({ e, fr, fc });
  }
  drawn.sort((a, b2) => a.fr - b2.fr);
  for (const { e, fr, fc } of drawn) {
    const [x, y] = cellXY(side, fr, fc);
    const dc = e.nc - e.c;
    let screenDx = SIDE[side].mirrored ? -dc : dc;
    if (screenDx === 0) screenDx = SIDE[side].mirrored ? 1 : -1;
    const faceLeft = screenDx < 0;
    const tint = e.max >= 30 ? DINO_TINTS.tank : e.speed >= 1 ? DINO_TINTS.fast : null;
    const bob = Math.sin(now / 90 + hash(0, e.id.length + e.max)) > 0 ? 0 : 1;
    drawSprite(ctx, SPRITES.dino, x + 2, y + 8 + bob, 2, side, faceLeft, e.hp / e.max < 0.35 ? DINO_TINTS.hurt : tint);
    if (e.mud) {
      const wob = Math.floor(now / 160) % 2;
      ctx.fillStyle = "#9C8155"; ctx.fillRect(x + 6 + wob * 3, y + 31, 4, 3); ctx.fillRect(x + 22 - wob * 3, y + 32, 4, 2);
      ctx.fillStyle = "#4E422E"; ctx.fillRect(x + 13, y + 33, 8, 2);
    }
    const frac = Math.max(0, e.hp / e.max);
    ctx.fillStyle = "#15291F"; ctx.fillRect(x + 3, y + 1, 29, 4);
    ctx.fillStyle = frac > 0.4 ? "#9DCF7B" : "#E9AA76"; ctx.fillRect(x + 4, y + 2, 27 * frac, 2);
  }

  drawFx(ctx, side, now);
  drawHover(ctx, side, b);
  drawSearchTag(ctx, side, st, b, anim, ap);
  drawBanner(ctx, side, st, b);
}

function interpEnemy(p, e, t) {
  const cur = enemyPos(e);
  if (!p) return cur;
  const path = p.path || [];
  let k = -1;
  for (let i = 0; i < path.length; i++) if (path[i][0] === e.r && path[i][1] === e.c) { k = i; break; }
  if (k < 0 || path.length < 2) {
    const from = enemyPos(p);
    return [from[0] + (cur[0] - from[0]) * t, from[1] + (cur[1] - from[1]) * t];
  }
  const onSame = k + 1 < path.length && path[k + 1][0] === e.nr && path[k + 1][1] === e.nc;
  const d0 = p.p, d1 = k + (onSame ? e.p : 0);
  const d = d0 + (d1 - d0) * t;
  const i = Math.min(Math.floor(d), path.length - 1), f = d - i;
  const a = path[i], bb = path[Math.min(i + 1, path.length - 1)];
  return [a[0] + (bb[0] - a[0]) * f, a[1] + (bb[1] - a[1]) * f];
}

function drawSearchTag(ctx, side, st, b, anim, ap) {
  if (st.phase === "setup" || !st.goal_reachable) return;
  let text, color = "#9BD6CF";
  if (anim && ap && !ap.done) {
    text = ap.searching ? `${anim.algo} · SEARCHING · ${ap.vN} CELLS` : `${anim.algo} · ${anim.expanded} CELLS · BUILDING PATH ${ap.pN}/${anim.path.length}`;
  } else {
    text = `${PF_LABEL[b.pathfinder]} · ${b.route.expanded} CELLS · COST ${b.route.cost} · ${b.score.total} PTS`;
    color = "#A9B4AA";
    if (b.first_arrival) text += ` · 1ST T${b.first_arrival}`;
  }
  ctx.font = "10px 'IBM Plex Mono', monospace";
  const w = Math.ceil(ctx.measureText(text).width) + 16;
  const x = SIDE[side].mirrored ? BOARD_W - 14 - w : 14;
  ctx.fillStyle = "rgba(17,28,27,0.82)"; ctx.fillRect(x, 12, w, 20);
  ctx.strokeStyle = "#557879"; ctx.lineWidth = 1; ctx.strokeRect(x + 0.5, 12.5, w - 1, 19);
  ctx.fillStyle = color; ctx.textAlign = "left"; ctx.textBaseline = "middle"; ctx.fillText(text, x + 8, 22.5);
}

function enemyPos(e) { return [e.r + (e.nr - e.r) * e.p, e.c + (e.nc - e.c) * e.p]; }

function tile(ctx, x, y, T, fill, border) {
  ctx.fillStyle = fill; ctx.fillRect(x, y, T, T);
  ctx.strokeStyle = border; ctx.lineWidth = 1; ctx.strokeRect(x + 0.5, y + 0.5, T - 1, T - 1);
}
function drawWall(ctx, x, y, T) {
  tile(ctx, x, y, T, "#505652", "#747A6B");
  ctx.fillStyle = "#828675"; ctx.fillRect(x + 3, y + 3, T - 6, 5);
  ctx.fillStyle = "#2D3631"; ctx.fillRect(x + 2, y + 18, T - 4, 3);
  ctx.fillStyle = "#343E37"; ctx.fillRect(x + 16, y + 3, 3, 15); ctx.fillRect(x + 9, y + 21, 3, 12);
}
function ring(ctx, side, r, c, range, alpha) {
  const g = geom();
  const [x, y] = cellXY(side, r, c);
  ctx.save();
  ctx.globalAlpha = alpha;
  ctx.strokeStyle = "#EDC76E"; ctx.setLineDash([4, 4]); ctx.lineWidth = 1.5;
  ctx.beginPath(); ctx.arc(x + g.t / 2, y + g.t / 2, range * g.t, 0, Math.PI * 2); ctx.stroke();
  ctx.globalAlpha = alpha * 0.18; ctx.fillStyle = "#EDC76E"; ctx.fill();
  ctx.restore();
}
function label(ctx, text, x, y, color, size, align = "left") {
  ctx.font = `${size}px Silkscreen, monospace`;
  ctx.textAlign = align; ctx.textBaseline = "alphabetic";
  ctx.fillStyle = color; ctx.fillText(text, x, y);
}

function drawHover(ctx, side, b) {
  let h = S.hover[side];
  let kind = S.sel[side];
  let mirroredGhost = false;
  if (!h && S.state.mirrored && S.state.phase !== "over") {
    const other = side === "a" ? "b" : "a";
    if (S.hover[other] && S.sel[other]) {
      h = S.hover[other];
      kind = S.sel[other];
      mirroredGhost = true;
    }
  }
  if (!h) return;
  const g = geom();
  const [x, y] = cellXY(side, h.r, h.c);
  if (kind && S.state.phase !== "over") {
    const ok = h.check ? h.check.ok : null;
    if (ok === false) {
      tile(ctx, x, y, g.t, "rgba(102,80,74,0.92)", "#DB8B79");
      label(ctx, "×", x + g.t / 2, y + g.t / 2 + 8, "#FFC2A5", 23, "center");
    } else {
      tile(ctx, x, y, g.t, "rgba(75,89,66,0.85)", "#E8C775");
      if (kind === "tower") {
        ctx.globalAlpha = 0.5; drawSprite(ctx, SPRITES.tower, x + 8, y - 4, 2, side); ctx.globalAlpha = 1;
        ring(ctx, side, h.r, h.c, S.cfg.tower_range, mirroredGhost ? 0.45 : 0.7);
      } else label(ctx, "+", x + g.t / 2, y + g.t / 2 + 5, "#FFE0A0", 14, "center");
    }
    if (h.check && !mirroredGhost) tooltip(ctx, h.check.message, h.check.ok ? "#ECD28C" : "#EFA394", x, y, g);
  } else if (!mirroredGhost) {
    const t = b.towers.find((t2) => t2.r === h.r && t2.c === h.c);
    ctx.strokeStyle = "rgba(233,232,217,0.6)"; ctx.lineWidth = 1; ctx.strokeRect(x + 1.5, y + 1.5, g.t - 3, g.t - 3);
    if (t) tooltip(ctx, `${t.id} · ${t.dmg} DMG · ${t.shots} SHOTS`, "#ECD28C", x, y, g);
    else {
      const ch = b.cells[h.r][h.c];
      const name = { ".": "GRASS · COST 1", "~": `MUD · COST ${S.cfg.mud_cost}`, "#": "WALL · BLOCKED", "T": "TOWER" }[ch];
      const tag = (h.r === S.state.start[0] && h.c === S.state.start[1]) ? "SPAWN" : (h.r === S.state.goal[0] && h.c === S.state.goal[1]) ? "FORTRESS" : name;
      tooltip(ctx, `(${h.r},${h.c}) ${tag}`, "#C2CABE", x, y, g);
    }
  }
}
function tooltip(ctx, text, color, cx, cy, g) {
  ctx.font = "10px 'IBM Plex Mono', monospace";
  const w = Math.ceil(ctx.measureText(text).width) + 22;
  let x = Math.min(Math.max(cx + g.t / 2 - w / 2, 10), BOARD_W - w - 10);
  let y = cy + g.t + 6;
  if (y + 27 > BOARD_H - 6) y = cy - 33;
  ctx.fillStyle = "#242B26"; ctx.fillRect(x, y, w, 27);
  ctx.strokeStyle = "#917E4B"; ctx.lineWidth = 1; ctx.strokeRect(x + 0.5, y + 0.5, w - 1, 26);
  ctx.fillStyle = color; ctx.textAlign = "left"; ctx.textBaseline = "middle"; ctx.fillText(text, x + 11, y + 14);
}

function drawBanner(ctx, side, st, b) {
  let text = null, color = "#E5CE8F", sub = null, sub2 = null;
  if (!st.goal_reachable) { text = "GOAL UNREACHABLE"; color = "#EFA394"; sub = "BFS · DIJKSTRA · A* FOUND NO PATH"; }
  else if (st.phase === "over") {
    if (st.winner === "draw") { text = "DRAW"; }
    else if (st.winner === side) { text = `${PF_LABEL[b.pathfinder]} VICTORY`; color = SIDE[side].color; }
    else { text = `${PF_LABEL[b.pathfinder]} DEFEAT`; color = "#9aa39c"; }
    const sc = b.score;
    const hitTag = sc.fall_tick ? `FALL T${sc.fall_tick}` : (sc.first_arrival ? `1ST T${sc.first_arrival}` : "NO HIT");
    sub = `SCORE ${sc.total} PTS · ${sc.fortress_dmg} DMG · ${sc.deaths} LOST · ${hitTag}`;
    sub2 = `DMG ${sc.dmg_pts >= 0 ? "+" : ""}${sc.dmg_pts} · LOST ${sc.death_pts} · 1ST +${sc.first_hit_pts}${sc.destroy_pts ? ` · KILL +${sc.destroy_pts}` : ""}`;
  } else if (b.finished && b.lives === 0) {
    text = "FORTRESS DESTROYED"; color = SIDE[side].color;
    sub = `${PF_LABEL[b.pathfinder]} · FALL T${b.fall_tick} · ${b.score.total} PTS`;
  } else if (st.phase === "setup") {
    const cx = BOARD_W / 2;
    ctx.fillStyle = "rgba(48,47,37,0.92)"; ctx.fillRect(cx - 95, 344, 190, 22);
    ctx.strokeStyle = "#8E8057"; ctx.strokeRect(cx - 94.5, 344.5, 189, 21);
    label(ctx, "↓ BUILD PHASE ↓", cx, 359, "#E5CE8F", 11, "center");
    return;
  }
  if (!text) return;
  ctx.fillStyle = "rgba(17,28,27,0.72)"; ctx.fillRect(8, 5, 660, 370);
  const w = 430, h = sub2 ? 96 : (sub ? 76 : 56), x = BOARD_W / 2 - w / 2, y = 140;
  ctx.fillStyle = "#302F25"; ctx.fillRect(x, y, w, h);
  ctx.strokeStyle = "#8E8057"; ctx.lineWidth = 1; ctx.strokeRect(x + 0.5, y + 0.5, w - 1, h - 1);
  label(ctx, text, BOARD_W / 2, y + 38, color, 22, "center");
  if (sub) { ctx.font = "10px 'IBM Plex Mono', monospace"; ctx.fillStyle = "#C8D0C9"; ctx.textAlign = "center"; ctx.fillText(sub, BOARD_W / 2, y + 60); }
  if (sub2) { ctx.font = "9px 'IBM Plex Mono', monospace"; ctx.fillStyle = "#8FA095"; ctx.textAlign = "center"; ctx.fillText(sub2, BOARD_W / 2, y + 80); }
}

function spawnFx(state, prevState) {
  const now = performance.now();
  for (const side of ["a", "b"]) {
    const b = state.boards[side];
    for (const s of b.shots) {
      const er = s.er + (s.nr - s.er) * s.p, ec = s.ec + (s.nc - s.ec) * s.p;
      S.fx.push({ type: "shot", side, t0: now, dur: tickMs() * 0.6, from: [s.tr, s.tc], to: [er, ec] });
      S.fx.push({ type: "float", side, t0: now + tickMs() * 0.5, dur: 700, at: [er, ec], text: `−${s.dmg}`, color: "#F7C489" });
      if (s.killed) S.fx.push({ type: "puff", side, t0: now + tickMs() * 0.55, dur: 450, at: [er, ec] });
    }
    if (prevState && b.leaks > prevState.boards[side].leaks) {
      S.fx.push({ type: "float", side, t0: now, dur: 900, at: [state.goal[0] - 0.6, state.goal[1]], text: `−${b.leaks - prevState.boards[side].leaks} LIFE`, color: "#EFA394" });
    }
  }
}
function drawFx(ctx, side, now) {
  const g = geom();
  const half = g.t / 2;
  S.fx = S.fx.filter((f) => now < f.t0 + f.dur + 50);
  for (const f of S.fx) {
    if (f.side !== side || now < f.t0) continue;
    const k = Math.min(1, (now - f.t0) / f.dur);
    if (f.type === "shot") {
      const [x0, y0] = cellXY(side, f.from[0], f.from[1]);
      const [x1, y1] = cellXY(side, f.to[0], f.to[1]);
      const sx = x0 + half, sy = y0 + 2, ex = x1 + half, ey = y1 + half;
      for (let i = 0; i < 5; i++) {
        const kk = Math.max(0, k - i * 0.07);
        ctx.globalAlpha = 0.9 - i * 0.15;
        ctx.fillStyle = i === 0 ? "#F8D78C" : "#A88E51";
        const s = i === 0 ? 7 : 4;
        ctx.fillRect(sx + (ex - sx) * kk - s / 2, sy + (ey - sy) * kk - s / 2, s, i === 0 ? 7 : 3);
      }
      ctx.globalAlpha = 1;
    } else if (f.type === "float") {
      const [x, y] = cellXY(side, f.at[0], f.at[1]);
      ctx.globalAlpha = 1 - k;
      label(ctx, f.text, x + half, y - 2 - 18 * k, f.color, 14, "center");
      ctx.globalAlpha = 1;
    } else if (f.type === "puff") {
      const [x, y] = cellXY(side, f.at[0], f.at[1]);
      ctx.fillStyle = "#FFE1A0";
      ctx.globalAlpha = 1 - k;
      const d = 4 + 14 * k;
      for (const [dx, dy] of [[-1, -1], [1, -1], [-1, 1], [1, 1], [0, -1.3], [1.3, 0]]) ctx.fillRect(x + half + dx * d - 2, y + half + dy * d - 2, 4, 4);
      ctx.globalAlpha = 1;
    }
  }
}

function renderHud() {
  const st = S.state;
  if (!st) return;
  $(".status-left .mode").textContent = st.mirrored ? "SYNCED MIRROR MAP" : "MIRRORED MAP";
  $(".status-left .mode").classList.toggle("gold", Boolean(st.mirrored));
  $("#st-wave").textContent = `${pad(st.wave, 2)} / ${pad(st.waves, 2)}`;
  $("#st-tick").innerHTML = `TICK&nbsp; ${pad(st.tick, 4)}`;
  const ra = st.boards.a.remaining, rb = st.boards.b.remaining;
  $("#st-remain").textContent = ra === rb ? `${ra} ENEMIES REMAIN` : `${ra} / ${rb} ENEMIES REMAIN`;

  const badge = $("#st-badge");
  badge.className = "badge";
  if (st.phase === "setup") badge.textContent = "BUILD PHASE";
  else if (routeAnimating()) { badge.textContent = "◎ PLANNING ROUTE"; badge.classList.add("plan"); }
  else if (st.phase === "over") { badge.textContent = "MATCH OVER"; badge.classList.add("over"); }
  else if (S.running) { badge.textContent = "► RUNNING"; badge.classList.add("running"); }
  else badge.textContent = "II PAUSED";

  for (const side of ["a", "b"]) {
    const b = st.boards[side];
    const head = $(`.side[data-side="${side}"] .side-head`);
    const lv = $('[data-stat="lives"]', head);
    if (lv.textContent !== String(b.lives)) { lv.classList.add("flash"); setTimeout(() => lv.classList.remove("flash"), 400); }
    lv.textContent = b.lives;
    $('[data-stat="kills"]', head).textContent = b.kills;
    $('[data-stat="towers"]', head).textContent = `${b.counts.tower} / ${S.cfg.limits.tower}`;
    $(`select[data-policy="${side}"]`).value = b.policy;
    $(`select[data-pathfinder="${side}"]`).value = b.pathfinder;
    $(`select[data-pathfinder="${side}"]`).disabled = st.phase === "battle";
    $('[data-stat="route"]', head).textContent = st.phase === "setup" ? "?" : (b.route.found ? b.route.cost : "—");
    renderPalette(side, b);
  }

  const lock = st.phase !== "setup";
  for (const id of ["#sel-map", "#sel-wave"]) $(id).disabled = lock && st.phase !== "over";
  $("#inp-seed").disabled = lock && st.phase !== "over";

  const startLabel = st.phase === "setup" ? "> START" : st.phase === "over" ? "> REMATCH" : S.running ? "II PAUSE" : "> RESUME";
  $("#tp-start").textContent = startLabel;
  $("#btn-start").textContent = st.phase === "over" ? "> REMATCH" : "> START";
  $("#btn-pause").classList.toggle("active", !S.running && st.phase === "battle");
  $("#tp-pause").classList.toggle("active", !S.running && st.phase === "battle");
  $("#tp-hint").textContent = st.phase === "setup" ? "SPACE TO START" : st.phase === "over" ? "SPACE FOR REMATCH" : S.running ? "SPACE TO PAUSE" : "SPACE TO RESUME";
  $("#log-tag").textContent = st.phase === "battle" ? "LIVE" : st.phase === "over" ? "FINAL" : "IDLE";

  renderLog(st.log);
  renderDamage(st.leaderboard);
  renderLastDuel();
}

function renderPalette(side, b) {
  const host = $(`.palette[data-side="${side}"]`);
  if (!host.dataset.built) {
    host.dataset.built = "1";
    host.innerHTML = "";
    KINDS.forEach((kind, i) => {
      const card = document.createElement("button");
      card.className = "card";
      card.dataset.kind = kind;
      card.title = `[${i + 1}] ${kind}`;
      card.innerHTML = `<canvas width="28" height="40"></canvas><span class="nm">${kind.toUpperCase()}</span><span class="cost">${S.cfg.costs[kind]}G</span><span class="left"></span><span class="chk"></span>`;
      drawCardIcon($("canvas", card), kind, side);
      card.addEventListener("click", () => selectKind(side, S.sel[side] === kind ? null : kind));
      host.appendChild(card);
    });
    const gold = document.createElement("div");
    gold.className = "goldbox";
    gold.innerHTML = `<span class="lbl">GOLD</span><span><span class="amt"></span><span class="max">/ ${S.cfg.gold}</span></span>`;
    host.appendChild(gold);
  }
  for (const card of $$(".card", host)) {
    const kind = card.dataset.kind;
    const left = S.cfg.limits[kind] - b.counts[kind];
    const affordable = b.gold >= S.cfg.costs[kind];
    card.classList.toggle("sel", S.sel[side] === kind);
    card.classList.toggle("empty", left <= 0 || !affordable);
    $(".left", card).textContent = left <= 0 ? "0 LEFT · EMPTY" : !affordable ? `${left} LEFT · NO GOLD` : `${left} LEFT`;
    $(".chk", card).textContent = S.sel[side] === kind ? "✓" : "";
  }
  $(".amt", host).textContent = pad(b.gold, 2);
}

function drawCardIcon(cv, kind, side) {
  const ctx = cv.getContext("2d");
  ctx.imageSmoothingEnabled = false;
  if (kind === "tower") { drawSprite(ctx, SPRITES.tower, 4, 4, 2, side); return; }
  if (kind === "mud") {
    ctx.fillStyle = "#6B573D"; ctx.fillRect(0, 7, 28, 26); ctx.strokeStyle = "#9B8157"; ctx.strokeRect(0.5, 7.5, 27, 25);
    ctx.fillStyle = "#9C8155"; ctx.fillRect(5, 12, 10, 4); ctx.fillStyle = "#493E2E"; ctx.fillRect(16, 23, 7, 4);
  } else {
    ctx.fillStyle = "#646B5E"; ctx.fillRect(0, 7, 28, 26); ctx.strokeStyle = "#929781"; ctx.strokeRect(0.5, 7.5, 27, 25);
    ctx.fillStyle = "#303A32"; ctx.fillRect(0, 18, 28, 3); ctx.fillRect(12, 8, 3, 10); ctx.fillRect(6, 21, 3, 11);
  }
}

function renderLog(log) {
  const host = $("#log");
  const rows = log.slice().reverse().map((e) => {
    const who = e.side ? e.side : "sys";
    const cls = e.kind.toLowerCase();
    return `<div class="log-row ${cls}"><span class="t">${pad(e.tick, 4)}</span><span class="who ${who}">${esc(e.who.padEnd(5, " "))} ${e.kind}</span><span class="what">${esc(e.text)}</span><span class="d">${esc(e.detail)}</span></div>`;
  });
  host.innerHTML = rows.length ? rows.join("") : `<div class="empty-note">Build towers, mud and walls, then press START.</div>`;
}

function renderDamage(board) {
  const host = $("#dmg");
  if (!board.length) { host.innerHTML = `<div class="empty-note">No towers built yet.</div>`; return; }
  const max = Math.max(1, board[0].dmg);
  host.innerHTML = board.map((t, i) => `
    <div class="dmg-row"><span class="rk">${pad(i + 1, 2)}</span><span class="id ${t.side}">${t.id}</span>
      <span class="track"><span class="fill" style="width:${(100 * t.dmg) / max}%;background:${SIDE[t.side].bar}"></span></span>
      <span class="tot">${t.dmg}</span></div>`).join("");
}

function renderLastDuel() {
  const n = $("#ld-name"), sc = $("#ld-score");
  if (!S.lastDuel) { n.textContent = "—"; n.className = "ld-name"; sc.textContent = "– : –"; return; }
  const d = S.lastDuel;
  n.textContent = d.winner === "draw" ? "DRAW" : `${d.algo} · ${SIDE[d.winner].label} WINS`;
  n.className = `ld-name ${d.winner === "draw" ? "" : d.winner}`;
  sc.textContent = `${d.a} : ${d.b} PTS`;
}

const esc = (s) => String(s).replace(/[&<>"]/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[ch]));

let benchTimer = 0;
function maybeBenchmark() {
  const st = S.state;
  const side = S.activeSide;
  const key = `${side}|${st.boards[side].pathfinder}|${st.boards[side].cells.join("")}`;
  if (key === S.benchKey) { highlightBench(); return; }
  S.benchKey = key;
  clearTimeout(benchTimer);
  benchTimer = setTimeout(async () => {
    try {
      const { rows } = await api("benchmark", { side });
      renderBench(rows, side);
    } catch (e) { }
  }, 120);
}
function renderBench(rows, side) {
  S.benchSide = side;
  $("#bench-tag").textContent = `BOARD ${side.toUpperCase()} · SAME SEED`;
  const found = rows.filter((r) => r.found);
  const minExp = Math.min(...found.map((r) => r.expanded));
  const minCost = Math.min(...found.map((r) => r.cost));
  const minMs = Math.min(...found.map((r) => r.ms));
  $("#bench tbody").innerHTML = rows.map((r) => {
    if (!r.found) return `<tr data-algo="${r.algo}"><td>${r.label}</td><td>${r.expanded}</td><td class="bad" colspan="3">NO PATH</td><td>${r.ms.toFixed(2)} ms</td></tr>`;
    return `<tr data-algo="${r.algo}"><td>${r.label}</td>
      <td class="${r.expanded === minExp ? "best" : ""}">${r.expanded}</td>
      <td class="${r.cost === minCost ? "best" : "bad"}">${r.cost}</td>
      <td>${r.hops}</td><td>${r.heap_ops}</td>
      <td class="${r.ms === minMs ? "best" : ""}">${r.ms.toFixed(2)} ms</td></tr>`;
  }).join("");
  highlightBench();
}
function highlightBench() {
  for (const tr of $$("#bench tbody tr")) tr.classList.toggle("cur", tr.dataset.algo === S.state.boards[S.benchSide].pathfinder);
}

function toast(msg, good = false) {
  const el = $("#toast");
  el.textContent = msg;
  el.className = `toast${good ? " good" : ""}`;
  clearTimeout(S.toastTimer);
  S.toastTimer = setTimeout(() => el.classList.add("hidden"), 1800);
}

function defaultHintText(side) {
  const kind = S.sel[side];
  const syncNote = S.state && S.state.mirrored ? " (SYNCS TO BOTH)" : "";
  return kind ? `${kind.toUpperCase()} SELECTED · CLICK A GRASS CELL TO PLACE${syncNote}` : `HOVER TO INSPECT · CLICK CARD, THEN CELL${syncNote}`;
}

function selectKind(side, kind) {
  S.sel[side] = kind;
  S.activeSide = side;
  S.checkCache.clear();
  if (S.hover[side]) refreshCheck(side);
  renderHud();
  const hint = $(`[data-hint="${side}"]`);
  hint.className = "hint";
  hint.textContent = defaultHintText(side);
}

async function newGame() {
  S.running = false;
  const seed = parseInt($("#inp-seed").value.replace(/\D/g, "") || "0", 10);
  const body = {
    map: $("#sel-map").value, wave: $("#sel-wave").value, seed,
    pathfinder_a: $('select[data-pathfinder="a"]').value, pathfinder_b: $('select[data-pathfinder="b"]').value,
    policy_a: $('select[data-policy="a"]').value, policy_b: $('select[data-policy="b"]').value,
  };
  S.prev = null; S.fx = []; S.routeAnim = { a: null, b: null };
  S.state = null;
  setState(await api("new", body));
  S.prev = null;
  for (const side of ["a", "b"]) {
    const hint = $(`[data-hint="${side}"]`);
    hint.className = "hint";
    hint.textContent = defaultHintText(side);
  }
}

async function beginBattle(autoRun) {
  if (!S.state.goal_reachable) { toast("GOAL UNREACHABLE · PICK ANOTHER MAP"); return; }
  const res = await api("start", {});
  if (!res.result.ok) { toast(res.result.message); return; }
  setState(res);
  S.prev = null;
  startRouteAnim("a");
  startRouteAnim("b");
  S.running = autoRun;
  S.lastStepAt = 0;
  renderHud();
}

async function doStep() {
  if (S.inflight || !S.state) return;
  if (S.state.phase === "over") return;
  if (S.state.phase === "setup") { await beginBattle(false); return; }
  if (routeAnimating()) return;
  if (S.state.phase === "setup" && !S.state.goal_reachable) { toast("GOAL UNREACHABLE · PICK ANOTHER MAP"); S.running = false; renderHud(); return; }
  S.inflight = true;
  try {
    const before = S.state;
    const next = await api("step", { n: 1 });
    if (next.result && !next.result.ok) { toast(next.result.message); S.running = false; }
    setState(next);
    S.animStart = performance.now();
    spawnFx(next, before);
    if (next.phase === "over") {
      S.running = false;
      recordLastDuel(next);
      renderHud();
    }
  } catch (e) { toast(e.message); S.running = false; }
  finally { S.inflight = false; }
}

async function togglePlay() {
  const st = S.state;
  if (!st) return;
  if (st.phase === "over") { await newGame(); return; }
  if (st.phase === "setup") { await beginBattle(true); return; }
  S.running = !S.running;
  S.lastStepAt = 0;
  renderHud();
}
function pause() { S.running = false; renderHud(); }

async function placeAt(side, r, c) {
  const kind = S.sel[side];
  if (!kind) return;
  const res = await api("place", { side, kind, r, c });
  const keepPrev = S.prev;
  setState(res);
  S.prev = keepPrev;
  if (!res.result.ok) { toast(res.result.message); flashHint(side, res.result.message, false); }
  else {
    flashHint(side, `${kind.toUpperCase()} BUILT${res.mirrored ? " ON BOTH" : ""} · ${res.boards[side].gold}G LEFT`, true);
    if (res.phase === "battle") {
      startRouteAnim(side, true);
      if (res.mirrored) startRouteAnim(side === "a" ? "b" : "a", true);
    }
  }
  refreshCheck(side);
}
async function removeAt(side, r, c) {
  const res = await api("remove", { side, r, c });
  const keepPrev = S.prev;
  setState(res);
  S.prev = keepPrev;
  if (!res.result.ok) flashHint(side, res.result.message, false);
  else flashHint(side, res.mirrored ? "SOLD ON BOTH · GOLD REFUNDED" : "SOLD · GOLD REFUNDED", true);
}
function flashHint(side, text, good) {
  const hint = $(`[data-hint="${side}"]`);
  hint.textContent = text;
  hint.className = `hint ${good ? "good" : "bad"}`;
}

async function refreshCheck(side) {
  const h = S.hover[side];
  const kind = S.sel[side];
  if (!h || !kind || !S.state) return;
  const key = `${side}|${kind}|${h.r}|${h.c}|${S.state.tick}`;
  h.key = key;
  if (S.checkCache.has(key)) { h.check = S.checkCache.get(key); return; }
  try {
    const chk = await api("check", { side, kind, r: h.r, c: h.c });
    S.checkCache.set(key, chk);
    if (S.hover[side] && S.hover[side].key === key) S.hover[side].check = chk;
  } catch (e) { }
}

function fillSelect(sel, items, value) {
  sel.innerHTML = items.map((i) => `<option value="${i.id}">${esc(i.label)}</option>`).join("");
  if (value) sel.value = value;
}

function wireBoard(side) {
  const cv = $(`#board-${side}`);
  const toLocal = (ev) => {
    const rect = cv.getBoundingClientRect();
    return [(ev.clientX - rect.left) * (BOARD_W / rect.width), (ev.clientY - rect.top) * (BOARD_H / rect.height)];
  };
  cv.addEventListener("mousemove", (ev) => {
    S.activeSide = side;
    const cell = pixelToCell(side, ...toLocal(ev));
    const old = S.hover[side];
    if (!cell) { S.hover[side] = null; return; }
    if (old && old.r === cell.r && old.c === cell.c) return;
    S.hover[side] = { r: cell.r, c: cell.c, check: null };
    refreshCheck(side);
  });
  cv.addEventListener("mouseleave", () => { S.hover[side] = null; });
  cv.addEventListener("mouseenter", () => { if (S.state) maybeBenchmark(); });
  cv.addEventListener("click", (ev) => {
    const cell = pixelToCell(side, ...toLocal(ev));
    if (!cell) return;
    if (!S.sel[side]) { flashHint(side, "PICK TOWER, MUD OR WALL FIRST  [1][2][3]", false); return; }
    placeAt(side, cell.r, cell.c).catch((e) => toast(e.message));
  });
  cv.addEventListener("contextmenu", (ev) => {
    ev.preventDefault();
    const cell = pixelToCell(side, ...toLocal(ev));
    if (cell) removeAt(side, cell.r, cell.c).catch((e) => toast(e.message));
  });
}

function drawLogo() {
  const ctx = $("#logo").getContext("2d");
  ctx.imageSmoothingEnabled = false;
  const sp = { px: SPRITES.tower.px, pal: { ...SPRITES.tower.pal } };
  drawSprite(ctx, sp, 3, 3, 2.1, "a", false, { s: "#EDC76E" });
}

function loop(now) {
  const planning = routeAnimating(now);
  if (planning !== S.wasPlanning) { S.wasPlanning = planning; renderHud(); }
  if (S.running && !planning && S.state && S.state.phase !== "over" && !S.inflight && now - S.lastStepAt >= tickMs()) {
    S.lastStepAt = now;
    doStep();
  }
  drawBoard("a", now);
  drawBoard("b", now);
  requestAnimationFrame(loop);
}

async function init() {
  S.cfg = await api("config");
  fillSelect($('select[data-pathfinder="a"]'), S.cfg.pathfinders, "astar");
  fillSelect($('select[data-pathfinder="b"]'), S.cfg.pathfinders, "bfs");
  fillSelect($("#sel-map"), S.cfg.maps, "seeded");
  fillSelect($("#sel-wave"), S.cfg.waves, "balanced");
  fillSelect($('select[data-policy="a"]'), S.cfg.policies, "first_in_range");
  fillSelect($('select[data-policy="b"]'), S.cfg.policies, "weakest_hp");
  $("#mud-label").textContent = `MUD ×${S.cfg.mud_cost}`;

  for (const id of ["#sel-map", "#sel-wave"]) $(id).addEventListener("change", () => newGame());
  $("#inp-seed").addEventListener("change", () => {
    const v = $("#inp-seed").value.replace(/\D/g, "").slice(0, 7);
    $("#inp-seed").value = pad(v || "0", 6);
    newGame();
  });
  for (const side of ["a", "b"]) {
    $(`select[data-policy="${side}"]`).addEventListener("change", async (ev) => {
      setState(await api("policy", { side, policy: ev.target.value }));
    });
    $(`select[data-pathfinder="${side}"]`).addEventListener("change", async (ev) => {
      if (S.state.phase === "over") { await newGame(); return; }
      const res = await api("pathfinder", { side, pathfinder: ev.target.value });
      setState(res);
      if (!res.result.ok) toast(res.result.message);
    });
    wireBoard(side);
  }
  $("#btn-start").addEventListener("click", async () => {
    if (S.state.phase === "over") { await newGame(); return; }
    if (!S.running) togglePlay();
  });
  $("#btn-pause").addEventListener("click", pause);
  $("#tp-pause").addEventListener("click", pause);
  $("#btn-step").addEventListener("click", () => { pause(); doStep(); });
  $("#tp-step").addEventListener("click", () => { pause(); doStep(); });
  $("#btn-reset").addEventListener("click", newGame);
  $("#tp-reset").addEventListener("click", newGame);
  $("#tp-start").addEventListener("click", togglePlay);
  $("#st-speed").addEventListener("click", () => {
    S.speedIdx = (S.speedIdx + 1) % SPEEDS.length;
    $("#st-speed").textContent = `${SPEEDS[S.speedIdx].toFixed(1)}× SPEED`;
  });
  for (const btn of $$(".lg[data-toggle]")) {
    btn.addEventListener("click", () => {
      const k = btn.dataset.toggle;
      S.show[k] = !S.show[k];
      btn.classList.toggle("on", S.show[k]);
    });
  }

  document.addEventListener("keydown", (ev) => {
    if (ev.target.matches("input, select")) return;
    if (ev.code === "Space") { ev.preventDefault(); togglePlay(); }
    else if (ev.key === "ArrowRight") { ev.preventDefault(); pause(); doStep(); }
    else if (ev.key === "Escape") selectKind(S.activeSide, null);
    else if (["1", "2", "3"].includes(ev.key)) selectKind(S.activeSide, KINDS[Number(ev.key) - 1]);
  });

  drawLogo();
  setState(await api("state"));
  S.prev = null;
  $("#sel-map").value = S.state.map;
  $("#sel-wave").value = S.state.wave_preset;
  $("#inp-seed").value = pad(S.state.seed, 6);
  selectKind("a", "tower");
  requestAnimationFrame(loop);
}

init().catch((e) => {
  document.body.insertAdjacentHTML("afterbegin", `<div class="toast">Cannot reach the server: ${esc(e.message)} — run <b>python3 server.py</b></div>`);
});
