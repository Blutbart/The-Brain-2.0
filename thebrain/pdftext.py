"""PDF-Text: Zwischenspeicher für den Text von PDFs mit Textebene.

Das Auslesen macht die Mac-Hülle (PDFKit) im Modus „--pdf-text <Datei>“. Der Kern ruft sie auf
(Pfad über THEBRAIN_PDF_HELPER). Ohne Hülle (Tests, Linux) passiert nichts, die Suche hat dann keine PDF-Treffer.

Der Text liegt in den App-Daten (pdftext/<Tresor>.sqlite), nie im Tresor. Neu gelesen werden nur neue oder
geänderte PDFs (Pfad, Größe, Änderungszeit). Fehler (kaputt, verschlüsselt, zu groß) werden gemerkt, damit
nicht jeder Lauf es neu versucht.
"""
import json
import os
import re
import sqlite3
import subprocess
from pathlib import Path

MAX_BYTES = 50 * 1024 * 1024
MAX_PAGES = 500
TIMEOUT = 30
PAGE_CHARS = 200_000
MARK_START, MARK_END = "\x02", "\x03"
SF_DATALESS = 0x40000000  # macOS: Datei liegt nur in iCloud, ist nicht geladen
_VAULT_ID = re.compile(r"^[a-z0-9-]{1,200}$")


class PdfError(Exception):
    pass


def db_path(home, vault_id: str) -> Path:
    if not isinstance(vault_id, str) or not _VAULT_ID.match(vault_id):
        raise ValueError("Ungültiger Tresor.")
    return Path(home) / "pdftext" / f"{vault_id}.sqlite"


def run_helper(cmd: list, path: str) -> list:
    """Ruft das Hilfsprogramm auf und liefert die Seiten als Liste von Texten. Fehler → PdfError."""
    try:
        r = subprocess.run([*cmd, "--pdf-text", str(Path(path).absolute())], capture_output=True, timeout=TIMEOUT,
                           stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise PdfError("Zeitlimit beim Auslesen") from None
    except OSError as e:
        raise PdfError(f"Hilfsprogramm nicht startbar: {e.strerror or e}") from None
    try:
        data = json.loads(r.stdout.decode("utf-8", errors="replace") or "null")
    except ValueError:
        raise PdfError("Antwort des Hilfsprogramms unlesbar") from None
    if not isinstance(data, dict):
        raise PdfError("Antwort des Hilfsprogramms unlesbar")
    if r.returncode != 0 or "error" in data:
        raise PdfError(str(data.get("error") or "Auslesen fehlgeschlagen")[:200])
    pages = data.get("pages")
    if not isinstance(pages, list) or not all(isinstance(p, str) for p in pages):
        raise PdfError("Antwort des Hilfsprogramms unlesbar")
    return pages


def default_runner(env=None):
    """Runner über die Hülle, wenn THEBRAIN_PDF_HELPER auf ein ausführbares Programm zeigt; sonst None."""
    env = os.environ if env is None else env
    helper = env.get("THEBRAIN_PDF_HELPER", "")
    if not helper or not os.path.isabs(helper) or not os.access(helper, os.X_OK):
        return None
    return lambda path: run_helper([helper], path)


def _open(p: Path):
    p.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(p.parent, 0o700)
    con = sqlite3.connect(p)
    con.execute("CREATE TABLE IF NOT EXISTS pdfs(path TEXT PRIMARY KEY, size INTEGER, mtime REAL, "
                "pages INTEGER, error TEXT)")
    con.execute("CREATE VIRTUAL TABLE IF NOT EXISTS pdf_fts USING fts5(path UNINDEXED, page UNINDEXED, body, "
                "tokenize=\"unicode61 remove_diacritics 2\")")
    return con


def update(home, vault_id: str, root, pdf_paths: list, runner, *, max_bytes: int = MAX_BYTES,
           max_pages: int = MAX_PAGES) -> dict:
    """Bringt den Zwischenspeicher auf den Stand der PDFs im Tresor. pdf_paths relativ zum Tresor."""
    out = {"read": 0, "errors": 0, "skipped": 0, "removed": 0}
    if runner is None:
        return out
    root = Path(root)
    con = _open(db_path(home, vault_id))
    try:
        known = {r[0]: (r[1], r[2]) for r in con.execute("SELECT path, size, mtime FROM pdfs")}
        wanted = set(pdf_paths)
        for gone in sorted(set(known) - wanted):
            con.execute("DELETE FROM pdfs WHERE path = ?", (gone,))
            con.execute("DELETE FROM pdf_fts WHERE path = ?", (gone,))
            out["removed"] += 1
        con.commit()
        for rel in sorted(wanted):
            p = root / rel
            try:
                st = os.lstat(p)
            except OSError:
                continue
            if p.is_symlink() or not p.is_file():
                continue
            if getattr(st, "st_flags", 0) & SF_DATALESS:
                out["skipped"] += 1  # nicht geladen: später noch einmal
                continue
            if known.get(rel) == (st.st_size, st.st_mtime):
                continue
            pages, error = [], None
            if st.st_size > max_bytes:
                error = "zu groß"
                out["skipped"] += 1
            else:
                try:
                    pages = runner(str(p))[:max_pages]
                    out["read"] += 1
                except (PdfError, OSError, ValueError) as e:
                    error = str(e)[:200] or "Fehler"
                    out["errors"] += 1
            con.execute("DELETE FROM pdf_fts WHERE path = ?", (rel,))
            con.execute("INSERT OR REPLACE INTO pdfs VALUES (?,?,?,?,?)",
                        (rel, st.st_size, st.st_mtime, len(pages), error))
            con.executemany("INSERT INTO pdf_fts(path, page, body) VALUES (?,?,?)",
                            [(rel, i + 1, text[:PAGE_CHARS]) for i, text in enumerate(pages) if text.strip()])
            con.commit()
    finally:
        con.close()
    return out


def _fts_query(query: str) -> str:
    words = re.findall(r"\w+", query or "")
    return " ".join(f'"{w}"*' for w in words)


def search(home, vault_id: str, query: str, limit: int = 8) -> list:
    """PDF-Seiten zur Suche: [{path, page, snippet}], beste zuerst. Ohne Zwischenspeicher leer."""
    q = _fts_query(query)
    p = db_path(home, vault_id)
    if not q or not p.is_file():
        return []
    try:
        con = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True)
    except sqlite3.Error:
        return []
    try:
        rows = con.execute(
            "SELECT path, page, snippet(pdf_fts, 2, ?, ?, '…', 12) FROM pdf_fts WHERE pdf_fts MATCH ? "
            "ORDER BY bm25(pdf_fts), path, page LIMIT ?", (MARK_START, MARK_END, q, limit)).fetchall()
    except sqlite3.Error:
        return []
    finally:
        con.close()
    return [{"path": r[0], "page": int(r[1]), "snippet": r[2]} for r in rows]


def status(home, vault_id: str) -> dict:
    """Wie viele PDFs gelesen, mit Fehler übergangen; für die Einstellungen."""
    p = db_path(home, vault_id)
    if not p.is_file():
        return {"pdfs": 0, "errors": 0}
    con = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True)
    try:
        n, e = con.execute("SELECT COUNT(*), COUNT(error) FROM pdfs").fetchone()
    except sqlite3.Error:
        n, e = 0, 0
    finally:
        con.close()
    return {"pdfs": n, "errors": e}


def remove(home, vault_id: str) -> None:
    try:
        db_path(home, vault_id).unlink(missing_ok=True)
    except (OSError, ValueError):
        pass
