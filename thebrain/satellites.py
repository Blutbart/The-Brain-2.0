"""Satelliten (Stufe 8b, Punkt 4): Skills und MCP-Server, die Claude auf diesem Mac kennt, als kleine Punkte um die
Mitte der Wolke.

Nur lesen, nur Namen und Beschreibungen. Befehle, Argumente, Adressen und Umgebungsvariablen der MCP-Server werden
nie gelesen oder weitergegeben (dort stehen oft Schlüssel). Quellen:
- Skills: <Tresor>/.claude/skills/*/SKILL.md und ~/.claude/skills/*/SKILL.md (Name und Beschreibung aus dem Kopf)
- MCP: <Tresor>/.mcp.json, ~/.claude.json (allgemein und für diesen Tresor), Konfiguration der Claude-App
"""
import json
import os
import unicodedata
from pathlib import Path

from .note import parse_frontmatter

MAX_ITEMS = 120
HEAD_READ = 16 * 1024
JSON_MAX = 20 * 1024 * 1024  # ~/.claude.json kann groß werden
DESC_MAX = 300
NAME_MAX = 80
DESKTOP_CONFIG = ("Library", "Application Support", "Claude", "claude_desktop_config.json")


def _nfc(s) -> str:
    return unicodedata.normalize("NFC", str(s or "")).strip()


def _clean(s, limit: int) -> str:
    s = " ".join(_nfc(s).split())
    return s[:limit - 1] + "…" if len(s) > limit else s


def _read_json(p: Path):
    try:
        if not p.is_file() or p.is_symlink() or p.stat().st_size > JSON_MAX:
            return None
        return json.loads(p.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return None


def _skills(folder: Path, origin: str) -> list:
    out = []
    try:
        entries = sorted(os.scandir(folder), key=lambda e: e.name.casefold()) if folder.is_dir() else []
    except OSError:
        return out
    for e in entries:
        if e.name.startswith(".") or not e.is_dir(follow_symlinks=False):
            continue
        f = Path(e.path) / "SKILL.md"
        try:
            if not f.is_file() or f.is_symlink():
                continue
            with open(f, "rb") as fh:
                head = fh.read(HEAD_READ).decode("utf-8", errors="replace")
        except OSError:
            continue
        fm, _, _ = parse_frontmatter(head.lstrip("﻿"))
        name = _clean(fm.get("name") or e.name, NAME_MAX)
        desc = fm.get("description")
        out.append({"kind": "skill", "name": name, "origin": origin,
                    "desc": _clean(desc if isinstance(desc, str) else "", DESC_MAX)})
    return out


def _servers(data, origin: str) -> list:
    """Nur die Namen unter „mcpServers“ und die Art (stdio/http/sse), sonst nichts."""
    if not isinstance(data, dict) or not isinstance(data.get("mcpServers"), dict):
        return []
    out = []
    for name, cfg in sorted(data["mcpServers"].items(), key=lambda kv: str(kv[0]).casefold()):
        if not isinstance(name, str) or not name.strip():
            continue
        kind = cfg.get("type") if isinstance(cfg, dict) else None
        if kind not in ("stdio", "http", "sse"):
            kind = "http" if isinstance(cfg, dict) and "url" in cfg else "stdio"
        out.append({"kind": "mcp", "name": _clean(name, NAME_MAX), "origin": origin, "desc": kind})
    return out


def discover(vault_root, home_dir=None) -> list:
    """Alle Satelliten (Skills zuerst, dann MCP-Server), ohne Doppelte (gleiche Art, gleicher Name, gleiche
    Herkunft), höchstens MAX_ITEMS. home_dir: Benutzerordner (für Tests einstellbar)."""
    root = Path(vault_root)
    home = Path(home_dir) if home_dir is not None else Path.home()
    items = []
    items += _skills(root / ".claude" / "skills", "Tresor")
    items += _skills(home / ".claude" / "skills", "Persönlich")
    items += _servers(_read_json(root / ".mcp.json"), "Tresor (.mcp.json)")
    cfg = _read_json(home / ".claude.json")
    items += _servers(cfg, "Claude Code")
    if isinstance(cfg, dict) and isinstance(cfg.get("projects"), dict):
        try:
            key = str(root.resolve())
        except OSError:
            key = str(root)
        proj = cfg["projects"].get(key)
        items += _servers(proj, "Claude Code (dieser Tresor)")
    items += _servers(_read_json(home.joinpath(*DESKTOP_CONFIG)), "Claude-App")
    seen, out = set(), []
    for it in items:
        k = (it["kind"], it["name"].casefold(), it["origin"])
        if k in seen:
            continue
        seen.add(k)
        out.append(it)
    return out[:MAX_ITEMS]
