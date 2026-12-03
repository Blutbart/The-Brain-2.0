/* The Brain 2.0 – Stufe 7: Kommentare im Leser (markieren → Kommentieren), Kommentar-Leiste der Notiz,
   gelbe Stellen (K2) und Seite „Kommentare“ (K3). Die Notiz selbst wird nie verändert.
   Ohne Fremdbibliotheken. Texte nur über textContent (el), nie als HTML. */
"use strict";

(function () {
  const enc = encodeURIComponent;
  const QUOTE_MAX = 500;
  const STATUS = { offen: "offen", erledigt: "erledigt", verworfen: "verworfen" };

  function lineOf(node) {
    const e = node && (node.nodeType === 1 ? node : node.parentElement);
    const b = e && e.closest("[data-l]");
    return b ? parseInt(b.dataset.l, 10) : null;
  }
  function placeText(c) {
    if (c.whole) return "ganze Notiz";
    if (c.detached) return "losgelöst";
    return c.line_from === c.line_to ? "Zeile " + c.line_from : `Zeile ${c.line_from}–${c.line_to}`;
  }
  function statusText(c) {
    return c.status === "offen" ? "offen" : `${STATUS[c.status] || c.status} ${window.TBPages ? window.TBPages.fmtDate(c.status_date) : c.status_date}`;
  }

  // Blöcke einer Stelle: der Block, in dem die erste Zeile liegt, und alle, die bis zur letzten Zeile beginnen
  function blocksFor(content, from, to) {
    const all = [...content.querySelectorAll("[data-l]")];
    let start = null;
    for (const b of all) {
      const l = parseInt(b.dataset.l, 10);
      if (l <= from && (!start || l >= parseInt(start.dataset.l, 10))) start = b;
    }
    const out = start ? [start] : [];
    for (const b of all) {
      const l = parseInt(b.dataset.l, 10);
      if (l > from && l <= to && !out.some((x) => x.contains(b) || b.contains(x))) out.push(b);
    }
    return out;
  }

  // Zitat innerhalb eines Blocks gelb markieren, wenn es in einem Textstück steht (sonst bleibt der Block markiert)
  function markQuote(block, quote, kid) {
    const first = (quote || "").split("\n")[0].trim();
    if (!first || first.length < 2) return false;
    const walker = document.createTreeWalker(block, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      const node = walker.currentNode;
      const i = node.nodeValue.indexOf(first);
      if (i < 0) continue;
      const hit = node.splitText(i);
      hit.splitText(first.length);
      const m = document.createElement("mark");
      m.className = "com-mark";
      m.dataset.k = kid;
      hit.parentNode.replaceChild(m, hit);
      m.append(hit);
      return true;
    }
    return false;
  }
  function clearMarks(content) {
    content.querySelectorAll("mark.com-mark").forEach((m) => {
      const p = m.parentNode;
      p.replaceChild(document.createTextNode(m.textContent), m);
      p.normalize();
    });
    content.querySelectorAll(".com-block").forEach((b) => { b.classList.remove("com-block"); delete b.dataset.k; });
  }

  // --- Kommentare einer Notiz --------------------------------------------------------------
  function forNote(ctx, n, content) {
    const { el, api, vpath, toast } = ctx;
    const st = { fp: "", list: [], open: 0, showDone: false, editor: null, pop: null, alive: true };
    const count = el("button", { type: "button", class: "note-act com-count", hidden: true, title: "Offene Kommentare zu dieser Notiz", onclick: () => reveal() });
    const addBtn = el("button", { type: "button", class: "note-act", title: "Kommentar zur Markierung oder zur ganzen Notiz (⌥⌘M)", onclick: () => add() }, "Kommentar");
    const listBox = el("div", { class: "com-list" });
    const doneToggle = el("label", { class: "check small" });
    const extra = el("div", { class: "row com-tools" });
    const work = el("div", { class: "com-work" });   // Umsetzen: Warten, Vorher/Nachher, Auftrag
    const panel = el("details", { class: "com-panel", hidden: true, open: true },
      el("summary", {}, el("span", { class: "com-title" }, "Kommentare")), extra, work, listBox, doneToggle);
    const node = panel;

    async function reload() {
      let d;
      try { d = await api("GET", vpath("comments?note=" + enc(n.id))); }
      catch (e) { if (e.status !== 404) toast(e.message); return; }
      if (!st.alive) return;
      st.fp = d.fp;
      st.list = d.comments;
      st.open = d.open;
      draw();
      if (ctx.refreshComments) ctx.refreshComments();
    }

    function draw() {
      const open = st.list.filter((c) => c.status === "offen");
      const done = st.list.filter((c) => c.status !== "offen");
      count.hidden = !open.length;
      count.textContent = "💬 " + open.length;
      panel.hidden = !st.list.length && !st.editor;
      panel.querySelector(".com-title").textContent = open.length ? `Kommentare · ${open.length} offen` : "Kommentare";
      // losgelöste zuerst, dann nach Stelle
      const order = (a, b) => (b.detached - a.detached) || ((a.line_from || 0) - (b.line_from || 0)) || a.created.localeCompare(b.created);
      const shown = open.slice().sort(order).concat(st.showDone ? done.slice().sort(order) : []);
      listBox.replaceChildren(...(shown.length ? shown.map(item) : [el("p", { class: "help" }, "Keine offenen Kommentare.")]));
      const box = el("input", { type: "checkbox", checked: st.showDone });
      box.addEventListener("change", () => { st.showDone = box.checked; draw(); });
      doneToggle.replaceChildren(...(done.length ? [box, el("span", {}, ` Erledigte und verworfene zeigen (${done.length})`)] : []));
      const ids = open.map((c) => c.id);
      extra.replaceChildren(...(open.length ? [
        el("button", { type: "button", class: "btn primary", title: "Claude schlägt die geänderte Notiz vor. Geschrieben wird erst nach „Übernehmen“.", onclick: () => revise(ids) },
          open.length > 1 ? `Kommentare umsetzen (${open.length})` : "Kommentar umsetzen"),
        el("button", { type: "button", class: "btn", title: "Für Änderungen über mehrere Notizen: Claude Code arbeitet im Hintergrund, mit Sicherung vorher.", onclick: () => handoff(ids) }, "Als Auftrag im Hintergrund …"),
      ] : []));
      paint();
    }

    function item(c) {
      const text = el("p", { class: "com-text" }, c.text);
      const where = c.whole || c.detached ? el("span", { class: "chip" + (c.detached ? " warn" : "") }, placeText(c))
        : el("a", { href: "#", onclick: (e) => { e.preventDefault(); jump(c); } }, placeText(c));
      const box = el("div", { class: "com-item s-" + c.status + (c.detached ? " detached" : ""), "data-k": c.id },
        el("div", { class: "com-head" },
          el("span", { class: "chip run-status" + (c.status === "offen" ? " warn" : "") }, statusText(c)),
          where, el("span", { class: "help" }, c.created)),
        c.detached ? el("p", { class: "help" }, "Die Stelle steht nicht mehr in der Notiz. Der Kommentar bleibt erhalten.") : null,
        c.quote ? el("blockquote", { class: "com-quote" }, c.quote) : null,
        text,
        el("div", { class: "row com-actions" },
          el("button", { type: "button", class: "link-btn", onclick: () => edit(c, box, text) }, "Bearbeiten"),
          c.status === "offen" ? [
            el("button", { type: "button", class: "link-btn", onclick: () => setStatus(c, "erledigt") }, "Erledigt"),
            el("button", { type: "button", class: "link-btn", onclick: () => setStatus(c, "verworfen") }, "Verwerfen"),
            el("button", { type: "button", class: "link-btn", onclick: () => revise([c.id]) }, "Umsetzen"),
            el("button", { type: "button", class: "link-btn", onclick: () => handoff([c.id]) }, "Als Auftrag …"),
          ] : el("button", { type: "button", class: "link-btn", onclick: () => setStatus(c, "offen") }, "Wieder öffnen")));
      return box;
    }

    async function put(c, body) {
      try {
        const d = await api("PUT", vpath("comments/" + enc(c.id)), Object.assign({ note: n.id, fp: st.fp }, body));
        st.fp = d.fp; st.list = d.comments; st.open = d.open;
        draw();
        if (ctx.refreshComments) ctx.refreshComments();
        return true;
      } catch (e) {
        toast(e.status === 409 ? "Die Kommentare wurden inzwischen geändert. Neu geladen." : e.message);
        await reload();
        return false;
      }
    }
    function setStatus(c, status) {
      return put(c, { status }).then((ok) => { if (ok) toast(status === "offen" ? "Wieder offen." : "Kommentar " + status + "."); });
    }
    function edit(c, box, textNode) {
      const ta = el("textarea", { class: "com-input", rows: "3", "aria-label": "Kommentar bearbeiten" });
      ta.value = c.text;
      const save = async () => { if (await put(c, { text: ta.value })) toast("Gespeichert."); };
      ta.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && e.metaKey) { e.preventDefault(); save(); }
        if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); draw(); }
      });
      textNode.replaceWith(el("div", { class: "com-edit" }, ta, el("div", { class: "row" },
        el("button", { type: "button", class: "btn primary", onclick: save }, "Speichern"),
        el("button", { type: "button", class: "btn", onclick: () => draw() }, "Abbrechen"))));
      ta.focus();
    }

    function jump(c) {
      const blocks = blocksFor(content, c.line_from, c.line_to);
      if (!blocks.length) return;
      blocks[0].scrollIntoView({ block: "center" });
      blocks.forEach((b) => { b.classList.add("flash"); setTimeout(() => b.classList.remove("flash"), 1600); });
    }
    function reveal(kid) {
      panel.hidden = false;
      panel.open = true;
      const target = kid ? listBox.querySelector(`[data-k="${CSS.escape(kid)}"]`) : panel;
      (target || panel).scrollIntoView({ block: "nearest" });
      if (target && kid) { target.classList.add("flash"); setTimeout(() => target.classList.remove("flash"), 1600); }
    }

    // K2: offene Stellen gelb hinterlegen; Klick öffnet den Kommentar
    function paint() {
      clearMarks(content);
      st.list.filter((c) => c.status === "offen" && !c.whole && !c.detached).forEach((c) => {
        const blocks = blocksFor(content, c.line_from, c.line_to);
        if (!blocks.length) return;
        const inline = c.quote && blocks.length === 1 && markQuote(blocks[0], c.quote, c.id);
        if (!inline) blocks.forEach((b) => { b.classList.add("com-block"); b.dataset.k = ((b.dataset.k || "") + " " + c.id).trim(); });
      });
    }
    content.addEventListener("click", (e) => {
      const m = e.target.closest("mark.com-mark, .com-block");
      if (!m || e.target.closest("a, input, button")) return;
      if (String(window.getSelection() || "").trim()) return;
      reveal((m.dataset.k || "").split(" ")[0]);
    });

    // --- Markieren → Kommentieren (V8) ---------------------------------------------------------
    function selectionInContent() {
      const sel = window.getSelection();
      if (!sel || sel.isCollapsed || !sel.rangeCount) return null;
      const r = sel.getRangeAt(0);
      if (!content.contains(r.commonAncestorContainer)) return null;
      const quote = sel.toString().trim();
      if (!quote) return null;
      return { quote: quote.slice(0, QUOTE_MAX), line: lineOf(r.startContainer), line_end: lineOf(r.endContainer), rect: r.getBoundingClientRect() };
    }
    function hidePop() { if (st.pop) { st.pop.remove(); st.pop = null; } }
    function showPop(x, y) {
      hidePop();
      const s = selectionInContent();
      if (!s) return;
      st.pop = el("button", { type: "button", class: "com-pop", onmousedown: (e) => e.preventDefault(), onclick: () => { hidePop(); add(s); } }, "Kommentieren");
      st.pop.style.setProperty("--x", Math.max(8, Math.min(x, window.innerWidth - 140)) + "px");
      st.pop.style.setProperty("--y", Math.max(8, y) + "px");
      document.body.append(st.pop);
    }
    content.addEventListener("mouseup", () => setTimeout(() => {
      const s = selectionInContent();
      if (s) showPop(s.rect.left + s.rect.width / 2 - 50, s.rect.top - 40); else hidePop();
    }, 0));
    content.addEventListener("contextmenu", (e) => {
      if (!selectionInContent()) return;
      e.preventDefault();
      showPop(e.clientX, e.clientY - 10);
    });
    const onSel = () => { if (st.pop && !selectionInContent()) hidePop(); };
    document.addEventListener("selectionchange", onSel);

    function closeEditor() {
      if (st.editor) { st.editor.remove(); st.editor = null; }
      panel.hidden = !st.list.length;
    }
    // Neuer Kommentar: zur Markierung (s) oder ohne Markierung zur ganzen Notiz; line ohne Zitat = Zeile (aus der Pflege)
    function add(s, line) {
      s = s || selectionInContent() || (line ? { quote: "", line, line_end: line } : { quote: "", line: null, line_end: null });
      hidePop();
      closeEditor();
      const ta = el("textarea", { class: "com-input", rows: "4", placeholder: "Was soll sich ändern? (⌘↩ speichert)", "aria-label": "Kommentar" });
      const status = el("span", { class: "help", role: "status" });
      const save = async () => {
        status.textContent = "Wird gespeichert …";
        try {
          await api("POST", vpath("comments"), { note: n.id, quote: s.quote, line: s.line, line_end: s.line_end, text: ta.value, fp: st.fp });
          closeEditor();
          toast("Kommentar gespeichert.");
          await reload();
        } catch (e) {
          if (e.status === 409) { await reload(); status.textContent = "Die Kommentare wurden inzwischen geändert und neu geladen. Bitte nochmal speichern."; }
          else status.textContent = e.message;
        }
      };
      ta.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && e.metaKey) { e.preventDefault(); save(); }
        if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); closeEditor(); }
      });
      const where = s.quote ? el("blockquote", { class: "com-quote" }, s.quote.length > 200 ? s.quote.slice(0, 200) + " …" : s.quote)
        : el("p", { class: "help" }, s.line ? "Zu Zeile " + s.line + " der Notiz." : "Zur ganzen Notiz.");
      st.editor = el("div", { class: "com-editor" }, el("b", {}, "Neuer Kommentar"), where, ta,
        el("div", { class: "row" },
          el("button", { type: "button", class: "btn primary", onclick: save }, "Speichern"),
          el("button", { type: "button", class: "btn", onclick: closeEditor }, "Abbrechen"), status),
        el("p", { class: "help" }, "Die Notiz bleibt unverändert. Der Kommentar landet in der Kommentar-Datei im Tresor."));
      panel.hidden = false;
      panel.open = true;
      panel.insertBefore(st.editor, extra);
      st.editor.scrollIntoView({ block: "nearest" });
      ta.focus();
    }

    // --- Umsetzen (V12–V16) ---------------------------------------------------------------------
    const rv = { job: null, current: null, ids: [] };
    function dropProposal() {
      if (rv.current && rv.current.id) api("POST", vpath("revise/cancel"), { id: rv.current.id }).catch(() => {});
      rv.current = null;
    }
    function cancelJob() {
      const j = rv.job;
      rv.job = null;
      if (j) api("POST", vpath("revise/cancel"), { job: j }).catch(() => {});
      work.replaceChildren(el("p", { class: "help" }, "Abgebrochen."));
    }
    async function revise(ids, extraHint, engine) {
      if (rv.job) return;
      dropProposal();
      rv.ids = ids;
      rv.job = window.TBEntry.jobId();
      panel.hidden = false; panel.open = true;
      work.replaceChildren(el("div", { class: "row com-wait" }, el("span", { class: "run-pulse", "aria-hidden": "true" }),
        el("span", { class: "help" }, `Claude setzt ${ids.length > 1 ? ids.length + " Kommentare" : "den Kommentar"} um … (bis zu 3 Minuten)`),
        el("button", { type: "button", class: "btn danger", onclick: cancelJob }, "Abbrechen")));
      work.scrollIntoView({ block: "nearest" });
      const body = { note: n.id, ids, job: rv.job };
      if (extraHint) body.extra = extraHint;
      if (engine) body.engine = engine;
      let r;
      try { r = await api("POST", vpath("revise/propose"), body); }
      catch (e) {
        const was = rv.job;
        rv.job = null;
        if (was) work.replaceChildren(el("p", { class: "status" }, e.message));
        return;
      }
      if (!rv.job) return;  // abgebrochen
      rv.job = null;
      if (r.ask === "no_claude") {
        work.replaceChildren(el("div", { class: "confirm" },
          el("p", {}, "Claude Code wurde auf diesem Mac nicht gefunden."),
          el("div", { class: "row" },
            r.key ? el("button", { type: "button", class: "btn primary", onclick: () => revise(ids, extraHint, "api") }, "Mit Claude-API umsetzen") : null,
            el("a", { class: "btn", href: "#/einstellungen/claude" }, "Einstellungen → Claude Code"))));
        return;
      }
      showProposal(r);
    }
    function showProposal(r) {
      rv.current = r.id ? { id: r.id, expected: r.expected } : null;
      const skipped = (r.nicht_umgesetzt || []).map((x) => el("li", {}, el("b", {}, x.id), " – " + (x.grund || "ohne Grund")));
      const again = el("textarea", { class: "com-input", rows: "2", placeholder: "Zusätzlicher Hinweis an Claude (für „Nochmal“)", "aria-label": "Zusätzlicher Hinweis" });
      work.replaceChildren(el("div", { class: "com-proposal" },
        el("h3", {}, "Vorschlag" + (r.engine === "api" ? " (Claude-API)" : " (Claude Code)")),
        r.diff.length ? [el("p", { class: "help" }, "Rot = fällt weg, grün = neu. Geänderte Wörter sind kräftiger."), window.TBEntry.diffView(el, r.diff)]
          : el("p", { class: "help" }, "Claude hat nichts geändert."),
        r.hinweis ? el("p", { class: "entry-hint" }, r.hinweis) : null,
        r.erledigt && r.erledigt.length ? el("p", { class: "help" }, "Wird als erledigt markiert: " + r.erledigt.join(", ")) : null,
        skipped.length ? [el("p", { class: "help" }, "Nicht umgesetzt:"), el("ul", { class: "com-skipped" }, skipped)] : null,
        again,
        el("div", { class: "row" },
          r.id ? el("button", { type: "button", class: "btn primary", onclick: accept }, "Übernehmen") : null,
          el("button", { type: "button", class: "btn", onclick: () => revise(rv.ids, again.value) }, "Nochmal"),
          el("button", { type: "button", class: "btn", onclick: () => { dropProposal(); work.replaceChildren(); } }, "Verwerfen"))));
      work.scrollIntoView({ block: "nearest" });
    }
    async function accept() {
      if (!rv.current) return;
      try {
        const r = await api("POST", vpath("revise/accept"), rv.current);
        rv.current = null;
        work.replaceChildren();
        if (ctx.undoToast) ctx.undoToast(`Übernommen${r.done && r.done.length ? ", " + r.done.length + " Kommentar(e) erledigt" : ""}. Vorher gesichert.`, r, ctx.reloadNote);
        else toast("Übernommen. Vorher gesichert.");
        if (r.hint) toast(r.hint);
        if (ctx.reloadNote) ctx.reloadNote();
      } catch (e) {
        work.replaceChildren(el("p", { class: "status" }, e.status === 409
          ? "Die Notiz wurde inzwischen geändert. Nichts geschrieben. Bitte neu laden und noch einmal umsetzen lassen." : e.message));
        if (e.status === 409 || e.status === 410) rv.current = null;
      }
    }

    // --- Als Auftrag im Hintergrund (V17) ---------------------------------------------------------
    async function handoff(ids) {
      let d;
      try { d = await api("POST", vpath("revise/handoff"), { note: n.id, ids, preview: true }); }
      catch (e) { toast(e.message); return; }
      dropProposal();
      const ta = el("textarea", { class: "com-input", rows: "8", "aria-label": "Auftrag" });
      ta.value = d.prompt;
      let level = "bearbeiten";
      const seg = ctx.segmented([["lesen", "Nur lesen"], ["bearbeiten", "Notizen bearbeiten"], ["befehle", "Auch Befehle"]], level,
        (v) => { level = v; }, null, "Rechte");
      const backupBox = el("input", { type: "checkbox", checked: true });
      const status = el("p", { class: "status", role: "status" });
      const start = async (skip) => {
        status.textContent = "Wird gestartet …";
        try {
          const r = await api("POST", vpath("revise/handoff"), { note: n.id, ids: d.ids, prompt: ta.value, level, skip_backup: skip || !backupBox.checked });
          if (r.ask === "too_large") {
            status.replaceChildren("Die Sicherung wäre sehr groß. ",
              el("button", { type: "button", class: "btn", onclick: () => start(true) }, "Ohne Sicherung starten"));
            return;
          }
          if (ctx.runStarted) ctx.runStarted(r.run);
          location.hash = "#/lauf/" + enc(r.run);
        } catch (e) { status.textContent = e.message; }
      };
      panel.hidden = false; panel.open = true;
      work.replaceChildren(el("div", { class: "com-handoff" },
        el("h3", {}, "Als Auftrag im Hintergrund"),
        el("p", { class: "help" }, "Claude Code arbeitet im Tresor und darf auch andere betroffene Notizen ändern. Danach kannst du auf der Lauf-Seite die Kommentare als erledigt markieren."),
        ta, seg.node,
        el("label", { class: "check" }, backupBox, el("span", {}, "Vorher sichern")),
        el("div", { class: "row" },
          el("button", { type: "button", class: "btn primary", onclick: () => start(false) }, "Im Hintergrund starten"),
          el("button", { type: "button", class: "btn", onclick: () => work.replaceChildren() }, "Abbrechen")),
        status));
      work.scrollIntoView({ block: "nearest" });
    }

    function dispose() {
      if (rv.job) cancelJob();
      dropProposal();
      st.alive = false;
      hidePop();
      document.removeEventListener("selectionchange", onSel);
    }
    reload();
    return { node, count, addBtn, add, reload, dispose, revise, state: st };
  }

  // --- Seite #/kommentare (K3) ------------------------------------------------------------------
  async function page(view, ctx, status) {
    const { el, api, vpath } = ctx;
    status = ["offen", "erledigt", "verworfen", "alle"].includes(status) ? status : "offen";
    ctx.setCrumbs(["Kommentare"]);
    document.title = "Kommentare – The Brain 2.0";
    let d;
    try { d = await api("GET", vpath("comments/all?status=" + status)); }
    catch (e) { view.replaceChildren(ctx.errorBox(e.message, false)); return; }
    const seg = ctx.segmented([["offen", "Offen"], ["erledigt", "Erledigt"], ["verworfen", "Verworfen"], ["alle", "Alle"]], status,
      (v) => { location.hash = "#/kommentare?s=" + v; }, null, "Filter");
    const group = (g) => el("section", { class: "com-group" },
      el("h2", {}, g.id ? el("a", { href: ctx.noteHref(g.id) }, g.title) : el("span", {}, g.title),
        g.missing ? el("span", { class: "chip warn" }, "Notiz fehlt") : null,
        // Stufe 8b (7): verwaiste Kommentare in einem Rutsch verwerfen (die Datei bleibt, nur der Status ändert sich)
        g.missing && g.comments.some((c) => c.status === "offen") ? el("button", { type: "button", class: "btn small",
          title: "Alle offenen Kommentare zu dieser fehlenden Notiz auf „verworfen“ setzen. Die Kommentar-Datei bleibt.",
          onclick: async (e) => {
            e.target.disabled = true;
            try {
              const r = await api("POST", vpath("comments/orphan"), { note: g.note });
              ctx.toast(`${r.dismissed} ${r.dismissed === 1 ? "Kommentar" : "Kommentare"} verworfen.`);
              if (ctx.refreshComments) ctx.refreshComments();
              page(view, ctx, status);
            } catch (err) { e.target.disabled = false; ctx.toast(err.message); }
          } }, "Alle verwerfen") : null),
      el("ul", { class: "com-plain" }, g.comments.map((c) => el("li", { class: "com-item s-" + c.status },
        el("div", { class: "com-head" },
          el("span", { class: "chip" + (c.status === "offen" ? " warn" : "") }, statusText(c)),
          g.id && !c.detached && !c.whole ? el("a", { href: ctx.noteHref(g.id) + "?z=" + c.line_from }, placeText(c))
            : el("span", { class: "chip" + (c.detached ? " warn" : "") }, placeText(c)),
          el("span", { class: "help" }, c.created)),
        c.quote ? el("blockquote", { class: "com-quote" }, c.quote) : null,
        el("p", { class: "com-text" }, c.text)))));
    view.replaceChildren(el("div", { class: "panel com-page" },
      el("h1", {}, "Kommentare"),
      el("p", { class: "lead" }, `${d.open} offen von ${d.total}. Kommentare liegen als Markdown im Ordner „${ctx.vault().comment_dir || "Kommentare"}“ des Tresors.`),
      seg.node,
      d.groups.length ? d.groups.map(group) : el("p", { class: "help" }, status === "offen" ? "Keine offenen Kommentare." : "Keine Kommentare.")));
  }

  window.TBComments = { forNote, page, blocksFor, placeText };
})();
