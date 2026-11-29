import json
import random
import unicodedata
import unittest

from thebrain.config import VaultConfig
from thebrain.graph import build_graph, cluster_of, dump_json, resolve_links
from thebrain.note import parse_note


def N(path, text=""):
    return parse_note(path, text.encode("utf-8"), ["titel"], ["tags"])


VAULT = VaultConfig(id="t", name="Testtresor", path="/tmp/x")


class GraphTests(unittest.TestCase):
    def test_resolve_by_basename_case_insensitive(self):
        res = resolve_links([N("a/Quelle.md", "[[ziel]]"), N("b/Ziel.md")])
        self.assertEqual(res.edges, [("a/Quelle", "b/Ziel")])

    def test_resolve_nfd_file_nfc_link(self):
        nfd = unicodedata.normalize("NFD", "Über Größe")
        text = f"[[{nfd}]]"
        res = resolve_links([N("q.md", text), N("Über Größe.md")])
        self.assertEqual(res.edges, [("q", "Über Größe")])
        res2 = resolve_links([N("q.md", "[[Über Größe]]"), N(nfd + ".md")])
        self.assertEqual(len(res2.edges), 1)

    def test_resolve_path_suffix(self):
        res = resolve_links([N("q.md", "[[a/b]]"), N("x/a/b.md"), N("y/b.md")])
        self.assertEqual(res.edges, [("q", "x/a/b")])
        self.assertEqual(res.ambiguous, [])

    def test_ambiguous_prefers_same_folder(self):
        res = resolve_links([N("a/x.md", "[[index]]"), N("a/index.md"), N("b/index.md")])
        self.assertEqual(res.edges, [("a/x", "a/index")])
        self.assertEqual(len(res.ambiguous), 1)
        amb = res.ambiguous[0]
        self.assertEqual(amb["chosen"], "a/index")
        self.assertEqual(amb["candidates"], ["a/index", "b/index"])
        self.assertEqual((amb["source"], amb["target"]), ("a/x", "index"))

    def test_ambiguous_tie_alphabetical(self):
        res = resolve_links([N("q.md", "[[index]]"), N("b/index.md"), N("a/index.md")])
        self.assertEqual(res.edges, [("q", "a/index")])

    def test_broken_link_recorded(self):
        res = resolve_links([N("q.md", "[[gibtsnicht]]")])
        self.assertEqual(res.broken, [("q", "gibtsnicht")])
        self.assertEqual(res.edges, [])

    def test_no_self_edges_no_duplicates(self):
        res = resolve_links([N("q.md", "[[q]] [[z]] [[z|alias]]"), N("z.md")])
        self.assertEqual(res.edges, [("q", "z")])

    def test_cluster_folder_and_root_label(self):
        notes = [N("a/b/n.md", "#x"), N("r.md")]
        self.assertEqual(cluster_of(notes[0], "folder"), "a/b")
        self.assertEqual(cluster_of(notes[1], "folder"), "")
        self.assertEqual(cluster_of(notes[0], "tag"), "x")
        self.assertEqual(cluster_of(notes[1], "tag"), "")
        g = build_graph(VAULT, notes, resolve_links(notes))
        labels = {c["id"]: c["label"] for c in g["clusters"]}
        self.assertEqual(labels, {"": "Testtresor", "a/b": "b"})
        self.assertEqual(g["stats"]["clusters"], 2)

    def test_graph_content(self):
        notes = [N("a.md", "[[b]] [[fehlt]]"), N("b.md", "[[a]]")]
        g = build_graph(VAULT, notes, resolve_links(notes))
        self.assertEqual(g["stats"], {"notes": 2, "edges": 2, "broken": 1, "ambiguous": 0, "clusters": 1})
        by_id = {n["id"]: n for n in g["nodes"]}
        self.assertEqual((by_id["a"]["in"], by_id["a"]["out"]), (1, 1))
        self.assertEqual(g["edges"], [["a", "b"], ["b", "a"]])
        self.assertEqual(g["broken"], [["a", "fehlt"]])

    def test_graph_deterministic(self):
        notes = [N("a/x.md", "[[index]] [[c]]"), N("a/index.md"), N("b/index.md", "[[x]]"),
                 N("c.md", "#t [[a/index]]"), N("d.md", "[[nix]]")]
        g1 = dump_json(build_graph(VAULT, notes, resolve_links(notes)))
        g2 = dump_json(build_graph(VAULT, notes, resolve_links(notes)))
        shuffled = notes[:]
        random.Random(1).shuffle(shuffled)
        g3 = dump_json(build_graph(VAULT, shuffled, resolve_links(shuffled)))
        self.assertEqual(g1, g2)
        self.assertEqual(g1, g3)
        self.assertTrue(g1.endswith("\n"))
        json.loads(g1)


if __name__ == "__main__":
    unittest.main()
