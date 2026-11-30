/* The Brain 2.0 – Stufe 7: KI-Prüfung auf Widersprüche (V18–V25, K8).
   Schätzung vor dem Start, Fortschritt mit Abbrechen, Berichtsseite #/pruefung/<id>.
   Die Prüfung schreibt nie in den Tresor. Funde werden erst über „Als Kommentar übernehmen“ zu Kommentaren.
   Ohne Fremdbibliotheken, Texte nur über textContent (el). */
"use strict";

(function () {
  const enc = encodeURIComponent;
  const fmt = (x) => Number(x || 0).toLocaleString("de-DE");
  // „2030-01-02T03:04:05“ → „02.01.2030, 03:04“ (ohne Zeitzonen-Umrechnung)
  function stamp(iso) {
    const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(String(iso || ""));
    return m ? `${m[3]}.${m[2]}.${m[1]}, ${m[4]}:${m[5]}` : String(iso || "");
  }
  const noteId = (path) => String(path || "").replace(/\.md$/i, "");
  const STATUS = { running: "läuft", done: "fertig", cancelled: "abgebrochen", failed: "fehlgeschlagen" };
  const STATE = { neu: "", uebernommen: "Als Kommentar übernommen", ausgeblendet: "Kein Widerspruch (ausgeblendet)" };

  function progressText(c) {
    return `${fmt(c.done)} von ${fmt(c.total)}` + (c.current ? ` · ${noteId(c.current)}` : "");
  }

  // K8: Bericht als Markdown (zum Einfügen in eine Notiz oder Mail)
  function reportMarkdown(d) {
    const out = [`# Prüfbericht vom ${stamp(d.started)}`, "",
      `${fmt(d.done)} von ${fmt(d.total)} Notizen geprüft · ${STATUS[d.status] || d.status} · ${fmt((d.findings || []).length)} Funde`, ""];
    (d.findings || []).forEach((f, i) => {
      out.push(`## ${i + 1}. [[${noteId(f.a.path)}]] ↔ [[${noteId(f.b.path)}]] (Sicherheit: ${f.certainty})`, "");
      out.push(`- A, Zeile ${f.a.line}: „${f.a.quote}“`);
      out.push(`- B, Zeile ${f.b.line}: „${f.b.quote}“`);
      if (f.explanation) out.push("", f.explanation);
      if (STATE[f.state]) out.push("", `_${STATE[f.state]}_`);
      out.push("");
    });
    if (d.dropped) out.push(`${fmt(d.dropped)} Funde ohne Beleg verworfen.`);
    if (d.hidden) out.push(`${fmt(d.hidden)} ausgeblendete Funde ausgelassen.`);
    (d.failed || []).forEach((x) => out.push(`Fehlgeschlagen: ${x.note || "Prüfung"} – ${x.error}`));
    return out.join("\n").replace(/\n{3,}/g, "\n\n").trim() + "\n";
  }

  // --- Schätzung und Start (V18) -------------------------------------------------------------
  // box: Platz für die Rückfrage. body: {} = Geändertes, {note} = eine Notiz.
  async function confirmStart(ctx, box, body, after) {
    const { el, api, vpath } = ctx;
    box.hidden = false;
    box.replaceChildren(el("p", { class: "help" }, "Schätzung wird berechnet …"));
    let est;
    try { est = await api("POST", vpath("check/estimate"), body); }
    catch (e) { box.replaceChildren(el("p", { class: "error" }, e.message)); return; }
    if (!est.requests) {
      box.replaceChildren(el("p", { class: "help" }, est.notes
        ? "Keine passenden Partner gefunden: Es gibt keine Notiz zum Vergleichen (Verweise oder ähnliche Notizen im selben Bereich)."
        : "Es gibt nichts zu prüfen. Alle Notizen sind seit der letzten Prüfung unverändert."),
      el("button", { type: "button", class: "btn", onclick: () => { box.hidden = true; } }, "Schließen"));
      return;
    }
    const cost = est.engine === "api"
      ? (est.cost_usd !== null ? `Kosten etwa ${est.cost_usd.toLocaleString("de-DE", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} US-Dollar (${est.model}). ${est.hint}` : est.hint)
      : est.hint;
    const status = el("p", { class: "status", role: "status" });
    box.replaceChildren(
      el("p", {}, el("b", {}, `${fmt(est.requests)} ${est.requests === 1 ? "Anfrage" : "Anfragen"}`),
        `, etwa ${fmt(est.chars)} Zeichen. `, cost),
      est.without_partner ? el("p", { class: "help" }, `${fmt(est.without_partner)} ${est.without_partner === 1 ? "Notiz" : "Notizen"} ohne passende Partner ${est.without_partner === 1 ? "wird" : "werden"} nur als geprüft vermerkt.`) : null,
      el("p", { class: "help" }, "Die Prüfung läuft im Hintergrund, eine Notiz nach der anderen. Sie ändert nichts im Tresor."),
      el("div", { class: "row" },
        el("button", { type: "button", class: "btn primary", onclick: async (ev) => {
          ev.target.disabled = true;
          status.textContent = "Wird gestartet …";
          try {
            const r = await api("POST", vpath("check/start"), body);
            if (r.ask === "no_claude") {
              status.replaceChildren("Claude Code wurde nicht gefunden. ", el("a", { href: "#/einstellungen/claude" }, "Einstellungen → Claude"));
              ev.target.disabled = false;
              return;
            }
            box.hidden = true;
            if (ctx.checkStarted) ctx.checkStarted(r.id);
            if (after) after(r);
          } catch (e) { status.textContent = e.message; ev.target.disabled = false; }
        } }, "Prüfung starten"),
        el("button", { type: "button", class: "btn", onclick: () => { box.hidden = true; } }, "Abbrechen")),
      status);
  }

  // --- Kopf auf der Seite Pflege (V3, V18, V22, V25) -----------------------------------------
  async function panel(ctx, box) {
    const { el, api, vpath } = ctx;
    let d;
    try { d = await api("GET", vpath("check")); }
    catch (e) { box.replaceChildren(el("p", { class: "error" }, e.message)); return; }
    const ask = el("div", { class: "confirm check-confirm", hidden: true });
    const running = d.active && d.active.status === "running" ? d.active : null;
    const prog = running ? el("div", { class: "check-progress", role: "status" },
      el("span", { class: "run-pulse", "aria-hidden": "true" }),
      el("a", { href: "#/pruefung/" + enc(running.id) }, "KI-Prüfung läuft: " + progressText(running)),
      el("button", { type: "button", class: "btn", onclick: async () => {
        try { await api("POST", "/api/checks/" + enc(running.id) + "/cancel"); ctx.toast("Die Prüfung hört nach der laufenden Notiz auf."); }
        catch (e) { ctx.toast(e.message); }
      } }, "Abbrechen")) : null;
    const startBtn = el("button", {
      type: "button", class: "btn primary", disabled: (running || !d.changed) ? true : null,
      title: "Notizen, die seit der letzten Prüfung geändert wurden, mit verwandten Notizen vergleichen",
      onclick: () => confirmStart(ctx, ask, {}, () => panel(ctx, box)),
    }, `Geändertes prüfen (${fmt(d.changed)} ${d.changed === 1 ? "Notiz" : "Notizen"})`);
    const more = d.changed_total > d.changed ? el("span", { class: "help" }, ` Insgesamt ${fmt(d.changed_total)} geändert, je Durchgang höchstens ${fmt(d.max)}.`) : null;
    const reports = d.reports.length ? el("ul", { class: "check-reports" }, d.reports.slice(0, 5).map((r) => el("li", {},
      el("a", { href: "#/pruefung/" + enc(r.id) }, stamp(r.started)),
      el("span", { class: "help" }, ` · ${fmt(r.done)} von ${fmt(r.total)} Notizen · ${fmt(r.findings)} Funde` + (r.open ? `, ${fmt(r.open)} offen` : "") +
        (r.status !== "done" ? ` · ${STATUS[r.status] || r.status}` : ""))))) : null;
    const hidden = el("details", { class: "check-ignored" }, el("summary", {}, `Ausgeblendete Funde (${fmt(d.ignored)})`));
    hidden.addEventListener("toggle", () => { if (hidden.open) ignoredList(ctx, hidden, () => panel(ctx, box)); });
    box.replaceChildren(el("section", { class: "check-panel" },
      el("h2", {}, "KI-Prüfung auf Widersprüche"),
      el("p", { class: "help" }, "Claude vergleicht geänderte Notizen mit verwandten Notizen und meldet nur Widersprüche mit wörtlichen Belegen. Die Prüfung ändert nichts. Funde übernimmst du als Kommentar."),
      prog,
      el("div", { class: "row" }, startBtn, more),
      ask,
      reports ? el("h3", {}, "Letzte Berichte") : null, reports,
      d.ignored ? hidden : null));
    if (running) {
      const t = setTimeout(() => { if (box.isConnected) panel(ctx, box); }, 3000);
      if (ctx.onLeave) ctx.onLeave(() => clearTimeout(t));
    }
  }

  async function ignoredList(ctx, box, changed) {
    const { el, api, vpath } = ctx;
    const summary = box.querySelector("summary");
    let d;
    try { d = await api("GET", vpath("check/ignored")); }
    catch (e) { box.replaceChildren(summary, el("p", { class: "error" }, e.message)); return; }
    box.replaceChildren(summary, d.items.length ? el("ul", { class: "care-list" }, d.items.map((x) => el("li", {},
      el("div", {}, el("a", { href: ctx.noteHref(noteId(x.a)) }, noteId(x.a)), " ↔ ", el("a", { href: ctx.noteHref(noteId(x.b)) }, noteId(x.b)),
        el("span", { class: "help" }, " · ausgeblendet am " + (window.TBPages ? window.TBPages.fmtDate(x.date) : x.date))),
      el("div", { class: "help" }, `„${x.a_quote}“ ↔ „${x.b_quote}“`),
      el("button", { type: "button", class: "btn", onclick: async () => {
        try { await api("DELETE", vpath("check/ignored?key=" + enc(x.key))); changed(); }
        catch (e) { ctx.toast(e.message); }
      } }, "wieder zeigen")))) : el("p", { class: "help" }, "Keine."));
  }

  // --- Berichtsseite #/pruefung/<id> (V23–V25) -----------------------------------------------
  function side(ctx, label, s) {
    const el = ctx.el;
    return el("div", { class: "check-side" },
      el("div", { class: "check-side-head" }, el("span", { class: "chip" }, label), " ",
        el("a", { href: ctx.noteHref(noteId(s.path)) + "?z=" + s.line, title: s.path + ", Zeile " + s.line }, s.title || noteId(s.path)),
        el("span", { class: "help" }, " · Zeile " + s.line)),
      el("blockquote", {}, s.quote));
  }

  async function report(view, ctx, id) {
    const { el, api } = ctx;
    ctx.setCrumbs(["Pflege", "Prüfbericht"]);
    document.title = "Prüfbericht – The Brain 2.0";
    let d;
    try { d = await api("GET", "/api/checks/" + enc(id)); }
    catch (e) { view.replaceChildren(ctx.errorBox(e.message, false)); return; }
    const running = d.status === "running";
    const reload = () => report(view, ctx, id);
    const cards = (d.findings || []).map((f) => {
      const status = el("p", { class: "status", role: "status" });
      const act = f.state === "neu" && !running ? el("div", { class: "row" },
        el("button", { type: "button", class: "btn primary", title: "Kommentar an der Stelle in Notiz A anlegen", onclick: async (ev) => {
          ev.target.disabled = true;
          try { await api("POST", `/api/checks/${enc(id)}/finding/${f.n}/comment`); if (ctx.refresh) ctx.refresh(); reload(); }
          catch (e) { status.textContent = e.message; ev.target.disabled = false; }
        } }, "Als Kommentar übernehmen"),
        el("button", { type: "button", class: "btn", title: "Diesen Fund künftig nicht mehr melden", onclick: async (ev) => {
          ev.target.disabled = true;
          try { await api("POST", `/api/checks/${enc(id)}/finding/${f.n}/ignore`); reload(); }
          catch (e) { status.textContent = e.message; ev.target.disabled = false; }
        } }, "Kein Widerspruch")) : null;
      const done = STATE[f.state] ? el("p", { class: "check-state" }, STATE[f.state],
        f.comment ? [" · ", el("a", { href: ctx.noteHref(noteId(f.a.path)) + "?z=" + f.a.line }, "zur Stelle")] : null) : null;
      return el("li", { class: "check-finding" + (f.state !== "neu" ? " settled" : "") },
        el("div", { class: "check-pair" }, side(ctx, "A", f.a), side(ctx, "B", f.b)),
        el("p", {}, el("span", { class: "chip" + (f.certainty === "hoch" ? " warn" : "") }, "Sicherheit " + f.certainty), " ", f.explanation),
        done, act, status);
    });
    const notes = [];
    if (d.dropped) notes.push(`${fmt(d.dropped)} ${d.dropped === 1 ? "Fund" : "Funde"} ohne Beleg verworfen.`);
    if (d.hidden) notes.push(`${fmt(d.hidden)} ausgeblendete ${d.hidden === 1 ? "Fund" : "Funde"} ausgelassen.`);
    const failed = (d.failed || []).length ? el("details", { class: "check-failed" },
      el("summary", {}, `Fehlgeschlagen (${fmt(d.failed.length)})`),
      el("ul", {}, d.failed.map((x) => el("li", {}, x.note ? el("a", { href: ctx.noteHref(noteId(x.note)) }, noteId(x.note)) : "Prüfung", " – ", x.error)))) : null;
    const lonely = (d.no_partner || []).length ? el("details", {},
      el("summary", {}, `Ohne passende Partner (${fmt(d.no_partner.length)})`),
      el("ul", {}, d.no_partner.map((p) => el("li", {}, el("a", { href: ctx.noteHref(noteId(p)) }, noteId(p)))))) : null;
    view.replaceChildren(el("div", { class: "panel care check-report" },
      el("h1", {}, "Prüfbericht"),
      el("p", { class: "lead" }, `${stamp(d.started)} · ${fmt(d.done)} von ${fmt(d.total)} Notizen geprüft · ${STATUS[d.status] || d.status}` +
        (d.engine === "api" ? ` · API (${d.model})` : " · Claude Code")),
      running ? el("div", { class: "check-progress", role: "status" },
        el("span", { class: "run-pulse", "aria-hidden": "true" }), el("span", {}, "Läuft: " + progressText(d)),
        el("button", { type: "button", class: "btn", onclick: async () => {
          try { await api("POST", "/api/checks/" + enc(id) + "/cancel"); ctx.toast("Die Prüfung hört nach der laufenden Notiz auf."); }
          catch (e) { ctx.toast(e.message); }
        } }, "Abbrechen")) : null,
      el("div", { class: "row" },
        el("button", { type: "button", class: "btn", onclick: () => ctx.copyText(reportMarkdown(d), "Bericht") }, "Als Markdown kopieren"),
        el("a", { href: "#/pflege", class: "btn" }, "‹ Zur Seite Pflege")),
      cards.length ? el("ol", { class: "check-findings" }, cards)
        : el("p", { class: "help" }, running ? "Noch keine Funde." : "Keine Widersprüche mit Beleg gefunden."),
      notes.length ? el("p", { class: "help" }, notes.join(" ")) : null,
      failed, lonely));
    if (running) {
      const t = setTimeout(() => { if (view.isConnected && location.hash.startsWith("#/pruefung/")) reload(); }, 3000);
      if (ctx.onLeave) ctx.onLeave(() => clearTimeout(t));
    }
  }

  // --- Seitenleiste: Fortschritt und Hinweis bei Ende (V22) ----------------------------------
  function watcher(ctx, box, onEnd) {
    const { el, api } = ctx;
    let last = null;
    let timer = 0;
    function draw(c) {
      box.hidden = !c;
      if (!c) { box.replaceChildren(); return; }
      box.replaceChildren(el("a", { class: "run-hint", href: "#/pruefung/" + enc(c.id), title: "KI-Prüfung auf Widersprüche" },
        el("span", { class: "run-pulse", "aria-hidden": "true" }), el("span", {}, `Prüfung ${fmt(c.done)} von ${fmt(c.total)}`)));
    }
    async function check() {
      clearTimeout(timer);
      try {
        const r = await api("GET", "/api/checks/active");
        const c = r.active;
        if (last && (!c || c.id !== last)) {
          try { onEnd(await api("GET", "/api/checks/" + enc(last)), r.notify !== false); }
          catch (e) { /* Bericht nicht mehr lesbar: keine Meldung */ }
        }
        last = c ? c.id : null;
        draw(c);
        timer = setTimeout(check, c ? 3000 : 15000);
      } catch (e) { timer = setTimeout(check, 15000); }
    }
    check();
    return { check, started(id) { last = id; check(); } };
  }

  window.TBCheck = { panel, confirmStart, report, watcher, reportMarkdown, STATUS };
})();
