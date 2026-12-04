"""Feste Anordnung der Wolke: berechnet aus graph.json die Lage jedes Bereichs und jeder Notiz.

Rein und gleichbleibend: kein Zufall, keine Datei, keine Uhr. Gleiche Landkarte ergibt immer dieselbe
layout.json, egal in welcher Reihenfolge die Notizen eingelesen wurden. Die Werte entsprechen der Skizze
(docs/skizzen/stufe-3-wolke.html).
"""
import hashlib
import math

VERSION = 2
CENTER_MIN = 50     # kleinster Radius der Tresor-Wolke in der Mitte (etwa ein Bereich mit 8 Notizen)
CENTER_GROW = 1.2   # die Tresor-Wolke wird wie ein Bereich nach ihren Notizen bemessen, etwas hervorgehoben
CENTER_CLEAR = 1.35  # so weit reicht das Leuchten der Mitte (je Radius); dahinter beginnt der Ring
NEIGHBOUR_CLEAR = 1.3  # so weit reicht der Nebel eines Bereichs zur Mitte hin (je gestrecktem Radius)
K = 16              # Radius je Bereich: K * sqrt(Anzahl) + R_PAD
R_PAD = 10
GAP = 10            # Abstand zwischen Bereichen im Ring
SPACE = 1.08        # Platzbedarf eines Bereichs im Ring je Radius
STRETCH_T = 1.3     # Nebel längs des Rings (tangential) gestreckt
STRETCH_R = 1.15    # Nebel in Richtung Mitte (radial) gestreckt
OUT_SHIFT = 22      # jeder zweite Bereich weiter außen …
IN_SHIFT = 8        # … die übrigen etwas innen
JITTER = 8          # Zittern der Punkte (Spannweite vor dem Strecken)
COLORS = 12
GOLDEN = math.pi * (3 - math.sqrt(5))
SHAPES = ("ring", "band", "brain", "constellation")
BASE_N = 600        # Band und Gehirn haben bei so vielen Notizen ihre Grundgröße; sie wachsen mit der Wurzel


def _r(x: float) -> float:
    return round(x, 2) + 0.0  # + 0.0 macht aus -0.0 eine 0.0


def _jitter(note_id: str):
    """Kleine feste Verschiebung aus einem Hash der Notiz-id, je Achse in [-JITTER/2, JITTER/2]."""
    h = hashlib.blake2b(note_id.encode("utf-8"), digest_size=4).digest()
    return ((h[0] * 256 + h[1]) / 65535 - 0.5) * JITTER, ((h[2] * 256 + h[3]) / 65535 - 0.5) * JITTER


def ring_order(clusters: list) -> list:
    """Nach Größe absteigend (Gleichstand: id), dann abwechselnd größter und kleinster."""
    by_size = sorted(clusters, key=lambda c: (-c["count"], c["id"]))
    order, lo, hi = [], 0, len(by_size) - 1
    while lo <= hi:
        order.append(by_size[lo])
        lo += 1
        if lo <= hi:
            order.append(by_size[hi])
            hi -= 1
    return order


def compute_layout(graph: dict, shape: str = "ring") -> dict:
    """Der Tresor selbst ist die große Wolke in der Mitte (Bereich "", dort liegen die Notizen direkt im
    Tresor bzw. ohne Tag). Die Bereiche umkreisen sie im Ring.

    shape wählt die Form der Wolke (Einstellungen → Darstellung): "ring" (Standard, wird als layout.json
    gespeichert), "band" (Nebelband), "brain" (Gehirn) oder "constellation" (Sternbilder). Alle Formen sind
    fest berechnet; die Tresor-Mitte liegt immer bei (0, 0)."""
    if shape not in SHAPES:
        shape = "ring"
    clusters = [c for c in graph.get("clusters", []) if c.get("count", 0) > 0]
    if not clusters:
        out = {"version": VERSION, "center_r": CENTER_MIN, "clusters": [], "nodes": []}
        if shape != "ring":
            out["shape"] = shape
        return out
    if shape == "band":
        return _band(graph, clusters)
    if shape == "brain":
        return _brain(graph, clusters)

    root = next((c for c in clusters if c["id"] == ""), None)
    if root is None:
        root = {"id": "", "label": (graph.get("vault") or {}).get("name") or "Tresor", "count": 0}
    others = [c for c in clusters if c["id"] != ""]

    radius = {c["id"]: K * math.sqrt(c["count"]) + R_PAD for c in others}
    max_r = max(radius.values(), default=0.0)
    center_r = max(CENTER_MIN, (K * math.sqrt(root["count"]) + R_PAD) * CENTER_GROW)
    radius[""] = center_r
    color = {c["id"]: k % COLORS for k, c in enumerate(sorted(others, key=lambda c: (-c["count"], c["id"])))}
    color[""] = -1
    order = ring_order(others)
    circ = sum(2 * radius[c["id"]] * SPACE + GAP for c in order)
    angles, acc = [], 0.0
    for c in order:
        r = radius[c["id"]]
        angles.append((acc + r * SPACE + GAP / 2) / circ * 2 * math.pi - math.pi / 2)
        acc += 2 * r * SPACE + GAP
    # innerster Bereich (Ring - IN_SHIFT, nach innen gestreckt, samt Nebelrand) bleibt GAP vor dem Leuchten der Mitte
    ring = max(circ / (2 * math.pi), center_r * CENTER_CLEAR + GAP + max_r * STRETCH_R * NEIGHBOUR_CLEAR + IN_SHIFT)
    if len(order) > 1:
        # Die Sehne ist kürzer als der Bogen: Ring so weit vergrößern, dass Nachbarn sich nicht überlappen.
        # Abstand zweier Punkte mit Radius >= ring - IN_SHIFT und Winkel t <= π ist >= 2 (ring - IN_SHIFT) sin(t/2).
        for j in range(len(order)):
            k = (j + 1) % len(order)
            t = (angles[k] - angles[j]) % (2 * math.pi)
            need = (radius[order[j]["id"]] + radius[order[k]["id"]]) * SPACE
            ring = max(ring, need / (2 * math.sin(min(t, 2 * math.pi - t) / 2)) + IN_SHIFT)

    place = {"": (0.0, 0.0, -math.pi / 2)}
    for j, c in enumerate(order):
        a = angles[j]
        rr = ring + (OUT_SHIFT if j % 2 else -IN_SHIFT)
        place[c["id"]] = (math.cos(a) * rr, math.sin(a) * rr, a)

    members: dict = {}
    for n in graph.get("nodes", []):
        members.setdefault(n["cluster"], []).append(n)

    nodes = []
    for c in clusters:
        cid = c["id"]
        if cid == "":
            continue
        cx, cy, a = place[cid]
        r = radius[cid]
        ca, sa = math.cos(a), math.sin(a)
        group = sorted(members.get(cid, []), key=lambda n: (-n.get("in", 0), n["id"]))
        count = len(group)
        subs = _clumps(cid, r) if shape == "constellation" else None
        for i, n in enumerate(group):
            if subs:
                lx, ly = _clump_point(n["id"], i, count, r, subs)
            else:
                rad = (r - R_PAD) * math.sqrt((i + 0.5) / count)
                th = i * GOLDEN + a
                jx, jy = _jitter(n["id"])
                lx, ly = math.cos(th) * rad + jx, math.sin(th) * rad + jy
            # lx längs des Rings (Tangente), ly in Richtung Mitte (Radius)
            x = cx - sa * lx * STRETCH_T + ca * ly * STRETCH_R
            y = cy + ca * lx * STRETCH_T + sa * ly * STRETCH_R
            nodes.append({"id": n["id"], "x": _r(x), "y": _r(y), "s": _r(1 + math.sqrt(n.get("in", 0)) * 0.5)})
    # Mitte: Sonnenblume ungestreckt im Kreis, Zittern innerhalb des Rands
    group = sorted(members.get("", []), key=lambda n: (-n.get("in", 0), n["id"]))
    inner = center_r - R_PAD - JITTER
    for i, n in enumerate(group):
        if shape == "constellation":  # locker gestreut statt Sonnenblume, Zittern bleibt im Rand
            rad = (inner + JITTER / 2) * math.sqrt(_u(n["id"], "r"))
            th = _u(n["id"], "a") * 2 * math.pi
            jx = jy = 0.0
        else:
            rad = inner * math.sqrt((i + 0.5) / len(group))
            th = i * GOLDEN - math.pi / 2
            jx, jy = _jitter(n["id"])
        nodes.append({"id": n["id"], "x": _r(math.cos(th) * rad + jx), "y": _r(math.sin(th) * rad + jy),
                      "s": _r(1 + math.sqrt(n.get("in", 0)) * 0.5)})
    nodes.sort(key=lambda n: n["id"])

    out_clusters = []
    for c in sorted(others + [root], key=lambda c: c["id"]):
        cx, cy, a = place[c["id"]]
        out_clusters.append({
            "id": c["id"], "label": c.get("label", c["id"]), "count": c["count"],
            "x": _r(cx), "y": _r(cy), "r": _r(radius[c["id"]]), "angle": round(a, 4) + 0.0,
            "color": color[c["id"]], "center": c["id"] == "",
        })
    out = {"version": VERSION, "center_r": _r(center_r), "clusters": out_clusters, "nodes": nodes}
    if shape != "ring":
        out["shape"] = shape
    return out


# --- Weitere Formen (Einstellungen → Darstellung → Form der Wolke) --------------------------------------
# Zufall nur über Hashes der Kennungen: gleiche Landkarte ergibt immer dasselbe Bild.

def _u(text: str, salt: str) -> float:
    """Feste Zahl in [0, 1) aus Kennung und Zweck."""
    h = hashlib.blake2b((salt + "\x00" + text).encode("utf-8"), digest_size=6).digest()
    return int.from_bytes(h, "big") / 2 ** 48


def _gauss(text: str, salt: str) -> float:
    """Feste, normalverteilte Zahl (Box-Muller), auf ±3 begrenzt."""
    u, v = max(_u(text, salt + "1"), 1e-9), _u(text, salt + "2")
    return max(-3.0, min(3.0, math.sqrt(-2 * math.log(u)) * math.cos(2 * math.pi * v)))


def _clumps(cid: str, r: float) -> list:
    """Sternbilder: 2 bis 4 Teilhaufen je Bereich (Mittelpunkte im gestreckten Kreis des Bereichs)."""
    k = 2 + int(_u(cid, "teile") * 3)
    out = []
    for j in range(k):
        a, d = _u(cid, f"ta{j}") * 2 * math.pi, (r - R_PAD) * (0.2 + _u(cid, f"td{j}") * 0.4)
        out.append((math.cos(a) * d, math.sin(a) * d))
    return out


def _clump_point(nid: str, i: int, count: int, r: float, subs: list):
    """Lage einer Notiz im Teilhaufen; die meistverlinkten liegen dicht am Haufenkern. Bleibt im Kreis r."""
    sx, sy = subs[i % len(subs)]
    spread = (r - R_PAD) * (0.15 + 0.35 * i / max(1, count))
    lx, ly = sx + _gauss(nid, "cx") * spread, sy + _gauss(nid, "cy") * spread
    d, lim = math.hypot(lx, ly), r - R_PAD / 2
    if d > lim:
        q = lim * (0.8 + 0.2 * _u(nid, "rand")) / d
        lx, ly = lx * q, ly * q
    return lx, ly


def _split(graph: dict, clusters: list):
    root = next((c for c in clusters if c["id"] == ""), None)
    if root is None:
        root = {"id": "", "label": (graph.get("vault") or {}).get("name") or "Tresor", "count": 0}
    others = [c for c in clusters if c["id"] != ""]
    members: dict = {}
    for n in graph.get("nodes", []):
        members.setdefault(n["cluster"], []).append(n)
    for v in members.values():
        v.sort(key=lambda n: (-n.get("in", 0), n["id"]))
    color = {c["id"]: k % COLORS for k, c in enumerate(sorted(others, key=lambda c: (-c["count"], c["id"])))}
    color[""] = -1
    return root, others, members, color


def _size(n: int) -> float:
    return 1 + math.sqrt(n) * 0.5


def _free_result(shape, root, others, members, color, pos, labels, center_r, extra) -> dict:
    """Ergebnis für Formen ohne Ring: Bereich = Schwerpunkt seiner Notizen, r = Streuung."""
    nodes = []
    out_clusters = []
    for c in sorted(others + [root], key=lambda c: c["id"]):
        cid = c["id"]
        group = members.get(cid, [])
        for n in group:
            x, y = pos[n["id"]]
            nodes.append({"id": n["id"], "x": _r(x), "y": _r(y), "s": _r(_size(n.get("in", 0)))})
        if cid == "":
            cx = cy = 0.0
            r = center_r
        elif group:
            cx = sum(pos[n["id"]][0] for n in group) / len(group)
            cy = sum(pos[n["id"]][1] for n in group) / len(group)
            r = max(R_PAD * 2, 1.3 * math.sqrt(sum((pos[n["id"]][0] - cx) ** 2 + (pos[n["id"]][1] - cy) ** 2
                                                   for n in group) / len(group)))
        else:
            cx = cy = 0.0
            r = R_PAD * 2
        item = {"id": cid, "label": c.get("label", cid), "count": c["count"], "x": _r(cx), "y": _r(cy), "r": _r(r),
                "angle": round(math.atan2(cy, cx), 4) + 0.0 if cid else -1.5708, "color": color[cid],
                "center": cid == ""}
        if cid in labels:
            item["lx"], item["ly"] = _r(labels[cid][0]), _r(labels[cid][1])
        out_clusters.append(item)
    nodes.sort(key=lambda n: n["id"])
    out = {"version": VERSION, "shape": shape, "center_r": _r(center_r), "clusters": out_clusters, "nodes": nodes}
    out.update(extra)
    return out


def _band(graph: dict, clusters: list) -> dict:
    """Nebelband: geschwungenes Band wie eine Milchstraße. Bereiche reihen sich entlang (ring_order),
    Fasern quer zum Band, der Tresor ist der helle Kern am oberen Ende."""
    root, others, members, color = _split(graph, clusters)
    total = sum(len(v) for v in members.values())
    f = max(0.45, math.sqrt(max(total, 1) / BASE_N))
    P = [(-520 * f, 330 * f), (-120 * f, 260 * f), (60 * f, -260 * f), (430 * f, -330 * f)]

    def curve(t):
        u = 1 - t
        return tuple(u * u * u * P[0][k] + 3 * u * u * t * P[1][k] + 3 * u * t * t * P[2][k] + t * t * t * P[3][k]
                     for k in (0, 1))

    def normal(t):
        a, b = curve(max(0.0, t - 0.002)), curve(min(1.0, t + 0.002))
        dx, dy = b[0] - a[0], b[1] - a[1]
        d = math.hypot(dx, dy) or 1.0
        return -dy / d, dx / d

    width = lambda t: (44 + 70 * math.sin(math.pi * t)) * f
    order = ring_order(others)
    tot = sum(c["count"] for c in order) or 1
    pos, labels, acc = {}, {}, 0
    for j, c in enumerate(order):
        cid, group = c["id"], members.get(c["id"], [])
        t0, t1 = 0.04 + acc / tot * 0.82, 0.04 + (acc + c["count"]) / tot * 0.82
        acc += c["count"]
        for i, n in enumerate(group):
            hub = i / max(1, len(group))
            t = t0 + (t1 - t0) * (0.5 + (_u(n["id"], "t") - 0.5) * (0.35 + hub * 0.75))
            (bx, by), (nx, ny), w = curve(t), normal(t), width(t)
            fiber = math.sin(t * 46 + j) * w * 0.35 + math.sin(t * 113) * w * 0.12
            off = fiber + _gauss(n["id"], "quer") * w * (0.25 + hub * 0.4)
            along = _gauss(n["id"], "laengs") * 8 * f
            pos[n["id"]] = (bx + nx * off + ny * along, by + ny * off - nx * along)
        tm = (t0 + t1) / 2
        (bx, by), (nx, ny), w = curve(tm), normal(tm), width(tm)
        side = 1 if j % 2 else -1
        labels[cid] = (bx + nx * side * (w + 20 * f + 14), by + ny * side * (w + 20 * f + 14))
    core = curve(0.97)
    group = members.get("", [])
    spread = (12 + 50) * f
    center_r = CENTER_MIN
    for i, n in enumerate(group):
        s = (12 * f + 50 * f * math.sqrt((i + 0.5) / len(group)))
        a = _u(n["id"], "kern") * 2 * math.pi
        pos[n["id"]] = (core[0] + math.cos(a) * s * 1.15, core[1] + math.sin(a) * s * 0.9)
        center_r = max(center_r, s * 1.15 + R_PAD)
    if group:
        center_r = max(center_r, spread * 0.6)
    # Kern in den Ursprung legen (dort zeichnet die Oberfläche Leuchten und Satelliten)
    pos = {k: (x - core[0], y - core[1]) for k, (x, y) in pos.items()}
    labels = {k: (x - core[0], y - core[1]) for k, (x, y) in labels.items()}
    return _free_result("band", root, others, members, color, pos, labels, center_r, {})


def _halton(i: int, b: int) -> float:
    f, r = 1.0, 0.0
    while i > 0:
        f /= b
        r += f * (i % b)
        i //= b
    return r


def _inside(poly: list, x: float, y: float) -> bool:
    hit = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            hit = not hit
        j = i
    return hit


def brain_outline() -> list:
    """Umriss in Grundgröße (Seitenansicht, Stirn links): Großhirn, Kleinhirn, Hirnstamm als Vielecke."""
    cer = []
    for k in range(72):
        th = k / 72 * 2 * math.pi
        x, y = math.cos(th) * 310, math.sin(th) * 215 - 30
        if y > 70:
            y = 70 + (y - 70) * 0.32
        b = 1 + 0.025 * math.sin(th * 11) + 0.015 * math.sin(th * 23)
        x, y = x * b, (y + 30) * b - 30
        if x < -150 and y > 0:
            y *= 0.85
        cer.append((x, y))
    cbl = []
    for k in range(36):
        th = k / 36 * 2 * math.pi
        ex, ey = math.cos(th) * 105, math.sin(th) * 58
        ca, sa = math.cos(-0.12), math.sin(-0.12)
        cbl.append((150 + ex * ca - ey * sa, 128 + ex * sa + ey * ca))
    stem = [(30, 96), (95, 96), (118, 250), (95, 258), (72, 250)]
    return [cer, cbl, stem]


BRAIN_CORE = (-30.0, -10.0)  # dort glüht der Tresor (Grundgröße)


def _brain(graph: dict, clusters: list) -> dict:
    """Gehirn: alle Notizen füllen eine Gehirn-Silhouette gleichmäßig (Halton-Folge, kein Zufall). Der Tresor
    glüht innen, die Bereiche sind Felder (Sektoren um den Kern), die meistverlinkten Notizen in ihrer Mitte."""
    root, others, members, color = _split(graph, clusters)
    total = sum(len(v) for v in members.values())
    f = max(0.55, math.sqrt(max(total, 1) / BASE_N))
    polys = [[(x * f, y * f) for x, y in p] for p in brain_outline()]
    boxes = [(min(x for x, _ in p), min(y for _, y in p), max(x for x, _ in p), max(y for _, y in p)) for p in polys]
    x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
    pts, i = [], 1
    while len(pts) < total and i < total * 6 + 1000:
        x, y = x0 + _halton(i, 2) * (x1 - x0), y0 + _halton(i, 3) * (y1 - y0)
        i += 1
        if any(b[0] <= x <= b[2] and b[1] <= y <= b[3] and _inside(p, x, y) for p, b in zip(polys, boxes)):
            pts.append((x, y))
    while len(pts) < total:  # kommt praktisch nicht vor; dann eben am Kern
        pts.append((BRAIN_CORE[0] * f, BRAIN_CORE[1] * f))
    cx0, cy0 = BRAIN_CORE[0] * f, BRAIN_CORE[1] * f
    pts.sort(key=lambda p: (math.hypot(p[0] - cx0, p[1] - cy0), p[0], p[1]))
    pos, labels = {}, {}
    group = members.get("", [])
    for n, p in zip(group, pts):
        pos[n["id"]] = p
    center_r = max([CENTER_MIN * 0.6] + [math.hypot(p[0] - cx0, p[1] - cy0) + R_PAD for p in pts[:len(group)]])
    rest = sorted(pts[len(group):], key=lambda p: (math.atan2(p[1] - cy0, p[0] - cx0), p[0], p[1]))
    k = 0
    rx, ry = (x1 - x0) / 2, (y1 - y0) / 2
    for c in ring_order(others):
        grp = members.get(c["id"], [])
        part = rest[k:k + len(grp)]
        k += len(grp)
        if not part:
            continue
        mx, my = sum(p[0] for p in part) / len(part), sum(p[1] for p in part) / len(part)
        part.sort(key=lambda p: (math.hypot(p[0] - mx, p[1] - my), p[0], p[1]))
        for n, p in zip(grp, part):
            pos[n["id"]] = p
        a = math.atan2(my - cy0, mx - cx0)
        labels[c["id"]] = (cx0 + math.cos(a) * (rx * 1.1 + 30), cy0 + math.sin(a) * (ry * 1.15 + 24))
    shift = lambda p: (p[0] - cx0, p[1] - cy0)
    pos = {key: shift(p) for key, p in pos.items()}
    labels = {key: shift(p) for key, p in labels.items()}
    outline = [[[_r(x - cx0), _r(y - cy0)] for x, y in p] for p in polys]
    far = max(math.hypot(x, y) for p in outline for x, y in p)
    low = max([y1 - cy0 + 22] + [y + 26 for _, y in labels.values()])  # Tresor-Name unter Umriss und Namen
    extra = {"outline": outline, "sat_r": _r(far + 24 * f), "name_y": _r(low)}
    return _free_result("brain", root, others, members, color, pos, labels, center_r, extra)
