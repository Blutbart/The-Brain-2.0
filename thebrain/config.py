"""Konfiguration: Speicherort der App und Liste der eingebundenen Tresore."""
import json
import os
import re
import sys
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path

DEFAULT_EXCLUDE = (".git/", ".obsidian/", ".claude/", ".trash/", "node_modules/", ".thebrain/")


def app_home() -> Path:
    env = os.environ.get("THEBRAIN_HOME")
    if env:
        return Path(env)
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "The Brain 2.0"
    return Path.home() / ".local" / "share" / "the-brain-2"


@dataclass
class VaultConfig:
    id: str
    name: str
    path: str
    exclude: list = field(default_factory=lambda: list(DEFAULT_EXCLUDE))
    cluster_mode: str = "folder"
    cluster_depth: int = 2
    cluster_min_size: int = 3
    catalog_path: "str | None" = "INDEX.md"
    catalog_top_n: int = 10
    title_keys: list = field(default_factory=lambda: ["titel", "title"])
    tag_keys: list = field(default_factory=lambda: ["tags"])


_UMLAUTE = {"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}


def slugify(name: str) -> str:
    s = unicodedata.normalize("NFC", name).casefold()
    for k, v in _UMLAUTE.items():
        s = s.replace(k, v)
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "tresor"


def _registry_file(home: Path) -> Path:
    return Path(home) / "vaults.json"


def load_registry(home: Path) -> list:
    f = _registry_file(home)
    if not f.exists():
        return []
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ValueError(f"Die Datei vaults.json ist fehlerhaft ({e}). Bitte prüfen: {f}") from e
    try:
        vaults = [VaultConfig(**item) for item in data["vaults"]]
        for v in vaults:
            if not all(isinstance(x, list) for x in (v.exclude, v.title_keys, v.tag_keys)):
                raise TypeError("exclude, title_keys und tag_keys müssen Listen sein")
        return vaults
    except (TypeError, KeyError, AttributeError) as e:
        raise ValueError(f"Die Datei vaults.json ist fehlerhaft ({e}). Bitte prüfen: {f}") from e


def _save_registry(home: Path, vaults: list) -> None:
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    payload = {"vaults": [asdict(v) for v in vaults]}
    _registry_file(home).write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def add_vault(home: Path, path: Path, name: "str | None" = None) -> VaultConfig:
    folder = Path(path).expanduser()
    if not folder.is_dir():
        raise ValueError(f"Ordner nicht gefunden: {folder}")
    resolved = str(folder.resolve())
    vaults = load_registry(home)
    if any(v.path == resolved for v in vaults):
        raise ValueError(f"Dieser Ordner ist schon eingebunden: {resolved}")
    final_name = unicodedata.normalize("NFC", name or folder.resolve().name)
    vault_id = slugify(final_name)
    if any(v.id == vault_id for v in vaults):
        raise ValueError(f"Es gibt schon einen Tresor mit der Kennung „{vault_id}“. Bitte anderen Namen wählen.")
    vault = VaultConfig(id=vault_id, name=final_name, path=resolved)
    vaults.append(vault)
    _save_registry(home, vaults)
    return vault


def get_vault(home: Path, vault_id: str) -> VaultConfig:
    for v in load_registry(home):
        if v.id == vault_id:
            return v
    raise KeyError(f"Kein Tresor mit der Kennung „{vault_id}“ eingebunden.")


def vault_data_dir(home: Path, vault_id: str) -> Path:
    d = Path(home) / "vaults" / vault_id
    d.mkdir(parents=True, exist_ok=True)
    return d
