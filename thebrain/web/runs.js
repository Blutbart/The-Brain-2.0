/* The Brain 2.0 – Stufe 6: Hintergrund-Läufe von Claude Code (Seite „Lauf“, Seite „Läufe“, Hinweis in der Seitenleiste).
   Ohne Fremdbibliotheken. Texte nur über textContent (el), nie als HTML. */
"use strict";

(function () {
  const enc = encodeURIComponent;
  const STATUS = { running: "läuft", done: "fertig", error: "Fehler", cancelled: "abgebrochen", timeout: "Zeit überschritten" };
  const TOOL_VERB = { Read: "liest", Glob: "sucht", Grep: "sucht", Edit: "ändert", MultiEdit: "ändert", Write: "schreibt",
    NotebookEdit: "ändert", Bash: "führt aus" };

  function fmtStamp(iso) { return window.TBPages ? window.TBPages.fmtStamp(iso) : String(iso || ""); }
  function fmtDuration(s) {
    if (s === null || s === undefined || s < 0) return "";
    s = Math.round(s);
    if (s < 60) return s + " s";
    const m = Math.floor(s / 60);
    if (m < 60) return m + " min " + String(s % 60).padStart(2, "0") + " s";
    return Math.floor(m / 60) + " h " + String(m % 60).padStart(2, "0") + " min";
  }
  // „2030-01-02T09:05:00“ ist Ortszeit des Macs (wie im Kern), Date liest es ebenso
  function since(iso) {
    const t = new Date(iso).getTime();
    return isNaN(t) ? null : (Date.now() - t) / 1000;
  }
  function statusChip(el, st) {
    return el("span", { class: "chip run-status run-" + st }, STATUS[st] || st);
  }

  // Eine Zeile im Verlauf
  function eventNode(el, ev) {
    if (ev.kind === "text") return el("p", { class: "run-text" }, ev.text);
    if (ev.kind === "tool") return el("p", { class: "run-tool" }, (TOOL_VERB[ev.name] || ev.name) + (ev.target ? " " + ev.target : ""));
    if (ev.kind === "note") return el("p", { class: "run-note" }, ev.text);
    return null;
  }

  // --- Seite #/lauf/<id> ---------------------------------------------------------------
  async function page(view, ctx, id) {
    const { el, api, errorBox, toast } = ctx;
    const href = "#/lauf/" + enc(id);
    let run;
    try { run = await api("GET", "/api/runs/" + enc(id) + "?since=0"); }
    catch (e) { view.replaceChildren(errorBox(e.message, false)); return; }
    ctx.setCrumbs(["Läufe", run.title]);
    document.title = run.title + " – Lauf – The Brain 2.0";
    const head = el("div", { class: "run-head" });
    const log = el("div", { class: "run-log", "aria-live": "polite" });
    const end = el("div", { class: "run-end" });
    const status = el("div", { class: "status", role: "status" });
    let next = 0;
    let timer = 0;
    let state = run;

    function addEvents(events) {
      events.forEach((ev) => { const n = eventNode(el, ev); if (n) log.append(n); });
      if (events.length && run.status === "running") log.lastChild && log.lastChild.scrollIntoView({ block: "nearest" });
    }
    function drawHead() {
      const dur = state.status === "running" ? since(state.started) : state.duration_s;
      head.replaceChildren(...[
        el("h1", {}, state.title),
        el("div", { class: "run-meta" }, statusChip(el, state.status),
          el("span", {}, "Dauer " + (fmtDuration(dur) || "–")),
          el("span", {}, "Rechte: " + state.level_label),
          el("span", { class: "run-folder", title: state.folder }, "Ordner: " + (state.folder_rel || "ganzer Tresor"))),
        state.status === "running" ? el("div", { class: "row" },
          el("span", { class: "run-pulse", "aria-hidden": "true" }),
          el("span", { class: "help" }, "Claude arbeitet … Du kannst die App normal weiter benutzen."),
          el("button", { type: "button", class: "btn danger", onclick: cancel }, "Abbrechen")) : null].filter(Boolean));
    }
    function sameVault() { return ctx.vaultId === state.vault; }
    function changedItem(p) {
      const rel = state.folder_rel ? state.folder_rel + "/" + p : p;
      if (sameVault() && /\.md$/i.test(rel) && !rel.startsWith("..") && !rel.startsWith("/")) {
        return el("li", {}, el("a", { href: ctx.noteHref(rel.replace(/\.md$/i, "")) }, rel));
      }
      return el("li", {}, el("code", {}, rel));
    }
    function drawEnd() {
      if (state.status === "running") { end.replaceChildren(); return; }
      const reply = el("textarea", { class: "entry-text", rows: "3", placeholder: "Antwort oder weiterer Auftrag …", "aria-label": "Antwort" });
      const sendBtn = el("button", { type: "button", class: "btn primary", onclick: () => send(reply, sendBtn) }, "Senden");
      reply.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.metaKey) { e.preventDefault(); send(reply, sendBtn); } });
      const canResume = !!state.session;
      end.replaceChildren(...[
        state.error ? el("div", { class: "confirm" }, el("p", {}, state.error)) : null,
        state.result ? el("div", {}, el("h2", {}, "Ergebnis"), el("div", { class: "run-result" }, state.result)) : null,
        commentsBox(),
        el("h2", {}, "Geänderte Dateien"),
        state.changed.length ? el("ul", { class: "plain-list run-files" }, state.changed.map(changedItem))
          : el("p", { class: "help" }, "Keine."),
        state.denials.length ? el("div", {},
          el("h2", {}, "Abgelehnt"),
          el("p", { class: "help" }, "Das hätte eine Freigabe gebraucht und wurde deshalb nicht ausgeführt."),
          el("ul", { class: "plain-list run-denials" }, state.denials.map((d) =>
            el("li", {}, el("strong", {}, d.tool), d.target ? " " : "", d.target ? el("code", {}, d.target) : null)))) : null,
        el("div", { class: "row" },
          state.backup && sameVault() ? el("a", { class: "btn", href: "#/sicherungen/" + enc(state.backup) }, "Vorher/Nachher ansehen") : null,
          canResume ? el("button", { type: "button", class: "btn", onclick: terminal }, "Im Terminal fortsetzen") : null,
          el("a", { class: "help", href: "#/laeufe" }, "Alle Läufe")),
        state.backup && !sameVault() ? el("p", { class: "help" }, "Die Sicherung gehört zu einem anderen Tresor (dort unter Sicherungen).") : null,
        canResume ? el("div", { class: "run-reply" },
          el("h2", {}, "Antwort oder weiterer Auftrag"),
          el("p", { class: "help" }, "Läuft in derselben Claude-Sitzung weiter, mit denselben Rechten. Vorher wird neu gesichert."),
          reply, el("div", { class: "row" }, sendBtn)) : null].filter(Boolean));
    }
    // Stufe 7 (V17): Kommentare aus diesem Auftrag erst auf Klick als erledigt markieren
    function commentsBox() {
      const c = state.meta && state.meta.comments;
      if (!c || !Array.isArray(c.ids)) return null;
      if (c.done) return el("p", { class: "help" }, `Die ${c.ids.length} Kommentar(e) zu „${c.note}“ sind als erledigt markiert.`);
      return el("div", { class: "confirm" },
        el("p", {}, `Dieser Auftrag gehört zu ${c.ids.length} Kommentar(en) in „${c.note}“. Wenn Claude sie umgesetzt hat, markiere sie als erledigt.`),
        el("div", { class: "row" }, el("button", { type: "button", class: "btn primary", onclick: async () => {
          try {
            const r = await api("POST", "/api/runs/" + enc(id) + "/comments-done", {});
            state.meta = Object.assign({}, state.meta, { comments: Object.assign({}, c, { done: true }) });
            toast(r.done.length ? r.done.length + " Kommentar(e) als erledigt markiert." : "Die Kommentare waren schon erledigt.");
            drawEnd();
          } catch (e) { toast(e.message); }
        } }, "Kommentare als erledigt markieren")));
    }
    async function poll() {
      if (location.hash !== href) return;  // Seite verlassen: nicht mehr fragen
      try {
        const r = await api("GET", "/api/runs/" + enc(id) + "?since=" + next);
        next = r.next;
        addEvents(r.events);
        const was = state.status;
        state = r;
        drawHead();
        if (r.status !== "running") {
          drawEnd();
          if (was === "running") toast("Lauf " + (STATUS[r.status] || r.status) + ".");
          if (ctx.runChanged) ctx.runChanged();
          return;
        }
      } catch (e) { status.textContent = e.message; }
      timer = setTimeout(poll, 1000);
    }
    async function cancel() {
      try { await api("POST", "/api/runs/" + enc(id) + "/cancel", {}); status.textContent = "Wird abgebrochen …"; }
      catch (e) { status.textContent = e.message; }
    }
    async function terminal() {
      try { await api("POST", "/api/runs/" + enc(id) + "/terminal", {}); status.textContent = "Das Terminal öffnet die Sitzung."; }
      catch (e) { status.textContent = e.message; }
    }
    async function send(box, btn) {
      if (!box.value.trim()) { box.focus(); return; }
      btn.disabled = true;
      status.textContent = "Sicherung und Start …";
      try {
        const r = await api("POST", "/api/runs/" + enc(id) + "/reply", { text: box.value });
        if (r.ask === "too_large") { status.textContent = "Die Sicherung wäre zu groß. Bitte über die Vorplanung ohne Sicherung übergeben."; btn.disabled = false; return; }
        if (ctx.runStarted) ctx.runStarted(r.run);
        location.hash = "#/lauf/" + enc(r.run);
      } catch (e) { status.textContent = e.message; btn.disabled = false; }
    }
    next = run.next;
    view.replaceChildren(el("div", { class: "panel wide run-page" }, head,
      el("h2", {}, "Verlauf"), log, status, end));
    addEvents(run.events);
    drawHead();
    drawEnd();
    if (run.status === "running") timer = setTimeout(poll, 1000);
    else if (ctx.runChanged) ctx.runChanged();
    if (ctx.onLeave) ctx.onLeave(() => clearTimeout(timer));
  }

  // --- Seite #/laeufe (K9) ----------------------------------------------------------------
  async function list(view, ctx) {
    const { el, api, errorBox } = ctx;
    ctx.setCrumbs(["Läufe"]);
    document.title = "Läufe – The Brain 2.0";
    let d;
    try { d = await api("GET", "/api/runs"); } catch (e) { view.replaceChildren(errorBox(e.message, false)); return; }
    const rows = d.runs.map((r) => el("li", { class: "backup-row run-row" },
      el("a", { href: "#/lauf/" + enc(r.id) }, r.title || "Auftrag"),
      el("span", { class: "muted" }, fmtStamp(r.started)),
      el("span", { class: "muted" }, r.status === "running" ? "" : fmtDuration(r.duration_s)),
      statusChip(el, r.status),
      r.backup && r.vault === ctx.vaultId ? el("a", { class: "help", href: "#/sicherungen/" + enc(r.backup) }, "Sicherung") : null));
    view.replaceChildren(el("div", { class: "panel wide" },
      el("h1", {}, "Läufe"),
      el("p", { class: "lead" }, "Die letzten 20 Hintergrund-Läufe von Claude Code. Starten kannst du einen Lauf in der Vorplanung (Prompt → An Claude Code übergeben → Im Hintergrund)."),
      el("p", { class: "help" }, "Die Protokolle liegen in den App-Daten, nie im Tresor."),
      rows.length ? el("ul", { class: "plain-list backups" }, rows) : el("p", { class: "help" }, "Noch kein Lauf.")));
  }

  // --- Hinweis in der Seitenleiste und Meldung bei Ende -------------------------------------
  // box: Element in der Seitenleiste; onEnd(run, notify): nach dem Ende eines Laufs (Meldung, Hülle)
  function watcher(ctx, box, onEnd) {
    const { el, api } = ctx;
    let last = null;
    let timer = 0;
    function draw(run) {
      box.hidden = !run;
      if (!run) { box.replaceChildren(); return; }
      box.replaceChildren(el("a", { class: "run-hint", href: "#/lauf/" + enc(run.id), title: run.title },
        el("span", { class: "run-pulse", "aria-hidden": "true" }), el("span", {}, "Claude arbeitet …")));
    }
    async function check() {
      clearTimeout(timer);
      try {
        const r = await api("GET", "/api/runs/active");
        const run = r.run;
        if (last && (!run || run.id !== last)) {
          try {
            const done = await api("GET", "/api/runs/" + enc(last) + "?since=100000");
            onEnd(done, r.notify !== false);
          } catch (e) { /* Lauf nicht mehr lesbar: keine Meldung */ }
        }
        last = run ? run.id : null;
        draw(run);
      } catch (e) { /* Kern startet neu: später wieder */ }
      timer = setTimeout(check, 3000);
    }
    check();
    return { check, started(id) { last = id; check(); } };
  }

  window.TBRuns = { page, list, watcher, STATUS, fmtDuration };
})();
