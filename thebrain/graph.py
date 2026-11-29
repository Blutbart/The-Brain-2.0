"""Verweise auflösen, Cluster bestimmen und die Landkarte (graph.json) bauen."""
import json
import posixpath
import unicodedata
from dataclasses import dataclass, field

from .config import VaultConfig
from .note import Note


@dataclass
class Resolution:
    edges: list = field(default_factory=list)
    broken: list = field(default_factory=list)
    ambiguous: list = field(default_factory=list)


def _key(s: str) -> str:
    return unicodedata.normalize("NFC", s).casefold()


def _common_prefix(a: str, b: str) -> int:
    n = 0
    for x, y in zip(a.split("/") if a else [], b.split("/") if b else []):
        if x != y:
            break
        n += 1
    return n


def resolve_links(notes: list) -> Resolution:
    by_base: dict = {}
    for n in notes:
        by_base.setdefault(_key(posixpath.basename(n.id)), []).append(n.id)
    edges, broken, ambiguous = set(), set(), {}
    for n in notes:
        src_dir = posixpath.dirname(n.id)
        for link in n.links:
            target = link.target
            if target.lower().endswith(".md"):
                target = target[:-3]
            tkey = _key(target).strip("/")
            if not tkey:
                continue
            base = tkey.rsplit("/", 1)[-1]
            cands = by_base.get(base, [])
            if "/" in tkey:
                cands = [c for c in cands if _key(c) == tkey or _key(c).endswith("/" + tkey)]
            cands = sorted(set(cands))
            if not cands:
                broken.add((n.id, link.target))
                continue
            if len(cands) == 1:
                chosen = cands[0]
            else:
                chosen = sorted(cands, key=lambda c: (-_common_prefix(src_dir, posixpath.dirname(c)), c))[0]
                ambiguous[(n.id, link.target)] = {
                    "source": n.id, "target": link.target, "chosen": chosen, "candidates": cands,
                }
            if chosen != n.id:
                edges.add((n.id, chosen))
    return Resolution(
        edges=sorted(edges),
        broken=sorted(broken),
        ambiguous=[ambiguous[k] for k in sorted(ambiguous)],
    )


def cluster_of(note: Note, mode: str) -> str:
    if mode == "tag":
        return sorted(note.tags, key=str.casefold)[0] if note.tags else ""
    return posixpath.dirname(note.path)


def _label(cluster_id: str, vault_name: str) -> str:
    return cluster_id.rsplit("/", 1)[-1] if cluster_id else vault_name


def build_graph(vault: VaultConfig, notes: list, res: Resolution) -> dict:
    indeg: dict = {}
    outdeg: dict = {}
    for s, t in res.edges:
        outdeg[s] = outdeg.get(s, 0) + 1
        indeg[t] = indeg.get(t, 0) + 1
    counts: dict = {}
    nodes = []
    for n in sorted(notes, key=lambda x: x.id):
        c = cluster_of(n, vault.cluster_mode)
        counts[c] = counts.get(c, 0) + 1
        nodes.append({
            "id": n.id, "title": n.title, "cluster": c, "size": n.size, "words": n.words,
            "tags": list(n.tags), "in": indeg.get(n.id, 0), "out": outdeg.get(n.id, 0),
        })
    clusters = [{"id": c, "label": _label(c, vault.name), "count": counts[c]} for c in sorted(counts)]
    return {
        "version": 1,
        "vault": {"id": vault.id, "name": vault.name},
        "stats": {
            "notes": len(nodes), "edges": len(res.edges), "broken": len(res.broken),
            "ambiguous": len(res.ambiguous), "clusters": len(clusters),
        },
        "clusters": clusters,
        "nodes": nodes,
        "edges": [list(e) for e in res.edges],
        "broken": [list(b) for b in res.broken],
        "ambiguous": res.ambiguous,
    }


def dump_json(obj: dict) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=1) + "\n"
