/* The Brain 2.0 – Seiten der Stufe 5: Sicherungen, Wiedervorlage, Aufgaben, Zuletzt geändert.
   Ohne Fremdbibliotheken. Texte nur über textContent (el), nie als HTML. */
"use strict";

(function () {
  const fmtNum = (n) => Number(n || 0).toLocaleString("de-DE");
  function fmtSize(b) {
    if (b >= 1024 * 1024) return (b / 1024 / 1024).toLocaleString("de-DE", { maximumFractionDigits: 1 }) + " MB";
    if (b >= 1024) return Math.round(b / 1024).toLocaleString("de-DE") + " KB";
    return fmtNum(b) + " Byte";
  }
  // „2030-01-02T03:04:05“ → „02.01.2030, 03:04“ (ohne Zeitzonen-Umrechnung)
  function fmtStamp(iso) {
    const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(String(iso || ""));
    return m ? `${m[3]}.${m[2]}.${m[1]}, ${m[4]}:${m[5]}` : String(iso || "");
  }
  // „2030-01-02“ → „02.01.2030“
  function fmtDate(d) {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(d || ""));
    return m ? `${m[3]}.${m[2]}.${m[1]}` : String(d || "");
  }
  const enc = encodeURIComponent;

  // --- Sicherungen ---------------------------------------------------------------
  async function backups(view, ctx, backupId) {
    if (backupId) return backupDetail(view, ctx, backupId);
    const { el, api, vpath, errorBox } = ctx;
    ctx.setCrumbs(["Sicherungen"]);
    document.title = "Sicherungen – The Brain 2.0";
    let d;
    try { d = await api("GET", vpath("backups")); } catch (e) { view.replaceChildren(errorBox(e.message, false)); return; }
    const status = el("div", { class: "status", role: "status" });
    const ask = el("div", { class: "confirm", hidden: true });
    async function backupNow(force) {
      status.textContent = "Wird gesichert …";
      ask.hidden = true;
      try {
        const r = await api("POST", vpath("backups"), force ? { force: true } : {});
        if (r.ask === "too_large") {
          status.textContent = "";
          ask.replaceChildren(
            el("p", {}, `Die Sicherung wäre groß: ${fmtSize(r.size)} in ${fmtNum(r.count)} Dateien. Trotzdem sichern?`),
            el("div", { class: "row" },
              el("button", { type: "button", class: "btn primary", onclick: () => backupNow(true) }, "Trotzdem sichern"),
              el("button", { type: "button", class: "btn", onclick: () => { ask.hidden = true; } }, "Abbrechen")));
          ask.hidden = false;
          return;
        }
        ctx.toast(`Gesichert: ${fmtNum(r.files.length)} Dateien.`);
        backups(view, ctx);
      } catch (e) { status.textContent = e.message; }
    }
    const rows = d.backups.map((b) => el("li", { class: "backup-row" },
      el("a", { href: "#/sicherungen/" + enc(b.id) }, fmtStamp(b.created)),
      el("span", { class: "backup-reason" }, b.reason),
      el("span", { class: "muted" }, `${fmtNum(b.count)} ${b.count === 1 ? "Datei" : "Dateien"} · ${fmtSize(b.size)}`),
      b.single ? el("span", { class: "chip" }, "einzeln") : null));
    view.replaceChildren(el("div", { class: "panel wide" },
      el("h1", {}, "Sicherungen"),
      el("p", { class: "lead" }, d.enabled
        ? `Vor jeder Übergabe an Claude Code sichert die App die Markdown-Dateien des Ordners. Es bleiben die letzten ${d.keep} Stände; dazu kommen Einzelsicherungen vor dem Zurückholen und vor einer Wiedervorlage.`
        : "Die Sicherung vor der Übergabe an Claude Code ist ausgeschaltet (Einstellungen → Tresor → Sicherung)."),
      el("p", { class: "help" }, "Die Sicherungen liegen in den App-Daten, nie im Tresor. Gesichert werden nur .md-Dateien, ohne Bilder und PDFs."),
      el("div", { class: "row" },
        el("button", { type: "button", class: "btn primary", onclick: () => backupNow(false) }, "Jetzt sichern"),
        el("button", { type: "button", class: "btn", onclick: async () => {
          try { await api("POST", vpath("backups/reveal")); } catch (e) { status.textContent = e.message; }
        } }, "Ordner im Finder zeigen"),
        el("a", { class: "help", href: "#/einstellungen" }, "Einstellungen")),
      ask, status,
      rows.length ? el("ul", { class: "plain-list backups" }, rows)
        : el("p", { class: "help" }, "Noch keine Sicherung.")));
  }

  async function backupDetail(view, ctx, id) {
    const { el, api, vpath, errorBox } = ctx;
    const base = "backups/" + enc(id);
    let c;
    try { c = await api("GET", vpath(base)); } catch (e) { view.replaceChildren(errorBox(e.message, false)); return; }
    ctx.setCrumbs(["Sicherungen", fmtStamp(c.created)]);
    document.title = "Sicherung " + fmtStamp(c.created) + " – The Brain 2.0";
    const status = el("div", { class: "status", role: "status" });
    const confirmBox = el("div", { class: "confirm", hidden: true });
    // Fingerabdruck beim Anzeigen: hat sich die Datei seitdem geändert, holt der Kern sie nicht zurück
    const expected = {};
    c.changed.forEach((f) => { expected[f.path] = f.fp; });
    c.missing.forEach((p) => { expected[p] = null; });

    function askRestore(paths) {
      confirmBox.replaceChildren(
        el("p", {}, paths.length === 1
          ? "Diese Datei mit dem Stand der Sicherung überschreiben?"
          : `Diese ${paths.length} Dateien mit dem Stand der Sicherung überschreiben?`),
        el("ul", { class: "plain-list" }, paths.map((p) => el("li", {}, p))),
        el("p", { class: "help" }, "Vorher sichert die App den jetzigen Stand dieser Dateien. Neue Dateien bleiben unberührt."),
        el("div", { class: "row" },
          el("button", { type: "button", class: "btn primary", onclick: () => restore(paths) }, "Zurückholen"),
          el("button", { type: "button", class: "btn", onclick: () => { confirmBox.hidden = true; } }, "Abbrechen")));
      confirmBox.hidden = false;
      confirmBox.scrollIntoView({ block: "nearest" });
    }
    async function restore(paths) {
      confirmBox.hidden = true;
      status.textContent = "Wird zurückgeholt …";
      const files = {};
      paths.forEach((p) => { files[p] = expected[p]; });
      try {
        const r = await api("POST", vpath(base + "/restore"), { files });
        const bad = r.results.filter((x) => x.status !== "ok");
        await backupDetail(view, ctx, id);
        const msg = bad.length
          ? `${r.results.length - bad.length} zurückgeholt. Nicht zurückgeholt: ` + bad.map((x) => `${x.path} (${x.message})`).join("; ")
          : (r.results.length === 1 ? "Zurückgeholt." : `${r.results.length} Dateien zurückgeholt.`);
        const st = view.querySelector(".status");
        if (st) st.textContent = msg;
        ctx.toast(bad.length ? "Nicht alles zurückgeholt, siehe Hinweis." : msg);
      } catch (e) { status.textContent = e.message; }
    }
    function diffBox(path) {
      const box = el("div", { class: "diff", hidden: true });
      let loaded = false;
      const toggle = el("button", { type: "button", class: "act-btn", onclick: async () => {
        box.hidden = !box.hidden;
        toggle.textContent = box.hidden ? "Vergleichen" : "Vergleich ausblenden";
        if (loaded || box.hidden) return;
        loaded = true;
        try {
          const d = await api("GET", vpath(base + "/diff?path=" + enc(path)));
          if (d.too_large) { box.replaceChildren(el("p", { class: "help" }, "Zu groß für die Gegenüberstellung.")); return; }
          if (!d.lines.length) { box.replaceChildren(el("p", { class: "help" }, "Keine Unterschiede in den Zeilen.")); return; }
          box.replaceChildren(el("pre", {}, d.lines.map(([op, text]) => el("span", {
            class: "d-line " + (op === "+" ? "d-add" : op === "-" ? "d-del" : op === "@" ? "d-hunk" : "d-same"),
          }, (op === "@" ? "" : op + " ") + text + "\n"))));
        } catch (e) { box.replaceChildren(el("p", { class: "help" }, e.message)); }
      } }, "Vergleichen");
      return { toggle, box };
    }
    function fileRow(path, kind) {
      const { toggle, box } = diffBox(path);
      return el("li", { class: "backup-file" },
        el("div", { class: "row" },
          el("span", { class: "backup-path" }, path),
          toggle,
          el("button", { type: "button", class: "act-btn", onclick: () => askRestore([path]) },
            kind === "missing" ? "Wiederherstellen" : "Zurückholen")),
        box);
    }
    const all = [...c.changed.map((f) => f.path), ...c.missing];
    view.replaceChildren(el("div", { class: "panel wide" },
      el("p", {}, el("a", { href: "#/sicherungen" }, "‹ Alle Sicherungen")),
      el("h1", {}, "Sicherung vom " + fmtStamp(c.created)),
      el("p", { class: "lead" }, c.reason + (c.folder ? ` · Ordner „${c.folder}“` : "")),
      el("p", { class: "help" }, `${fmtNum(c.same)} unverändert, ${fmtNum(c.changed.length)} geändert, ${fmtNum(c.missing.length)} fehlen, ${fmtNum(c.new.length)} neu.`),
      all.length > 1 ? el("div", { class: "row" },
        el("button", { type: "button", class: "btn", onclick: () => askRestore(all) }, "Alle geänderten zurückholen")) : null,
      confirmBox, status,
      el("h2", {}, `Geändert (${c.changed.length})`),
      c.changed.length ? el("ul", { class: "plain-list" }, c.changed.map((f) => fileRow(f.path, "changed")))
        : el("p", { class: "help" }, "Keine."),
      el("h2", {}, `Fehlen jetzt (${c.missing.length})`),
      c.missing.length ? el("ul", { class: "plain-list" }, c.missing.map((p) => fileRow(p, "missing")))
        : el("p", { class: "help" }, "Keine."),
      c.single ? null : el("h2", {}, `Neu seit der Sicherung (${c.new.length})`),
      c.single ? null : el("p", { class: "help" }, "Neue Dateien bleiben, wie sie sind. Die App löscht nichts."),
      c.single ? null : (c.new.length ? el("ul", { class: "plain-list" }, c.new.map((p) => el("li", {}, p)))
        : el("p", { class: "help" }, "Keine."))));
  }

  // --- Wiedervorlage ---------------------------------------------------------------
  async function review(view, ctx) {
    const { el, api, vpath, errorBox, noteHref } = ctx;
    ctx.setCrumbs(["Wiedervorlage"]);
    document.title = "Wiedervorlage – The Brain 2.0";
    let d;
    try { d = await api("GET", vpath("review")); } catch (e) { view.replaceChildren(errorBox(e.message, e.status === 409)); return; }
    const status = el("div", { class: "status", role: "status" });
    // Erst die Notiz frisch lesen (Fingerabdruck), dann nur die eine Kopfzeile ändern
    async function setTo(id, when, done) {
      status.textContent = "";
      try {
        const n = await api("GET", vpath("note?id=" + enc(id)));
        await api("POST", vpath("review?id=" + enc(id)), { when, fp: n.fp });
        ctx.toast(done);
        setTimeout(() => { review(view, ctx); ctx.refresh(); }, 1200); // nach dem Neu-Einlesen
      } catch (e) { status.textContent = e.message; }
    }
    const group = (title, items, cls) => el("section", { class: "review-group " + cls },
      el("h2", {}, `${title} (${items.length})`),
      items.length ? el("ul", { class: "plain-list" }, items.map((n) => el("li", {},
        el("a", { href: noteHref(n.id), title: n.id }, n.title),
        el("span", { class: "muted" }, (n.folder ? n.folder + " · " : "") + fmtDate(n.review)),
        el("button", { type: "button", class: "act-btn", onclick: () => setTo(n.id, "woche", "Um eine Woche verschoben.") }, "+1 Woche"),
        el("button", { type: "button", class: "act-btn", onclick: () => setTo(n.id, "entfernen", "Erledigt.") }, "Erledigt"))))
        : el("p", { class: "help" }, "Keine."));
    view.replaceChildren(el("div", { class: "panel wide" },
      el("h1", {}, "Wiedervorlage"),
      el("p", { class: "lead" }, "Notizen mit einem Datum im Kopf. Setzen über den Knopf „Wiedervorlage“ in einer Notiz."),
      el("p", { class: "help" }, "„Erledigt“ entfernt die Zeile aus dem Kopf, „+1 Woche“ setzt das Datum auf heute in einer Woche. Vorher sichert die App die Notiz."),
      status,
      group("Überfällig", d.overdue, "overdue"),
      group("Heute", d.today, "today"),
      group("Demnächst (14 Tage)", d.soon, "soon")));
  }

  // --- Aufgaben (nur lesen) ---------------------------------------------------------
  async function tasks(view, ctx) {
    const { el, api, vpath, errorBox, noteHref } = ctx;
    ctx.setCrumbs(["Aufgaben"]);
    document.title = "Aufgaben – The Brain 2.0";
    let d;
    try { d = await api("GET", vpath("tasks")); } catch (e) { view.replaceChildren(errorBox(e.message, e.status === 409)); return; }
    const href = (id, text) => noteHref(id) + "?f=" + enc(text);
    view.replaceChildren(el("div", { class: "panel wide" },
      el("h1", {}, "Aufgaben"),
      el("p", { class: "lead" }, d.count
        ? `${fmtNum(d.count)} offene Aufgaben („- [ ]“) in ${fmtNum(d.groups.length)} Notizen.`
        : "Keine offenen Aufgaben („- [ ]“) im Tresor."),
      el("p", { class: "help" }, "Nur zum Ansehen. Abhaken geht in der Notiz selbst (Im Editor öffnen, ⌥⌘E). Ein Klick springt zur Stelle."),
      d.groups.map((g) => el("section", { class: "task-group" },
        el("h2", {}, el("a", { href: noteHref(g.id), title: g.id }, g.title),
          g.folder ? el("span", { class: "muted" }, " " + g.folder) : null),
        el("ul", { class: "plain-list task-list" }, g.tasks.map((t) => el("li", {},
          el("span", { class: "task-box", "aria-hidden": "true" }),
          el("a", { href: href(g.id, t.text) }, t.text),
          el("span", { class: "muted" }, "Zeile " + t.line))))))));
  }

  // --- Zuletzt geändert -------------------------------------------------------------
  async function recent(view, ctx, days) {
    const { el, api, vpath, errorBox, noteHref } = ctx;
    ctx.setCrumbs(["Zuletzt geändert"]);
    document.title = "Zuletzt geändert – The Brain 2.0";
    const d0 = days || 7;
    let d;
    try { d = await api("GET", vpath("recent?days=" + d0)); } catch (e) { view.replaceChildren(errorBox(e.message, e.status === 409)); return; }
    const seg = ctx.segmented([["1", "1 Tag"], ["7", "7 Tage"], ["30", "30 Tage"]], String(d.days),
      (v) => recent(view, ctx, Number(v)), null, "Zeitraum");
    const when = (t) => {
      const x = new Date(t * 1000);
      return x.toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", year: "numeric" }) + ", " +
        x.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
    };
    view.replaceChildren(el("div", { class: "panel wide" },
      el("h1", {}, "Zuletzt geändert"),
      el("p", { class: "lead" }, "Notizen nach Änderungszeit, neueste oben. Zeigt auch, was Claude Code angefasst hat."),
      el("div", { class: "field" }, seg.node),
      d.notes.length ? el("ul", { class: "plain-list" }, d.notes.map((n) => el("li", {},
        el("a", { href: noteHref(n.id), title: n.id }, n.title),
        el("span", { class: "muted" }, n.folder),
        el("span", { class: "in" }, when(n.mtime)))))
        : el("p", { class: "help" }, "Keine Änderungen in diesem Zeitraum.")));
  }

  window.TBPages = { backups, review, tasks, recent, fmtDate, fmtStamp, fmtSize };
})();
