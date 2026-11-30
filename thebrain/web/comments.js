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
    const panel = el("details", { class: "com-panel", hidden: true, open: true },
      el("summary", {}, el("span", { class: "com-title" }, "Kommentare")), extra, listBox, doneToggle);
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
      extra.replaceChildren(...(ctx.noteTools ? ctx.noteTools(n, open, api) : []));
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
            ctx.commentTools ? ctx.commentTools(n, c) : null,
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

    function dispose() {
      st.alive = false;
      hidePop();
      document.removeEventListener("selectionchange", onSel);
    }
    reload();
    return { node, count, addBtn, add, reload, dispose, state: st };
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
        g.missing ? el("span", { class: "chip warn" }, "Notiz fehlt") : null),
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
