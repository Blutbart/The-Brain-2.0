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
          box.replaceChildren(el("pre", {}, d.lines.map((l) => window.TBEntry.diffLine(el, l))));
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
    // Je Notiz eine kleine Auswahl wie im Notizkopf: verschieben oder erledigen
    function moveMenu(n) {
      const pop = el("details", { class: "pop" }, el("summary", { class: "act-btn", title: "Neues Datum wählen" }, "Verschieben ▾"));
      const item = (when, text, done) => el("button", { type: "button", class: "pop-item",
        onclick: () => { pop.open = false; setTo(n.id, when, done); } }, text);
      const date = el("input", { type: "date", class: "input", "aria-label": "Datum wählen", value: n.review || "" });
      date.addEventListener("change", () => { if (date.value) { pop.open = false; setTo(n.id, date.value, "Neues Datum gesetzt."); } });
      pop.append(el("div", { class: "pop-menu" },
        item("morgen", "Morgen", "Auf morgen verschoben."), item("woche", "In 1 Woche", "Um eine Woche verschoben."),
        item("monat", "In 1 Monat", "Um einen Monat verschoben."),
        el("label", { class: "pop-item pop-date" }, el("span", {}, "Datum"), date)));
      ctx.onPage(document, "click", (e) => { if (pop.open && !pop.contains(e.target)) pop.open = false; });
      return pop;
    }
    const group = (title, items, cls, emptyText) => el("section", { class: "review-group " + cls },
      el("h2", {}, `${title} (${items.length})`),
      items.length ? el("ul", { class: "plain-list" }, items.map((n) => el("li", {},
        el("a", { href: noteHref(n.id), title: n.id }, n.title),
        el("span", { class: "muted" }, (n.folder ? n.folder + " · " : "") + fmtDate(n.review)),
        moveMenu(n),
        el("button", { type: "button", class: "act-btn", onclick: () => setTo(n.id, "entfernen", "Erledigt.") }, "Erledigt"))))
        : el("p", { class: "help" }, emptyText || "Keine."));
    const total = d.overdue.length + d.today.length + d.soon.length + (d.later || []).length;
    view.replaceChildren(el("div", { class: "panel wide" },
      el("h1", {}, "Wiedervorlage"),
      el("p", { class: "lead" }, "Hier siehst du alle Notizen, die du dir wieder vorlegen lässt, nach Datum geordnet."),
      el("ol", { class: "help steps" },
        el("li", {}, "Neue Wiedervorlage: Notiz öffnen und oben im Notizkopf auf „Wiedervorlage“ klicken (Morgen, 1 Woche, 1 Monat oder Datum)."),
        el("li", {}, "Ist der Tag da, steht die Notiz hier unter „Heute“, und die Zahl in der Seitenleiste zählt sie mit."),
        el("li", {}, "„Erledigt“ nimmt das Datum wieder heraus, „Verschieben“ setzt ein neues. Vorher sichert die App die Notiz.")),
      status,
      total ? null : el("p", { class: "help" }, "Noch keine Notiz mit Wiedervorlage."),
      group("Überfällig", d.overdue, "overdue"),
      group("Heute", d.today, "today"),
      group("Demnächst (14 Tage)", d.soon, "soon"),
      (d.later || []).length ? group("Später", d.later, "later") : null));
  }

  // --- Aufgaben: ansehen und abhaken (Stufe 6, K2) -------------------------------
  // Abhaken ändert in der Datei genau ein Zeichen („[ ]“ → „[x]“), vorher Einzelsicherung im Kern.
  async function taskDone(ctx, note, t, box, onDone) {
    box.disabled = true;
    try {
      const r = await ctx.api("POST", ctx.vpath("task/done"), { id: note.id, line: t.line, text: t.text, fp: note.fp });
      note.fp = r.fp;
      onDone();
      if (ctx.undoToast) ctx.undoToast("Erledigt. Vorher gesichert.", r); else ctx.toast("Erledigt. Die Notiz wurde vorher gesichert.");
    } catch (e) {
      box.checked = false;
      box.disabled = false;
      ctx.toast(e.status === 409 ? "Die Notiz wurde inzwischen geändert. Bitte neu laden." : e.message);
    }
  }

  // K1: erledigte Aufgabe wieder öffnen („[x]“ → „[ ]“), vorher gesichert
  async function taskOpen(ctx, note, t, box, onDone) {
    box.disabled = true;
    try {
      const r = await ctx.api("POST", ctx.vpath("task/open"), { id: note.id, line: t.line, text: t.text, fp: note.fp });
      note.fp = r.fp;
      onDone();
      if (ctx.undoToast) ctx.undoToast("Wieder offen. Vorher gesichert.", r); else ctx.toast("Wieder offen. Die Notiz wurde vorher gesichert.");
    } catch (e) {
      box.checked = true;
      box.disabled = false;
      ctx.toast(e.status === 409 ? "Die Notiz wurde inzwischen geändert. Bitte neu laden." : e.message);
    }
  }

  async function tasks(view, ctx, showDone) {
    const { el, api, vpath, errorBox, noteHref } = ctx;
    ctx.setCrumbs(["Aufgaben"]);
    document.title = "Aufgaben – The Brain 2.0";
    let d;
    try { d = await api("GET", vpath("tasks" + (showDone ? "?done=1" : ""))); } catch (e) { view.replaceChildren(errorBox(e.message, e.status === 409)); return; }
    const href = (id, text) => noteHref(id) + "?f=" + enc(text);
    const row = (g, t) => {
      const li = el("li", { class: showDone ? "done" : null });
      const box = el("input", { type: "checkbox", class: "task-check", checked: showDone ? true : null,
        "aria-label": (showDone ? "Wieder öffnen: " : "Erledigt: ") + t.text,
        title: showDone ? "Wieder öffnen: setzt „[ ]“ in der Datei (vorher gesichert)" : "Abhaken: setzt „[x]“ in der Datei (vorher gesichert)" });
      box.addEventListener("change", () => {
        if (!showDone && box.checked) taskDone(ctx, g, t, box, () => { li.classList.add("done"); if (ctx.refresh) ctx.refresh(); });
        if (showDone && !box.checked) taskOpen(ctx, g, t, box, () => { li.classList.remove("done"); if (ctx.refresh) ctx.refresh(); });
      });
      li.append(box, el("a", { href: href(g.id, t.text) }, t.text), el("span", { class: "muted" }, "Zeile " + t.line));
      return li;
    };
    const toggle = el("input", { type: "checkbox", checked: showDone ? true : null });
    toggle.addEventListener("change", () => tasks(view, ctx, toggle.checked));
    view.replaceChildren(el("div", { class: "panel wide" },
      el("h1", {}, "Aufgaben"),
      el("p", { class: "lead" }, showDone
        ? (d.count ? `${fmtNum(d.count)} erledigte Aufgaben („- [x]“) in ${fmtNum(d.groups.length)} Notizen.` : "Keine erledigten Aufgaben („- [x]“) im Tresor.")
        : (d.count ? `${fmtNum(d.count)} offene Aufgaben („- [ ]“) in ${fmtNum(d.groups.length)} Notizen.` : "Keine offenen Aufgaben („- [ ]“) im Tresor.")),
      el("label", { class: "check" }, toggle, el("span", {}, "Erledigte zeigen")),
      el("p", { class: "help" }, showDone
        ? "Häkchen entfernen öffnet die Aufgabe wieder: In der Datei wird aus „[x]“ ein „[ ]“, sonst bleibt alles gleich. Vorher legt die App eine Sicherung an."
        : "Kästchen anklicken hakt die Aufgabe ab: In der Datei wird aus „[ ]“ ein „[x]“, sonst bleibt alles gleich. Vorher legt die App eine Sicherung an. Ein Klick auf den Text springt zur Stelle."),
      d.groups.map((g) => el("section", { class: "task-group" },
        el("h2", {}, el("a", { href: noteHref(g.id), title: g.id }, g.title),
          g.folder ? el("span", { class: "muted" }, " " + g.folder) : null),
        el("ul", { class: "plain-list task-list" }, g.tasks.map((t) => row(g, t)))))));
  }

  // Im Leser: offene Kästchen anklickbar machen, wenn sie eindeutig den Aufgaben der Datei entsprechen
  function enableTasks(content, n, ctx) {
    const boxes = [...content.querySelectorAll("li.task > input[type=checkbox]")].filter((b) => !b.checked);
    const list = n.tasks || [];
    if (!n.fp || !boxes.length || boxes.length !== list.length) return;  // sonst nur anzeigen
    boxes.forEach((box, i) => {
      const t = { line: list[i][0], text: list[i][1] };
      box.disabled = false;
      box.title = "Abhaken: setzt „[x]“ in der Datei (vorher gesichert)";
      box.setAttribute("aria-label", "Erledigt: " + t.text);
      box.addEventListener("change", () => {
        if (box.checked) taskDone(ctx, n, t, box, () => box.closest("li").classList.add("done"));
      });
    });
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


  // --- Löschliste (Stufe 8a) -------------------------------------------------------
  // Vorgemerkte Notizen ansehen und nach Bestätigung in den Papierkorb von macOS legen. Vorher Sicherung,
  // 5 Minuten lang zurücknehmbar. Ohne Mac-App (Hülle) geht nur Vormerken und Aufheben.
  function fmtTime(sec) {
    if (!sec) return "";
    const d = new Date(sec * 1000), p = (n) => String(n).padStart(2, "0");
    return `${p(d.getDate())}.${p(d.getMonth() + 1)}.${d.getFullYear()}`;
  }
  async function trashList(view, ctx) {
    const { el, api, vpath, errorBox } = ctx;
    ctx.setCrumbs(["Löschliste"]);
    document.title = "Löschliste – The Brain 2.0";
    const ids = ctx.trashMarks();
    let d;
    try { d = await api("POST", vpath("trash/preview"), { ids }); }
    catch (e) { view.replaceChildren(errorBox(e.message, e.status === 409)); return; }
    const status = el("div", { class: "status", role: "status" });
    const help = el("a", { class: "help-q", href: "#/hilfe/loeschen", title: "Hilfe zur Löschliste", "aria-label": "Hilfe zur Löschliste" }, "?");
    const head = el("div", { class: "row trash-head" }, el("h1", {}, "Löschliste"), help);
    if (!d.notes.length) {
      if (d.missing.length) ctx.unmarkIds(d.missing);  // Vormerkungen für Notizen, die es nicht mehr gibt
      view.replaceChildren(el("div", { class: "panel wide" }, head,
        el("p", { class: "lead" }, "Nichts vorgemerkt. Vormerken geht im Kopf jeder Notiz (Papierkorb-Zeichen), mit ⌥⌘⌫, per Rechtsklick in der Seitenleiste oder unter Pflege."),
        status));
      return;
    }
    const sel = new Set(d.notes.map((n) => n.id));
    const boxes = new Map();
    const delBtn = el("button", { type: "button", class: "btn danger solid", disabled: !d.available || null });
    const unBtn = el("button", { type: "button", class: "btn" }, "Vormerkung aufheben");
    const sum = el("span", { class: "muted" });
    function update() {
      const chosen = d.notes.filter((n) => sel.has(n.id));
      delBtn.textContent = `Ausgewählte löschen (${chosen.length}) …`;
      delBtn.disabled = !d.available || !chosen.length || null;
      unBtn.disabled = !chosen.length || null;
      sum.textContent = `${fmtNum(d.notes.length)} vorgemerkt · ausgewählt ${fmtNum(chosen.length)} · ${fmtSize(chosen.reduce((a, n) => a + n.size, 0))}`;
      all.checked = chosen.length === d.notes.length;
      all.indeterminate = chosen.length > 0 && chosen.length < d.notes.length;
    }
    const all = el("input", { type: "checkbox", "aria-label": "Alle auswählen" });
    all.addEventListener("change", () => {
      d.notes.forEach((n) => { if (all.checked) sel.add(n.id); else sel.delete(n.id); boxes.get(n.id).checked = all.checked; });
      update();
    });
    const rows = d.notes.map((n) => {
      const box = el("input", { type: "checkbox", checked: true, "aria-label": "„" + n.title + "“ auswählen" });
      boxes.set(n.id, box);
      box.addEventListener("change", () => { if (box.checked) sel.add(n.id); else sel.delete(n.id); update(); });
      return el("tr", {},
        el("td", {}, box),
        el("td", {}, el("a", { href: ctx.noteHref(n.id), title: n.path }, n.title),
          n.protected ? el("span", { class: "chip", title: "Gebrauchsdatei (Einstellungen → Pflege), wird nicht gelöscht" }, "geschützt") : null),
        el("td", { class: "muted" }, n.folder || "–"),
        el("td", { class: "num" }, fmtSize(n.size)),
        el("td", { class: "num" }, fmtTime(n.mtime)),
        el("td", { class: "num", title: "Notizen, die hierher verweisen" }, n.incoming ? fmtNum(n.incoming) : "–"));
    });
    const table = el("table", { class: "trash-table" },
      el("thead", {}, el("tr", {}, el("th", {}, all), el("th", {}, "Titel"), el("th", {}, "Ordner"), el("th", { class: "num" }, "Größe"),
        el("th", { class: "num" }, "Geändert"), el("th", { class: "num", title: "Zahl der Notizen, die hierher verweisen" }, "Verweise hierher"))),
      el("tbody", {}, rows));
    unBtn.addEventListener("click", () => {
      const chosen = [...sel];
      ctx.unmarkIds(chosen);
      ctx.toast(chosen.length === 1 ? "Vormerkung aufgehoben." : `${fmtNum(chosen.length)} Vormerkungen aufgehoben.`);
      trashList(view, ctx);
    });
    delBtn.addEventListener("click", () => confirmRemove(view, ctx, [...sel]));
    update();
    view.replaceChildren(el("div", { class: "panel wide" }, head,
      el("p", { class: "lead" }, "Die App löscht nur, was du hier bestätigst, und nur in den Papierkorb. Vorher legt sie eine Sicherung an."),
      table,
      el("div", { class: "row trash-foot" }, sum, el("span", { class: "spacer" }), unBtn, delBtn),
      d.available ? null : el("p", { class: "help" }, "In den Papierkorb nur in der Mac-App. Vormerken und Aufheben gehen auch hier."),
      status));
  }

  // Bestätigungsfenster (kein Browser-Dialog). Die Bestätigung gilt nur für genau diese Auswahl.
  async function confirmRemove(view, ctx, ids) {
    const { el, api, vpath } = ctx;
    let d;
    try { d = await api("POST", vpath("trash/preview"), { ids }); } catch (e) { ctx.toast(e.message); return; }
    if (!d.notes.length) { ctx.toast("Nichts mehr da."); return; }
    const withAtt = el("input", { type: "checkbox" });
    const withCom = el("input", { type: "checkbox", checked: true });  // Stufe 8b (7)
    const protectedN = d.notes.filter((x) => x.protected);
    const go = el("button", { type: "button", class: "btn danger solid" }, "In den Papierkorb");
    const cancel = el("button", { type: "button", class: "btn" }, "Abbrechen");
    const shade = el("div", { class: "tb-modal", role: "dialog", "aria-modal": "true", "aria-labelledby": "tb-trash-title" });
    const close = () => { shade.remove(); document.removeEventListener("keydown", onKey); };
    function onKey(e) { if (e.key === "Escape") { e.preventDefault(); close(); } }
    document.addEventListener("keydown", onKey);
    cancel.addEventListener("click", close);
    shade.addEventListener("click", (e) => { if (e.target === shade) close(); });
    const n = d.notes.length;
    shade.append(el("div", { class: "tb-modal-box" },
      el("h2", { id: "tb-trash-title" }, n === 1 ? "1 Notiz in den Papierkorb legen?" : `${fmtNum(n)} Notizen in den Papierkorb legen?`),
      el("ul", { class: "trash-names" }, d.notes.map((x) => el("li", {}, x.title, el("span", { class: "muted" }, x.folder ? "  " + x.folder : "")))),
      d.dangling ? el("p", { class: "warn-line" }, d.dangling === 1 ? "1 Verweis aus einer anderen Notiz zeigt danach ins Leere." : `${fmtNum(d.dangling)} Verweise aus anderen Notizen zeigen danach ins Leere.`) : null,
      d.attachments.length ? el("label", { class: "check" }, withAtt,
        el("span", {}, d.attachments.length === 1 ? "Auch 1 Anhang löschen, der nur hier eingebunden ist" : `Auch ${fmtNum(d.attachments.length)} Anhänge löschen, die nur hier eingebunden sind`,
          el("small", { class: "muted" }, " (" + d.attachments.map((a) => a.path.split("/").pop()).join(", ") + ")"))) : null,
      protectedN.length ? el("p", { class: "warn-line" }, protectedN.length === 1
        ? `„${protectedN[0].title}“ ist eine Gebrauchsdatei und bleibt.` : `${fmtNum(protectedN.length)} Gebrauchsdateien bleiben.`) : null,
      d.comments_open ? el("label", { class: "check" }, withCom,
        el("span", {}, d.comments_open === 1 ? "Den offenen Kommentar dazu verwerfen" : `Die ${fmtNum(d.comments_open)} offenen Kommentare dazu verwerfen`,
          el("small", { class: "muted" }, " (die Kommentar-Datei bleibt, Zurücknehmen öffnet sie wieder)"))) : null,
      el("p", { class: "help" }, "Vorher legt die App eine Sicherung an. 5 Minuten lang kannst du das Löschen zurücknehmen, danach über den Papierkorb oder die Sicherungen. Verweise in anderen Notizen bleiben, wie sie sind."),
      el("div", { class: "row" }, el("span", { class: "spacer" }), cancel, go)));
    document.body.append(shade);
    go.focus();
    go.addEventListener("click", async () => {
      go.disabled = true; cancel.disabled = true; go.textContent = "Wird gelöscht …";
      const expected = {};
      d.notes.forEach((x) => { expected[x.path] = x.fp; });
      if (withAtt.checked) d.attachments.forEach((a) => { expected[a.path] = a.fp; });
      let r;
      try {
        r = await api("POST", vpath("trash/remove"), { ids: d.notes.map((x) => x.id), with_attachments: withAtt.checked, expected,
          dismiss_comments: !!d.comments_open && withCom.checked });
      } catch (e) { close(); ctx.toast(e.message); return; }
      close();
      await ctx.syncState();
      const skipped = r.results.filter((x) => x.status !== "deleted");
      const notes = r.results.filter((x) => x.status === "deleted" && x.kind === "note").length;
      const att = r.deleted - notes;
      const msg = (notes === 1 ? "1 Notiz gelöscht" : `${fmtNum(notes)} Notizen gelöscht`) + (att ? (att === 1 ? " (und 1 Anhang)" : ` (und ${fmtNum(att)} Anhänge)`) : "")
        + (r.comments_dismissed ? `, ${fmtNum(r.comments_dismissed)} ${r.comments_dismissed === 1 ? "Kommentar" : "Kommentare"} verworfen` : "");
      if (r.deleted) trashUndo(ctx, msg, r.undo, () => trashList(view, ctx)); else ctx.toast("Nichts gelöscht.");
      await trashList(view, ctx);
      const st = view.querySelector(".status");
      if (st && (skipped.length || r.warning)) {
        st.replaceChildren(r.warning ? el("p", { class: "warn-line" }, r.warning) : "",
          skipped.length ? el("p", {}, "Nicht gelöscht:") : "",
          skipped.length ? el("ul", {}, skipped.map((x) => el("li", {}, x.path + ": " + x.message))) : "");
      }
    });
  }

  // „3 Notizen gelöscht · Zurücknehmen“, 5 Minuten lang (der Kern prüft die Frist selbst)
  let trashUndoTimer = 0;
  function trashUndo(ctx, msg, token, after) {
    const { el, api, vpath } = ctx;
    let box = document.getElementById("tb-undo");
    if (!box) { box = el("div", { id: "tb-undo", class: "undo-toast", role: "status" }); document.body.append(box); }
    clearTimeout(trashUndoTimer);
    const hide = () => { box.hidden = true; clearTimeout(trashUndoTimer); };
    box.replaceChildren(el("span", {}, msg + ". "),
      el("button", { type: "button", class: "link-btn", onclick: async () => {
        hide();
        try {
          const r = await api("POST", vpath("trash/undo"), { token });
          const taken = r.results.filter((x) => x.status !== "restored");
          ctx.toast(taken.length ? `Zurückgenommen, ${fmtNum(taken.length)} nicht (Platz belegt).` : "Zurückgenommen.");
          await ctx.syncState();
          if (after && location.hash.startsWith("#/loeschen")) after();
        } catch (e) { ctx.toast(e.message); }
      } }, "Zurücknehmen"),
      el("button", { type: "button", class: "act-btn", "aria-label": "Hinweis schließen", onclick: hide }, "✕"));
    box.hidden = false;
    trashUndoTimer = setTimeout(hide, 5 * 60 * 1000);
  }

  window.TBPages = { backups, review, tasks, enableTasks, recent, trashList, fmtDate, fmtStamp, fmtSize };
})();
