"""Schnellerfassung: Text oder Screenshot als neue Notiz in den Posteingang des Tresors."""
from datetime import datetime
from pathlib import Path

from . import vaultwrite as vw
from .config import VaultConfig

IMAGE_MAX = 10 * 1024 * 1024
MAX_IMAGES = 20
TEXT_MAX = 200_000
PNG_SIG = b"\x89PNG\r\n\x1a\n"


def image_ext(data: bytes) -> str:
    """„.png“ oder „.jpg“ nach dem Dateianfang, sonst „“."""
    if data.startswith(PNG_SIG):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    return ""


def yaml_text(s: str) -> str:
    """Einzeiliger Wert in doppelten Anführungszeichen, ohne Zeichen, die das Lesen stören."""
    s = " ".join(str(s).replace('"', "'").replace("\\", "/").split())
    return f'"{s}"'


def first_words(text: str, n: int = 6) -> str:
    for line in text.splitlines():
        line = line.strip().lstrip("#>-*+ ").strip()
        if line:
            return " ".join(line.split()[:n])
    return ""


def check_images(images: list) -> list:
    if not isinstance(images, list) or len(images) > MAX_IMAGES:
        raise ValueError(f"Höchstens {MAX_IMAGES} Bilder auf einmal.")
    out = []
    for data in images:
        if not isinstance(data, (bytes, bytearray)) or not data:
            raise ValueError("Ein Bild ist leer.")
        if len(data) > IMAGE_MAX:
            raise ValueError("Ein Bild ist größer als 10 MB.")
        ext = image_ext(bytes(data))
        if not ext:
            raise ValueError("Bilder bitte als PNG oder JPEG.")
        out.append((bytes(data), ext))
    return out


def image_markdown(folder_rel: str, name: str, k: int) -> str:
    """Bild-Verweis relativ zur Notiz; spitze Klammern, damit Leerzeichen im Pfad erlaubt sind."""
    return f"![Bild {k}](<{folder_rel}/{name}>)"


def capture(root: Path, vault: VaultConfig, text: str, images: list, now: datetime) -> dict:
    """Schreibt eine neue Notiz <Posteingang>/<JJJJ-MM-TT HHMM> <erste Wörter>.md, Bilder in „…-bilder/“."""
    text = (text or "").replace("\r\n", "\n").strip()
    if len(text) > TEXT_MAX:
        raise ValueError("Der Text ist zu lang.")
    imgs = check_images(images or [])
    if not text and not imgs:
        raise ValueError("Bitte Text eingeben oder einen Screenshot einfügen.")
    inbox = vw.check_folder(vault.inbox_dir)
    words = first_words(text)
    stem0 = vw.safe_stem(f"{now:%Y-%m-%d %H%M} {words or 'Screenshot'}", limit=70)
    # freien Namen für Notiz und Bilderordner gemeinsam suchen
    k = 1
    while True:
        stem = stem0 if k == 1 else f"{stem0} {k}"
        note_rel = f"{inbox}/{stem}.md"
        img_dir = f"{stem}-bilder"
        if not vw.target(root, note_rel).exists() and not vw.target(root, f"{inbox}/{img_dir}").exists():
            break
        k += 1
    title = words if words else f"Screenshot {now:%d.%m.%Y %H:%M}"
    title_key = vault.title_keys[0] if vault.title_keys else "title"
    lines = ["---", f"{title_key}: {yaml_text(title)}", f"erstellt: {now:%Y-%m-%d %H:%M}",
             "quelle: schnellerfassung", "---", ""]
    if text:
        lines += [text, ""]
    written = []
    for i, (data, ext) in enumerate(imgs, 1):
        name = f"bild-{i}{ext}"
        vw.create_file(root, f"{inbox}/{img_dir}/{name}", data)
        written.append(f"{inbox}/{img_dir}/{name}")
        lines += [image_markdown(img_dir, name, i), ""]
    vw.create_file(root, note_rel, ("\n".join(lines).rstrip() + "\n").encode("utf-8"))
    return {"path": note_rel, "id": note_rel[:-3], "images": written}
