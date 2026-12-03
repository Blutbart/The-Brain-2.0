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

from .vaultwrite import check_folder

CLUSTER_MODES = ("folder", "tag")
FOLDER_KEYS = ("inbox_dir", "plan_dir", "project_dir", "template_dir")
FOLDER_LABELS = {"inbox_dir": "Posteingang", "plan_dir": "Vorplanung", "project_dir": "Projekte",
                 "template_dir": "Vorlagen"}
DEFAULT_EXCLUDE = (".git/", ".obsidian/", ".claude/", ".trash/", "node_modules/", ".thebrain/")
# Stufe 8b: Gebrauchsdateien (Anweisungen, Projektstand) bleiben durchsuchbar, aber nie in der Pflege
DEFAULT_USAGE_FILES = ("CLAUDE.md", "AGENTS.md", "GEMINI.md", "STATUS.md", "README.md", "UEBERGABE.md",
                       "ENTSCHEIDUNGEN.md", "IDEEN.md")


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
    # Ordner im Tresor, in die die App nach einem Klick schreibt (Stufe 4); werden beim ersten Schreiben angelegt
    inbox_dir: str = "Posteingang"
    plan_dir: str = "Vorplanung"
    project_dir: str = "Projekte"
    template_dir: str = "Vorlagen"
    watch: bool = True  # bei Dateiänderungen automatisch neu einlesen
    # Stufe 5
    review_field: str = "wiedervorlage"  # Feld im Kopf für die Wiedervorlage
    daily_dir: str = ""                  # Ordner der Tagesnotizen; leer = Posteingang
    pdf_search: bool = True              # PDFs mit Textebene durchsuchen
    ocr: bool = True                     # Stufe 6: Text in Scans und Bildern erkennen (Apple Vision, nur mit Hülle)
    backup: bool = True                  # vor Übergabe an Claude Code sichern
    backup_keep: int = 10                # so viele Sicherungen je Tresor
    # Stufe 7: Pflege und Kommentare
    care_required: list = field(default_factory=list)  # Pflichtfelder im Kopf (leer = Prüfung aus)
    care_updated_field: str = "aktualisiert"           # Datumsfeld für „veraltet“
    care_stale_months: int = 12                        # Frist in Monaten (1–60)
    care_conflict_word: str = "Widerspr"               # Suchwort für Widerspruchs-Abschnitte
    comment_dir: str = "Kommentare"                    # Ordner der Kommentar-Dateien (wird nie eingelesen)
    check_max: int = 20                                # KI-Prüfung: höchstens so viele Notizen je Durchgang
    # Stufe 8b: Pflege schärfen, Aufnahmeregel, Rückfluss
    usage_files: list = field(default_factory=lambda: list(DEFAULT_USAGE_FILES))  # nie in der Pflege, nie löschen
    care_exclude: list = field(default_factory=list)   # nur aus der Pflege ausblenden (Schreibweise wie exclude)
    care_thin_chars: int = 400                         # dünne Hauptseite: weniger Zeichen als …
    care_thin_mentions: int = 5                        # … bei mindestens so vielen Rückverweisen
    care_missing_min: int = 3                          # fehlende Seite: so viele Notizen verweisen ins Leere darauf
    care_sources_field: str = "quellen"                # Kopf-Feld mit Quellenangaben (leer = Prüfung aus)
    intake_heading: str = "Was ins Brain gehört"       # Überschrift der Aufnahmeregel in CLAUDE.md/AGENTS.md (leer = aus)
    status_file: str = "STATUS.md"                     # Statusdatei in Projektordnern (leer = Rückfluss-Prüfung aus)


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
            if not all(isinstance(getattr(v, k), str) for k in FOLDER_KEYS) or not isinstance(v.watch, bool):
                raise TypeError("Ordner-Einstellungen müssen Text sein, watch ja/nein")
            if not (isinstance(v.review_field, str) and isinstance(v.daily_dir, str)
                    and isinstance(v.pdf_search, bool) and isinstance(v.backup, bool) and isinstance(v.ocr, bool)
                    and isinstance(v.backup_keep, int) and not isinstance(v.backup_keep, bool)):
                raise TypeError("Einstellungen der Stufe 5 haben einen falschen Typ")
            if not (isinstance(v.care_required, list) and all(isinstance(x, str) for x in v.care_required)
                    and isinstance(v.care_updated_field, str) and isinstance(v.care_conflict_word, str)
                    and isinstance(v.comment_dir, str) and v.comment_dir.strip()
                    and all(isinstance(x, int) and not isinstance(x, bool) for x in (v.care_stale_months, v.check_max))):
                raise TypeError("Einstellungen der Stufe 7 haben einen falschen Typ")
            if not (all(isinstance(x, list) and all(isinstance(y, str) for y in x) for x in (v.usage_files, v.care_exclude))
                    and all(isinstance(x, str) for x in (v.care_sources_field, v.intake_heading, v.status_file))
                    and all(isinstance(x, int) and not isinstance(x, bool)
                            for x in (v.care_thin_chars, v.care_thin_mentions, v.care_missing_min))):
                raise TypeError("Einstellungen der Stufe 8b haben einen falschen Typ")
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


def effective_exclude(v: VaultConfig) -> list:
    """Ausschlüsse des Tresors plus der Kommentar-Ordner (V7, V34: nie einlesen, nie sichern, nie beobachten)."""
    rule = "/" + v.comment_dir.strip("/") + "/"
    return list(v.exclude) + ([rule] if rule not in v.exclude else [])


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


BACKUP_KEEP_RANGE = (3, 50)
_FIELD_NAME = re.compile(r"^[A-Za-zÄÖÜäöüß0-9_-]{1,40}$")


def check_field_name(name) -> str:
    if not isinstance(name, str) or not _FIELD_NAME.match(name.strip()):
        raise ValueError("Feldname der Wiedervorlage: nur Buchstaben, Ziffern, „-“ und „_“, höchstens 40 Zeichen.")
    return unicodedata.normalize("NFC", name.strip()).casefold()


STALE_RANGE = (1, 60)
CHECK_MAX_RANGE = (5, 100)
REQUIRED_MAX = 20


def _care_field(name, label: str) -> str:
    if not isinstance(name, str) or not _FIELD_NAME.match(name.strip()):
        raise ValueError(f"{label}: nur Buchstaben, Ziffern, „-“ und „_“, höchstens 40 Zeichen.")
    return unicodedata.normalize("NFC", name.strip()).casefold()


def _check_stage7(care_required, care_updated_field, care_stale_months, care_conflict_word, comment_dir,
                  check_max) -> dict:
    out = {}
    if care_required is not None:
        if not isinstance(care_required, list):
            raise ValueError("Pflichtfelder: bitte eine Liste angeben.")
        seen = []
        for x in care_required:
            if isinstance(x, str) and not x.strip():
                continue
            f = _care_field(x, "Pflichtfeld")
            if f not in seen:
                seen.append(f)
        if len(seen) > REQUIRED_MAX:
            raise ValueError(f"Höchstens {REQUIRED_MAX} Pflichtfelder.")
        out["care_required"] = seen
    if care_updated_field is not None:
        out["care_updated_field"] = _care_field(care_updated_field, "Feld für „aktualisiert“")
    if care_stale_months is not None:
        out["care_stale_months"] = _check_range("Die Frist für „veraltet“", care_stale_months, *STALE_RANGE)
    if care_conflict_word is not None:
        w = unicodedata.normalize("NFC", care_conflict_word.strip()) if isinstance(care_conflict_word, str) else ""
        if not 2 <= len(w) <= 40 or _CONTROL_CHARS.search(w):
            raise ValueError("Suchwort für Widersprüche: 2 bis 40 Zeichen.")
        out["care_conflict_word"] = w
    if comment_dir is not None:
        try:
            out["comment_dir"] = check_folder(comment_dir)
        except ValueError:
            raise ValueError("Ordner für Kommentare: bitte einen Ordner im Tresor angeben "
                             "(ohne „..“, nicht versteckt).") from None
    if check_max is not None:
        out["check_max"] = _check_range("Höchstzahl der Notizen je Prüfung", check_max, *CHECK_MAX_RANGE)
    return out


_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")

THIN_CHARS_RANGE = (50, 5000)
THIN_MENTIONS_RANGE = (2, 100)
MISSING_MIN_RANGE = (2, 50)
LIST_MAX_8B = 50
_FILE_NAME = re.compile(r"^[^/\\\x00-\x1f\x7f]{1,80}$")


def _name_list(values, label: str, check) -> list:
    if not isinstance(values, list):
        raise ValueError(f"{label}: bitte eine Liste angeben.")
    out = []
    for x in values:
        if isinstance(x, str) and not x.strip():
            continue
        if not isinstance(x, str):
            raise ValueError(f"{label}: nur Text.")
        x = check(unicodedata.normalize("NFC", x.strip()))
        if x not in out:
            out.append(x)
    if len(out) > LIST_MAX_8B:
        raise ValueError(f"{label}: höchstens {LIST_MAX_8B} Einträge.")
    return out


def _check_file_name(x: str) -> str:
    if not _FILE_NAME.match(x) or x in (".", ".."):
        raise ValueError(f"Gebrauchsdateien: „{x}“ ist kein Dateiname (ohne „/“).")
    return x


def _check_optional_text(value, label: str, max_len: int = 80) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{label}: bitte Text angeben.")
    w = unicodedata.normalize("NFC", value.strip())
    if len(w) > max_len or _CONTROL_CHARS.search(w):
        raise ValueError(f"{label}: höchstens {max_len} Zeichen.")
    return w


def check_stage8b(changes: dict) -> dict:
    """Prüft die Einstellungen der Stufe 8b (nur die übergebenen)."""
    out = {}
    if changes.get("usage_files") is not None:
        out["usage_files"] = _name_list(changes["usage_files"], "Gebrauchsdateien", _check_file_name)
    if changes.get("care_exclude") is not None:
        rules = changes["care_exclude"]
        if not isinstance(rules, list):
            raise ValueError("Pflege-Ausschlüsse: bitte eine Liste angeben.")
        try:
            out["care_exclude"] = validate_exclude(rules)
        except ValueError as e:
            raise ValueError(str(e).replace("Ausschlussregel", "Pflege-Ausschluss")) from None
        if len(out["care_exclude"]) > LIST_MAX_8B:
            raise ValueError(f"Pflege-Ausschlüsse: höchstens {LIST_MAX_8B} Einträge.")
    for key, label, rng in (("care_thin_chars", "Dünne Seite: Zeichen", THIN_CHARS_RANGE),
                            ("care_thin_mentions", "Dünne Seite: Rückverweise", THIN_MENTIONS_RANGE),
                            ("care_missing_min", "Fehlende Seite: Notizen", MISSING_MIN_RANGE)):
        if changes.get(key) is not None:
            out[key] = _check_range(label, changes[key], *rng)
    if changes.get("care_sources_field") is not None:
        f = changes["care_sources_field"]
        out["care_sources_field"] = "" if isinstance(f, str) and not f.strip() else _care_field(f, "Feld für Quellen")
    if changes.get("intake_heading") is not None:
        out["intake_heading"] = _check_optional_text(changes["intake_heading"], "Überschrift der Aufnahmeregel")
    if changes.get("status_file") is not None:
        f = _check_optional_text(changes["status_file"], "Statusdatei")
        out["status_file"] = _check_file_name(f) if f else ""
    return out


STAGE8B_KEYS = ("usage_files", "care_exclude", "care_thin_chars", "care_thin_mentions", "care_missing_min",
                "care_sources_field", "intake_heading", "status_file")


def update_vault(home: Path, vault_id: str, *, name: "str | None" = None, exclude: "list | None" = None,
                 cluster_depth: "int | None" = None, cluster_min_size: "int | None" = None,
                 catalog: "bool | None" = None, cluster_mode: "str | None" = None,
                 watch: "bool | None" = None, review_field: "str | None" = None,
                 daily_dir: "str | None" = None, pdf_search: "bool | None" = None,
                 backup: "bool | None" = None, backup_keep: "int | None" = None, ocr: "bool | None" = None,
                 care_required: "list | None" = None, care_updated_field: "str | None" = None,
                 care_stale_months: "int | None" = None, care_conflict_word: "str | None" = None,
                 comment_dir: "str | None" = None, check_max: "int | None" = None,
                 stage8b: "dict | None" = None, **folders) -> VaultConfig:
    vaults = load_registry(home)
    for v in vaults:
        if v.id == vault_id:
            break
    else:
        raise KeyError(f"Kein Tresor mit der Kennung „{vault_id}“ eingebunden.")
    if cluster_mode is not None and cluster_mode not in CLUSTER_MODES:
        raise ValueError("Bereiche bilden nach: erlaubt sind nur Ordner oder Tags.")
    unknown = set(folders) - set(FOLDER_KEYS)
    if unknown:
        raise TypeError(f"Unbekannte Einstellung: {', '.join(sorted(unknown))}")
    checked = {}
    for k, val in folders.items():
        if val is None:
            continue
        try:
            checked[k] = check_folder(val)
        except ValueError:
            raise ValueError(f"Ordner für {FOLDER_LABELS[k]}: bitte einen Ordner im Tresor angeben "
                             "(ohne „..“, nicht versteckt).") from None
    if watch is not None and not isinstance(watch, bool):
        raise ValueError("Automatisch neu einlesen: nur an oder aus.")
    for flag, label in ((pdf_search, "PDFs durchsuchen"), (backup, "Sicherung"), (ocr, "Texterkennung")):
        if flag is not None and not isinstance(flag, bool):
            raise ValueError(f"{label}: nur an oder aus.")
    if review_field is not None:
        review_field = check_field_name(review_field)
    if backup_keep is not None:
        backup_keep = _check_range("Die Zahl der Sicherungen", backup_keep, *BACKUP_KEEP_RANGE)
    if daily_dir is not None:
        if not isinstance(daily_dir, str):
            raise ValueError("Ordner für Tagesnotizen: bitte Text angeben.")
        if daily_dir.strip().strip("/"):
            try:
                daily_dir = check_folder(daily_dir)
            except ValueError:
                raise ValueError("Ordner für Tagesnotizen: bitte einen Ordner im Tresor angeben "
                                 "(ohne „..“, nicht versteckt).") from None
        else:
            daily_dir = ""
    stage7 = _check_stage7(care_required, care_updated_field, care_stale_months, care_conflict_word, comment_dir,
                           check_max)
    s8 = check_stage8b(stage8b or {})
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
    for k, val in checked.items():
        setattr(v, k, val)
    if watch is not None:
        v.watch = watch
    for k, val in (("review_field", review_field), ("daily_dir", daily_dir), ("pdf_search", pdf_search),
                   ("backup", backup), ("backup_keep", backup_keep), ("ocr", ocr)):
        if val is not None:
            setattr(v, k, val)
    for k, val in stage7.items():
        setattr(v, k, val)
    for k, val in s8.items():
        setattr(v, k, val)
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
