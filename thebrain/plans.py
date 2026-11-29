"""Vorplanung: Planungen als Markdown-Dateien aus Blöcken, mit Bilderordner daneben.

Eine Planung liegt in <Vorplanungs-Ordner>/<Name>.md und trägt im Kopf „typ: vorplanung“.
Nur solche Dateien überschreibt die App, und nur, wenn sie seit dem Laden unverändert sind.
Blöcke sind durch Leerzeilen getrennt: Überschrift, Text, Bild, Tabelle, Code.
"""
import os
import re
from datetime import datetime
from pathlib import Path

from . import vaultwrite as vw
from .config import VaultConfig
from .note import parse_frontmatter

PLAN_TYPE = "vorplanung"
STATUSES = ("entwurf", "bereit", "erledigt")
DEFAULT_SECTIONS = ("Ziel", "Kontext", "Aufgabe", "Grenzen", "Fertig, wenn …", "Offene Punkte")
MAX_BLOCKS = 2000
MAX_TEXT = 500_000
IMAGE_MAX = 10 * 1024 * 1024
_IMAGE_NAME = re.compile(r"^bild-(\d{1,5})\.(png|jpg)$")
_IMAGE_LINE = re.compile(r"^!\[([^\]\n]*)\]\((<[^>\n]+>|[^)\s]+)\)\s*$")
_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_FENCE = re.compile(r"^(`{3,}|~{3,})(.*)$")
_DELIM = re.compile(r"^\s*\|?\s*:?-{1,}:?\s*(\|\s*:?-{1,}:?\s*)*\|?\s*$")


class NotAPlan(Exception):
    """Die Datei ist keine Planung der App und wird deshalb nicht überschrieben."""


# --- Kopf ---------------------------------------------------------------------------
def split_frontmatter(text: str):
    """(Kopf samt Trennlinien, Rest). Ohne Kopf: ("", text)."""
    if not text.startswith("---\n") and not text.startswith("---\r\n"):
        return "", text
    lines = text.splitlines(keepends=True)
    for k in range(1, len(lines)):
        if lines[k].rstrip("\r\n").rstrip() in ("---", "..."):
            return "".join(lines[:k + 1]), "".join(lines[k + 1:])
    return "", text


def _yaml_text(s: str) -> str:
    s = " ".join(str(s).replace('"', "'").replace("\\", "/").split())
    return f'"{s}"'


def set_frontmatter_value(fm: str, key: str, value: str) -> str:
    """Ersetzt oder ergänzt eine Zeile „key: value“ im Kopf (fm mit Trennlinien)."""
    lines = fm.splitlines(keepends=True)
    pat = re.compile(rf"^{re.escape(key)}\s*:", re.IGNORECASE)
    for k in range(1, len(lines) - 1):
        if pat.match(lines[k]):
            lines[k] = f"{key}: {value}\n"
            return "".join(lines)
    lines.insert(len(lines) - 1, f"{key}: {value}\n")
    return "".join(lines)


# --- Blöcke ------------------------------------------------------------------------
def _split_row(line: str) -> list:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    cells, cur, i = [], [], 0
    while i < len(s):
        if s[i] == "\\" and i + 1 < len(s) and s[i + 1] == "|":
            cur.append("|")
            i += 2
            continue
        if s[i] == "|":
            cells.append("".join(cur).strip())
            cur = []
        else:
            cur.append(s[i])
        i += 1
    cells.append("".join(cur).strip())
    return cells


def _is_table_start(lines: list, i: int) -> bool:
    return (lines[i].lstrip().startswith("|") and i + 1 < len(lines) and "-" in lines[i + 1]
            and bool(_DELIM.match(lines[i + 1])))


def parse_blocks(body: str) -> list:
    lines = body.replace("\r\n", "\n").split("\n")
    blocks, i, n = [], 0, len(lines)
    while i < n:
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        m = _FENCE.match(line.strip())
        if m:
            fence, lang = m.group(1), m.group(2).strip()
            j = i + 1
            code = []
            while j < n and not (lines[j].strip().startswith(fence[0] * len(fence)) and not lines[j].strip().strip(fence[0])):
                code.append(lines[j])
                j += 1
            blocks.append({"type": "code", "lang": lang, "text": "\n".join(code)})
            i = j + 1
            continue
        m = _HEADING.match(line)
        if m:
            blocks.append({"type": "heading", "level": len(m.group(1)), "text": m.group(2)})
            i += 1
            continue
        m = _IMAGE_LINE.match(line.strip())
        if m:
            src = m.group(2)
            if src.startswith("<"):
                src = src[1:-1]
            blocks.append({"type": "image", "alt": m.group(1), "src": src})
            i += 1
            continue
        if _is_table_start(lines, i):
            rows = [_split_row(lines[i])]
            j = i + 2
            while j < n and lines[j].lstrip().startswith("|"):
                rows.append(_split_row(lines[j]))
                j += 1
            width = max(len(r) for r in rows)
            blocks.append({"type": "table", "rows": [r + [""] * (width - len(r)) for r in rows]})
            i = j
            continue
        text = [line]
        j = i + 1
        while (j < n and lines[j].strip() and not _HEADING.match(lines[j]) and not _FENCE.match(lines[j].strip())
               and not _is_table_start(lines, j)):
            text.append(lines[j])
            j += 1
        blocks.append({"type": "text", "text": "\n".join(text)})
        i = j
    return blocks


def _cell(s) -> str:
    return " ".join(str(s).split()).replace("|", "\\|")


def serialize(blocks: list) -> str:
    out = []
    for b in blocks:
        t = b["type"]
        if t == "heading":
            text = " ".join(b.get("text", "").split()) or "Abschnitt"
            out.append("#" * b.get("level", 2) + " " + text)
        elif t == "text":
            text = b.get("text", "").strip("\n")
            if text.strip():
                out.append(text)
        elif t == "image":
            alt = " ".join(b.get("alt", "").replace("]", " ").split())
            out.append(f"![{alt}](<{b['src']}>)")
        elif t == "table":
            rows = [list(r) for r in b.get("rows", []) if isinstance(r, list)]
            if not rows:
                continue
            width = max(1, max(len(r) for r in rows))
            rows = [r + [""] * (width - len(r)) for r in rows]
            lines = ["| " + " | ".join(_cell(c) for c in rows[0]) + " |",
                     "|" + "|".join(" --- " for _ in range(width)) + "|"]
            lines += ["| " + " | ".join(_cell(c) for c in r) + " |" for r in rows[1:]]
            out.append("\n".join(lines))
        elif t == "code":
            text = b.get("text", "")
            fence = "~~~~" if "```" in text else "```"
            out.append(f"{fence}{b.get('lang', '')}\n{text}\n{fence}")
    return "\n\n".join(out) + "\n"


def check_blocks(blocks) -> list:
    """Prüft Blöcke aus der Oberfläche und liefert eine bereinigte Liste. Wirft ValueError."""
    if not isinstance(blocks, list) or len(blocks) > MAX_BLOCKS:
        raise ValueError("Ungültige Blöcke.")
    out, total = [], 0
    for b in blocks:
        if not isinstance(b, dict):
            raise ValueError("Ungültiger Block.")
        t = b.get("type")
        if t == "heading":
            lv = b.get("level", 2)
            if not isinstance(lv, int) or isinstance(lv, bool) or not 1 <= lv <= 6:
                lv = 2
            out.append({"type": t, "level": lv, "text": str(b.get("text", ""))})
        elif t in ("text", "code"):
            if not isinstance(b.get("text", ""), str):
                raise ValueError("Ungültiger Block.")
            nb = {"type": t, "text": b.get("text", "")}
            if t == "code":
                lang = str(b.get("lang", ""))
                nb["lang"] = lang if re.fullmatch(r"[\w+#.-]{0,30}", lang) else ""
            out.append(nb)
        elif t == "image":
            src = b.get("src")
            if not isinstance(src, str) or not src or "\n" in src or ">" in src or "<" in src:
                raise ValueError("Ungültiges Bild.")
            out.append({"type": t, "src": src, "alt": str(b.get("alt", ""))})
        elif t == "table":
            rows = b.get("rows")
            if not isinstance(rows, list) or not rows or not all(isinstance(r, list) for r in rows):
                raise ValueError("Ungültige Tabelle.")
            out.append({"type": t, "rows": [[str(c) for c in r] for r in rows]})
        else:
            raise ValueError("Unbekannte Blockart.")
        total += len(str(b.get("text", ""))) + sum(len(str(c)) for r in b.get("rows", []) or [] for c in r)
    if total > MAX_TEXT:
        raise ValueError("Die Planung ist zu groß.")
    return out


# --- Dateien -----------------------------------------------------------------------
def _folder(vault: VaultConfig) -> str:
    return vw.check_folder(vault.plan_dir)


def plan_rel(vault: VaultConfig, plan_id: str) -> str:
    if not isinstance(plan_id, str) or not plan_id or "/" in plan_id or plan_id != plan_id.strip():
        raise ValueError("Ungültige Planung.")
    return vw.check_rel(f"{_folder(vault)}/{plan_id}.md")


def _title_key(vault: VaultConfig) -> str:
    return vault.title_keys[0] if vault.title_keys else "title"


def _meta(vault: VaultConfig, fm_raw: str) -> dict:
    data, _, _ = parse_frontmatter(fm_raw + "\n") if fm_raw else ({}, "", [])
    title = ""
    for k in vault.title_keys:
        v = data.get(k.casefold())
        if v:
            title = ", ".join(v) if isinstance(v, list) else str(v)
            break
    return {"is_plan": str(data.get("typ", "")).strip().casefold() == PLAN_TYPE,
            "title": title, "status": str(data.get("status", "entwurf")) or "entwurf",
            "created": str(data.get("erstellt", ""))}


def list_plans(root: Path, vault: VaultConfig) -> list:
    folder = Path(root) / _folder(vault)
    out = []
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return out
    for name in names:
        if not name.lower().endswith(".md") or name.startswith("."):
            continue
        p = folder / name
        if p.is_symlink() or not p.is_file():
            continue
        try:
            fm, _ = split_frontmatter(p.read_text(encoding="utf-8", errors="replace"))
            st = p.stat()
        except OSError:
            continue
        meta = _meta(vault, fm)
        if not meta["is_plan"]:
            continue
        stem = name[:-3]
        out.append({"id": stem, "title": meta["title"] or stem, "status": meta["status"],
                    "created": meta["created"], "mtime": st.st_mtime})
    out.sort(key=lambda x: (-x["mtime"], x["id"]))
    for x in out:
        del x["mtime"]
    return out


def create_plan(root: Path, vault: VaultConfig, title: str, now: datetime, sections=DEFAULT_SECTIONS) -> dict:
    title = " ".join(str(title or "").split()) or "Neue Planung"
    rel = vw.unique_name(root, _folder(vault), vw.safe_stem(title), ".md")
    plan_id = rel.rsplit("/", 1)[-1][:-3]
    fm = (f"---\n{_title_key(vault)}: {_yaml_text(title)}\ntyp: {PLAN_TYPE}\n"
          f"erstellt: {now:%Y-%m-%d}\nstatus: entwurf\n---\n")
    blocks = [{"type": "heading", "level": 2, "text": s} for s in sections]
    vw.create_file(root, rel, (fm + "\n" + serialize(blocks)).encode("utf-8"))
    return load_plan(root, vault, plan_id)


def load_plan(root: Path, vault: VaultConfig, plan_id: str) -> dict:
    rel = plan_rel(vault, plan_id)
    p = vw.target(root, rel)
    if not p.is_file() or p.is_symlink():
        raise FileNotFoundError("Planung nicht gefunden.")
    raw = p.read_bytes()
    text = raw.decode("utf-8", errors="replace")
    fm, body = split_frontmatter(text)
    meta = _meta(vault, fm)
    return {"id": plan_id, "path": rel, "title": meta["title"] or plan_id, "status": meta["status"],
            "is_plan": meta["is_plan"], "created": meta["created"], "blocks": parse_blocks(body),
            "fp": vw.fingerprint(p), "images": f"{plan_id}-bilder"}


def save_plan(root: Path, vault: VaultConfig, plan_id: str, blocks, fp: str,
              title: "str | None" = None, status: "str | None" = None) -> dict:
    """Schreibt die Blöcke zurück. Kopf bleibt erhalten (Titel und Status werden angepasst)."""
    blocks = check_blocks(blocks)
    rel = plan_rel(vault, plan_id)
    p = vw.target(root, rel)
    if not p.is_file():
        raise vw.WriteConflict("Die Planung gibt es nicht mehr.")
    fm, _ = split_frontmatter(p.read_text(encoding="utf-8", errors="replace"))
    if not _meta(vault, fm)["is_plan"]:
        raise NotAPlan("Diese Datei ist keine Planung der App und wird nicht verändert.")
    if title is not None:
        title = " ".join(str(title).split())
        if not title:
            raise ValueError("Der Titel darf nicht leer sein.")
        fm = set_frontmatter_value(fm, _title_key(vault), _yaml_text(title))
    if status is not None:
        if status not in STATUSES:
            raise ValueError("Unbekannter Status.")
        fm = set_frontmatter_value(fm, "status", status)
    new_fp = vw.replace_file(root, rel, (fm + "\n" + serialize(blocks)).encode("utf-8"), fp)
    return {"fp": new_fp}


def image_ext(data: bytes) -> str:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    return ""


def add_image(root: Path, vault: VaultConfig, plan_id: str, data: bytes) -> dict:
    """Legt ein Bild im Bilderordner der Planung ab: bild-1.png, bild-2.png …"""
    rel = plan_rel(vault, plan_id)
    if not vw.target(root, rel).is_file():
        raise FileNotFoundError("Planung nicht gefunden.")
    if not data or len(data) > IMAGE_MAX:
        raise ValueError("Bilder bis 10 MB.")
    ext = image_ext(data)
    if not ext:
        raise ValueError("Bilder bitte als PNG oder JPEG.")
    folder = f"{_folder(vault)}/{plan_id}-bilder"
    d = vw.target(root, folder)
    nums = []
    if d.is_dir():
        for name in os.listdir(d):
            m = _IMAGE_NAME.match(name)
            if m:
                nums.append(int(m.group(1)))
    k = max(nums, default=0) + 1
    while True:
        name = f"bild-{k}{ext}"
        try:
            vw.create_file(root, f"{folder}/{name}", data)
            break
        except FileExistsError:
            k += 1
    return {"name": name, "src": f"{plan_id}-bilder/{name}", "alt": f"Bild {k}"}


def image_path(root: Path, vault: VaultConfig, plan_id: str, name: str):
    """(Pfad, Content-Type) eines Bildes der Planung. Nur Namen wie bild-3.png."""
    plan_rel(vault, plan_id)
    m = _IMAGE_NAME.match(name or "")
    if not m:
        raise FileNotFoundError("Bild nicht gefunden.")
    p = vw.target(root, f"{_folder(vault)}/{plan_id}-bilder/{name}")
    if not p.is_file() or p.is_symlink():
        raise FileNotFoundError("Bild nicht gefunden.")
    return p, "image/png" if m.group(2) == "png" else "image/jpeg"
