/* The Brain 2.0 – Vorplanung: Liste und Editor aus Blöcken. Ohne Fremdbibliotheken. */
"use strict";

(function () {
  const STATUS = [["entwurf", "Entwurf"], ["bereit", "Bereit"], ["erledigt", "Erledigt"]];
  const SAVE_DELAY = 1500;
  const HINTS = [
    ["ziel", "Was soll am Ende erreicht sein? Ein, zwei Sätze."],
    ["kontext", "Was muss man wissen? Vorhandenes, Hintergründe, Screenshots."],
    ["aufgabe", "Was genau ist zu tun? Gern als Liste."],
    ["grenzen", "Was darf nicht passieren? Was ist ausdrücklich nicht Teil der Aufgabe?"],
    ["fertig", "Woran erkennt man, dass es erledigt ist?"],
    ["offen", "Was ist noch unklar oder zu entscheiden?"],
  ];
  function hintFor(heading) {
    const h = String(heading || "").toLowerCase();
    const m = HINTS.find(([k]) => h.includes(k));
    return m ? m[1] : "";
  }

  // --- Liste --------------------------------------------------------------------
  async function list(view, ctx) {
    const { el, api, vpath, errorBox } = ctx;
    ctx.setCrumbs(["Vorplanung"]);
    document.title = "Vorplanung – The Brain 2.0";
    let d;
    try { d = await api("GET", vpath("plans")); } catch (e) { view.replaceChildren(errorBox(e.message, false)); return; }
    const title = el("input", { type: "text", class: "input", placeholder: "Wie heißt das Vorhaben?", "aria-label": "Titel der neuen Planung" });
    const status = el("div", { class: "status", role: "status" });
    async function create() {
      status.textContent = "Wird angelegt …";
      try {
        const p = await api("POST", vpath("plans"), { title: title.value });
        location.hash = "#/vorplanung/" + encodeURIComponent(p.id);
      } catch (e) { status.textContent = e.message; }
    }
    title.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); create(); } });
    const label = Object.fromEntries(STATUS);
    view.replaceChildren(el("div", { class: "panel wide" },
      el("h1", {}, "Vorplanung"),
      el("p", { class: "lead" }, "Vorhaben in Blöcken durchdenken: Text, Tabellen, Screenshots. Daraus entsteht mit einem Klick ein Prompt für Claude. Jede Planung ist eine Markdown-Datei in „" + d.folder + "“."),
      el("div", { class: "row" }, title, el("button", { type: "button", class: "btn primary", onclick: create }, "Neue Planung")),
      status,
      d.plans.length ? el("ul", { class: "plan-list" }, d.plans.map((p) => el("li", {},
        el("a", { href: "#/vorplanung/" + encodeURIComponent(p.id) },
          el("span", { class: "plan-title" }, p.title),
          el("span", { class: "plan-chip s-" + p.status }, label[p.status] || p.status),
          p.created ? el("span", { class: "muted" }, p.created.split("-").reverse().join(".")) : null))))
        : el("p", { class: "help" }, "Noch keine Planung. Gib oben einen Titel ein.")));
    title.focus();
  }

  // --- Editor ---------------------------------------------------------------------
  async function edit(view, ctx, planId) {
    const { el, api, vpath, toast, errorBox, segmented } = ctx;
    let plan;
    try { plan = await api("GET", vpath("plan?id=" + encodeURIComponent(planId))); }
    catch (e) { view.replaceChildren(errorBox(e.message, false)); return; }
    ctx.setCrumbs(["Vorplanung", plan.title]);
    document.title = plan.title + " – Vorplanung";
    // Unter jede leere Überschrift ein leeres Textfeld (wird nicht gespeichert, solange es leer bleibt)
    const blocks = [];
    plan.blocks.forEach((b, i) => {
      blocks.push(Object.assign({ key: Math.random().toString(36).slice(2) }, b));
      const next = plan.blocks[i + 1];
      if (b.type === "heading" && (!next || next.type === "heading")) {
        blocks.push({ key: Math.random().toString(36).slice(2), type: "text", text: "", hint: hintFor(b.text) });
      }
    });
    let fp = plan.fp;
    let dirty = false;
    let saving = null;
    let timer = 0;
    let conflict = false;
    let focusIndex = -1;
    ctx.setBusy(true);

    const imgPrefix = plan.images + "/";
    const imageUrl = (src) => src.startsWith(imgPrefix)
      ? vpath("plan/image?id=" + encodeURIComponent(plan.id) + "&name=" + encodeURIComponent(src.slice(imgPrefix.length)))
      : null;

    // Kopf
    const titleIn = el("input", { type: "text", class: "plan-title-input", value: plan.title, "aria-label": "Titel" });
    let status = plan.status;
    const statusSeg = segmented(STATUS, status, (v) => { status = v; changed(); }, null, "Status");
    const saveState = el("span", { class: "save-state", role: "status" }, "Gespeichert");
    const banner = el("div", { class: "conflict", hidden: true });
    titleIn.addEventListener("input", changed);

    // Speichern
    function changed() {
      if (conflict) return;
      dirty = true;
      saveState.textContent = "Nicht gespeichert";
      clearTimeout(timer);
      timer = setTimeout(save, SAVE_DELAY);
    }
    const payload = () => ({
      blocks: blocks.map(({ key, hint, ...b }) => b), fp, title: titleIn.value, status,
    });
    async function save() {
      clearTimeout(timer);
      if (!dirty || conflict) return;
      if (saving) { await saving; if (!dirty) return; }
      dirty = false;
      saveState.textContent = "Speichert …";
      saving = api("PUT", vpath("plan?id=" + encodeURIComponent(plan.id)), payload()).then((r) => {
        fp = r.fp;
        saveState.textContent = dirty ? "Nicht gespeichert" : "Gespeichert";
        ctx.setCrumbs(["Vorplanung", titleIn.value || plan.title]);
      }).catch((e) => {
        dirty = true;
        if (e.status === 409) showConflict(e.message);
        else { saveState.textContent = "Fehler beim Speichern"; toast(e.message); }
      }).finally(() => { saving = null; });
      return saving;
    }
    function showConflict(msg) {
      conflict = true;
      saveState.textContent = "Nicht gespeichert";
      banner.hidden = false;
      banner.replaceChildren(
        el("p", {}, "Die Datei wurde außerhalb der App geändert. Deine Änderungen sind noch hier im Fenster."),
        el("div", { class: "row" },
          el("button", { type: "button", class: "btn primary", onclick: saveAsCopy }, "Meine Fassung als Kopie speichern"),
          el("button", { type: "button", class: "btn", onclick: () => { ctx.setBusy(false); edit(view, ctx, planId); } },
            "Neu laden (meine Änderungen verwerfen)")));
    }
    async function saveAsCopy() {
      try {
        const copy = await api("POST", vpath("plans"), { title: (titleIn.value || plan.title) + " (Kopie)" });
        const p = payload();
        p.fp = copy.fp;
        p.title = copy.title;
        await api("PUT", vpath("plan?id=" + encodeURIComponent(copy.id)), p);
        toast("Als Kopie gespeichert.");
        location.hash = "#/vorplanung/" + encodeURIComponent(copy.id);
      } catch (e) { toast(e.message); }
    }
    // Beim Verlassen der Seite sofort speichern
    ctx.onPage(window, "hashchange", () => { if (dirty && !conflict) save(); ctx.setBusy(false); });
    ctx.onPage(window, "beforeunload", () => { if (dirty && !conflict) save(); });

    // Blöcke
    const list = el("div", { class: "blocks" });
    function grow(ta) { ta.style.height = "auto"; ta.style.height = Math.max(ta.scrollHeight, 28) + "px"; }
    function move(i, d) {
      const j = i + d;
      if (j < 0 || j >= blocks.length) return;
      [blocks[i], blocks[j]] = [blocks[j], blocks[i]];
      draw();
      changed();
    }
    function insert(at, b, focus) {
      blocks.splice(at, 0, Object.assign({ key: Math.random().toString(36).slice(2) }, b));
      draw();
      changed();
      if (focus) {
        const row = list.children[at];
        const f = row && row.querySelector("textarea, input");
        if (f) f.focus();
      }
    }
    let dragFrom = -1;
    function blockEditor(b, i) {
      const track = (node) => { node.addEventListener("focus", () => { focusIndex = i; }); return node; };
      if (b.type === "heading") {
        const inp = track(el("input", { type: "text", class: "blk-heading lv" + b.level, value: b.text, placeholder: "Überschrift" }));
        inp.addEventListener("input", () => { b.text = inp.value; changed(); });
        inp.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); insert(i + 1, { type: "text", text: "" }, true); } });
        return inp;
      }
      if (b.type === "text" || b.type === "code") {
        const ta = track(el("textarea", { class: b.type === "code" ? "blk-code" : "blk-text", rows: 1, spellcheck: b.type === "code" ? "false" : "true",
          placeholder: b.type === "code" ? "Code oder Befehle" : (b.hint || "Text (Markdown: - Liste, **fett**, [[Verweis]])") }));
        ta.value = b.text;
        ta.addEventListener("input", () => { b.text = ta.value; grow(ta); changed(); });
        requestAnimationFrame(() => grow(ta));
        return ta;
      }
      if (b.type === "image") {
        const url = imageUrl(b.src);
        const alt = track(el("input", { type: "text", class: "blk-alt", value: b.alt || "", placeholder: "Bildunterschrift" }));
        alt.addEventListener("input", () => { b.alt = alt.value; changed(); });
        return el("figure", { class: "blk-image" },
          url ? el("img", { src: url, alt: b.alt || "" }) : el("div", { class: "blk-missing" }, "Bild: " + b.src),
          alt);
      }
      if (b.type === "table") {
        const tbl = el("table", { class: "blk-table" });
        const drawTable = () => {
          tbl.replaceChildren(...b.rows.map((row, r) => el("tr", {}, row.map((cell, c) => {
            const inp = track(el("input", { type: "text", value: cell, "aria-label": `Zeile ${r + 1}, Spalte ${c + 1}` }));
            inp.addEventListener("input", () => { b.rows[r][c] = inp.value; changed(); });
            return el(r === 0 ? "th" : "td", {}, inp);
          }))));
        };
        drawTable();
        const tool = (label, fn) => el("button", { type: "button", class: "mini-btn", onclick: () => { fn(); drawTable(); changed(); } }, label);
        return el("div", { class: "blk-table-wrap" }, tbl, el("div", { class: "row tbl-tools" },
          tool("+ Zeile", () => b.rows.push(b.rows[0].map(() => ""))),
          tool("+ Spalte", () => b.rows.forEach((r) => r.push(""))),
          tool("− Zeile", () => { if (b.rows.length > 1) b.rows.pop(); }),
          tool("− Spalte", () => { if (b.rows[0].length > 1) b.rows.forEach((r) => r.pop()); })));
      }
      return el("div", {}, b.type);
    }
    function draw() {
      list.replaceChildren(...blocks.map((b, i) => {
        const handle = el("span", { class: "blk-handle", title: "Ziehen zum Verschieben", draggable: "true", "aria-hidden": "true" }, "⋮⋮");
        const row = el("div", { class: "blk blk-" + b.type, "data-i": String(i) },
          handle,
          el("div", { class: "blk-body" }, blockEditor(b, i)),
          el("div", { class: "blk-tools" },
            el("button", { type: "button", title: "Nach oben", "aria-label": "Block nach oben", onclick: () => move(i, -1) }, "↑"),
            el("button", { type: "button", title: "Nach unten", "aria-label": "Block nach unten", onclick: () => move(i, 1) }, "↓"),
            el("button", { type: "button", title: "Text darunter einfügen", "aria-label": "Text darunter einfügen", onclick: () => insert(i + 1, { type: "text", text: "" }, true) }, "＋"),
            el("button", { type: "button", title: "Block löschen", "aria-label": "Block löschen", class: "danger", onclick: () => {
              blocks.splice(i, 1); draw(); changed();
              toast("Block gelöscht.");
            } }, "✕")));
        handle.addEventListener("dragstart", (e) => { dragFrom = i; e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", String(i)); row.classList.add("dragging"); });
        handle.addEventListener("dragend", () => { row.classList.remove("dragging"); dragFrom = -1; });
        row.addEventListener("dragover", (e) => { if (dragFrom >= 0) { e.preventDefault(); row.classList.add("drop-target"); } });
        row.addEventListener("dragleave", () => row.classList.remove("drop-target"));
        row.addEventListener("drop", (e) => {
          if (dragFrom < 0) return;
          e.preventDefault();
          e.stopPropagation();
          const [b2] = blocks.splice(dragFrom, 1);
          blocks.splice(i, 0, b2);
          dragFrom = -1;
          draw();
          changed();
        });
        return row;
      }));
    }

    // Bilder: ⌘V oder hineinziehen → hochladen und als Bild-Block einfügen
    async function addImages(dt, ev) {
      const imgs = await ctx.imagesFrom(dt);
      if (!imgs.length) return false;
      if (ev) ev.preventDefault();
      let at = focusIndex >= 0 ? focusIndex + 1 : blocks.length;
      for (const im of imgs) {
        try {
          const res = await fetch(vpath("plan/image?id=" + encodeURIComponent(plan.id)), {
            method: "PUT", headers: { "X-TheBrain": "1", "Content-Type": im.type }, body: im.file,
          });
          const data = await res.json().catch(() => ({}));
          if (!res.ok) throw new Error(data.error || "Bild konnte nicht gespeichert werden.");
          insert(at++, { type: "image", src: data.src, alt: data.alt });
        } catch (e) { toast(e.message); }
      }
      return true;
    }
    ctx.onPage(document, "paste", (ev) => {
      const items = [...((ev.clipboardData && ev.clipboardData.items) || [])];
      if (items.some((x) => x.kind === "file" && /^image\//.test(x.type))) { ev.preventDefault(); addImages(ev.clipboardData); }
    });
    ctx.onPage(document, "dragover", (ev) => { if (dragFrom < 0) ev.preventDefault(); });
    ctx.onPage(document, "drop", (ev) => { if (dragFrom < 0) { ev.preventDefault(); addImages(ev.dataTransfer); } });
    ctx.onPage(document, "keydown", (ev) => { if (ev.metaKey && ev.key.toLowerCase() === "s") { ev.preventDefault(); dirty = true; save(); } });

    const add = (label, b) => el("button", { type: "button", class: "btn", onclick: () => insert(blocks.length, b, true) }, label);
    const id = encodeURIComponent(plan.id);
    view.replaceChildren(el("div", { class: "planner" },
      el("div", { class: "plan-head" },
        titleIn,
        el("div", { class: "row plan-bar" }, statusSeg.node, saveState,
          el("span", { class: "spacer" }),
          el("a", { class: "btn", href: "#/vorplanung/" + id + "/projekt" }, "Projektordner …"),
          el("a", { class: "btn primary", href: "#/vorplanung/" + id + "/prompt" }, "Prompt erzeugen")),
        el("small", { class: "help" }, plan.path + " · Speichert automatisch · Screenshots mit ⌘V einfügen"),
        plan.is_plan ? null : el("p", { class: "conflict" }, "Diese Datei ist keine Planung der App (im Kopf fehlt „typ: vorplanung“). Sie wird nur angezeigt, nicht verändert.")),
      banner, list,
      el("div", { class: "row add-bar" }, el("span", { class: "help" }, "Hinzufügen:"),
        add("Text", { type: "text", text: "" }), add("Überschrift", { type: "heading", level: 2, text: "" }),
        add("Tabelle", { type: "table", rows: [["Spalte 1", "Spalte 2"], ["", ""]] }), add("Code", { type: "code", lang: "", text: "" }),
        el("span", { class: "help" }, "Bild: ⌘V oder hineinziehen"))));
    if (!plan.is_plan) { conflict = true; titleIn.readOnly = true; }
    draw();
  }

  window.TBPlanner = { list, edit };
})();
