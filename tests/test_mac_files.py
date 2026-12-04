"""Prüft die Bau-Dateien der Mac-Hülle, soweit das ohne Mac geht (übersetzt wird im Mac-Job der CI)."""
import plistlib
import re
import unittest
from pathlib import Path

import thebrain

MAC = Path(__file__).resolve().parent.parent / "mac"


class MacFilesTests(unittest.TestCase):
    def test_info_plist(self):
        data = plistlib.loads((MAC / "Info.plist").read_bytes())
        self.assertEqual(data["CFBundleIdentifier"], "io.github.blutbart.thebrain")
        self.assertEqual(data["CFBundleExecutable"], "TheBrain")
        self.assertEqual(data["LSMinimumSystemVersion"], "14.0")
        self.assertEqual(data["CFBundleShortVersionString"], "__VERSION__")

    def test_info_plist_accepts_folders(self):
        data = plistlib.loads((MAC / "Info.plist").read_bytes())
        types = data["CFBundleDocumentTypes"]
        folder = [t for t in types if "public.folder" in t.get("LSItemContentTypes", [])]
        self.assertEqual(len(folder), 1)
        self.assertEqual(folder[0]["CFBundleTypeRole"], "Viewer")
        self.assertEqual(folder[0]["LSHandlerRank"], "Alternate")

    def test_version_is_0_10_0(self):
        self.assertEqual(thebrain.__version__, "0.10.1")

    def test_swift_trash_falls_back_to_finder(self):
        # Abnahme 8a: trashItem lehnt manche Dateien in iCloud Drive ab („keine Zugriffsrechte“) -> über den Finder
        swift = (MAC / "Sources" / "main.swift").read_text(encoding="utf-8")
        self.assertIn("NSWorkspace.shared.recycle(", swift)
        # dritter Weg: den Finder selbst bitten (er darf in den Papierkorb von iCloud Drive), mit Begründung im Info.plist
        self.assertIn('tell application \\"Finder\\" to delete', swift)
        self.assertIn("NSAppleEventsUsageDescription", (MAC / "Info.plist").read_text(encoding="utf-8"))
        self.assertNotIn("removeItem(", swift.split("private func trashMode", 1)[1].split("let cliArgs", 1)[0])

    def test_swift_has_trash_mode(self):
        # Stufe 8a: Papierkorb über FileManager.trashItem, nie endgültig; Menüs für Vormerken und Löschliste
        swift = (MAC / "Sources" / "main.swift").read_text(encoding="utf-8")
        for part in ('cliValue("--trash")', "fm.trashItem(at:", 'env["THEBRAIN_TRASH_HELPER"] = exe',
                     'item("Zum Löschen vormerken", #selector(trashMark), "\\u{8}", [.command, .option])',
                     'item("Löschliste", #selector(openTrash))', "window.TheBrain.go('#/loeschen')",
                     "window.TheBrain.trashMark()"):
            self.assertIn(part, swift)
        self.assertNotIn("removeItem(", swift)
        smoke = (MAC / "smoke.sh").read_text(encoding="utf-8")
        self.assertIn("--trash", smoke)

    def test_shell_stage_6_menus(self):
        swift = (MAC / "Sources" / "main.swift").read_text(encoding="utf-8")
        for part in ('item("Eintrag …", #selector(openEntry), "e", [.command, .shift])',
                     'item("Paperless", #selector(openPaperless))', 'item("Läufe", #selector(openRuns))',
                     "window.TheBrain.openEntry()", "window.TheBrain.go('#/paperless')"):
            self.assertIn(part, swift)

    def test_shell_stage_4(self):
        swift = (MAC / "Sources" / "main.swift").read_text(encoding="utf-8")
        # Nur Ordner fängt die Hülle beim Ziehen ab; Dateien (Bilder) gehen an die Webansicht
        drop = swift.split("final class DropWebView")[1].split("final class AppDelegate")[0]
        self.assertIn("isDirectoryKey", drop)
        self.assertIn("if !hasFolder(sender) { return super.performDragOperation(sender) }", drop)
        # Erfassen-Kürzel, Menüs, Zwischenablage, Ordnerwahl für den Assistenten
        for part in ('"Erfassen …"', '"Neue Planung"', '"Zufällige Notiz"', "NSPasteboard.general.setString",
                     'case "closeCapture"', 'purpose == "setup"', "canCreateDirectories = true"):
            self.assertIn(part, swift)

    def test_shell_stage_5(self):
        swift = (MAC / "Sources" / "main.swift").read_text(encoding="utf-8")
        build = (MAC / "build.sh").read_text(encoding="utf-8")
        # PDF-Text: eigener Modus ohne Fenster, vor dem Start der App; Kern bekommt den Pfad der Hülle
        self.assertIn("import PDFKit", swift)
        self.assertIn("-framework PDFKit", build)
        self.assertLess(swift.index('cliValue("--pdf-text")'), swift.index("let app = NSApplication.shared"))
        self.assertIn('env["THEBRAIN_PDF_HELPER"]', swift)
        for part in ('item("Tagesnotiz", #selector(dailyNote), "d")',
                     'item("Im Editor öffnen", #selector(openInEditor), "e", [.command, .option])',
                     'item("Suchen in Notiz", #selector(findInNote), "f")',
                     'item("Wiedervorlage", #selector(openReview))', 'item("Sicherungen", #selector(openBackups))',
                     'item("Waisen", #selector(openOrphans))',
                     'forKey: "pageZoom"'):
            self.assertIn(part, swift)
        smoke = (MAC / "smoke.sh").read_text(encoding="utf-8")
        self.assertIn("--pdf-text", smoke)

    def test_shell_ocr_with_vision(self):
        swift = (MAC / "Sources" / "main.swift").read_text(encoding="utf-8")
        build = (MAC / "build.sh").read_text(encoding="utf-8")
        smoke = (MAC / "smoke.sh").read_text(encoding="utf-8")
        # Texterkennung: Apple Vision, genau, deutsch und englisch, vor dem Start der App
        self.assertIn("import Vision", swift)
        self.assertIn("-framework Vision", build)
        for part in ("VNRecognizeTextRequest", "recognitionLevel = .accurate", '"de-DE", "en-US"',
                     '"--ocr"', '"--ocr-max"', "ocrEmptyChars = 20"):
            self.assertIn(part, swift)
        app_start = swift.index("let app = NSApplication.shared")
        self.assertLess(swift.index('cliValue("--image-text")'), app_start)
        for part in ("--ocr", "--image-text", "leuchtturm"):
            self.assertIn(part, smoke)

    def test_shell_overview_shortcuts(self):
        # Abnahme A2: ⌘1/⌘2/⌘3 springen direkt in Schichten, Wolke, Liste
        swift = (MAC / "Sources" / "main.swift").read_text(encoding="utf-8")
        for title, key, mode in (("Schichten", "1", "layers"), ("Wolke", "2", "cloud"), ("Liste", "3", "list")):
            self.assertIn(f'item("{title}", #selector(show_{mode}), "{key}")', swift)
            self.assertIn(f'window.TheBrain.showOverview(\'{mode}\')', swift)

    def test_install_registers_app(self):
        # Abnahme A10: nach dem Kopieren bei macOS anmelden (open -a, Spotlight, Launchpad)
        build = (MAC / "build.sh").read_text(encoding="utf-8")
        inst = build.split('if [ "$INSTALL" = 1 ]; then', 1)[1]
        self.assertIn('"$LSREG" -f "$TARGET/The Brain 2.0.app"', inst)
        self.assertLess(inst.index("ditto"), inst.index('"$LSREG" -f'))

    def test_python_env_complete(self):
        env = dict(line.split("=", 1) for line in (MAC / "python.env").read_text(encoding="utf-8").splitlines()
                   if line and not line.startswith("#"))
        self.assertEqual(set(env), {"PY_VERSION", "PBS_TAG", "PBS_FILE", "PBS_SHA256"})
        self.assertTrue(env["PY_VERSION"].startswith("3.13."))
        self.assertEqual(env["PBS_FILE"],
                         f"cpython-{env['PY_VERSION']}+{env['PBS_TAG']}-aarch64-apple-darwin-install_only_stripped.tar.gz")
        self.assertRegex(env["PBS_SHA256"], r"^[0-9a-f]{64}$")

    def test_start_error_shown_natively(self):
        # 0.10.1: kein leeres Fenster mehr. Start- und Fehleranzeige nativ, Startbericht zum Kopieren,
        # Zeitlimit für die Oberfläche, Hinweis auf die Quarantäne
        swift = (MAC / "Sources" / "main.swift").read_text(encoding="utf-8")
        for part in ("final class StartOverlay: NSView", "private func showStartError(", "private func startReport(",
                     '"Protokoll kopieren"', '"Protokollordner öffnen"', '"Neu starten"', "com.apple.quarantine",
                     "/AppTranslocation/", 'case "uiReady":', 'case "jsError":', "private func startUiWatch()",
                     "didFailProvisionalNavigation", '"startbericht.txt"', '"core-stderr.log", "core.log"',
                     "container.addSubview(overlay)"):
            self.assertIn(part, swift)
        self.assertNotIn("loadHTMLString", swift)  # Meldungen nicht mehr als HTML in der Webansicht
        app = (MAC.parent / "thebrain" / "web" / "app.js").read_text(encoding="utf-8")
        start = app.split("async function start() {")[1].split("try {")[0]
        self.assertIn('shell.postMessage({ cmd: "uiReady" })', start)

    def test_menu_new_area(self):
        swift = (MAC / "Sources" / "main.swift").read_text(encoding="utf-8")
        self.assertIn('item("Neues Wissensgebiet …", #selector(openAreas))', swift)
        self.assertIn("window.TheBrain.go('#/wissensgebiete')", swift)
        self.assertIn('purpose == "area"', swift)

    def test_version(self):
        self.assertRegex(thebrain.__version__, r"^\d+\.\d+\.\d+$")

    def test_shell_and_core_agree(self):
        swift = (MAC / "Sources" / "main.swift").read_text(encoding="utf-8")
        server = (MAC.parent / "thebrain" / "server.py").read_text(encoding="utf-8")
        self.assertIn('"THEBRAIN_READY port="', swift)
        self.assertIn("THEBRAIN_READY port=", server)
        self.assertIn('"THEBRAIN_TOKEN"', swift)
        self.assertIn('"-I", "-B", "-m", "thebrain", "serve", "--port", "0"', swift)
        self.assertIn("readabilityHandler = nil", swift.split("private func coreEnded")[0].split("readabilityHandler = {")[1])
        self.assertIn("hasSuffix(\"\\n\")", swift)
        smoke = (MAC / "smoke.sh").read_text(encoding="utf-8")
        self.assertIn("-I -B -m thebrain serve", smoke)
        self.assertIn("compileall", (MAC / "build.sh").read_text(encoding="utf-8"))
        for fn in ("openSearch", "folderPicked", "folderDropped", "notice", "reindex", "windowFocused"):
            self.assertIn(f"TheBrain.{fn}", swift)
        self.assertIn('case "setAppearance"', swift)
        self.assertIn("runOpenPanelWith", swift)
        self.assertIn("performDragOperation", swift)
        self.assertIn("func application(_ application: NSApplication, open urls: [URL])", swift)
        self.assertNotRegex(swift, re.compile(r"/Users/"))

    def test_clean_exit_on_signals_and_core_follows_app(self):
        swift = (MAC / "Sources" / "main.swift").read_text(encoding="utf-8")
        # Beenden von außen (kill, Abmelden) läuft wie ⌘Q: Kern stoppen, Rückgabewert 0, launchd startet nicht neu
        self.assertIn("DispatchSource.makeSignalSource(signal: sig, queue: .main)", swift)
        for sig in ("SIGTERM", "SIGINT", "SIGHUP"):
            self.assertIn(sig, swift.split("private func watchSignals")[1].split("\n    }\n")[0])
        self.assertIn("NSApp.terminate(nil)", swift.split("private func watchSignals")[1].split("\n    }\n")[0])
        # Der Kern beendet sich selbst, wenn die App hart beendet wurde
        self.assertIn('env["THEBRAIN_PARENT_PID"] = String(getpid())', swift)
        self.assertIn("THEBRAIN_PARENT_PID", (MAC.parent / "thebrain" / "server.py").read_text(encoding="utf-8"))
        self.assertIn("THEBRAIN_PARENT_PID=999999", (MAC / "smoke.sh").read_text(encoding="utf-8"))

    def test_mouse_back_and_forward_buttons(self):
        swift = (MAC / "Sources" / "main.swift").read_text(encoding="utf-8")
        # Seitentasten der Maus (Taste 4 und 5, in AppKit buttonNumber 3 und 4) wie ⌘[ und ⌘]
        self.assertIn("addLocalMonitorForEvents(matching: [.otherMouseDown, .otherMouseUp])", swift)
        self.assertIn("case 3:", swift)
        self.assertIn("case 4:", swift)
        monitor = swift.split("addLocalMonitorForEvents")[1].split("\n    }\n")[0]
        self.assertIn("goBack()", monitor)
        self.assertIn("goForward()", monitor)


    def test_swift_asks_before_quit_with_run(self):
        swift = (MAC / "Sources" / "main.swift").read_text(encoding="utf-8")
        build = (MAC / "build.sh").read_text(encoding="utf-8")
        quit_fn = swift.split("func applicationShouldTerminate(")[1].split("private func coreRequest(")[0]
        self.assertIn('coreRequest("GET", "/api/runs/active")', quit_fn)
        self.assertIn("Claude arbeitet noch. Lauf abbrechen und beenden?", quit_fn)
        self.assertIn(".terminateCancel", quit_fn)
        self.assertIn("/cancel", quit_fn)
        self.assertIn("if forceQuit { return .terminateNow }", quit_fn)  # Abmelden/Signal: ohne Nachfrage
        # Anfrage an den eigenen Kern mit Cookie und Schreib-Kopfzeile, ohne fremde Cookies
        req = swift.split("private func coreRequest(")[1].split("private func runDone(")[0]
        for part in ('"http://127.0.0.1:\\(port)', 'tb_\\(port)=\\(token)', '"X-TheBrain"', "httpShouldHandleCookies = false"):
            self.assertIn(part, req)
        # K8: Marke, Hüpfen, Mitteilung; Menü „Läufe“
        for part in ('case "runDone"', "dockTile.badgeLabel", "requestUserAttention(.informationalRequest)",
                     "UNUserNotificationCenter", 'item("Läufe", #selector(openRuns))', "go('#/laeufe')"):
            self.assertIn(part, swift)
        self.assertIn("-framework UserNotifications", build)


if __name__ == "__main__":
    unittest.main()


class LicenseTests(unittest.TestCase):
    ROOT = Path(__file__).resolve().parent.parent

    def test_mit_license_without_personal_data(self):
        text = (self.ROOT / "LICENSE").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("MIT License"))
        self.assertIn("Copyright (c) 2026 Blutbart", text)
        self.assertNotIn("@", text)
        self.assertIn("MIT-Lizenz", (self.ROOT / "README.md").read_text(encoding="utf-8"))
        self.assertIn("MIT-Lizenz", (self.ROOT / "thebrain" / "web" / "hilfe.html").read_text(encoding="utf-8"))

    def test_app_bundle_keeps_license_texts(self):
        build = (self.ROOT / "mac" / "build.sh").read_text(encoding="utf-8")
        smoke = (self.ROOT / "mac" / "smoke.sh").read_text(encoding="utf-8")
        self.assertIn('cp "$REPO/LICENSE" "$REPO/DRITTANBIETER.md" "$RES/"', build)
        self.assertIn('rm -f "$LIB"/lib-dynload/_dbm.*.so', build)  # mit GNU gdbm gebaut, nicht gebraucht
        self.assertNotIn("LICENSE.txt", build)  # Lizenztext von Python bleibt im Paket
        self.assertIn('"$PYLIB/LICENSE.txt"', smoke)
        self.assertTrue((self.ROOT / "DRITTANBIETER.md").is_file())

    def test_funding_github_sponsors(self):
        funding = (self.ROOT / ".github" / "FUNDING.yml").read_text(encoding="utf-8")
        active = [l.split("#")[0].strip() for l in funding.splitlines()
                  if l.strip() and not l.lstrip().startswith("#")]
        self.assertEqual(active, ["github: Blutbart"])
        url = "https://github.com/sponsors/Blutbart"
        for rel in ("README.md", "README.en.md"):  # Hilfe bleibt ohne externe Adressen
            text = (self.ROOT / rel).read_text(encoding="utf-8")
            self.assertIn(url, text, rel)
            self.assertNotIn("Spendenlink folgt", text, rel)
            self.assertNotIn("will be added here once", text, rel)

    def test_readme_images_exist(self):
        readme = (self.ROOT / "README.md").read_text(encoding="utf-8")
        imgs = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", readme)
        self.assertGreaterEqual(len(imgs), 5)
        for rel in imgs:
            self.assertTrue((self.ROOT / rel).is_file(), rel)


class CommunityFilesTests(unittest.TestCase):
    ROOT = Path(__file__).resolve().parent.parent

    def _read(self, rel):
        return (self.ROOT / rel).read_text(encoding="utf-8")

    def test_readmes_link_each_other(self):
        self.assertIn("(README.en.md)", self._read("README.md"))
        self.assertIn("(README.md)", self._read("README.en.md"))
        self.assertIn("MIT License", self._read("README.en.md"))
        for rel in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", self._read("README.en.md")):
            self.assertTrue((self.ROOT / rel).is_file(), rel)

    def test_issue_templates_and_contributing(self):
        tpl = self.ROOT / ".github" / "ISSUE_TEMPLATE"
        bug = self._read(".github/ISSUE_TEMPLATE/fehler.yml")
        for field in ("id: app_version", "id: macos", "id: steps", "id: message"):
            self.assertIn(field, bug)
        self.assertIn("Zugangsdaten", bug)
        self.assertTrue((tpl / "wunsch.yml").is_file())
        self.assertIn("blank_issues_enabled: false", self._read(".github/ISSUE_TEMPLATE/config.yml"))
        contributing = self._read("CONTRIBUTING.md")
        self.assertIn("Externe Dienste nur lesen", contributing)
        self.assertIn("(CONTRIBUTING.md)", self._read("README.md"))

    def test_release_text_used_by_workflow(self):
        text = self._read(".github/release-text.md")
        self.assertIn("Trotzdem öffnen", text)
        self.assertIn("Open Anyway", text)
        self.assertIn("--notes-file .github/release-text.md --generate-notes",
                      self._read(".github/workflows/release.yml"))

    def test_no_personal_data_in_community_files(self):
        for rel in ("README.en.md", "CONTRIBUTING.md", ".github/release-text.md",
                    ".github/ISSUE_TEMPLATE/fehler.yml", ".github/ISSUE_TEMPLATE/wunsch.yml",
                    ".github/ISSUE_TEMPLATE/config.yml"):
            self.assertNotIn("@", self._read(rel), rel)
