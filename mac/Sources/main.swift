// The Brain 2.0 – Mac-Hülle.
// Startet den Python-Kern aus dem Paket, zeigt die Oberfläche in einem WKWebView und liefert
// Dock-Symbol, globales Kürzel ⌥⌘K, Ordner-Dialog, Ordner hineinziehen (Fenster und Dock), Hell/Dunkel
// und Menüs. Gebaut mit swiftc, ohne Xcode.

import AppKit
import ImageIO
import Carbon.HIToolbox
import EventKit
import PDFKit
import ServiceManagement
import UniformTypeIdentifiers
import UserNotifications
import Vision
import WebKit

private let appName = "The Brain 2.0"
private let readyPrefix = "THEBRAIN_READY port="
// Beim ersten Start nach dem Laden prüft macOS das ganze Programmpaket (Gatekeeper). Auf einem neuen Mac dauert
// das deutlich länger als später, deshalb großzügige Zeitlimits (0.10.1).
private let startTimeout: TimeInterval = 45
private let uiTimeout: TimeInterval = 25   // so lange darf die Oberfläche nach der Bereitmeldung des Kerns brauchen

private func logDir() -> URL {
    let base = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
    let dir = base.appendingPathComponent(appName).appendingPathComponent("logs")
    try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
    return dir
}

private func randomToken() -> String {
    var gen = SystemRandomNumberGenerator()
    return (0..<32).map { _ in String(format: "%02x", UInt8.random(in: 0...255, using: &gen)) }.joined()
}

private func jsString(_ s: String) -> String {
    guard let data = try? JSONSerialization.data(withJSONObject: [s]),
          let json = String(data: data, encoding: .utf8) else { return "\"\"" }
    return String(json.dropFirst().dropLast())
}

// --- Startbericht (0.10.1): was beim Start schiefging, zum Kopieren ---------------------------------------

private func tailOfFile(_ url: URL, lines: Int) -> String {
    guard let data = try? Data(contentsOf: url) else { return "(nicht vorhanden)" }
    let slice = data.count > 64_000 ? data.suffix(64_000) : data
    let text = String(decoding: slice, as: UTF8.self)
    let out = text.split(separator: "\n", omittingEmptySubsequences: false).suffix(lines).joined(separator: "\n")
    return out.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ? "(leer)" : out
}

private func machineModel() -> String {
    var size = 0
    sysctlbyname("hw.model", nil, &size, nil, 0)
    guard size > 0 else { return "?" }
    var buf = [CChar](repeating: 0, count: size)
    sysctlbyname("hw.model", &buf, &size, nil, 0)
    return buf.withUnsafeBufferPointer { String(cString: $0.baseAddress!) }
}

// Quarantäne-Merkmal am Programmpaket (aus dem Internet geladen) und App-Translocation (Start aus einem
// vorläufigen, schreibgeschützten Ort, solange die App nicht in „Programme“ verschoben wurde)
private func quarantineState() -> (quarantined: Bool, translocated: Bool) {
    let path = Bundle.main.bundlePath
    let quarantined = getxattr(path, "com.apple.quarantine", nil, 0, 0, 0) >= 0
    return (quarantined, path.contains("/AppTranslocation/"))
}

private func quarantineCommand() -> String {
    let path = quarantineState().translocated ? "/Applications/\(appName).app" : Bundle.main.bundlePath
    return "xattr -dr com.apple.quarantine \"\(path)\""
}

// Knopf mit Block statt Selektor (für die Startmeldung)
final class ActionButton: NSButton {
    private var handler: (() -> Void)?

    convenience init(_ title: String, primary: Bool = false, _ handler: @escaping () -> Void) {
        self.init(frame: .zero)
        self.title = title
        self.bezelStyle = .rounded
        self.handler = handler
        self.target = self
        self.action = #selector(fire)
        if primary { self.keyEquivalent = "\r" }
    }

    @objc private func fire() { handler?() }
}

// Start- und Fehleranzeige über der Webansicht. Nativ gezeichnet (nicht als HTML), damit sie auch dann
// erscheint, wenn die Webansicht selbst nicht startet. Vorher blieb das Fenster in so einem Fall ganz leer.
final class StartOverlay: NSView {
    private let spinner = NSProgressIndicator()
    private let titleLabel = NSTextField(labelWithString: "")
    private let detailLabel = NSTextField(wrappingLabelWithString: "")
    private let hintLabel = NSTextField(wrappingLabelWithString: "")
    private let statusLabel = NSTextField(labelWithString: "")
    private let buttonRow = NSStackView()
    private let stack = NSStackView()

    override init(frame: NSRect) {
        super.init(frame: frame)
        wantsLayer = true
        let base = NSFont.systemFont(ofSize: 22, weight: .semibold)
        if let serif = base.fontDescriptor.withDesign(.serif), let font = NSFont(descriptor: serif, size: 22) {
            titleLabel.font = font
        } else {
            titleLabel.font = base
        }
        detailLabel.textColor = .secondaryLabelColor
        detailLabel.isSelectable = true
        hintLabel.isSelectable = true
        statusLabel.textColor = .secondaryLabelColor
        spinner.style = .spinning
        spinner.controlSize = .regular
        buttonRow.orientation = .horizontal
        buttonRow.spacing = 8
        stack.orientation = .vertical
        stack.alignment = .leading
        stack.spacing = 12
        for v in [spinner, titleLabel, detailLabel, hintLabel, buttonRow, statusLabel] as [NSView] {
            stack.addArrangedSubview(v)
        }
        stack.translatesAutoresizingMaskIntoConstraints = false
        addSubview(stack)
        let wide = stack.widthAnchor.constraint(equalToConstant: 540)
        wide.priority = .defaultHigh
        NSLayoutConstraint.activate([
            stack.centerXAnchor.constraint(equalTo: centerXAnchor),
            stack.centerYAnchor.constraint(equalTo: centerYAnchor),
            stack.widthAnchor.constraint(lessThanOrEqualTo: widthAnchor, constant: -48),
            wide,
            detailLabel.widthAnchor.constraint(equalTo: stack.widthAnchor),
            hintLabel.widthAnchor.constraint(equalTo: stack.widthAnchor),
        ])
    }

    required init?(coder: NSCoder) { fatalError("nicht verwendet") }

    override var wantsUpdateLayer: Bool { true }
    override func updateLayer() { layer?.backgroundColor = NSColor.windowBackgroundColor.cgColor }

    func showStarting(_ title: String, detail: String) {
        spinner.isHidden = false
        spinner.startAnimation(nil)
        titleLabel.stringValue = title
        detailLabel.stringValue = detail
        detailLabel.isHidden = detail.isEmpty
        hintLabel.isHidden = true
        statusLabel.stringValue = ""
        statusLabel.isHidden = true
        buttonRow.arrangedSubviews.forEach { $0.removeFromSuperview() }
        buttonRow.isHidden = true
    }

    func showError(title: String, detail: String, hint: String, buttons: [NSButton]) {
        spinner.stopAnimation(nil)
        spinner.isHidden = true
        titleLabel.stringValue = title
        detailLabel.stringValue = detail
        detailLabel.isHidden = detail.isEmpty
        hintLabel.stringValue = hint
        hintLabel.isHidden = hint.isEmpty
        statusLabel.stringValue = ""
        statusLabel.isHidden = true
        buttonRow.arrangedSubviews.forEach { $0.removeFromSuperview() }
        buttons.forEach { buttonRow.addArrangedSubview($0) }
        buttonRow.isHidden = buttons.isEmpty
    }

    func flash(_ text: String) {
        statusLabel.stringValue = text
        statusLabel.isHidden = false
    }
}

// Carbon ruft diese Funktion bei einem globalen Kürzel auf: 1 = Suche (⌥⌘K), 2 = Erfassen (⌥⌘J).
private func hotKeyHandler(_ next: EventHandlerCallRef?, _ event: EventRef?, _ data: UnsafeMutableRawPointer?) -> OSStatus {
    var hk = EventHotKeyID()
    let status = GetEventParameter(event, EventParamName(kEventParamDirectObject), EventParamType(typeEventHotKeyID),
                                   nil, MemoryLayout<EventHotKeyID>.size, nil, &hk)
    let which = status == noErr ? hk.id : 1
    DispatchQueue.main.async {
        if which == 2 { AppDelegate.shared?.capturePressed() } else { AppDelegate.shared?.hotKeyPressed() }
    }
    return noErr
}

// WKWebView, das aus dem Finder gezogene Dateien und Ordner selbst annimmt. Alles andere (Text usw.)
// behandelt weiter die Webansicht.
final class DropWebView: WKWebView {
    var onDrop: (([URL]) -> Void)?

    private func fileURLs(_ info: NSDraggingInfo) -> [URL] {
        let opts: [NSPasteboard.ReadingOptionKey: Any] = [.urlReadingFileURLsOnly: true]
        return (info.draggingPasteboard.readObjects(forClasses: [NSURL.self], options: opts) as? [URL]) ?? []
    }

    // Nur Ordner fängt die Hülle ab (Tresor einbinden). Einzelne Dateien, z. B. Bilder für die
    // Vorplanung oder die Schnellerfassung, gehen wie gewohnt an die Webansicht.
    private func hasFolder(_ info: NSDraggingInfo) -> Bool {
        return fileURLs(info).contains { (try? $0.resourceValues(forKeys: [.isDirectoryKey]).isDirectory) == true }
    }

    override func draggingEntered(_ sender: NSDraggingInfo) -> NSDragOperation {
        if hasFolder(sender) { return .copy }
        return super.draggingEntered(sender)
    }

    override func draggingUpdated(_ sender: NSDraggingInfo) -> NSDragOperation {
        if hasFolder(sender) { return .copy }
        return super.draggingUpdated(sender)
    }

    override func prepareForDragOperation(_ sender: NSDraggingInfo) -> Bool {
        if hasFolder(sender) { return true }
        return super.prepareForDragOperation(sender)
    }

    override func performDragOperation(_ sender: NSDraggingInfo) -> Bool {
        if !hasFolder(sender) { return super.performDragOperation(sender) }
        onDrop?(fileURLs(sender))
        return true
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate,
                         WKUIDelegate, WKScriptMessageHandler {
    static weak var shared: AppDelegate?

    private var window: NSWindow!
    private var webView: WKWebView!
    private var core: Process?
    private var token = ""
    private var port = 0
    private var outBuffer = ""
    private var ready = false
    private var quitting = false
    private var startTimer: Timer?
    private var hotKeyRef: EventHotKeyRef?
    private var captureKeyRef: EventHotKeyRef?
    private var capturePanel: NSPanel?
    private var captureView: WKWebView?
    private var capturePort = 0
    private var wasActiveBeforeCapture = true
    private var loginItem: NSMenuItem?
    private var pageLoaded = false
    // Ordner, der vor dem Laden der Oberfläche kam (Dock beim Start); wird nach dem Laden weitergereicht
    private var pendingFolder: (path: String, note: String)?
    private var mouseMonitor: Any?
    private var signalSources: [DispatchSourceSignal] = []
    private var forceQuit = false   // Beenden von außen (Signal): ohne Nachfrage
    // 0.10.1: Startüberwachung. Die Oberfläche meldet sich mit „uiReady“; bleibt das aus, kommt eine klare Meldung.
    private var overlay: StartOverlay!
    private var uiTimer: Timer?
    private var uiShown = false
    private var jsErrors: [String] = []
    private var webCrashes: [Date] = []

    // MARK: Start und Ende

    func applicationDidFinishLaunching(_ notification: Notification) {
        AppDelegate.shared = self
        NSApp.setActivationPolicy(.regular)
        buildMenu()
        buildWindow()
        watchMouseButtons()
        watchSignals()
        registerHotKey()
        startCore()
        NSApp.activate(ignoringOtherApps: true)
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { false }

    // V18: Läuft ein Hintergrund-Lauf von Claude Code, fragt die App vor dem Beenden nach.
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        if forceQuit { return .terminateNow }
        guard let active = coreRequest("GET", "/api/runs/active"),
              let run = active["run"] as? [String: Any], let id = run["id"] as? String else { return .terminateNow }
        showWindow()
        let alert = NSAlert()
        alert.messageText = "Claude arbeitet noch. Lauf abbrechen und beenden?"
        let title = run["title"] as? String ?? ""
        alert.informativeText = title.isEmpty ? "Der Lauf wird abgebrochen." : "„\(title)“ wird abgebrochen."
        alert.addButton(withTitle: "Abbrechen")
        alert.addButton(withTitle: "Beenden")
        if alert.runModal() != .alertSecondButtonReturn { return .terminateCancel }
        let safe = id.addingPercentEncoding(withAllowedCharacters: .alphanumerics.union(CharacterSet(charactersIn: "-"))) ?? ""
        _ = coreRequest("POST", "/api/runs/\(safe)/cancel")
        return .terminateNow
    }

    // Kleine Anfrage an den eigenen Kern (wartet höchstens timeout Sekunden). Nur für Beenden und Läufe.
    private func coreRequest(_ method: String, _ path: String, timeout: TimeInterval = 2) -> [String: Any]? {
        guard ready, port != 0, !token.isEmpty, let url = URL(string: "http://127.0.0.1:\(port)\(path)") else { return nil }
        var req = URLRequest(url: url, timeoutInterval: timeout)
        req.httpMethod = method
        req.httpShouldHandleCookies = false
        req.setValue("tb_\(port)=\(token)", forHTTPHeaderField: "Cookie")
        req.setValue("1", forHTTPHeaderField: "X-TheBrain")
        if method == "POST" {
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
            req.httpBody = Data("{}".utf8)
        }
        final class Box: @unchecked Sendable { var value: [String: Any]? }
        let box = Box()
        let sem = DispatchSemaphore(value: 0)
        URLSession.shared.dataTask(with: req) { data, resp, _ in
            if let data = data, (resp as? HTTPURLResponse)?.statusCode == 200 {
                box.value = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any]
            }
            sem.signal()
        }.resume()
        _ = sem.wait(timeout: .now() + timeout + 0.5)
        return box.value
    }

    // K8: Lauf oder KI-Prüfung fertig. Ist die App nicht vorne: Dock-Symbol hüpft einmal, Marke, Mitteilung
    // (wenn erlaubt). head ist die Überschrift der Mitteilung (Standard „Claude ist fertig“).
    private func runDone(title: String, status: String, notify: Bool, head: String = "Claude ist fertig") {
        if NSApp.isActive { return }
        NSApp.dockTile.badgeLabel = "1"
        NSApp.requestUserAttention(.informationalRequest)
        guard notify else { return }
        let center = UNUserNotificationCenter.current()
        center.requestAuthorization(options: [.alert, .sound]) { granted, _ in
            guard granted else { return }  // nicht erlaubt (z. B. unsignierte App): Marke und Hüpfen bleiben
            let content = UNMutableNotificationContent()
            content.title = head
            content.body = title.isEmpty ? status : "„\(title)“ – \(status)"
            center.add(UNNotificationRequest(identifier: "thebrain-run", content: content, trigger: nil))
        }
    }

    // K9: Kalender-Erlaubnis (nur lesen). macOS fragt einmal; die Antwort geht an die Oberfläche.
    private lazy var eventStore = EKEventStore()

    private func requestCalendarAccess() {
        eventStore.requestFullAccessToEvents { [weak self] granted, _ in
            DispatchQueue.main.async {
                self?.js("window.TheBrain && window.TheBrain.calendarAccess(\(granted ? "true" : "false"))")
            }
        }
    }

    // Für einen einzelnen Termin gibt es keinen dokumentierten Weg: die Kalender-App öffnen
    private func openCalendarApp() {
        NSWorkspace.shared.open(URL(fileURLWithPath: "/System/Applications/Calendar.app"))
    }

    func applicationDidBecomeActive(_ notification: Notification) {
        NSApp.dockTile.badgeLabel = nil
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        showWindow()
        return true
    }

    func applicationWillTerminate(_ notification: Notification) {
        quitting = true
        stopCore()
        UserDefaults.standard.synchronize()
        // Sofort mit 0 enden, ohne Aufräumen in Bibliotheken (WebKit usw.). Ein Absturz dabei hätte einen
        // Rückgabewert ungleich 0, und launchd startet ein Anmeldeobjekt dann nach etwa 10 s neu.
        _exit(0)
    }

    // MARK: Fenster

    private func buildWindow() {
        let config = WKWebViewConfiguration()
        config.userContentController.add(self, name: "thebrain")
        config.preferences.isElementFullscreenEnabled = false
        // Fehler der Oberfläche an die Hülle melden (für den Startbericht); läuft vor allen Skripten der Seite
        let errScript = """
        (function () {
          function send(t) { try { webkit.messageHandlers.thebrain.postMessage({ cmd: "jsError", text: String(t).slice(0, 500) }); } catch (e) {} }
          window.addEventListener("error", function (e) { send((e.message || "Fehler") + " (" + String(e.filename || "").split("/").pop() + ":" + (e.lineno || 0) + ")"); });
          window.addEventListener("unhandledrejection", function (e) { send("Promise: " + ((e.reason && e.reason.message) || e.reason)); });
        })();
        """
        config.userContentController.addUserScript(WKUserScript(source: errScript, injectionTime: .atDocumentStart,
                                                                forMainFrameOnly: true))
        let dropView = DropWebView(frame: .zero, configuration: config)
        dropView.onDrop = { [weak self] urls in self?.handleDropped(urls) }
        dropView.registerForDraggedTypes([.fileURL])
        webView = dropView
        webView.navigationDelegate = self
        webView.uiDelegate = self
        webView.allowsBackForwardNavigationGestures = true
        let savedZoom = UserDefaults.standard.double(forKey: "pageZoom") // K5: Zoom bleibt nach Neustart
        if savedZoom >= 0.5 && savedZoom <= 3.0 { webView.pageZoom = savedZoom }

        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1240, height: 820),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable],
                          backing: .buffered, defer: false)
        window.title = appName
        window.minSize = NSSize(width: 640, height: 420)
        window.isReleasedWhenClosed = false
        let container = NSView(frame: NSRect(x: 0, y: 0, width: 1240, height: 820))
        webView.frame = container.bounds
        webView.autoresizingMask = [.width, .height]
        container.addSubview(webView)
        overlay = StartOverlay(frame: container.bounds)
        overlay.autoresizingMask = [.width, .height]
        container.addSubview(overlay)
        window.contentView = container
        window.delegate = self
        window.center()
        window.setFrameAutosaveName("TheBrainMainWindow")
        window.makeKeyAndOrderFront(nil)
        showStarting()
    }

    // Beenden von außen (kill, Abmelden, Aktivitätsanzeige „Beenden“) läuft wie ⌘Q: Kern stoppen und mit 0 enden.
    // Ohne das endet die App mit einem Signal, der Kern bleibt übrig, und launchd startet ein Anmeldeobjekt neu.
    private func watchSignals() {
        for sig in [SIGTERM, SIGINT, SIGHUP] {
            signal(sig, SIG_IGN)
            let src = DispatchSource.makeSignalSource(signal: sig, queue: .main)
            src.setEventHandler { [weak self] in self?.forceQuit = true; NSApp.terminate(nil) }
            src.resume()
            signalSources.append(src)
        }
    }

    // Seitentasten der Maus: Taste 4 (buttonNumber 3) zurück wie ⌘[, Taste 5 (buttonNumber 4) vor wie ⌘].
    // Beide Ereignisse werden geschluckt, damit die Webansicht sie nicht noch einmal auswertet.
    private func watchMouseButtons() {
        mouseMonitor = NSEvent.addLocalMonitorForEvents(matching: [.otherMouseDown, .otherMouseUp]) { [weak self] event in
            guard let self = self, event.window === self.window else { return event }
            switch event.buttonNumber {
            case 3:
                if event.type == .otherMouseUp { self.goBack() }
                return nil
            case 4:
                if event.type == .otherMouseUp { self.goForward() }
                return nil
            default:
                return event
            }
        }
    }

    private func showWindow() {
        if !window.isVisible { window.makeKeyAndOrderFront(nil) }
        window.deminiaturize(nil)
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
    }

    func windowShouldClose(_ sender: NSWindow) -> Bool {
        sender.orderOut(nil)
        return false
    }

    func windowDidBecomeKey(_ notification: Notification) {
        js("window.TheBrain && window.TheBrain.windowFocused()")
    }

    private func js(_ code: String) {
        guard ready else { return }
        webView.evaluateJavaScript(code, completionHandler: nil)
    }

    private func copyToPasteboard(_ text: String) {
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(text, forType: .string)
    }

    private func showStarting() {
        uiShown = false
        uiTimer?.invalidate()
        overlay.showStarting("The Brain 2.0 startet …",
                             detail: "Beim ersten Start auf einem Mac prüft macOS das Programm. Das kann bis zu einer Minute dauern.")
        overlay.isHidden = false
    }

    // Klare Meldung statt eines leeren Fensters (0.10.1), mit Startbericht zum Kopieren.
    private func showStartError(_ title: String, detail: String) {
        startTimer?.invalidate()
        uiTimer?.invalidate()
        pageLoaded = false
        let report = startReport(title: title, detail: detail)
        try? report.write(to: logDir().appendingPathComponent("startbericht.txt"), atomically: true, encoding: .utf8)
        NSLog("The Brain: %@ – %@", title, detail)
        var hint = ""
        var extra: [NSButton] = []
        let q = quarantineState()
        if q.translocated {
            hint = "macOS startet die App aus einem vorläufigen Ort. Zieh „\(appName)“ in den Ordner Programme und starte sie von dort. Hilft das nicht, im Terminal einmal eingeben:\n" + quarantineCommand()
        } else if q.quarantined {
            hint = "macOS hat die App als „aus dem Internet geladen“ markiert (Quarantäne). Scheitert der Start weiter, im Terminal einmal eingeben und die App neu öffnen:\n" + quarantineCommand()
        }
        if !hint.isEmpty {
            extra.append(ActionButton("Befehl kopieren") { [weak self] in
                self?.copyToPasteboard(quarantineCommand())
                self?.overlay.flash("Befehl kopiert. Im Terminal einsetzen und mit Return ausführen.")
            })
        }
        let buttons: [NSButton] = [
            ActionButton("Neu starten", primary: true) { [weak self] in self?.restartCore() },
            ActionButton("Protokoll kopieren") { [weak self] in
                guard let self = self else { return }
                self.copyToPasteboard(self.startReport(title: title, detail: detail))
                self.overlay.flash("Protokoll kopiert. Du kannst es jetzt in eine Nachricht einsetzen.")
            },
            ActionButton("Protokollordner öffnen") { NSWorkspace.shared.open(logDir()) },
        ] + extra
        overlay.showError(title: title, detail: detail + "\n\nProtokoll: " + logDir().path, hint: hint, buttons: buttons)
        overlay.isHidden = false
        showWindow()
    }

    // Startbericht: Version, System, Quarantäne, Fehler der Oberfläche, Ende der Protokolle. Keine Notizinhalte;
    // die Protokolle enthalten nur Pfade der Anfragen und Fehlermeldungen.
    private func startReport(title: String, detail: String) -> String {
        let info = Bundle.main.infoDictionary ?? [:]
        let version = info["CFBundleShortVersionString"] as? String ?? "?"
        let q = quarantineState()
        let pi = ProcessInfo.processInfo
        let memory = pi.physicalMemory / 1_073_741_824
        let quarantined = q.quarantined ? "ja" : "nein"
        let translocated = q.translocated ? "ja" : "nein"
        let coreState = ready ? "ja, Port \(port)" : "nein"
        let uiState = uiShown ? "ja" : "nein"
        var lines = [
            "The Brain 2.0 – Startbericht",
            "Zeit: " + ISO8601DateFormatter().string(from: Date()),
            "App-Version: " + version,
            "macOS: " + pi.operatingSystemVersionString,
            "Mac: \(machineModel()), \(pi.processorCount) Kerne, \(memory) GB",
            "Programm: " + Bundle.main.bundlePath,
            "Quarantäne: \(quarantined), App-Translocation: \(translocated)",
            "Kern bereit: \(coreState), Oberfläche gemeldet: \(uiState)",
            "",
            "Meldung: " + title,
            detail,
        ]
        if !jsErrors.isEmpty {
            lines.append("")
            lines.append("Fehler der Oberfläche:")
            lines += jsErrors.map { "- " + $0 }
        }
        for name in ["core-stderr.log", "core.log"] {
            lines.append("")
            lines.append("--- \(name) (letzte Zeilen) ---")
            lines.append(tailOfFile(logDir().appendingPathComponent(name), lines: 60))
        }
        return lines.joined(separator: "\n")
    }

    private func startUiWatch() {
        uiShown = false
        uiTimer?.invalidate()
        uiTimer = Timer.scheduledTimer(withTimeInterval: uiTimeout, repeats: false) { [weak self] _ in
            guard let self = self, !self.uiShown else { return }
            let errs = self.jsErrors.isEmpty ? "Die Oberfläche hat keinen Fehler gemeldet."
                : "Fehler der Oberfläche: " + self.jsErrors.suffix(3).joined(separator: " · ")
            self.showStartError("Die Oberfläche lädt nicht.",
                                detail: "Der Kern läuft, aber die Oberfläche hat sich nach \(Int(uiTimeout)) Sekunden nicht gemeldet. " + errs)
        }
    }

    // MARK: Kern

    private func startCore() {
        ready = false
        port = 0
        outBuffer = ""
        token = randomToken()
        jsErrors = []
        webCrashes = []
        guard let res = Bundle.main.resourceURL else { return }
        let python = res.appendingPathComponent("python/bin/python3")
        guard FileManager.default.isExecutableFile(atPath: python.path) else {
            showStartError("Python fehlt im Programmpaket.", detail: python.path)
            return
        }
        let p = Process()
        p.executableURL = python
        // -B: keine .pyc ins signierte Paket schreiben (-I ignoriert PYTHON*-Variablen)
        p.arguments = ["-I", "-B", "-m", "thebrain", "serve", "--port", "0"]
        var env = ProcessInfo.processInfo.environment
        env["THEBRAIN_TOKEN"] = token
        env["THEBRAIN_PARENT_PID"] = String(getpid()) // Kern beendet sich, wenn die App hart beendet wird
        if let exe = Bundle.main.executablePath {
            env["THEBRAIN_PDF_HELPER"] = exe   // PDF-Text über --pdf-text
            env["THEBRAIN_TRASH_HELPER"] = exe // Papierkorb über --trash (Stufe 8a)
        }
        p.environment = env

        let out = Pipe()
        p.standardOutput = out
        let errURL = logDir().appendingPathComponent("core-stderr.log")
        FileManager.default.createFile(atPath: errURL.path, contents: nil)
        p.standardError = (try? FileHandle(forWritingTo: errURL)) ?? FileHandle.nullDevice

        out.fileHandleForReading.readabilityHandler = { [weak self] h in
            let data = h.availableData
            if data.isEmpty {
                h.readabilityHandler = nil // Ende der Ausgabe, sonst wird der Handler endlos gerufen
                return
            }
            guard let text = String(data: data, encoding: .utf8) else { return }
            DispatchQueue.main.async { self?.coreOutput(text) }
        }
        p.terminationHandler = { [weak self] proc in
            DispatchQueue.main.async { self?.coreEnded(proc) }
        }
        do {
            try p.run()
        } catch {
            showStartError("Der Kern konnte nicht starten.", detail: error.localizedDescription)
            return
        }
        core = p
        startTimer?.invalidate()
        startTimer = Timer.scheduledTimer(withTimeInterval: startTimeout, repeats: false) { [weak self] _ in
            guard let self = self, !self.ready else { return }
            self.stopCore()
            self.showStartError("Der Kern antwortet nicht.",
                                detail: "Der Python-Kern hat sich nach \(Int(startTimeout)) Sekunden nicht bereit gemeldet.")
        }
    }

    private func coreOutput(_ text: String) {
        guard !ready else { return }
        outBuffer += text
        // nur vollständige Zeilen auswerten, sonst kann eine halbe Portnummer gelesen werden
        guard let lastBreak = outBuffer.lastIndex(of: "\n") else { return }
        let complete = String(outBuffer[..<lastBreak]) + "\n"
        guard complete.hasSuffix("\n") else { return }
        for line in complete.split(separator: "\n") where line.hasPrefix(readyPrefix) {
            if let n = Int(line.dropFirst(readyPrefix.count).trimmingCharacters(in: .whitespaces)) {
                port = n
                ready = true
                startTimer?.invalidate()
                load("/?t=\(token)")
                startUiWatch()
                return
            }
        }
    }

    private func load(_ path: String) {
        pageLoaded = false
        guard let url = URL(string: "http://127.0.0.1:\(port)\(path)") else { return }
        webView.load(URLRequest(url: url))
    }

    private func coreEnded(_ proc: Process) {
        guard proc === core else { return }
        core = nil
        ready = false
        if quitting { return }
        let how = proc.terminationReason == .uncaughtSignal ? "Signal" : "Rückgabewert"
        showStartError("Der Kern wurde beendet.", detail: "\(how) \(proc.terminationStatus).")
    }

    private func stopCore() {
        guard let p = core else { return }
        (p.standardOutput as? Pipe)?.fileHandleForReading.readabilityHandler = nil
        core = nil
        if p.isRunning {
            p.terminate()
            let deadline = Date().addingTimeInterval(3)
            while p.isRunning && Date() < deadline { usleep(50_000) }
            if p.isRunning { kill(p.processIdentifier, SIGKILL) }
        }
    }

    @objc private func restartCore() {
        stopCore()
        showStarting()
        startCore()
    }

    // MARK: Globales Kürzel ⌥⌘K

    private func registerHotKey() {
        var spec = EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed))
        InstallEventHandler(GetApplicationEventTarget(), hotKeyHandler, 1, &spec, nil, nil)
        let id = EventHotKeyID(signature: OSType(0x5442_524E), id: 1) // "TBRN"
        let status = RegisterEventHotKey(UInt32(kVK_ANSI_K), UInt32(cmdKey | optionKey), id,
                                         GetApplicationEventTarget(), 0, &hotKeyRef)
        let captureID = EventHotKeyID(signature: OSType(0x5442_524E), id: 2)
        let captureStatus = RegisterEventHotKey(UInt32(kVK_ANSI_J), UInt32(cmdKey | optionKey), captureID,
                                                GetApplicationEventTarget(), 0, &captureKeyRef)
        if captureStatus != noErr { NSLog("The Brain: Kürzel ⌥⌘J ist belegt, Erfassen nur über das Menü") }
        if status != noErr && !UserDefaults.standard.bool(forKey: "hotKeyWarned") {
            UserDefaults.standard.set(true, forKey: "hotKeyWarned")
            let alert = NSAlert()
            alert.messageText = "Kürzel ⌥⌘K ist belegt"
            alert.informativeText = "Ein anderes Programm nutzt ⌥⌘K bereits. The Brain läuft trotzdem; die Suche erreichst du im Fenster mit ⌘K."
            alert.runModal()
        }
    }

    // MARK: Schnellerfassung (⌥⌘J): kleines schwebendes Fenster mit derselben Oberfläche

    func capturePressed() {
        guard ready else { showWindow(); return }
        if capturePanel == nil { buildCapturePanel() }
        guard let panel = capturePanel, let view = captureView else { return }
        if !panel.isVisible { wasActiveBeforeCapture = NSApp.isActive }
        if capturePort != port || view.url == nil {
            capturePort = port
            if let url = URL(string: "http://127.0.0.1:\(port)/?t=\(token)&h=erfassen") { view.load(URLRequest(url: url)) }
        } else {
            view.evaluateJavaScript("location.hash = '#/erfassen?klein'; window.TheBrain && window.TheBrain.focusCapture()",
                                    completionHandler: nil)
        }
        NSApp.activate(ignoringOtherApps: true)
        panel.makeKeyAndOrderFront(nil)
    }

    private func buildCapturePanel() {
        let config = WKWebViewConfiguration()
        config.userContentController.add(self, name: "thebrain")
        let view = WKWebView(frame: .zero, configuration: config)
        view.navigationDelegate = self
        view.uiDelegate = self
        let panel = NSPanel(contentRect: NSRect(x: 0, y: 0, width: 540, height: 330),
                            styleMask: [.titled, .closable, .resizable, .utilityWindow],
                            backing: .buffered, defer: false)
        panel.title = "Erfassen"
        panel.level = .floating
        panel.isFloatingPanel = true
        panel.hidesOnDeactivate = false
        panel.isReleasedWhenClosed = false
        panel.contentView = view
        panel.center()
        panel.setFrameAutosaveName("TheBrainCapturePanel")
        capturePanel = panel
        captureView = view
    }

    private func closeCapture() {
        capturePanel?.orderOut(nil)
        if !wasActiveBeforeCapture { NSApp.hide(nil) } // zurück zum Programm, aus dem ⌥⌘J kam
    }

    @objc private func openCapture() { capturePressed() }

    func hotKeyPressed() {
        showWindow()
        js("window.TheBrain && window.TheBrain.openSearch()")
    }

    // MARK: Nachrichten aus der Oberfläche

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let body = message.body as? [String: Any], let cmd = body["cmd"] as? String else { return }
        switch cmd {
        case "pickFolder": pickFolder(purpose: body["purpose"] as? String ?? "", start: body["start"] as? String)
        case "uiReady":
            guard message.webView === webView else { return }
            uiShown = true
            uiTimer?.invalidate()
            overlay.isHidden = true
        case "jsError":
            guard message.webView === webView, let text = body["text"] as? String else { return }
            jsErrors.append(String(text.prefix(500)))
            if jsErrors.count > 20 { jsErrors.removeFirst(jsErrors.count - 20) }
        case "closeCapture": closeCapture()
        case "restart": restartCore()
        case "setAppearance": setAppearance(body["theme"] as? String ?? "system")
        case "runDone":
            let head = String((body["head"] as? String ?? "").prefix(80))
            runDone(title: String((body["title"] as? String ?? "").prefix(200)), status: body["status"] as? String ?? "",
                    notify: body["notify"] as? Bool ?? false, head: head.isEmpty ? "Claude ist fertig" : head)
        case "calendarAccess": requestCalendarAccess()
        case "openCalendar": openCalendarApp()
        case "copy":
            if let text = body["text"] as? String {
                NSPasteboard.general.clearContents()
                NSPasteboard.general.setString(text, forType: .string)
            }
        default: break
        }
    }

    // Hell/Dunkel aus der Oberfläche: Titelleiste und Menüs passen sich an. „system“ folgt macOS.
    private func setAppearance(_ theme: String) {
        switch theme {
        case "light": NSApp.appearance = NSAppearance(named: .aqua)
        case "dark": NSApp.appearance = NSAppearance(named: .darkAqua)
        default: NSApp.appearance = nil
        }
    }

    // MARK: Ordner hineinziehen (Fenster und Dock-Symbol)

    func application(_ application: NSApplication, open urls: [URL]) {
        handleDropped(urls)
    }

    private func handleDropped(_ urls: [URL]) {
        showWindow()
        let folders = urls.filter { (try? $0.resourceValues(forKeys: [.isDirectoryKey]).isDirectory) == true }
        guard let first = folders.first else {
            notice("Bitte einen Ordner hineinziehen. Einzelne Dateien bindet The Brain nicht ein.")
            return
        }
        let note = urls.count > 1 ? "Mehrere Objekte gezogen. Verwendet wird nur der Ordner „\(first.lastPathComponent)“." : ""
        deliverFolder(first.path, note: note)
    }

    private func deliverFolder(_ path: String, note: String) {
        guard ready && pageLoaded else {
            pendingFolder = (path, note)
            return
        }
        js("window.TheBrain && window.TheBrain.folderDropped(\(jsString(path)), \(jsString(note)))")
    }

    private func notice(_ text: String) {
        js("window.TheBrain && window.TheBrain.notice(\(jsString(text)))")
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        guard webView === self.webView, ready, webView.url?.host == "127.0.0.1" else { return }
        pageLoaded = true
        if let p = pendingFolder {
            pendingFolder = nil
            deliverFolder(p.path, note: p.note)
        }
    }

    // MARK: Datei-Feld „Eigenes Bild“

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        let panel = NSOpenPanel()
        panel.canChooseFiles = true
        panel.canChooseDirectories = false
        panel.allowsMultipleSelection = false
        panel.allowedContentTypes = [.png, .svg]
        panel.prompt = "Wählen"
        panel.message = "Bild für die Mitte der Wolke wählen (PNG oder SVG, höchstens 2 MB)"
        panel.beginSheetModal(for: window) { resp in
            completionHandler(resp == .OK ? panel.urls : nil)
        }
    }

    @objc private func pickFolder() {
        pickFolder(purpose: "")
    }

    private func pickFolder(purpose: String, start: String? = nil) {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.allowsMultipleSelection = false
        if purpose == "setup" {
            // Einrichtungs-Assistent: Ort für einen neuen Tresor oder vorhandener Ordner
            panel.canCreateDirectories = true
            panel.prompt = "Wählen"
            panel.message = "Ort für den neuen Tresor oder vorhandenen Ordner wählen"
        } else if purpose == "area" {
            // Wissensgebiet ergänzen: Ordner innerhalb des Tresors, Dialog startet im Tresor
            panel.canCreateDirectories = true
            panel.prompt = "Wählen"
            panel.message = "Ordner innerhalb des Tresors wählen"
            if let s = start, !s.isEmpty { panel.directoryURL = URL(fileURLWithPath: s, isDirectory: true) }
        } else {
            panel.prompt = "Einbinden"
            panel.message = "Ordner mit Markdown-Notizen wählen"
        }
        panel.beginSheetModal(for: window) { [weak self] resp in
            guard resp == .OK, let url = panel.url else { return }
            self?.js("window.TheBrain && window.TheBrain.folderPicked(\(jsString(url.path)))")
        }
    }

    // MARK: Links

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = action.request.url else { return decisionHandler(.cancel) }
        if url.scheme == "about" { return decisionHandler(.allow) }
        if url.scheme == "http" && url.host == "127.0.0.1" && url.port == port && port != 0 {
            return decisionHandler(.allow)
        }
        if ["http", "https", "mailto"].contains(url.scheme?.lowercased() ?? "") {
            NSWorkspace.shared.open(url)
        }
        decisionHandler(.cancel)
    }

    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let url = action.request.url, ["http", "https", "mailto"].contains(url.scheme?.lowercased() ?? "") {
            if !(url.host == "127.0.0.1" && url.port == port) { NSWorkspace.shared.open(url) }
        }
        return nil
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        if webView === captureView { capturePort = 0; return }
        let now = Date()
        webCrashes = webCrashes.filter { now.timeIntervalSince($0) < 60 } + [now]
        if webCrashes.count >= 3 {
            showStartError("Die Webansicht ist abgestürzt.",
                           detail: "Der Darstellungsdienst von macOS (WebKit) wurde \(webCrashes.count)-mal in einer Minute beendet.")
            return
        }
        if ready { load("/"); startUiWatch() }
    }

    // Seite lädt nicht (nur während des Starts, solange sich die Oberfläche noch nicht gemeldet hat)
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        navigationFailed(webView, error)
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        navigationFailed(webView, error)
    }

    private func navigationFailed(_ view: WKWebView, _ error: Error) {
        guard view === webView, ready, !uiShown else { return }
        let ns = error as NSError
        if ns.domain == NSURLErrorDomain && ns.code == NSURLErrorCancelled { return }
        if ns.domain == "WebKitErrorDomain" && ns.code == 102 { return }  // vom Link-Filter abgebrochen
        showStartError("Die Oberfläche konnte nicht geladen werden.",
                       detail: "\(ns.localizedDescription) (\(ns.domain) \(ns.code))")
    }

    // MARK: Menüs

    private func item(_ title: String, _ action: Selector?, _ key: String = "",
                      _ mods: NSEvent.ModifierFlags = [.command], target: AnyObject? = nil) -> NSMenuItem {
        let i = NSMenuItem(title: title, action: action, keyEquivalent: key)
        i.keyEquivalentModifierMask = mods
        if let t = target { i.target = t } else if action != nil { i.target = self }
        return i
    }

    private func submenu(_ title: String, _ items: [NSMenuItem]) -> NSMenuItem {
        let top = NSMenuItem(title: title, action: nil, keyEquivalent: "")
        let m = NSMenu(title: title)
        items.forEach { m.addItem($0) }
        top.submenu = m
        return top
    }

    private func buildMenu() {
        let main = NSMenu()
        let login = item("Beim Anmelden starten", #selector(toggleLogin))
        login.state = SMAppService.mainApp.status == .enabled ? .on : .off
        loginItem = login
        let about = NSMenuItem(title: "Über \(appName)",
                               action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)), keyEquivalent: "")
        let hide = NSMenuItem(title: "\(appName) ausblenden", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        let quit = NSMenuItem(title: "\(appName) beenden", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        main.addItem(submenu(appName, [about, .separator(), login, .separator(), hide, quit]))

        main.addItem(submenu("Ablage", [
            item("Erfassen …", #selector(openCapture), "j", [.command, .option]),
            item("Neue Planung", #selector(newPlan), "n"),
            item("Tagesnotiz", #selector(dailyNote), "d"),
            item("Im Editor öffnen", #selector(openInEditor), "e", [.command, .option]),
            item("Eintrag …", #selector(openEntry), "e", [.command, .shift]),
            .separator(),
            item("Tresor hinzufügen …", #selector(addVault)),
            item("Neues Wissensgebiet …", #selector(openAreas)),
            item("Neu einlesen", #selector(reindex), "r"),
            .separator(),
            NSMenuItem(title: "Fenster schließen", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w"),
        ]))

        main.addItem(submenu("Bearbeiten", [
            NSMenuItem(title: "Widerrufen", action: Selector(("undo:")), keyEquivalent: "z"),
            {
                let i = NSMenuItem(title: "Wiederholen", action: Selector(("redo:")), keyEquivalent: "z")
                i.keyEquivalentModifierMask = [.command, .shift]
                return i
            }(),
            .separator(),
            NSMenuItem(title: "Ausschneiden", action: #selector(NSText.cut(_:)), keyEquivalent: "x"),
            NSMenuItem(title: "Kopieren", action: #selector(NSText.copy(_:)), keyEquivalent: "c"),
            NSMenuItem(title: "Einsetzen", action: #selector(NSText.paste(_:)), keyEquivalent: "v"),
            NSMenuItem(title: "Alles auswählen", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a"),
            .separator(),
            item("Suchen in Notiz", #selector(findInNote), "f"),
            item("Kommentieren", #selector(commentSelection), "m", [.command, .option]),
            .separator(),
            item("Zum Löschen vormerken", #selector(trashMark), "\u{8}", [.command, .option]),
        ]))

        main.addItem(submenu("Darstellung", [
            item("Größer", #selector(zoomIn), "+"),
            item("Kleiner", #selector(zoomOut), "-"),
            item("Originalgröße", #selector(zoomReset), "0"),
        ]))

        main.addItem(submenu("Gehe zu", [
            item("Suchen", #selector(openSearch), "k"),
            item("Zufällige Notiz", #selector(randomNote), "r", [.command, .shift]),
            item("Vorplanung", #selector(openPlans), "p", [.command, .shift]),
            item("Wiedervorlage", #selector(openReview)),
            item("Aufgaben", #selector(openTasks)),
            item("Zuletzt geändert", #selector(openRecent)),
            item("Sicherungen", #selector(openBackups)),
            item("Läufe", #selector(openRuns)),
            item("Paperless", #selector(openPaperless)),
            item("Waisen", #selector(openOrphans)),
            item("Pflege", #selector(openCare)),
            item("Kommentare", #selector(openComments)),
            item("Löschliste", #selector(openTrash)),
            NSMenuItem.separator(),
            item("Schichten", #selector(show_layers), "1"),
            item("Wolke", #selector(show_cloud), "2"),
            item("Liste", #selector(show_list), "3"),
            NSMenuItem.separator(),
            item("Zurück", #selector(goBack), "["),
            item("Vor", #selector(goForward), "]"),
        ]))

        let windowMenu = submenu("Fenster", [
            NSMenuItem(title: "Im Dock ablegen", action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m"),
            NSMenuItem(title: "Zoomen", action: #selector(NSWindow.performZoom(_:)), keyEquivalent: ""),
            .separator(),
            item(appName, #selector(showMainWindow)),
        ])
        main.addItem(windowMenu)
        let helpMenu = submenu("Hilfe", [
            item("\(appName) Hilfe", #selector(openHelp), "?"),
        ])
        main.addItem(helpMenu)
        NSApp.mainMenu = main
        NSApp.windowsMenu = windowMenu.submenu
        NSApp.helpMenu = helpMenu.submenu
    }

    @objc private func toggleLogin() {
        do {
            if SMAppService.mainApp.status == .enabled {
                try SMAppService.mainApp.unregister()
            } else {
                try SMAppService.mainApp.register()
            }
        } catch {
            let alert = NSAlert()
            alert.messageText = "Anmeldeobjekt konnte nicht geändert werden"
            alert.informativeText = error.localizedDescription
            alert.runModal()
        }
        loginItem?.state = SMAppService.mainApp.status == .enabled ? .on : .off
    }

    @objc private func showMainWindow() { showWindow() }
    @objc private func addVault() { showWindow(); js("location.hash = '#/einrichtung'") }
    @objc private func openAreas() { showWindow(); js("window.TheBrain && window.TheBrain.go('#/wissensgebiete')") }
    @objc private func newPlan() { showWindow(); js("window.TheBrain && window.TheBrain.newPlan && window.TheBrain.newPlan()") }
    @objc private func openHelp() { showWindow(); js("location.hash = '#/hilfe'") }
    @objc private func openPlans() { showWindow(); js("location.hash = '#/vorplanung'") }
    @objc private func randomNote() { showWindow(); js("window.TheBrain && window.TheBrain.randomNote()") }
    @objc private func show_layers() { showWindow(); js("window.TheBrain && window.TheBrain.showOverview('layers')") }
    @objc private func show_cloud() { showWindow(); js("window.TheBrain && window.TheBrain.showOverview('cloud')") }
    @objc private func show_list() { showWindow(); js("window.TheBrain && window.TheBrain.showOverview('list')") }
    @objc private func reindex() { js("window.TheBrain && window.TheBrain.reindex()") }
    @objc private func openSearch() { showWindow(); js("window.TheBrain && window.TheBrain.openSearch()") }
    @objc private func goBack() { if webView.canGoBack { webView.goBack() } }
    @objc private func goForward() { if webView.canGoForward { webView.goForward() } }
    private func setZoom(_ z: CGFloat) {
        webView.pageZoom = z
        UserDefaults.standard.set(Double(z), forKey: "pageZoom")
    }
    @objc private func zoomIn() { setZoom(min(webView.pageZoom + 0.1, 3.0)) }
    @objc private func zoomOut() { setZoom(max(webView.pageZoom - 0.1, 0.5)) }
    @objc private func zoomReset() { setZoom(1.0) }
    @objc private func dailyNote() { showWindow(); js("window.TheBrain && window.TheBrain.dailyNote && window.TheBrain.dailyNote()") }
    @objc private func openInEditor() { js("window.TheBrain && window.TheBrain.openInEditor && window.TheBrain.openInEditor()") }
    @objc private func findInNote() { showWindow(); js("window.TheBrain && window.TheBrain.findInNote && window.TheBrain.findInNote()") }
    @objc private func openReview() { showWindow(); js("window.TheBrain && window.TheBrain.go('#/wiedervorlage')") }
    @objc private func openTasks() { showWindow(); js("window.TheBrain && window.TheBrain.go('#/aufgaben')") }
    @objc private func openRecent() { showWindow(); js("window.TheBrain && window.TheBrain.go('#/zuletzt')") }
    @objc private func openBackups() { showWindow(); js("window.TheBrain && window.TheBrain.go('#/sicherungen')") }
    @objc private func openEntry() { showWindow(); js("window.TheBrain && window.TheBrain.openEntry && window.TheBrain.openEntry()") }
    @objc private func openPaperless() { showWindow(); js("window.TheBrain && window.TheBrain.go('#/paperless')") }
    @objc private func openRuns() { showWindow(); js("window.TheBrain && window.TheBrain.go('#/laeufe')") }
    @objc private func openOrphans() { showWindow(); js("window.TheBrain && window.TheBrain.go('#/waisen')") }
    @objc private func openCare() { showWindow(); js("window.TheBrain && window.TheBrain.go('#/pflege')") }
    @objc private func openComments() { showWindow(); js("window.TheBrain && window.TheBrain.go('#/kommentare')") }
    @objc private func commentSelection() { showWindow(); js("window.TheBrain && window.TheBrain.comment && window.TheBrain.comment()") }
    @objc private func trashMark() { showWindow(); js("window.TheBrain && window.TheBrain.trashMark && window.TheBrain.trashMark()") }
    @objc private func openTrash() { showWindow(); js("window.TheBrain && window.TheBrain.go('#/loeschen')") }
}

// MARK: PDF-Text und Texterkennung (ohne Fenster)
// Aufrufe:
//   TheBrain --pdf-text <Datei>                       → {"pages": [Text je Seite]}
//   TheBrain --pdf-text <Datei> --ocr [--ocr-max N]   → {"pages": […], "ocr": [Seitennummern ab 1]}
//     Seiten mit weniger als 20 Zeichen Textebene werden mit Apple Vision erkannt (höchstens N Seiten).
//   TheBrain --image-text <Datei>                     → {"text": "…"}
// Bei Fehlern {"error": "…"} und Rückgabewert 1. Alles bleibt auf dem Mac. Der Kern begrenzt Größe und Zeit.
private func emitJSON(_ obj: [String: Any], _ code: Int32) -> Never {
    let data = (try? JSONSerialization.data(withJSONObject: obj)) ?? Data("{\"error\":\"Ausgabe\"}".utf8)
    FileHandle.standardOutput.write(data)
    FileHandle.standardOutput.write(Data("\n".utf8))
    exit(code)
}

private let ocrEmptyChars = 20
private let ocrMaxPixels: CGFloat = 4000

private func recognizeText(_ image: CGImage) throws -> String {
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.recognitionLanguages = ["de-DE", "en-US"]
    request.usesLanguageCorrection = true
    try VNImageRequestHandler(cgImage: image, options: [:]).perform([request])
    return (request.results ?? []).compactMap { $0.topCandidates(1).first?.string }.joined(separator: "\n")
}

// Seite in doppelter Größe als Bild (Drehung berücksichtigt), lange Kante höchstens 4000 Pixel
private func renderPage(_ page: PDFPage) -> CGImage? {
    var box = page.bounds(for: .mediaBox).size
    if page.rotation % 180 != 0 { box = CGSize(width: box.height, height: box.width) }
    guard box.width > 0, box.height > 0 else { return nil }
    let scale = min(2, ocrMaxPixels / max(box.width, box.height))
    let image = page.thumbnail(of: CGSize(width: box.width * scale, height: box.height * scale), for: .mediaBox)
    var rect = CGRect(origin: .zero, size: image.size)
    return image.cgImage(forProposedRect: &rect, context: nil, hints: nil)
}

private func pdfTextMode(_ path: String, ocr: Bool, ocrMax: Int) -> Never {
    guard let doc = PDFDocument(url: URL(fileURLWithPath: path)) else { emitJSON(["error": "PDF nicht lesbar"], 1) }
    if doc.isLocked { emitJSON(["error": "PDF ist verschlüsselt"], 1) }
    if doc.pageCount > 2000 { emitJSON(["error": "zu viele Seiten"], 1) }
    var pages: [String] = []
    var marked: [Int] = []
    for i in 0..<min(doc.pageCount, 500) {
        guard let page = doc.page(at: i) else { pages.append(""); continue }
        var text = page.string ?? ""
        let chars = text.filter { !$0.isWhitespace }.count
        if ocr, chars < ocrEmptyChars, marked.count < ocrMax, let image = renderPage(page) {
            do {
                let found = try autoreleasepool { try recognizeText(image) }
                if !found.isEmpty { text = found }
                marked.append(i + 1)
            } catch {
                emitJSON(["error": "Texterkennung fehlgeschlagen"], 1)
            }
        }
        pages.append(text)
    }
    emitJSON(ocr ? ["pages": pages, "ocr": marked] : ["pages": pages], 0)
}

// Durchsichtige Bereiche (PNG mit Alphakanal) auf Weiß legen, sonst sieht Vision schwarzen Text auf Schwarz
private func flattened(_ image: CGImage) -> CGImage? {
    guard image.alphaInfo != .none, image.alphaInfo != .noneSkipLast, image.alphaInfo != .noneSkipFirst,
          let ctx = CGContext(data: nil, width: image.width, height: image.height, bitsPerComponent: 8, bytesPerRow: 0,
                              space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)
    else { return nil }
    let rect = CGRect(x: 0, y: 0, width: image.width, height: image.height)
    ctx.setFillColor(CGColor(red: 1, green: 1, blue: 1, alpha: 1))
    ctx.fill(rect)
    ctx.draw(image, in: rect)
    return ctx.makeImage()
}

private func imageTextMode(_ path: String) -> Never {
    let opts: [CFString: Any] = [kCGImageSourceCreateThumbnailFromImageAlways: true,
                                 kCGImageSourceCreateThumbnailWithTransform: true,
                                 kCGImageSourceThumbnailMaxPixelSize: Int(ocrMaxPixels)]
    guard let src = CGImageSourceCreateWithURL(URL(fileURLWithPath: path) as CFURL, nil),
          let image = CGImageSourceCreateThumbnailAtIndex(src, 0, opts as CFDictionary) else {
        emitJSON(["error": "Bild nicht lesbar"], 1)
    }
    do {
        emitJSON(["text": try recognizeText(flattened(image) ?? image)], 0)
    } catch {
        emitJSON(["error": "Texterkennung fehlgeschlagen"], 1)
    }
}

// MARK: Kalender nur lesen (ohne Fenster, K9)
// Aufruf: TheBrain --calendar --from JJJJ-MM-TT --to JJJJ-MM-TT [--calendars id,id]
//   → {"status": "ok|denied|notDetermined", "events": [{id, title, start, end, allDay, calendar, location}],
//      "calendars": [{id, title, color}]}
// Teilnehmer und Notizen der Termine werden nicht gelesen. Ändert nie etwas im Kalender.
private func calendarStatus() -> String {
    switch EKEventStore.authorizationStatus(for: .event) {
    case .fullAccess: return "ok"
    case .notDetermined: return "notDetermined"
    default: return "denied"
    }
}

private func hexColor(_ color: CGColor?) -> String {
    guard let color, let ns = NSColor(cgColor: color)?.usingColorSpace(.sRGB) else { return "" }
    let r = Int((ns.redComponent * 255).rounded())
    let g = Int((ns.greenComponent * 255).rounded())
    let b = Int((ns.blueComponent * 255).rounded())
    return String(format: "#%02x%02x%02x", r, g, b)
}

private func calendarMode(from: String?, to: String?, ids: String?) -> Never {
    let status = calendarStatus()
    if status != "ok" { emitJSON(["status": status, "events": [], "calendars": []], 0) }
    let day = DateFormatter()
    day.locale = Locale(identifier: "en_US_POSIX")
    day.timeZone = TimeZone.current
    day.dateFormat = "yyyy-MM-dd"
    guard let f = from, let t = to, let start = day.date(from: f), let end = day.date(from: t), end > start,
          end.timeIntervalSince(start) <= 400 * 86400 else {
        emitJSON(["error": "Zeitraum ungültig"], 1)
    }
    let store = EKEventStore()
    let all = store.calendars(for: .event)
    let want = Set((ids ?? "").split(separator: ",").map(String.init))
    let chosen = want.isEmpty ? all : all.filter { want.contains($0.calendarIdentifier) }
    let calendars: [[String: Any]] = all.map {
        ["id": $0.calendarIdentifier, "title": $0.title, "color": hexColor($0.cgColor)]
    }
    var events: [[String: Any]] = []
    if !chosen.isEmpty {
        let iso = ISO8601DateFormatter()
        iso.timeZone = TimeZone.current
        iso.formatOptions = [.withInternetDateTime]
        let found = store.events(matching: store.predicateForEvents(withStart: start, end: end, calendars: chosen))
        for e in found.prefix(2000) {
            events.append(["id": e.eventIdentifier ?? "", "title": e.title ?? "",
                           "start": iso.string(from: e.startDate), "end": iso.string(from: e.endDate),
                           "allDay": e.isAllDay, "calendar": e.calendar?.calendarIdentifier ?? "",
                           "location": e.location ?? ""])
        }
    }
    emitJSON(["status": "ok", "events": events, "calendars": calendars], 0)
}

// MARK: Papierkorb (ohne Fenster, Stufe 8a)
// Aufruf: TheBrain --trash <Datei> → {"ok": true, "trashed": "Pfad im Papierkorb"} oder {"ok": false, "error": "…"}
// Nur einzelne Dateien, keine Ordner, keine Verknüpfungen. Legt in den Papierkorb, löscht nie endgültig.
// Der Kern prüft vorher Tresor, Fingerabdruck und Bestätigung und legt eine Sicherung an.
private func trashMode(_ path: String) -> Never {
    let fm = FileManager.default
    guard let attrs = try? fm.attributesOfItem(atPath: path) else {
        emitJSON(["ok": false, "error": "Datei nicht gefunden"], 1)
    }
    if (attrs[.type] as? FileAttributeType) != .typeRegular {
        emitJSON(["ok": false, "error": "Nur einzelne Dateien, keine Ordner oder Verknüpfungen"], 1)
    }
    let url = URL(fileURLWithPath: path)
    do {
        var result: NSURL?
        try fm.trashItem(at: url, resultingItemURL: &result)
        emitJSON(["ok": true, "trashed": result?.path ?? ""], 0)
    } catch {
        // Manche Dateien in iCloud Drive lehnt trashItem ab („keine Zugriffsrechte“). Dann über den Finder,
        // der auch den Papierkorb von iCloud Drive bedient. Nie endgültig löschen.
        let first = error.localizedDescription
        var done = false, moved: URL?, failure: Error?
        NSWorkspace.shared.recycle([url]) { urls, err in
            moved = urls[url]; failure = err; done = true
        }
        let deadline = Date().addingTimeInterval(20)
        while !done && Date() < deadline {
            RunLoop.main.run(mode: .default, before: Date().addingTimeInterval(0.1))
        }
        if done && failure == nil && !fm.fileExists(atPath: path) {
            emitJSON(["ok": true, "trashed": moved?.path ?? "", "via": "workspace"], 0)
        }
        // Dritter Weg: den Finder selbst bitten. Er darf in den Papierkorb von iCloud Drive, auch wenn die App
        // es nicht darf. macOS fragt dafür einmal nach der Erlaubnis („The Brain möchte Finder steuern“).
        let quoted = path.replacingOccurrences(of: "\\", with: "\\\\").replacingOccurrences(of: "\"", with: "\\\"")
        var info: NSDictionary?
        let script = NSAppleScript(source: "tell application \"Finder\" to delete (POSIX file \"\(quoted)\" as alias)")
        _ = script?.executeAndReturnError(&info)
        if !fm.fileExists(atPath: path) {
            emitJSON(["ok": true, "trashed": "", "via": "finder"], 0)
        }
        let second = failure?.localizedDescription ?? (done ? "Datei liegt noch am alten Platz" : "keine Antwort")
        let third = (info?[NSAppleScript.errorMessage] as? String) ?? "Datei liegt noch am alten Platz"
        emitJSON(["ok": false, "error": "Papierkorb: \(first) Über NSWorkspace: \(second) Über den Finder: \(third)"], 1)
    }
}

let cliArgs = CommandLine.arguments
func cliValue(_ flag: String) -> String? {
    guard let i = cliArgs.firstIndex(of: flag) else { return nil }
    guard i + 1 < cliArgs.count else { emitJSON(["error": "Datei fehlt"], 1) }
    return cliArgs[i + 1]
}
if cliArgs.contains("--calendar") {
    calendarMode(from: cliValue("--from"), to: cliValue("--to"), ids: cliValue("--calendars"))
}
if let path = cliValue("--trash") {
    trashMode(path)
}
if let path = cliValue("--image-text") {
    imageTextMode(path)
}
if let path = cliValue("--pdf-text") {
    let ocrMax = cliArgs.contains("--ocr-max") ? max(0, Int(cliValue("--ocr-max") ?? "") ?? 50) : 50
    pdfTextMode(path, ocr: cliArgs.contains("--ocr"), ocrMax: ocrMax)
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.run()
