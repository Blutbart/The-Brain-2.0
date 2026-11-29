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


def compute_layout(graph: dict) -> dict:
    """Der Tresor selbst ist die große Wolke in der Mitte (Bereich "", dort liegen die Notizen direkt im
    Tresor bzw. ohne Tag). Die Bereiche umkreisen sie im Ring."""
    clusters = [c for c in graph.get("clusters", []) if c.get("count", 0) > 0]
    if not clusters:
        return {"version": VERSION, "center_r": CENTER_MIN, "clusters": [], "nodes": []}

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
        for i, n in enumerate(group):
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
    return {"version": VERSION, "center_r": _r(center_r), "clusters": out_clusters, "nodes": nodes}
