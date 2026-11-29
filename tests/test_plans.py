import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from tests.helpers import make_vault
from tests.test_server import Client, TOKEN
from thebrain import api, config, plans
from thebrain import vaultwrite as vw

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
NOW = datetime(2026, 3, 4, 5, 6)


class BlockTests(unittest.TestCase):
    def test_roundtrip_blocks(self):
        blocks = [
            {"type": "heading", "level": 2, "text": "Ziel"},
            {"type": "text", "text": "Ein Satz.\n- Punkt eins\n- Punkt zwei"},
            {"type": "image", "alt": "Bild 1", "src": "Plan A-bilder/bild-1.png"},
            {"type": "table", "rows": [["Name", "Wert"], ["a", "1"], ["b", ""]]},
            {"type": "code", "lang": "python", "text": "x = 1\n\ny = 2"},
            {"type": "heading", "level": 3, "text": "Offene Punkte"},
        ]
        md = plans.serialize(blocks)
        self.assertEqual(plans.parse_blocks(md), blocks)
        self.assertEqual(plans.serialize(plans.parse_blocks(md)), md)
        self.assertIn("![Bild 1](<Plan A-bilder/bild-1.png>)", md)

    def test_table_escaping(self):
        blocks = [{"type": "table", "rows": [["a|b", "c\nd"], ["1", "2", "3"]]}]
        md = plans.serialize(blocks)
        self.assertIn("a\\|b", md)
        self.assertEqual(plans.parse_blocks(md), [{"type": "table", "rows": [["a|b", "c d", ""], ["1", "2", "3"]]}])

    def test_code_block_with_blank_lines_and_fences(self):
        b = [{"type": "code", "lang": "", "text": "a\n\n```\nb"}]
        self.assertEqual(plans.parse_blocks(plans.serialize(b)), b)

    def test_text_with_blank_line_becomes_two_blocks(self):
        md = plans.serialize([{"type": "text", "text": "eins\n\nzwei"}])
        self.assertEqual(plans.parse_blocks(md), [{"type": "text", "text": "eins"}, {"type": "text", "text": "zwei"}])

    def test_foreign_markdown_parses(self):
        md = "# Titel\nAbsatz\n| a | b |\n|---|---|\n| 1 | 2 |\n\n![x](bild.png)\n"
        types = [b["type"] for b in plans.parse_blocks(md)]
        self.assertEqual(types, ["heading", "text", "table", "image"])

    def test_check_blocks(self):
        for bad in ("x", [{"type": "video"}], [{"type": "image", "src": "a>b"}], [{"type": "table", "rows": []}],
                    [{"type": "text", "text": 3}], [None]):
            with self.assertRaises(ValueError, msg=repr(bad)):
                plans.check_blocks(bad)
        ok = plans.check_blocks([{"type": "heading", "level": 9, "text": "x"}, {"type": "code", "lang": "a b", "text": ""}])
        self.assertEqual(ok[0]["level"], 2)
        self.assertEqual(ok[1]["lang"], "")


class PlanFileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.home = base / "home"
        self.root = make_vault(base / "T", {"Vorplanung/fremd.md": "# Fremde Notiz\nText"})
        self.v = config.add_vault(self.home, self.root)

    def test_new_plan_has_sections(self):
        p = plans.create_plan(self.root, self.v, "Garten: neu!", NOW)
        self.assertEqual(p["id"], "Garten neu!")
        self.assertEqual(p["title"], "Garten: neu!")
        self.assertEqual([b["text"] for b in p["blocks"]], list(plans.DEFAULT_SECTIONS))
        text = (self.root / "Vorplanung" / "Garten neu!.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith('---\ntitel: "Garten: neu!"\ntyp: vorplanung\nerstellt: 2026-03-04\nstatus: entwurf\n---\n'))
        self.assertEqual([x["id"] for x in plans.list_plans(self.root, self.v)], ["Garten neu!"])  # fremd.md fehlt
        p2 = plans.create_plan(self.root, self.v, "Garten: neu!", NOW)
        self.assertEqual(p2["id"], "Garten neu! 2")

    def test_save_and_conflict(self):
        p = plans.create_plan(self.root, self.v, "Plan", NOW)
        blocks = p["blocks"] + [{"type": "text", "text": "Neu"}]
        r = plans.save_plan(self.root, self.v, "Plan", blocks, p["fp"], title="Plan neu", status="bereit")
        q = plans.load_plan(self.root, self.v, "Plan")
        self.assertEqual(q["fp"], r["fp"])
        self.assertEqual((q["title"], q["status"]), ("Plan neu", "bereit"))
        self.assertEqual(q["blocks"][-1], {"type": "text", "text": "Neu"})
        self.assertIn("erstellt: 2026-03-04", (self.root / "Vorplanung" / "Plan.md").read_text(encoding="utf-8"))
        with self.assertRaises(vw.WriteConflict):
            plans.save_plan(self.root, self.v, "Plan", blocks, p["fp"])  # alter Stand
        with self.assertRaises(ValueError):
            plans.save_plan(self.root, self.v, "Plan", blocks, r["fp"], status="kaputt")

    def test_only_own_plans_writable(self):
        p = plans.load_plan(self.root, self.v, "fremd")
        self.assertFalse(p["is_plan"])
        with self.assertRaises(plans.NotAPlan):
            plans.save_plan(self.root, self.v, "fremd", [], p["fp"])
        self.assertEqual((self.root / "Vorplanung" / "fremd.md").read_text(encoding="utf-8"), "# Fremde Notiz\nText")
        for bad in ("../x", "a/b", "", " x", ".versteckt"):
            with self.assertRaises(ValueError, msg=bad):
                plans.load_plan(self.root, self.v, bad)

    def test_plan_image_upload_and_get(self):
        plans.create_plan(self.root, self.v, "Bilder", NOW)
        a = plans.add_image(self.root, self.v, "Bilder", PNG)
        b = plans.add_image(self.root, self.v, "Bilder", b"\xff\xd8\xff" + b"0" * 8)
        self.assertEqual((a["src"], b["src"]), ("Bilder-bilder/bild-1.png", "Bilder-bilder/bild-2.jpg"))
        p, ctype = plans.image_path(self.root, self.v, "Bilder", "bild-1.png")
        self.assertEqual((p.read_bytes(), ctype), (PNG, "image/png"))
        with self.assertRaises(ValueError):
            plans.add_image(self.root, self.v, "Bilder", b"GIF89a")
        with self.assertRaises(FileNotFoundError):
            plans.add_image(self.root, self.v, "gibtsnicht", PNG)

    def test_plan_image_name_checked(self):
        plans.create_plan(self.root, self.v, "Bilder", NOW)
        for bad in ("../../fremd.md", "bild-1.gif", "x.png", "", "bild-1.png/../x"):
            with self.assertRaises(FileNotFoundError, msg=bad):
                plans.image_path(self.root, self.v, "Bilder", bad)

    def test_plan_folder_setting(self):
        v = config.update_vault(self.home, self.v.id, plan_dir="05 Vorplanung")
        p = plans.create_plan(self.root, v, "X", NOW)
        self.assertEqual(p["path"], "05 Vorplanung/X.md")


class PlanRouteTests(unittest.TestCase):
    def setUp(self):
        import threading
        from thebrain.server import make_server
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.home = base / "home"
        self.root = make_vault(base / "T", {"a.md": "# A"})
        self.vid = config.add_vault(self.home, self.root).id
        self.server = make_server(self.home, TOKEN, 0)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.c = Client(self.server.server_address[1])

    def test_routes(self):
        st, p = self.c.json("POST", f"/api/v/{self.vid}/plans", {"title": "Route"})
        self.assertEqual(st, 200)
        st, lst = self.c.json("GET", f"/api/v/{self.vid}/plans")
        self.assertEqual([x["id"] for x in lst["plans"]], ["Route"])
        st, got = self.c.json("GET", f"/api/v/{self.vid}/plan?id=Route")
        self.assertEqual(got["fp"], p["fp"])
        st, saved = self.c.json("PUT", f"/api/v/{self.vid}/plan?id=Route", {"blocks": [], "fp": p["fp"]})
        self.assertEqual(st, 200)
        st, err = self.c.json("PUT", f"/api/v/{self.vid}/plan?id=Route", {"blocks": [], "fp": p["fp"]})
        self.assertEqual(st, 409)
        r, data = self.c.req("PUT", f"/api/v/{self.vid}/plan/image?id=Route", raw=PNG, headers={"Content-Type": "image/png"})
        self.assertEqual(r.status, 200)
        r, data = self.c.req("GET", f"/api/v/{self.vid}/plan/image?id=Route&name=bild-1.png")
        self.assertEqual((r.status, data), (200, PNG))
        r, _ = self.c.req("GET", f"/api/v/{self.vid}/plan/image?id=Route&name=../a.md")
        self.assertEqual(r.status, 404)
        st, _ = self.c.json("GET", f"/api/v/{self.vid}/plan?id=..%2Fa")
        self.assertEqual(st, 400)


if __name__ == "__main__":
    unittest.main()
