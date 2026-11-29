"""Konfiguration: Speicherort der App und Liste der eingebundenen Tresore."""
import json
import os
import re
import shutil
import sys
import tempfile
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path

CLUSTER_MODES = ("folder", "tag")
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
    text = json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    fd, tmp = tempfile.mkstemp(dir=home, prefix=".vaults-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, _registry_file(home))
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def add_vault(home: Path, path: Path, name: "str | None" = None, catalog: bool = True) -> VaultConfig:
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
    vault = VaultConfig(id=vault_id, name=final_name, path=resolved,
                        catalog_path="INDEX.md" if catalog else None)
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


def validate_exclude(rules: list) -> list:
    out = []
    for r in rules:
        if not isinstance(r, str):
            raise ValueError("Ausschlussregeln müssen Text sein.")
        r = unicodedata.normalize("NFC", r.strip())
        if not r:
            continue
        if ".." in r or "\\" in r:
            raise ValueError(f"Ungültige Ausschlussregel „{r}“: „..“ und „\\“ sind nicht erlaubt.")
        if r not in out:
            out.append(r)
    return out


def _check_range(name: str, value, lo: int, hi: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not lo <= value <= hi:
        raise ValueError(f"{name} muss eine ganze Zahl von {lo} bis {hi} sein.")
    return value


def update_vault(home: Path, vault_id: str, *, name: "str | None" = None, exclude: "list | None" = None,
                 cluster_depth: "int | None" = None, cluster_min_size: "int | None" = None,
                 catalog: "bool | None" = None, cluster_mode: "str | None" = None) -> VaultConfig:
    vaults = load_registry(home)
    for v in vaults:
        if v.id == vault_id:
            break
    else:
        raise KeyError(f"Kein Tresor mit der Kennung „{vault_id}“ eingebunden.")
    if cluster_mode is not None and cluster_mode not in CLUSTER_MODES:
        raise ValueError("Bereiche bilden nach: erlaubt sind nur Ordner oder Tags.")
    if name is not None:
        name = unicodedata.normalize("NFC", name.strip())
        if not name:
            raise ValueError("Der Name darf nicht leer sein.")
        v.name = name
    if exclude is not None:
        v.exclude = validate_exclude(exclude)
    if cluster_depth is not None:
        v.cluster_depth = _check_range("Die Cluster-Tiefe", cluster_depth, 1, 10)
    if cluster_min_size is not None:
        v.cluster_min_size = _check_range("Die Mindestgröße", cluster_min_size, 1, 1000)
    if catalog is not None:
        v.catalog_path = "INDEX.md" if catalog else None
    if cluster_mode is not None:
        v.cluster_mode = cluster_mode
    _save_registry(home, vaults)
    return v


def remove_vault(home: Path, vault_id: str) -> VaultConfig:
    vaults = load_registry(home)
    keep = [v for v in vaults if v.id != vault_id]
    if len(keep) == len(vaults):
        raise KeyError(f"Kein Tresor mit der Kennung „{vault_id}“ eingebunden.")
    removed = next(v for v in vaults if v.id == vault_id)
    _save_registry(home, keep)
    base = (Path(home) / "vaults").resolve()
    data = (Path(home) / "vaults" / vault_id)
    if data.is_dir() and not data.is_symlink() and data.resolve().parent == base:
        shutil.rmtree(data)
    return removed
