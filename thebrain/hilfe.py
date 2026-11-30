"""Hilfe „Sinn, Ziel und Zweck“ als eigenständige Seite.

Die Hilfe steht nur in web/hilfe.html und web/hilfe.css. In der App lädt help.js sie unter #/hilfe.
Zum Weitergeben baut ``python3 -m thebrain hilfe <datei>`` daraus eine einzelne HTML-Datei mit
eingebettetem Stil, die ohne Netz und ohne die App in jedem Browser läuft.
"""
from pathlib import Path

WEB_DIR = Path(__file__).resolve().parent / "web"
CSS_LINK = '<link rel="stylesheet" href="/static/hilfe.css">'


def standalone(web_dir: Path = WEB_DIR) -> str:
    html = (web_dir / "hilfe.html").read_text(encoding="utf-8")
    css = (web_dir / "hilfe.css").read_text(encoding="utf-8")
    if html.count(CSS_LINK) != 1:
        raise ValueError("hilfe.html muss hilfe.css genau einmal einbinden.")
    style = "<style>\n" + css.rstrip() + "\nbody { margin: 0; background: var(--m-bg); }\n</style>"
    return html.replace(CSS_LINK, style)


def write_standalone(target: Path, web_dir: Path = WEB_DIR) -> Path:
    target = Path(target)
    if target.is_dir():
        target = target / "The Brain 2.0 Hilfe.html"
    target.write_text(standalone(web_dir), encoding="utf-8")
    return target
