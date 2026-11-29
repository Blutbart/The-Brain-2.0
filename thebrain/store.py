"""Suchdatenbank (SQLite FTS5). Wird bei jedem Lauf komplett neu gebaut."""
import os
import re
import sqlite3
from pathlib import Path


def build_store(db_path: Path, notes: list, clusters: dict) -> None:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = db_path.with_suffix(".tmp")
    if tmp.exists():
        tmp.unlink()
    con = sqlite3.connect(tmp)
    try:
        con.execute(
            "CREATE TABLE notes(id TEXT PRIMARY KEY, title TEXT, cluster TEXT, tags TEXT, size INTEGER, words INTEGER)"
        )
        con.execute(
            "CREATE VIRTUAL TABLE notes_fts USING fts5(id UNINDEXED, title, tags, body, "
            "tokenize=\"unicode61 remove_diacritics 2\")"
        )
        for n in sorted(notes, key=lambda x: x.id):
            tags = " ".join(n.tags)
            con.execute(
                "INSERT INTO notes VALUES (?,?,?,?,?,?)",
                (n.id, n.title, clusters.get(n.id, ""), tags, n.size, n.words),
            )
            con.execute(
                "INSERT INTO notes_fts(id, title, tags, body) VALUES (?,?,?,?)",
                (n.id, n.title, tags, n.body),
            )
        con.commit()
    except BaseException:
        con.close()
        if tmp.exists():
            tmp.unlink()
        raise
    con.close()
    os.replace(tmp, db_path)


def _fts_query(query: str) -> str:
    words = re.findall(r"\w+", query)
    return " ".join(f'"{w}"*' for w in words)


def search(db_path: Path, query: str, limit: int = 20) -> list:
    q = _fts_query(query)
    if not q or not Path(db_path).exists():
        return []
    con = sqlite3.connect(db_path)
    try:
        rows = con.execute(
            "SELECT id, title, snippet(notes_fts, 3, '[', ']', '…', 12) FROM notes_fts "
            "WHERE notes_fts MATCH ? ORDER BY bm25(notes_fts, 0, 5.0, 3.0, 1.0), id LIMIT ?",
            (q, limit),
        ).fetchall()
    except sqlite3.Error:
        return []
    finally:
        con.close()
    return [{"id": r[0], "title": r[1], "snippet": r[2]} for r in rows]
