"""Stufe 8b (4): Skills und MCP-Server finden, nur Namen und Beschreibungen, nie Befehle oder Schlüssel."""
import json
import tempfile
import unittest
from pathlib import Path

from tests.helpers import make_vault
from thebrain import api, config, satellites


class DiscoverTests(unittest.TestCase):
    def test_sources_and_secrets_never_read(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            root = make_vault(t / "v", {
                ".claude/skills/pflege/SKILL.md": "---\nname: tresor-pflege\ndescription: Pflegt den Tresor.\n---\n# x",
                ".claude/skills/ohne-kopf/SKILL.md": "# Nur Text",
                ".claude/skills/leer/README.md": "kein Skill",
                ".mcp.json": json.dumps({"mcpServers": {"paperless": {"command": "npx", "env": {"TOKEN": "geheim"}}}}),
            })
            home = make_vault(t / "h", {
                ".claude/skills/mail/SKILL.md": "---\nname: mail\ndescription: \"" + "lang " * 100 + "\"\n---\n",
                ".claude.json": json.dumps({"mcpServers": {"web": {"type": "http", "url": "https://x", "headers": {"A": "geheim"}}},
                                            "projects": {str(root.resolve()): {"mcpServers": {"tresor-db": {"command": "x"}}},
                                                         "/anders": {"mcpServers": {"fremd": {}}}}}),
                "Library/Application Support/Claude/claude_desktop_config.json":
                    json.dumps({"mcpServers": {"kalender": {"command": "y", "args": ["--key", "geheim"]}}}),
            })
            items = satellites.discover(root, home)
            names = [(i["kind"], i["name"], i["origin"]) for i in items]
            self.assertEqual(names, [
                ("skill", "ohne-kopf", "Tresor"), ("skill", "tresor-pflege", "Tresor"), ("skill", "mail", "Persönlich"),
                ("mcp", "paperless", "Tresor (.mcp.json)"), ("mcp", "web", "Claude Code"),
                ("mcp", "tresor-db", "Claude Code (dieser Tresor)"), ("mcp", "kalender", "Claude-App")])
            self.assertEqual(items[1]["desc"], "Pflegt den Tresor.")
            self.assertLessEqual(len(items[2]["desc"]), satellites.DESC_MAX)
            self.assertEqual(items[4]["desc"], "http")
            self.assertNotIn("geheim", json.dumps(items))
            self.assertNotIn("npx", json.dumps(items))

    def test_nothing_found_and_broken_files(self):
        with tempfile.TemporaryDirectory() as t:
            root = make_vault(Path(t) / "v", {".mcp.json": "kaputt", "a.md": "# A"})
            home = make_vault(Path(t) / "h", {".claude.json": "[1, 2]"})
            self.assertEqual(satellites.discover(root, home), [])

    def test_api(self):
        with tempfile.TemporaryDirectory() as t:
            home_app = Path(t) / "app"
            root = make_vault(Path(t) / "v", {".claude/skills/a/SKILL.md": "---\nname: a\n---\n"})
            vid = config.add_vault(home_app, root).id
            old = api.SATELLITE_HOME
            api.SATELLITE_HOME = Path(t) / "leer"
            try:
                r = api.satellites_view(home_app, vid)
            finally:
                api.SATELLITE_HOME = old
            self.assertEqual((r["skills"], r["mcp"]), (1, 0))


if __name__ == "__main__":
    unittest.main()
