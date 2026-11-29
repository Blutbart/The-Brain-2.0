"""Kommandozeile: python3 -m thebrain ..."""
import argparse
import sys
from pathlib import Path

from .config import add_vault, app_home, load_registry, vault_data_dir
from .indexer import run_index
from .store import search


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="thebrain", description="The Brain 2.0 – Tresor-Verwaltung und Indexer")
    sub = p.add_subparsers(dest="cmd", required=True)
    vault = sub.add_parser("vault", help="Tresore verwalten")
    vsub = vault.add_subparsers(dest="vcmd", required=True)
    add = vsub.add_parser("add", help="Ordner als Tresor einbinden")
    add.add_argument("pfad")
    add.add_argument("--name")
    vsub.add_parser("list", help="Eingebundene Tresore anzeigen")
    idx = sub.add_parser("index", help="Tresor einlesen und Ausgaben erzeugen")
    idx.add_argument("id")
    se = sub.add_parser("search", help="Im Tresor suchen")
    se.add_argument("id")
    se.add_argument("suchtext", nargs="+")
    return p


def main(argv=None) -> int:
    args = _build_parser().parse_args(argv)
    home = app_home()
    try:
        if args.cmd == "vault" and args.vcmd == "add":
            v = add_vault(home, Path(args.pfad), args.name)
            print(f"Tresor eingebunden: {v.name} (Kennung: {v.id})")
            print(f"Ausschlüsse ändern: {home / 'vaults.json'}")
            return 0
        if args.cmd == "vault" and args.vcmd == "list":
            vaults = load_registry(home)
            if not vaults:
                print("Noch kein Tresor eingebunden.")
            for v in vaults:
                print(f"{v.id}\t{v.name}\t{v.path}")
            return 0
        if args.cmd == "index":
            r = run_index(home, args.id)
            print(f"{r.notes} Notizen, {r.edges} Verweise, {r.broken} kaputte Verweise, "
                  f"{r.ambiguous} mehrdeutige Verweise, {r.skipped} übersprungen.")
            for w in r.warnings:
                print(f"Warnung: {w}")
            print(f"Katalog: {r.catalog}")
            print(f"Dauer: {r.seconds:.1f} s")
            if r.catalog.startswith("Konflikt"):
                return 2
            return 1 if r.catalog.startswith("Fehler") else 0
        if args.cmd == "search":
            from .config import get_vault
            get_vault(home, args.id)
            hits = search(vault_data_dir(home, args.id) / "index.sqlite", " ".join(args.suchtext))
            if not hits:
                print("Keine Treffer.")
            for h in hits:
                print(f"{h['id']}\t{h['title']}\t{h['snippet']}")
            return 0
    except KeyError as e:
        print(f"Fehler: {e.args[0]}", file=sys.stderr)
        return 1
    except (ValueError, OSError) as e:
        print(f"Fehler: {e}", file=sys.stderr)
        return 1
    return 1


if __name__ == "__main__":
    sys.exit(main())
