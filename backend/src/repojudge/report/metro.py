"""L1 module map, radial layout "B" (report presentation, imports nothing from repojudge).

Input: the display domains and their cross-domain import counts that report/render.py already computes (payload
`dom.domains` LOC, `dom.edges`, the catch-all `other` flag). Output: Cytoscape-ready geometry, stored in the payload as
`metro` and drawn by frontend/js/metro.js with a `preset` layout and `unbundled-bezier` edges.

Rules (all computed, nothing hand-placed or hand-named):
1. communities = Louvain (seed 7) on the symmetric import weights; colour = community;
2. hubs = the 2 domains imported most (never the catch-all bucket), at the centre;
3. every other domain on one of 2-3 rings by its imports to and from the hubs (heaviest inside); the bucket outside;
4. angles: a seeded spring layout, then 6 rounds of circular barycentre, then ordered by (community, angle, id) and
   spaced evenly with a 0.8-slot gap between communities; pushed apart to >= 2 x (r1 + r2) + 20 px;
5. lines = each domain's 3 heaviest links (or the 25 heaviest overall when that is more); width 1-6 px by sqrt;
   inside a community a curve pulled 35% to the centre (15% at a hub), across communities a grey curve via the
   communities' sectors; a curve that passes within r + 6 px of another station is bent around it;
6. labels on the station's ray from the centre, sliding outward (leader line when moved > 12 px); xN on the 6
   heaviest lines where it collides with nothing.
L2 (the drill-down) is laid out in the browser by frontend/js/metro.js.
Seeded, and every iteration is over sorted data: same input, same geometry (`hash`).
"""
from __future__ import annotations

import hashlib
import json
import math
import re

import networkx as nx

CANVAS_W, CANVAS_H = 600, 496   # px at zoom 1 = the Overview's L1 map area at a 1280x720 window (636 x 514, wider than tall)
FONT_PX = 14                    # station label size (stations >= 14 px)
LABEL_CHARS = 22                # a label longer than this is cut with an ellipsis (the full name is in the tooltip)
SEED = 7
N_HUBS, N_COLORS = 2, 8
WIDTH_MIN, WIDTH_MAX = 1.0, 6.0
R_MIN, R_MAX = 7.0, 20.0        # station radius by sqrt(LOC)
XN_TOP = 6
HUB_DX = 74                     # the 2 hubs this far left and right of the centre
SPREAD = 2.0                    # min centre distance = SPREAD x (r1 + r2) + pad
LABEL_ROOM = 40                 # px left and right of the outer ring for the labels
RULE = ("colour = import community (Louvain); centre = the 2 domains imported most; rings = imports to the hubs; "
        "lines = each domain's 3 heaviest links")


def metro_layout(loc: dict[str, int], edges, width: float = CANVAS_W, height: float = CANVAS_H,
                 labels: dict[str, str] | None = None, buckets=(), members: dict | None = None) -> dict:
    """loc: domain -> production LOC (every domain is placed); edges: (importer, imported, imports) between domains;
    labels: domain -> the text its label shows (default: the name); buckets: catch-all domains (never a hub, outer
    ring, drawn hollow); members: accepted for render.py, unused (L2 is laid out by frontend/js/metro.js)."""
    names = sorted(loc)
    text = {n: station_text((labels or {}).get(n) or n) for n in names}
    bucket = {n for n in names if n in set(buckets)}
    if not names:
        return finish(dict(stations={}, hubs=[], edges=[], xn=[], stats=empty_stats(), rule=RULE, canvas=[width, height],
                           font_px=FONT_PX, center=[width / 2, height / 2], communities=0))
    w = import_weights(names, edges)
    G = sym_graph(names, w, loc)
    cid = communities(G)
    w_in = {n: sum(v for (a, b), v in w.items() if b == n) for n in names}
    w_out = {n: sum(v for (a, b), v in w.items() if a == n) for n in names}
    hubs = sorted((n for n in names if n not in bucket and w_in[n] > 0), key=lambda n: (-w_in[n], n))[:N_HUBS] if len(names) > 2 else []
    r = radii(G)
    cx, cy = width / 2, height / 2
    pos, tier = radial(G, hubs, cid, bucket, r, width, height)
    drawn = pick_edges(G)
    sector = sectors(pos, cid, hubs, cx, cy)
    outer = max([abs(pos[n][0] - cx) for n in names] + [1.0])
    geo = [edge_geometry(a, b, n, w, pos, cid, hubs, sector, (cx, cy), outer, drawn, r) for a, b, n in drawn]
    lab = place_labels(names, pos, r, hubs, text, (cx, cy), width, height)
    xn = pick_xn(geo, lab, pos, r)
    on = sum(e["imports"] for e in geo)
    total = sum(w.values())
    stations = {n: dict(x=r1(pos[n][0]), y=r1(pos[n][1]), r=r1(r[n]), w=r1(2 * r[n]), h=r1(2 * r[n]), hub=n in hubs,
                        bucket=n in bucket, comm=cid[n], color=cid[n] % N_COLORS, tier=tier.get(n, -1), loc=int(loc[n]),
                        imports_in=w_in[n], imports_out=w_out[n], label=lab[n]["label"], lead=lab[n]["lead"])
                for n in names}
    out = dict(stations=stations, hubs=hubs, rule=RULE, canvas=[width, height], font_px=FONT_PX, center=[r1(cx), r1(cy)],
               communities=len(set(cid.values())), edges=geo, xn=xn,
               stats=dict(imports_total=total, imports_on_lines=on, share_on_lines=round(on / total, 4) if total else 0.0,
                          edges_drawn=len(geo), links_total=G.number_of_edges()))
    return finish(out)


def finish(out: dict) -> dict:
    out["hash"] = layout_hash(out)
    return out


def layout_hash(out: dict) -> str:
    body = {k: v for k, v in out.items() if k != "hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]


def r1(v: float) -> float:
    return round(float(v) + 0.0, 1)


def empty_stats() -> dict:
    return dict(imports_total=0, imports_on_lines=0, share_on_lines=0.0, edges_drawn=0, links_total=0)


def station_text(s: str) -> str:
    """the label on at most 3 lines of <= LABEL_CHARS: 'cli/src: workflows, services +56' -> 'cli/src:' / 'workflows, services +56';
    cut with an ellipsis only when even that does not fit (the full name is in the tooltip)."""
    if len(s) <= LABEL_CHARS:
        return s
    m = re.match(r"^(.*?): (.+?) \+(\d+)$", s)   # 'nodes-base: ServiceNow, Trello +259' -> 'nodes-base: ServiceNow +260'
    if m and ", " in m[2]:
        items = m[2].split(", ")
        s = f"{m[1]}: {items[0]} +{int(m[3]) + len(items) - 1}"
        if len(s) <= LABEL_CHARS:
            return s
    head, _, tail = s.partition(": ")
    if tail and len(head) < LABEL_CHARS and len(tail) <= LABEL_CHARS + 4:
        return head + ":\n" + tail
    lines = wrap_label(s, LABEL_CHARS)
    return "\n".join(lines) if len(lines) > 1 else short(s)


def short(s: str, n: int = LABEL_CHARS) -> str:
    return s if len(s) <= n else s[:n - 1] + "…"


# ---------------------------------------------------------------- graph: weights, communities, rings

def import_weights(names: list[str], edges) -> dict[tuple[str, str], int]:
    known, w = set(names), {}
    for a, b, n in sorted((str(a), str(b), int(n)) for a, b, n in edges):
        if a != b and a in known and b in known and n > 0:
            w[(a, b)] = w.get((a, b), 0) + n
    return w


def sym_graph(names: list[str], w: dict, loc: dict) -> nx.Graph:
    G = nx.Graph()
    for n in names:
        G.add_node(n, loc=max(1, int(loc[n])))
    for (a, b), n in sorted(w.items()):
        x, y = min(a, b), max(a, b)
        G.add_edge(x, y, w=(G[x][y]["w"] if G.has_edge(x, y) else 0) + n)
    mx = max([d["w"] for _, _, d in G.edges(data=True)] + [1])
    for _, _, d in G.edges(data=True):
        d["wn"] = d["w"] / mx
    return G


def communities(G: nx.Graph) -> dict[str, int]:
    """Louvain (seed 7) on the import weights; numbered by size (LOC) then name; isolated domains alone."""
    comm = nx.community.louvain_communities(G, weight="w", seed=SEED) if G.number_of_edges() else [{n} for n in G]
    comm = sorted((sorted(c) for c in comm), key=lambda c: (-sum(G.nodes[x]["loc"] for x in c), c[0]))
    return {x: i for i, c in enumerate(comm) for x in c}


def radii(G: nx.Graph) -> dict[str, float]:
    s = {k: math.sqrt(G.nodes[k]["loc"]) for k in G}
    a, b = min(s.values()), max(s.values())
    return {k: R_MIN + (R_MAX - R_MIN) * (s[k] - a) / ((b - a) or 1) for k in sorted(G)}


def radial(G: nx.Graph, hubs: list[str], cid: dict, bucket: set, r: dict, width: float, height: float):
    """hubs at the centre +-HUB_DX px; the rest on rings by imports to the hubs, angles from a spring layout refined by
    circular barycentre, ordered by community with gaps; returns (positions, ring per domain)."""
    cx, cy = width / 2, height / 2
    pos = {h: [cx + (-HUB_DX if i == 0 else HUB_DX) * (len(hubs) > 1), cy] for i, h in enumerate(hubs)}
    rest = [k for k in sorted(G) if k not in hubs]
    if not rest:
        return pos, {}
    cpl = {k: sum(G[k][h]["w"] for h in hubs if G.has_edge(k, h)) for k in rest}
    order = sorted(rest, key=lambda k: (-cpl[k], k))
    nr = 2 if len(rest) <= 14 else 3
    rx_out, ry_out = width / 2 - LABEL_ROOM, height / 2 - 44
    frac = [0.66, 0.85, 1.0] if nr == 3 else [0.7, 1.0]
    tier = {k: min(nr - 1, i * nr // len(order)) for i, k in enumerate(order)}
    tier.update({k: nr - 1 for k in rest if k in bucket})
    spring = nx.spring_layout(G, weight="wn", seed=SEED, k=1.6 / math.sqrt(len(G)), iterations=300) if len(G) > 1 else {}
    sp = {k: [float(spring[k][0]), float(spring[k][1])] for k in sorted(spring)} if spring else {}
    mx = sum(p[0] for p in sp.values()) / len(sp) if sp else 0.0
    my = sum(p[1] for p in sp.values()) / len(sp) if sp else 0.0
    ang = {k: math.atan2(sp[k][1] - my, sp[k][0] - mx) if sp else 0.0 for k in rest}
    for _ in range(6):   # circular barycentre: each angle moves towards its neighbours' (weighted), keeping half its own
        new = {}
        for k in rest:
            sx, sy = 0.5 * math.cos(ang[k]), 0.5 * math.sin(ang[k])
            for n in sorted(G[k]):
                if n in ang:
                    wn = G[k][n]["wn"]
                    sx, sy = sx + wn * math.cos(ang[n]), sy + wn * math.sin(ang[n])
            new[k] = math.atan2(sy, sx)
        ang = new
    cang = {}
    for c in sorted({cid[k] for k in rest}):
        ms = [k for k in rest if cid[k] == c]
        cang[c] = math.atan2(sum(math.sin(ang[k]) for k in ms), sum(math.cos(ang[k]) for k in ms))
    seq = sorted(rest, key=lambda k: (round(cang[cid[k]], 9), round(ang[k], 9), k))
    slots = len(seq) + len(cang) * 0.8
    t, prev = -math.pi / 2, None
    for k in seq:
        if prev is not None and cid[k] != cid[prev]:
            t += 0.8 * 2 * math.pi / slots
        f = frac[tier[k]]
        pos[k] = [cx + f * rx_out * math.cos(t), cy + f * ry_out * math.sin(t)]
        t += 2 * math.pi / slots
        prev = k
    return declutter(pos, r, width, height), tier


def declutter(pos: dict, r: dict, width: float, height: float, pad: float = 20, it: int = 200, mx: float = 30,
              my: float = 26) -> dict:
    ks = sorted(pos)
    for _ in range(it):
        moved = False
        for i, a in enumerate(ks):
            for b in ks[i + 1:]:
                dx, dy = pos[b][0] - pos[a][0], pos[b][1] - pos[a][1]
                d = math.hypot(dx, dy) or 0.01
                need = SPREAD * (r[a] + r[b]) + pad   # the gap grows with the stations' size
                if d < need:
                    m, ux, uy = (need - d) / 2, dx / d, dy / d
                    pos[a][0] -= ux * m; pos[a][1] -= uy * m; pos[b][0] += ux * m; pos[b][1] += uy * m
                    moved = True
        for k in ks:
            pos[k][0] = min(max(pos[k][0], mx), width - mx)
            pos[k][1] = min(max(pos[k][1], my), height - my)
        if not moved:
            break
    return pos


# ---------------------------------------------------------------- lines: which, how wide, which curve

def pick_edges(G: nx.Graph) -> list[tuple[str, str, int]]:
    """each domain's 3 heaviest links, or the 25 heaviest overall when that set is larger; heaviest first."""
    es = sorted(((a, b, d["w"]) for a, b, d in G.edges(data=True)), key=lambda e: (-e[2], e[0], e[1]))
    top = {(a, b) for a, b, _ in es[:25]}
    per = set()
    for n in sorted(G):
        inc = sorted(((min(n, m), max(n, m), G[n][m]["w"]) for m in G[n]), key=lambda e: (-e[2], e[0], e[1]))
        per |= {(a, b) for a, b, _ in inc[:3]}
    keep = per if len(per) > len(top) else top
    return [e for e in es if (e[0], e[1]) in keep]


def line_width(n: int, lo: int, hi: int) -> float:
    a, b = math.sqrt(lo), math.sqrt(hi)
    return r1(WIDTH_MIN + (WIDTH_MAX - WIDTH_MIN) * (math.sqrt(n) - a) / ((b - a) or 1))


def sectors(pos: dict, cid: dict, hubs: list[str], cx: float, cy: float) -> dict[int, float]:
    out = {}
    for c in sorted({cid[k] for k in pos if k not in hubs}):
        ms = [k for k in sorted(pos) if cid[k] == c and k not in hubs]
        out[c] = math.atan2(sum(pos[k][1] - cy for k in ms) / len(ms), sum(pos[k][0] - cx for k in ms) / len(ms))
    return out


def ctrl_params(s, t, pts) -> tuple[list[float], list[float]]:
    """Cytoscape control points with `edge-distances: node-position`: p = s + w (t - s) + d n, n = (-uy, ux)."""
    vx, vy = t[0] - s[0], t[1] - s[1]
    L2 = vx * vx + vy * vy or 1.0
    L = math.sqrt(L2)
    nx_, ny_ = -vy / L, vx / L
    ws = [round(((p[0] - s[0]) * vx + (p[1] - s[1]) * vy) / L2, 4) for p in pts]
    ds = [r1((p[0] - s[0]) * nx_ + (p[1] - s[1]) * ny_) for p in pts]
    return ws, ds


def curve_points(s, t, ctrl, n: int = 24) -> list[tuple[float, float]]:
    """the curve as Cytoscape draws unbundled-bezier: quadratic pieces s -> c1 -> mid(c1, c2) -> c2 -> t, sampled."""
    knots = [tuple(s)] + [tuple((ctrl[i][j] + ctrl[i + 1][j]) / 2 for j in (0, 1)) for i in range(len(ctrl) - 1)] + [tuple(t)]
    out = []
    for i, c in enumerate(ctrl):
        a, b = knots[i], knots[i + 1]
        for k in range(n + 1):
            u = k / n
            out.append(tuple((1 - u) ** 2 * a[j] + 2 * u * (1 - u) * c[j] + u * u * b[j] for j in (0, 1)))
    return out


def avoid(p, q, ctrl: list, obstacles: list, clear: float = 6) -> list:
    """bend the curve around every station it passes within r + clear px of; when it stays stuck between stations, the
    same from the control points mirrored across the chord, then shifted 40/80/120 px either side; the first that hits
    nothing wins, else the one that hits least."""
    vx, vy = q[0] - p[0], q[1] - p[1]
    L2 = vx * vx + vy * vy or 1.0
    mirror = [[2 * (p[0] + ((c[0] - p[0]) * vx + (c[1] - p[1]) * vy) / L2 * vx) - c[0],
               2 * (p[1] + ((c[0] - p[0]) * vx + (c[1] - p[1]) * vy) / L2 * vy) - c[1]] for c in ctrl]
    L = math.sqrt(L2)
    wide = [[[c[0] - sg * D * vy / L, c[1] + sg * D * vx / L] for c in ctrl] for D in (40, 80, 120) for sg in (1, -1)]
    best = None
    for start in [ctrl, mirror] + wide:   # wider detours, either side, only when the closer ones stay stuck
        out = bend(p, q, start, obstacles, clear)
        pts = curve_points(p, q, out)
        miss = sum(max(0.0, rr + clear - min(math.hypot(x - ox, y - oy) for x, y in pts)) for ox, oy, rr in obstacles)
        if best is None or miss < best[0] - 1e-9:
            best = (miss, out)
        if miss == 0:
            break
    return best[1]


def bend(p, q, ctrl: list, obstacles: list, clear: float, it: int = 40) -> list:
    """each round the deepest hit pushes the control points (the nearest one 2x, the others 1x) away from that station."""
    ctrl = [list(c) for c in ctrl]
    vx, vy = q[0] - p[0], q[1] - p[1]
    L = math.hypot(vx, vy) or 1.0
    nx_, ny_ = -vy / L, vx / L
    for _ in range(it):
        pts = curve_points(p, q, ctrl)
        worst = None
        for ox, oy, rr in obstacles:
            i, d = min(((i, math.hypot(x - ox, y - oy)) for i, (x, y) in enumerate(pts)), key=lambda z: (z[1], z[0]))
            depth = rr + clear + 1 - d
            if depth > 0 and (worst is None or depth > worst[0]):
                worst = (depth, i, ox, oy)
        if worst is None:
            break
        depth, i, ox, oy = worst
        x, y = pts[i]
        dx, dy = x - ox, y - oy
        dn = math.hypot(dx, dy)
        if dn < 1:   # on the curve: go to the side of the chord the station is not on
            side = -1 if (ox - p[0]) * nx_ + (oy - p[1]) * ny_ > 0 else 1
            dx, dy, dn = side * nx_, side * ny_, 1.0
        near = min(len(ctrl) - 1, i * len(ctrl) // len(pts))
        for j, c in enumerate(ctrl):
            f = 2.0 if j == near else 1.0
            c[0] += dx / dn * depth * f
            c[1] += dy / dn * depth * f
    return ctrl


def edge_geometry(a: str, b: str, n: int, w: dict, pos: dict, cid: dict, hubs: list[str], sector: dict, c, outer: float,
                  drawn: list, r: dict | None = None) -> dict:
    """one drawn link: source = the side that imports more; quadratic curve inside a community (pulled 35% to the centre,
    15% at a hub), two control points via the sectors of the two communities across them (drawn grey, underneath)."""
    src, dst = (a, b) if w.get((a, b), 0) >= w.get((b, a), 0) else (b, a)
    p, q = pos[src], pos[dst]
    lo, hi = min(e[2] for e in drawn), max(e[2] for e in drawn)
    mx_, my_ = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
    same, at_hub = cid[a] == cid[b], a in hubs or b in hubs
    if not same and not at_hub:
        k1 = [c[0] + .35 * outer * math.cos(sector[cid[src]]), c[1] + .35 * outer * math.sin(sector[cid[src]])]
        k2 = [c[0] + .35 * outer * math.cos(sector[cid[dst]]), c[1] + .35 * outer * math.sin(sector[cid[dst]])]
        k1 = [.8 * k1[i] + .2 * (p[i] + (q[i] - p[i]) / 3) for i in (0, 1)]
        k2 = [.8 * k2[i] + .2 * (p[i] + 2 * (q[i] - p[i]) / 3) for i in (0, 1)]
        ctrl, kind = [k1, k2], "cross"
    else:
        f = .15 if at_hub else .35
        ctrl, kind = [[mx_ + (c[0] - mx_) * f, my_ + (c[1] - my_) * f]], ("hub" if at_hub else "intra")
    if r:   # never through a station that is not an endpoint
        ctrl = avoid(p, q, ctrl, [(pos[k][0], pos[k][1], r[k]) for k in sorted(pos) if k not in (src, dst)])
    if len(ctrl) == 2:
        m = [(p[i] + 3 * ctrl[0][i] + 3 * ctrl[1][i] + q[i]) / 8 for i in (0, 1)]
    else:
        m = [(p[i] + 2 * ctrl[0][i] + q[i]) / 4 for i in (0, 1)]
    ws, ds = ctrl_params(p, q, ctrl)
    return dict(id=f"{src}|{dst}", source=src, target=dst, imports=n, fwd=w.get((src, dst), 0), back=w.get((dst, src), 0),
                width=line_width(n, lo, hi), kind=kind, comm=cid[a] if same else -1,
                color=cid[a] % N_COLORS if same else -1, weights=ws, distances=ds, mid=[r1(m[0]), r1(m[1])],
                ctrl=[[r1(x), r1(y)] for x, y in ctrl])


# ---------------------------------------------------------------- labels on the ray, xN

def text_w(s: str, px: float = FONT_PX) -> float:
    return sum(0.36 if ch in "ilj.,:;|! " else 0.78 if ch in "mwMW@" else 0.6 for ch in s) * px


def rect_hit(a, b) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def circ_rect(c, rr: float, b) -> bool:
    x, y = min(max(c[0], b[0]), b[2]), min(max(c[1], b[1]), b[3])
    return (x - c[0]) ** 2 + (y - c[1]) ** 2 < rr ** 2


def place_labels(names: list[str], pos: dict, r: dict, hubs: list[str], text: dict, c, width: float, height: float) -> dict:
    """label on the station's ray from the centre (hubs: left/right, else up/down), sliding outward 4 px at a time
    until it hits no label and no station; a label moved more than 12 px gets a leader line."""
    cx, cy = c
    boxes, out = [], {}
    sq = {n: (pos[n][0] - r[n] - 2, pos[n][1] - r[n] - 2, pos[n][0] + r[n] + 2, pos[n][1] + r[n] + 2) for n in names}
    for k in sorted(names, key=lambda k: (k not in hubs, -r[k], k)):
        s = text[k]
        w, h = max(text_w(t) for t in s.split("\n")) + 8, FONT_PX * 1.2 * (s.count("\n") + 1) + 6
        x, y = pos[k]
        th0 = math.atan2(y - cy, x - cx) if math.hypot(x - cx, y - cy) > 1 else -math.pi / 2
        best = None
        for dth in ((0, -math.pi / 2 - th0, math.pi / 2 - th0) if k in hubs else (0, 0.3, -0.3, 0.6, -0.6, 1.0, -1.0)):
            th = th0 + dth
            co, sn = math.cos(th), math.sin(th)
            for d, nud in [(d, u) for d in range(0, 68, 4) for u in ((0, -6, 6, -12, 12) if k in hubs and abs(co) > .25 else (0,))]:
                ax, ay = x + (r[k] + 5 + d) * co, y + (r[k] + 5 + d) * sn
                ha = "right" if co > .25 else "left" if co < -.25 else "center"
                va = "center" if abs(co) > .25 else "bottom" if sn > 0 else "top"
                bx = ax if ha == "right" else ax - w if ha == "left" else ax - w / 2
                by = (ay - h / 2 if va == "center" else ay if va == "bottom" else ay - h) + nud   # hubs: a small nudge first
                bx, by = min(max(bx, 2), width - 2 - w), min(max(by, 2), height - 2 - h)
                b = (bx, by, bx + w, by + h)
                pen = sum(rect_hit(b, o) for o in boxes) + circ_rect(pos[k], r[k] + 2, b) + sum(rect_hit(b, sq[n]) for n in names if n != k)
                score = pen * 1000 + d + abs(nud) + min(abs(dth), 1) * 40
                if best is None or score < best[0]:
                    best = (score, b, d, th, (ax, ay), ha, va)
                if pen == 0:
                    break
            if best[0] < 1000 and (best[2] <= 24 or k in hubs):
                break
        _, b, d, th, a, ha, va = best
        boxes.append(b)
        mx = b[0] - (x + r[k]) if ha == "right" else b[2] - (x - r[k]) if ha == "left" else (b[0] + b[2]) / 2 - x
        my = (b[1] + b[3]) / 2 - y if va == "center" else b[1] - (y + r[k]) if va == "bottom" else b[3] - (y - r[k])
        lead = [r1(x + (r[k] + 2) * math.cos(th)), r1(y + (r[k] + 2) * math.sin(th)), r1(a[0]), r1(a[1])] if d > 12 else None
        out[k] = dict(label=dict(text=s, halign=ha, valign=va, mx=r1(mx), my=r1(my), box=[r1(v) for v in b]), lead=lead)
    return out


def pick_xn(geo: list[dict], lab: dict, pos: dict, r: dict) -> list[str]:
    """xN on the XN_TOP heaviest lines, only where the pill hits no label, no station and no other pill."""
    taken = [tuple(v["label"]["box"]) for v in lab.values()]
    out = []
    for e in sorted(geo, key=lambda e: (-e["imports"], e["id"]))[:XN_TOP]:
        m, w = e["mid"], text_w(f"×{e['imports']:,}", 13) + 10
        b = (m[0] - w / 2, m[1] - 9, m[0] + w / 2, m[1] + 9)
        if any(rect_hit(b, o) for o in taken) or any(rect_hit(b, (pos[k][0] - r[k] - 3, pos[k][1] - r[k] - 3, pos[k][0] + r[k] + 3, pos[k][1] + r[k] + 3)) for k in pos):
            continue
        taken.append(b)
        out.append(e["id"])
    return out


# ---------------------------------------------------------------- kept for render.py (domain label lengths)

def grid_shape(n: int, width: float, height: float) -> dict:
    return dict(n=n, width=width, height=height)


def max_label_chars(grid: dict) -> int:
    return LABEL_CHARS


def wrap_label(name: str, max_chars: int) -> list[str]:
    """One line if it fits; else the name cut after ' · ', '/', '-' or ' ' and packed greedily into at most 3 lines of
    <= max_chars (never broken inside a word: a word longer than a line keeps its own line)."""
    if len(name) <= max_chars:
        return [name]
    tokens, cur, k = [], "", 0
    while k < len(name):
        for sep in (" · ", "/", "-", " "):
            if name.startswith(sep, k):
                tokens.append(cur + sep)
                cur, k = "", k + len(sep)
                break
        else:
            cur, k = cur + name[k], k + 1
    if cur:
        tokens.append(cur)
    lines = [""]
    for t in tokens:
        if lines[-1] and len((lines[-1] + t).strip()) > max_chars:
            lines.append("")
        lines[-1] += t
    lines = [ln.strip() for ln in lines if ln.strip()]
    return lines if len(lines) <= 3 else [name]
