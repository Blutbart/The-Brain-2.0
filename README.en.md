# The Brain 2.0

[Deutsch](README.md) · **English**

A local second-brain app for Markdown vaults on the Mac. It reads a folder of notes, displays them with tables, images, links and backlinks, and finds them with a keyword search (⌥⌘K from anywhere, ⌘K in the window) – no cloud, no network. On top of that: quick capture, a planning tool and a prompt generator for Claude. Your notes stay plain Markdown files. The app only writes after a click, backs up before changing an existing note, and deletes only what you confirm in the deletion list, and only to the macOS Trash.

> The app's interface and in-app help are in German. Issues and discussions in English are welcome.

Requirements: a Mac with Apple silicon (M1 or later), macOS 14 or later.

![Overview as a cloud: every note is a point, areas shown as coloured nebulae around the vault](docs/bilder/wolke.webp)

| Search from anywhere | Read with tables and images |
|---|---|
| ![Search with ⌘K and highlighted results](docs/bilder/suche.webp) | ![Reading view of a note with table, image and outline](docs/bilder/lesen.webp) |
| **Keep it tidy** | **Help inside the app** |
| ![Maintenance page with AI check and clean-up lists](docs/bilder/pflege.webp) | ![Help page explaining purpose and goals of the app](docs/bilder/hilfe.webp) |

<sub>The screenshots show a sample vault without real data.</sub>

## Why

- **Markdown is the single source of truth.** Search index, link map and overview are derived and can be rebuilt at any time. You can stop using the app tomorrow and keep every note.
- **Local.** No cloud, no account, no subscription.
- **External services are read-only.** Paperless-ngx and your calendar are read, never changed.
- **You decide, the AI delivers.** AI suggestions are shown as before/after and are only applied when you confirm.

## Installation

1. Download `The Brain 2.0-<version>.zip` from **Releases**.
2. Double-click the ZIP file, then drag **The Brain 2.0** into **Applications**.
3. First launch (the app is not notarized by Apple):
   - **macOS 15 and later:** double-click the app and close the warning. Open *System Settings → Privacy & Security*, scroll down and click **Open Anyway** next to "The Brain 2.0", then confirm with your password.
   - **macOS 14:** right-click the app → **Open** → **Open**.
4. On first start, click "Ordner wählen …" (choose folder) or drag your notes folder from Finder onto the window, then press "Einbinden und einlesen" (add and index).

After that the app opens normally. It can start automatically at login via the app menu.

## Features

- **Search:** ⌥⌘K brings the app to the front from any app. Searches notes, PDFs (including scanned ones via Apple's on-device text recognition), images, calendar events and Paperless-ngx documents.
- **Read:** notes with tables, images, outline, backlinks, link previews on hover, find in note (⌘F).
- **Overview:** the whole vault as a cloud of glowing points, as layers with statistics, or as a list. Positions stay stable between runs.
- **Capture:** quick capture window (⌥⌘J) into your inbox, screenshots via ⌘V. Daily note (⌘D).
- **Plan and prompt:** think a project through in blocks (heading, text, table, image, code), turn it into a structured prompt, copy it or hand it to Claude Code. Optionally create a project folder with CLAUDE.md, STATUS.md and skills.
- **Keep it tidy:** maintenance page with duplicate titles, missing front-matter fields, stale pages, broken and ambiguous links, orphans and open contradictions. Optional AI check for contradictions between related notes.
- **Clean up:** mark notes for deletion (⌥⌘⌫, right-click, ⌘K or from the maintenance page). Nothing happens until you confirm in the deletion list; then the app makes a backup and moves the files to the macOS Trash, with five minutes of undo.
- **Setup prompt:** the app describes your folder structure (without note contents) and builds a prompt asking Claude to suggest instructions and working folders for your vault.
- **Comment instead of edit:** select text and comment; comments are stored as Markdown in a separate folder. Claude can turn them into proposed edits, shown as before/after.
- **Background runs:** hand tasks to Claude Code without a terminal, with permission levels (read only, edit notes, run commands) and a before/after view based on the automatic backup.
- **Safety net:** before every hand-over to Claude Code the app backs up the Markdown files (kept in the app's data folder, not in your vault); restore single files or all changed ones.
- **Follow-ups, tasks, favourites, recent notes, orphans, light and dark mode.**

AI features use your local Claude Code installation (with your own subscription) or, optionally, the Claude API. API keys and tokens are stored only in the macOS Keychain, never in a file.

## Keyboard shortcuts

| Shortcut | Action |
|---|---|
| ⌥⌘K | from any app: bring The Brain to the front and search |
| ⌥⌘J | from any app: quick capture into the inbox |
| ⌘K | search in the window |
| ⌘F | find in the open note |
| ⌘D | create or open the daily note |
| ⌘N / ⇧⌘P | new plan / planning tool |
| ⇧⌘E | add an entry to the open note (with AI or appended) |
| ⌥⌘M | comment on the selected text |
| ⌥⌘⌫ | mark the open note for deletion |
| ⌘R | re-index the vault |
| ⌘1 · ⌘2 · ⌘3 | overview: layers · cloud · list |
| ⌘[ / ⌘] | back / forward |
| ⌘? | help |

## Where your data lives

The only file the app writes into your vault on its own is the optional catalog `INDEX.md` (never overwriting an existing foreign one). Notes it creates on your click (inbox, plans, projects, comments) are ordinary Markdown files. Everything else – link map, layout, search database, settings, backups, log – lives in `~/Library/Application Support/The Brain 2.0`.

## Build it yourself

Only the Command Line Tools are needed (`xcode-select --install`), no Xcode.

```
sh mac/build.sh install
```

The script downloads a pinned Python (python-build-standalone, version and checksum in `mac/python.env`), compiles the shell with `swiftc`, signs ad hoc and copies the app to `/Applications`. `sh mac/smoke.sh` checks the built app.

## Command line

The core also runs without the UI (Python 3.11 or later from the source folder, or the Python inside the app):

```
python3 -m thebrain vault add <path> [--name NAME]   # add a folder as a vault
python3 -m thebrain index <id>                       # index, link map, search, catalog
python3 -m thebrain search <id> <text>               # search a vault
python3 -m thebrain serve --open                     # UI in the browser (for development)
```

## Development

Python standard library only, UI without third-party libraries and without a build step (`thebrain/web/`), the macOS shell in a single Swift file (`mac/Sources/main.swift`).

Tests: `python3 -m unittest discover -s tests -v`

See [CONTRIBUTING.md](CONTRIBUTING.md) for how to report bugs, suggest ideas and send pull requests.

## License

The Brain 2.0 is free software under the [MIT License](LICENSE). The app bundle also contains a Python runtime with its own free licenses; see [DRITTANBIETER.md](DRITTANBIETER.md) (third-party notices).

## Support

The app is free. If you would like to support its development, you can do so via [GitHub Sponsors](https://github.com/sponsors/Blutbart). Thank you!
