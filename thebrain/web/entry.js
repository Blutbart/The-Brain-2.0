/* The Brain 2.0 – Stufe 6: Eintrag einarbeiten (Notizkopf) und Einstellungen → Claude Code.
   Ohne Fremdbibliotheken. Texte nur über textContent (el), nie als HTML.
   Die KI schlägt nur Einfügungen vor; geschrieben wird erst nach „Übernehmen“ (der Kern prüft alles). */
"use strict";

(function () {
  const enc = encodeURIComponent;
  function jobId() {
    const a = new Uint8Array(12);
    crypto.getRandomValues(a);
    return Array.from(a, (b) => b.toString(16).padStart(2, "0")).join("");
  }

  // Eine Zeile der Gegenüberstellung; ranges (K4): geänderte Wörter [[von, bis], …] kräftiger
  function diffLine(el, [op, text, ranges]) {
    const parts = [];
    if (Array.isArray(ranges) && ranges.length) {
      let pos = 0;
      ranges.forEach(([a, b]) => {
        if (a > pos) parts.push(text.slice(pos, a));
        parts.push(el("b", { class: "d-word" }, text.slice(a, b)));
        pos = b;
      });
      parts.push(text.slice(pos));
    } else parts.push(text);
    return el("span", { class: "d-line " + (op === "+" ? "d-add" : op === "-" ? "d-del" : op === "@" ? "d-hunk" : "d-same") },
      op === "@" ? "" : op + " ", ...parts, "\n");
  }
  function diffView(el, lines) {
    return el("div", { class: "diff entry-diff" }, el("pre", {}, lines.map((l) => diffLine(el, l))));
  }

  // Aufnahmeregel in einem <details> anzeigen (nur Text, nie HTML)
  function fillIntake(el, box, r) {
    if (!r || !r.text) { box.hidden = true; return; }
    box.replaceChildren(el("summary", {}, "Aufnahmeregel: " + r.heading),
      el("div", { class: "intake-text" }, r.text), el("small", { class: "muted" }, "aus " + r.path));
    box.hidden = false;
  }

  // Eintrag-Feld unter dem Notizkopf. n: Notiz aus /note, reload(): Notiz neu anzeigen.
  function panel(ctx, n, reload) {
    const { el, api, vpath, toast } = ctx;
    const text = el("textarea", { class: "entry-text", rows: "3", placeholder: "Eintrag schreiben … (⌘↩ mit KI einarbeiten)", "aria-label": "Eintrag" });
    const timeBox = el("input", { type: "checkbox" });
    const status = el("div", { class: "status", role: "status" });
    const result = el("div", { class: "entry-result" });
    const node = el("section", { class: "entry-panel", hidden: true, "aria-label": "Eintrag" });
    let current = null;   // offener Vorschlag {id, expected}
    let job = null;       // laufende Anfrage (für Abbrechen)
    let busy = false;

    api("GET", "/api/claude-code").then((s) => {
      timeBox.checked = typeof s.entry_time === "boolean" ? s.entry_time : !!n.daily;
    }).catch(() => { timeBox.checked = !!n.daily; });
    timeBox.addEventListener("change", () => {
      api("PUT", "/api/claude-code", { entry_time: timeBox.checked }).catch(() => {});
    });

    function setBusy(b, msg) {
      busy = b;
      [kiBtn, appendBtn].forEach((x) => { x.disabled = b; });
      cancelBtn.hidden = !b;
      status.textContent = msg || "";
    }
    async function dropProposal() {
      if (current) { api("POST", "/api/entry/cancel", { id: current.id }).catch(() => {}); current = null; }
      result.replaceChildren();
    }
    async function propose(engine) {
      if (busy) return;
      if (!text.value.trim()) { status.textContent = "Bitte zuerst einen Eintrag schreiben."; text.focus(); return; }
      await dropProposal();
      job = jobId();
      setBusy(true, "Claude arbeitet den Eintrag ein … (bis zu 3 Minuten)");
      const body = { entry: text.value, with_time: timeBox.checked, job };
      if (engine) body.engine = engine;
      let r;
      try {
        r = await api("POST", vpath("entry/propose?id=" + enc(n.id)), body);
      } catch (e) {
        setBusy(false, job ? e.message : "Abgebrochen.");
        job = null;
        return;
      }
      job = null;
      setBusy(false, "");
      if (r.ask === "no_claude") {
        result.replaceChildren(el("div", { class: "confirm" },
          el("p", {}, "Claude Code wurde auf diesem Mac nicht gefunden."),
          el("div", { class: "row" },
            r.key ? el("button", { type: "button", class: "btn primary", onclick: () => propose("api") }, "Mit Claude-API einarbeiten") : null,
            el("a", { class: "btn", href: "#/einstellungen/claude" }, "Einstellungen → Claude Code")),
          r.key ? null : el("p", { class: "help" }, "Für die Claude-API fehlt ein Schlüssel (Einstellungen → Prompt-Profile).")));
        return;
      }
      current = { id: r.id, expected: r.expected };
      result.replaceChildren(
        el("h3", {}, "Vorschlag" + (r.engine === "api" ? " (Claude-API)" : " (Claude Code)")),
        el("p", { class: "help" }, "Grün = neue Zeilen. Bestehende Zeilen bleiben unverändert."),
        diffView(el, r.diff),
        r.hinweis ? el("p", { class: "entry-hint" }, r.hinweis) : null,
        r.aufnahme && !r.aufnahme.passt ? el("p", { class: "warn-line entry-intake" },
          "Nach der Aufnahmeregel gehört das eher nicht ins Brain: " + (r.aufnahme.grund || "ohne Begründung") + " Du entscheidest.") : null,
        el("div", { class: "row" },
          el("button", { type: "button", class: "btn primary", onclick: accept }, "Übernehmen"),
          el("button", { type: "button", class: "btn", onclick: () => { dropProposal(); text.focus(); status.textContent = "Eintrag ändern und noch einmal einarbeiten lassen."; } }, "Nochmal"),
          el("button", { type: "button", class: "btn", onclick: () => { dropProposal(); status.textContent = "Verworfen."; } }, "Verwerfen")));
    }
    async function accept() {
      if (!current) return;
      try {
        const r = await api("POST", vpath("entry/accept?id=" + enc(n.id)), current);
        current = null;
        text.value = "";
        if (ctx.undoToast) ctx.undoToast("Eingearbeitet. Vorher gesichert.", r); else toast("Eingearbeitet. Vorher gesichert (Sicherungen).");
        reload();
      } catch (e) {
        status.textContent = e.status === 409 ? "Die Notiz wurde inzwischen geändert. Nichts geschrieben. Bitte neu laden und noch einmal einarbeiten."
          : e.message;
        if (e.status === 409 || e.status === 410) { current = null; result.replaceChildren(); }
      }
    }
    async function append() {
      if (busy) return;
      if (!text.value.trim()) { status.textContent = "Bitte zuerst einen Eintrag schreiben."; text.focus(); return; }
      await dropProposal();
      try {
        const r = await api("POST", vpath("entry/append?id=" + enc(n.id)), { entry: text.value, with_time: timeBox.checked, expected: n.fp });
        n.fp = r.fp;
        text.value = "";
        toast("Unten angehängt. Vorher gesichert (Sicherungen).");
        reload();
      } catch (e) {
        status.textContent = e.status === 409 ? "Die Notiz wurde inzwischen geändert. Nichts geschrieben. Bitte neu laden." : e.message;
      }
    }
    function cancel() {
      const j = job;
      job = null;
      if (j) api("POST", "/api/entry/cancel", { job: j }).catch(() => {});
      setBusy(false, "Abgebrochen.");
    }
    const kiBtn = el("button", { type: "button", class: "btn primary", title: "⌘↩", onclick: () => propose() }, "Mit KI einarbeiten");
    const appendBtn = el("button", { type: "button", class: "btn", title: "Ohne KI als neuen Absatz ans Ende", onclick: append }, "Unten anhängen");
    const cancelBtn = el("button", { type: "button", class: "btn danger", hidden: true, onclick: cancel }, "Abbrechen");
    text.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && e.metaKey) { e.preventDefault(); propose(); }
      else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(); }
    });
    function close() {
      if (busy) cancel();
      dropProposal();
      node.hidden = true;
    }
    // Stufe 8b (9): Aufnahmeregel des Tresors aufklappbar über dem Feld (wird erst beim Öffnen geladen)
    const intakeBox = el("details", { class: "intake-box", hidden: true });
    let intakeLoaded = false;
    function loadIntake() {
      if (intakeLoaded) return;
      intakeLoaded = true;
      api("GET", vpath("intake?note=" + enc(n.id))).then((r) => { fillIntake(el, intakeBox, r); }).catch(() => {});
    }
    node.append(
      intakeBox,
      text,
      el("div", { class: "row entry-tools" },
        el("label", { class: "entry-time" }, timeBox, el("span", {}, "Uhrzeit voranstellen")),
        kiBtn, appendBtn, cancelBtn,
        el("button", { type: "button", class: "act-btn", title: "Schließen (Esc)", onclick: close }, "✕")),
      status, result);
    return {
      node,
      // K7: mit Text aus dem Posteingang vorausfüllen (nur wenn das Feld leer ist)
      open(prefill) {
        node.hidden = false;
        loadIntake();
        if (typeof prefill === "string" && prefill && !text.value.trim()) text.value = prefill;
        text.focus();
      },
      toggle() { if (node.hidden) this.open(); else close(); },
      close,
    };
  }

  // --- Einstellungen → Claude Code --------------------------------------------------
  async function settings(view, ctx) {
    const { el, api, errorBox, settingsTabs } = ctx;
    ctx.setCrumbs(["Einstellungen", "Claude Code"]);
    document.title = "Claude Code – The Brain 2.0";
    let s;
    try { s = await api("GET", "/api/claude-code"); } catch (e) { view.replaceChildren(errorBox(e.message, false)); return; }
    const status = el("div", { class: "status", role: "status" });
    const found = el("div", { class: "key-state" });
    const path = el("input", { type: "text", value: s.claude_path || "", placeholder: "automatisch suchen", spellcheck: "false", "aria-label": "Pfad zu Claude Code" });
    const minutes = el("input", { type: "number", min: "5", max: "120", value: String(s.run_minutes) });
    const notify = el("input", { type: "checkbox", checked: s.notify !== false });
    let engine = s.entry_engine;
    const engineSeg = ctx.segmented([["claude_code", "Claude Code (Abo)"], ["api", "Claude-API"]], engine, (v) => { engine = v; }, null, "KI für Einträge");
    function showFound() {
      found.className = "key-state " + (s.found ? "on" : "off");
      found.replaceChildren(window.TBOverview.icon(s.found ? "check" : "dot"),
        el("span", {}, s.found ? "Gefunden: " + s.found + (s.version ? " (Version " + s.version + ")" : "") : "Claude Code nicht gefunden"));
    }
    showFound();
    async function check() {
      status.textContent = "Wird geprüft …";
      try { s = await api("POST", "/api/claude-code/check"); showFound(); status.textContent = s.found && !s.version ? "Gefunden, Version nicht ermittelbar." : ""; }
      catch (e) { status.textContent = e.message; }
    }
    async function save() {
      status.textContent = "Wird gespeichert …";
      try {
        s = await api("PUT", "/api/claude-code", { claude_path: path.value.trim(), entry_engine: engine,
          run_minutes: Number(minutes.value), notify: notify.checked });
        showFound();
        status.textContent = "Gespeichert.";
      } catch (e) { status.textContent = e.message; }
    }
    view.replaceChildren(el("div", { class: "panel" },
      el("h1", {}, "Einstellungen"),
      settingsTabs("claude"),
      el("p", { class: "lead" }, "Claude Code arbeitet mit deinem Abo auf diesem Mac: beim Einarbeiten von Einträgen und bei Aufträgen im Hintergrund."),
      found,
      el("div", { class: "row" }, el("button", { type: "button", class: "btn", onclick: check }, "Prüfen")),
      el("label", { class: "field" }, el("span", {}, "Pfad zu Claude Code"), path,
        el("small", {}, "Leer lassen: die App sucht in ~/.local/bin, /opt/homebrew/bin, /usr/local/bin und über die Anmelde-Shell.")),
      el("div", { class: "field" }, el("span", {}, "KI für Einträge"), engineSeg.node,
        el("small", {}, "Die Claude-API braucht einen Schlüssel (Prompt-Profile) und kostet je Anfrage. Fehlt Claude Code, bietet die App die API an.")),
      el("h2", {}, "Im Hintergrund"),
      el("p", { class: "help" }, "Einen Lauf startest du in der Vorplanung: Prompt → An Claude Code übergeben → Im Hintergrund. ",
        el("a", { href: "#/laeufe" }, "Läufe ansehen")),
      el("label", { class: "field" }, el("span", {}, "Höchstdauer eines Laufs (Minuten)"), minutes,
        el("small", {}, "5 bis 120. Danach bricht die App den Lauf ab.")),
      el("label", { class: "check" }, notify, el("span", {}, "Mitteilung, wenn ein Lauf fertig ist (wenn macOS es erlaubt)")),
      el("div", { class: "row" }, el("button", { type: "button", class: "btn primary", onclick: save }, "Speichern")),
      status));
  }

  window.TBEntry = { fillIntake, panel, settings, diffView, diffLine, jobId };
})();
