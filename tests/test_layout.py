import json
import math
import random
import tempfile
import unittest
from pathlib import Path

from tests.helpers import make_vault
from thebrain.config import add_vault, vault_data_dir
from thebrain.indexer import run_index
from thebrain.layout import (SHAPES, _inside, CENTER_CLEAR, CENTER_GROW, CENTER_MIN, GAP, K, NEIGHBOUR_CLEAR, R_PAD, STRETCH_R,
                             STRETCH_T, VERSION, compute_layout, ring_order)


def make_graph(sizes: dict, seed: int = 1) -> dict:
    """Landkarte wie graph.json: sizes = {Bereichs-id: Anzahl}. Rückverweise fest aus seed."""
    rnd = random.Random(seed)
    nodes = []
    for cid, n in sizes.items():
        for k in range(n):
            nid = f"{cid}/n{k:05d}" if cid else f"n{k:05d}"
            nodes.append({"id": nid, "title": nid, "cluster": cid, "in": int(rnd.random() ** 3 * 30)})
    clusters = [{"id": cid, "label": cid or "Mein Tresor", "count": n} for cid, n in sorted(sizes.items())]
    return {"version": 1, "vault": {"id": "v1", "name": "Mein Tresor"}, "clusters": clusters, "nodes": nodes}


def dist(a, b):
    return math.hypot(a["x"] - b["x"], a["y"] - b["y"])


def ring(lay):
    return [c for c in lay["clusters"] if not c["center"]]


def center(lay):
    found = [c for c in lay["clusters"] if c["center"]]
    assert len(found) == 1, found
    return found[0]


class LayoutTests(unittest.TestCase):
    def test_layout_deterministic_and_order_independent(self):
        g = make_graph({"a": 30, "b": 5, "c": 12, "": 3})
        first = compute_layout(g)
        shuffled = json.loads(json.dumps(g))
        random.Random(7).shuffle(shuffled["nodes"])
        shuffled["clusters"].reverse()
        self.assertEqual(json.dumps(compute_layout(shuffled), sort_keys=True), json.dumps(first, sort_keys=True))
        self.assertEqual(compute_layout(g), first)
        self.assertEqual(set(first), {"version", "center_r", "clusters", "nodes"})
        self.assertEqual(set(first["clusters"][0]), {"id", "label", "count", "x", "y", "r", "angle", "color", "center"})
        self.assertEqual(set(first["nodes"][0]), {"id", "x", "y", "s"})
        for n in first["nodes"]:
            self.assertEqual(n["x"], round(n["x"], 2))

    def test_ring_order_big_small_alternating(self):
        cl = [{"id": i, "count": n} for i, n in zip("abcdef", [5, 50, 1, 20, 5, 9])]
        self.assertEqual([c["id"] for c in ring_order(cl)], ["b", "c", "d", "e", "f", "a"])

    def test_clusters_do_not_overlap(self):
        rnd = random.Random(3)
        cases = [{"a": 10000, "b": 1}, {"a": 1, "b": 1, "c": 1}, {"x": 400}]
        for _ in range(60):
            k = rnd.randint(2, 45)
            cases.append({f"c{i}": max(1, int(rnd.random() ** 4 * 800)) for i in range(k)})
        for sizes in cases:
            lay = compute_layout(make_graph(sizes))
            by_id = {c["id"]: c for c in ring(lay)}
            order = [by_id[c["id"]] for c in ring_order(ring(lay))]
            mid = center(lay)
            for c in order:  # kein Bereich (samt Nebelrand) ragt in die Tresor-Wolke samt Leuchten
                self.assertGreaterEqual(math.hypot(c["x"], c["y"]) - c["r"] * STRETCH_R * NEIGHBOUR_CLEAR + 0.02,
                                        mid["r"] * CENTER_CLEAR + GAP, sizes)
            if len(order) < 2:
                continue
            for j in range(len(order)):
                a, b = order[j], order[(j + 1) % len(order)]
                if a is b:
                    continue
                self.assertGreaterEqual(dist(a, b) + 0.02, (a["r"] + b["r"]) * 1.08, sizes)

    def test_nodes_inside_their_cloud(self):
        g = make_graph({"a": 200, "b": 3, "c": 40, "": 1})
        lay = compute_layout(g)
        by_id = {c["id"]: c for c in lay["clusters"]}
        cl_of = {n["id"]: n["cluster"] for n in g["nodes"]}
        self.assertEqual(len(lay["nodes"]), len(g["nodes"]))
        for n in lay["nodes"]:
            c = by_id[cl_of[n["id"]]]
            self.assertLessEqual(dist(n, c), c["r"] * STRETCH_T, n["id"])

    def test_most_linked_closest_to_center(self):
        g = make_graph({"a": 300})
        g["nodes"][137]["in"] = 999
        lay = compute_layout(g)
        c = ring(lay)[0]
        pos = {n["id"]: n for n in lay["nodes"]}
        ranked = sorted(g["nodes"], key=lambda n: (-n["in"], n["id"]))
        top = pos[ranked[0]["id"]]
        self.assertEqual(ranked[0]["id"], g["nodes"][137]["id"])
        outer = min(dist(pos[n["id"]], c) for n in ranked[len(ranked) // 2:])
        self.assertLess(dist(top, c), outer)
        self.assertLess(dist(top, c), c["r"] * 0.25)
        self.assertGreater(top["s"], max(pos[n["id"]]["s"] for n in ranked[1:]))

    def test_empty_graph(self):
        self.assertEqual(compute_layout({"clusters": [], "nodes": []}),
                         {"version": VERSION, "center_r": CENTER_MIN, "clusters": [], "nodes": []})
        self.assertEqual(compute_layout({})["nodes"], [])

    def test_single_note(self):
        lay = compute_layout(make_graph({"a": 1}))
        self.assertEqual(len(ring(lay)), 1)
        self.assertEqual(len(lay["nodes"]), 1)
        c, n = ring(lay)[0], lay["nodes"][0]
        self.assertEqual((c["count"], c["color"]), (1, 0))
        self.assertLessEqual(dist(n, c), c["r"] * STRETCH_T)

    def test_root_cluster_only(self):
        lay = compute_layout(make_graph({"": 7}))
        self.assertEqual([(c["id"], c["label"], c["count"], c["center"]) for c in lay["clusters"]],
                         [("", "Mein Tresor", 7, True)])
        self.assertEqual(len(lay["nodes"]), 7)

    def test_vault_is_the_center_cloud(self):
        g = make_graph({"": 30, "Projekte": 120, "Archiv": 400, "Inbox": 4})
        lay = compute_layout(g)
        mid = center(lay)
        self.assertEqual((mid["id"], mid["label"], mid["count"], mid["x"], mid["y"]), ("", "Mein Tresor", 30, 0, 0))
        self.assertEqual(lay["center_r"], mid["r"])
        # Größe nach eigener Notizzahl wie jeder Bereich, etwas hervorgehoben, nicht nach den Nachbarn
        self.assertAlmostEqual(mid["r"], max(CENTER_MIN, (K * math.sqrt(30) + R_PAD) * CENTER_GROW), places=1)
        self.assertLess(mid["r"], max(c["r"] for c in ring(lay)))
        # Notizen direkt im Tresor liegen in der Mitte, ungestreckt im Kreis
        root_ids = {n["id"] for n in g["nodes"] if n["cluster"] == ""}
        for n in lay["nodes"]:
            if n["id"] in root_ids:
                self.assertLessEqual(math.hypot(n["x"], n["y"]), mid["r"], n["id"])

    def test_center_without_root_notes(self):
        g = make_graph({"a": 5, "b": 9})
        g["vault"]["name"] = "Wissen"
        mid = center(compute_layout(g))
        self.assertEqual((mid["id"], mid["label"], mid["count"], mid["x"], mid["y"]), ("", "Wissen", 0, 0, 0))
        g.pop("vault")
        self.assertEqual(center(compute_layout(g))["label"], "Tresor")

    def test_center_small_with_few_root_notes(self):
        lay = compute_layout(make_graph({"": 2, "riesig": 2000, "klein": 3}))
        self.assertEqual(center(lay)["r"], CENTER_MIN)
        self.assertLess(CENTER_MIN, K * math.sqrt(10) + R_PAD)  # Mindestgröße wie ein Bereich mit 10 Notizen

    def test_center_grows_with_root_notes(self):
        small = center(compute_layout(make_graph({"": 10, "a": 5})))["r"]
        big = center(compute_layout(make_graph({"": 2000, "a": 5})))["r"]
        self.assertGreater(big, small)

    def test_colors_by_size_rank(self):
        sizes = {f"c{i:02d}": 100 - i for i in range(14)}
        sizes[""] = 500  # die Mitte zählt nicht mit
        lay = compute_layout(make_graph(sizes))
        col = {c["id"]: c["color"] for c in lay["clusters"]}
        self.assertEqual(col[""], -1)
        self.assertEqual(col["c00"], 0)
        self.assertEqual(col["c11"], 11)
        self.assertEqual(col["c12"], 0)
        self.assertEqual(col["c13"], 1)

    def test_10000_nodes_runs(self):
        sizes = {f"bereich{i:02d}": 250 for i in range(40)}
        lay = compute_layout(make_graph(sizes))
        self.assertEqual(len(lay["nodes"]), 10000)
        self.assertEqual(len(ring(lay)), 40)
        self.assertEqual(len({n["id"] for n in lay["nodes"]}), 10000)


class RunIndexLayoutTests(unittest.TestCase):
    def test_run_index_writes_layout(self):
        with tempfile.TemporaryDirectory() as t:
            base = Path(t)
            root = make_vault(base / "T", {"a/x.md": "# X\n[[y]]", "a/y.md": "# Y", "b/z.md": "# Z\n[[y]]", "r.md": "r"})
            home = base / "home"
            v = add_vault(home, root, catalog=False)
            run_index(home, v.id)
            f = vault_data_dir(home, v.id) / "layout.json"
            lay = json.loads(f.read_text(encoding="utf-8"))
            graph = json.loads((f.parent / "graph.json").read_text(encoding="utf-8"))
            self.assertEqual(lay, compute_layout(graph))
            self.assertEqual(sorted(n["id"] for n in lay["nodes"]), ["a/x", "a/y", "b/z", "r"])
            mtime = f.stat().st_mtime_ns
            before = f.read_bytes()
            run_index(home, v.id)
            self.assertEqual(f.read_bytes(), before)
            self.assertEqual(f.stat().st_mtime_ns, mtime)  # nur bei Änderung neu geschrieben


class ShapeTests(unittest.TestCase):
    """Weitere Formen der Wolke: Nebelband, Gehirn, Sternbilder (Einstellungen → Darstellung)."""
    SIZES = {"": 25, "Projekte": 120, "Dienst": 80, "Technik": 40, "Lesen": 9, "Ideen": 3}
    OTHER = ("band", "brain", "constellation")

    def test_shapes_listed(self):
        self.assertEqual(SHAPES, ("ring", "band", "brain", "constellation"))

    def test_ring_is_default_and_unchanged(self):
        g = make_graph(self.SIZES)
        self.assertEqual(compute_layout(g, "ring"), compute_layout(g))
        self.assertEqual(compute_layout(g, "quatsch"), compute_layout(g))
        self.assertNotIn("shape", compute_layout(g))

    def test_each_shape_deterministic_and_order_independent(self):
        g = make_graph(self.SIZES)
        for shape in self.OTHER:
            first = compute_layout(g, shape)
            shuffled = json.loads(json.dumps(g))
            random.Random(11).shuffle(shuffled["nodes"])
            shuffled["clusters"].reverse()
            self.assertEqual(json.dumps(compute_layout(shuffled, shape), sort_keys=True),
                             json.dumps(first, sort_keys=True), shape)
            self.assertEqual(first["shape"], shape)
            self.assertEqual(first["version"], VERSION)
            self.assertEqual(len(first["nodes"]), len(g["nodes"]))
            self.assertEqual(len({n["id"] for n in first["nodes"]}), len(g["nodes"]))
            for n in first["nodes"]:
                self.assertTrue(math.isfinite(n["x"]) and math.isfinite(n["y"]), (shape, n))
                self.assertEqual(n["x"], round(n["x"], 2))
            mid = center(first)
            self.assertEqual((mid["x"], mid["y"], mid["color"]), (0, 0, -1))
            self.assertEqual(lay_ids(first), sorted(self.SIZES))

    def test_vault_notes_sit_at_the_core(self):
        g = make_graph(self.SIZES)
        root_ids = {n["id"] for n in g["nodes"] if n["cluster"] == ""}
        for shape in self.OTHER:
            lay = compute_layout(g, shape)
            for n in lay["nodes"]:
                if n["id"] in root_ids:
                    self.assertLessEqual(math.hypot(n["x"], n["y"]), lay["center_r"] * 1.2, (shape, n["id"]))

    def test_band_labels_and_spread(self):
        lay = compute_layout(make_graph(self.SIZES), "band")
        for c in ring(lay):
            self.assertIn("lx", c)
            self.assertIn("ly", c)
        xs = [n["x"] for n in lay["nodes"]]
        self.assertGreater(max(xs) - min(xs), 400)  # ein langes Band, kein Haufen

    def test_brain_all_inside_outline(self):
        for sizes in (self.SIZES, {"a": 1}, {"": 3}, {f"b{i}": 300 for i in range(12)}):
            lay = compute_layout(make_graph(sizes), "brain")
            polys = [[tuple(p) for p in poly] for poly in lay["outline"]]
            self.assertEqual(len(polys), 3)
            for n in lay["nodes"]:
                x, y = n["x"], n["y"]
                inside = any(_inside(p, x, y) or _inside(p, x * 0.995, y * 0.995) for p in polys)
                self.assertTrue(inside, (sizes.keys(), n))
            self.assertGreater(lay["sat_r"], max(math.hypot(x, y) for p in polys for x, y in p))
            self.assertGreater(lay["name_y"], 0)

    def test_brain_grows_with_notes_and_hubs_central(self):
        small = compute_layout(make_graph({"a": 600}), "brain")
        big = compute_layout(make_graph({"a": 2400}), "brain")
        self.assertAlmostEqual(big["sat_r"] / small["sat_r"], 2.0, delta=0.15)
        g = make_graph({"a": 200, "b": 200})
        g["nodes"][7]["in"] = 999
        lay = compute_layout(g, "brain")
        c = next(c for c in lay["clusters"] if c["id"] == "a")
        pos = {n["id"]: n for n in lay["nodes"]}
        others = sorted(dist(pos[n["id"]], c) for n in g["nodes"] if n["cluster"] == "a")
        self.assertLessEqual(dist(pos[g["nodes"][7]["id"]], c), others[5])

    def test_constellation_keeps_ring_and_stays_in_cloud(self):
        g = make_graph({"a": 200, "b": 3, "c": 40, "": 12})
        ringed = {c["id"]: c for c in compute_layout(g)["clusters"]}
        lay = compute_layout(g, "constellation")
        by_id = {c["id"]: c for c in lay["clusters"]}
        for cid, c in by_id.items():
            self.assertEqual((c["x"], c["y"], c["r"]), (ringed[cid]["x"], ringed[cid]["y"], ringed[cid]["r"]))
        cl_of = {n["id"]: n["cluster"] for n in g["nodes"]}
        for n in lay["nodes"]:
            c = by_id[cl_of[n["id"]]]
            self.assertLessEqual(dist(n, c), c["r"] * STRETCH_T + 0.02, n["id"])

    def test_empty_and_single_for_every_shape(self):
        for shape in self.OTHER:
            self.assertEqual(compute_layout({}, shape)["nodes"], [])
            self.assertEqual(compute_layout({"clusters": [], "nodes": []}, shape)["shape"], shape)
            self.assertEqual(len(compute_layout(make_graph({"a": 1}), shape)["nodes"]), 1)
            self.assertEqual(len(compute_layout(make_graph({"": 1}), shape)["nodes"]), 1)

    def test_10000_nodes_every_shape(self):
        g = make_graph({f"bereich{i:02d}": 250 for i in range(40)})
        for shape in self.OTHER:
            lay = compute_layout(g, shape)
            self.assertEqual(len({n["id"] for n in lay["nodes"]}), 10000, shape)


def lay_ids(lay):
    return sorted(c["id"] for c in lay["clusters"])


if __name__ == "__main__":
    unittest.main()
