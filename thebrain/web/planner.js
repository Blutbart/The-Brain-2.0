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
      el("div", { class: "row trash-head" }, el("h1", {}, "Vorplanung"),
        el("a", { class: "help-q", href: "#/hilfe/vorplanung", title: "Hilfe zur Vorplanung", "aria-label": "Hilfe zur Vorplanung" }, "?")),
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

  // --- Prompt aus einer Planung -----------------------------------------------------
  async function promptView(view, ctx, planId) {
    const { el, api, vpath, toast, errorBox, copyText, segmented } = ctx;
    let plan, settings, cc;
    try {
      [plan, settings, cc] = await Promise.all([
        api("GET", vpath("plan?id=" + encodeURIComponent(planId))), api("GET", "/api/prompt"),
        api("GET", "/api/claude-code").catch(() => ({}))]);
    } catch (e) { view.replaceChildren(errorBox(e.message, false)); return; }
    const planHref = "#/vorplanung/" + encodeURIComponent(plan.id);
    ctx.setCrumbs(["Vorplanung", plan.title, "Prompt"]);
    document.title = "Prompt – " + plan.title;
    const profileSel = el("select", { "aria-label": "Profil" },
      settings.profiles.map((p) => el("option", { value: p.id }, p.name)));
    const out = el("textarea", { class: "prompt-text", spellcheck: "false", "aria-label": "Prompt" });
    const info = el("p", { class: "help" });
    const sources = el("ul", { class: "plain-list prompt-sources" });
    const status = el("div", { class: "status", role: "status" });
    const targetSel = el("select", { "aria-label": "Ordner für Claude Code" });
    const sharpenOut = el("textarea", { class: "prompt-text", spellcheck: "false", "aria-label": "Geschärfter Prompt" });
    const sharpenBox = el("div", { class: "sharpen", hidden: true },
      el("h2", {}, "Vorschlag von Claude"), sharpenOut,
      el("div", { class: "row" },
        el("button", { type: "button", class: "btn", onclick: () => { out.value = sharpenOut.value; count(); sharpenBox.hidden = true; toast("Übernommen."); } }, "Übernehmen"),
        el("button", { type: "button", class: "btn", onclick: () => { sharpenBox.hidden = true; } }, "Verwerfen")));
    const count = () => { info.textContent = out.value.length.toLocaleString("de-DE") + " Zeichen. Du kannst den Text hier noch ändern."; };
    out.addEventListener("input", count);

    async function build() {
      status.textContent = "Wird erzeugt …";
      try {
        const r = await api("POST", vpath("plan/prompt?id=" + encodeURIComponent(plan.id)), { profile: profileSel.value });
        out.value = r.prompt;
        count();
        sources.replaceChildren(...r.sources.map((s) => el("li", {},
          el("code", {}, s.path), " ", s.found ? (s.cut ? "eingefügt, gekürzt auf 20.000 Zeichen" : "eingefügt") : el("span", { class: "muted" }, "nicht gefunden"))));
        sources.hidden = !r.sources.length;
        targetSel.replaceChildren(
          el("option", { value: "project", disabled: !r.project_exists, selected: r.project_exists }, "im Projektordner „" + r.project + "“" + (r.project_exists ? "" : " (gibt es noch nicht)")),
          el("option", { value: "vault", selected: !r.project_exists }, "im Tresor-Ordner"));
        status.textContent = "";
      } catch (e) { status.textContent = e.message; }
    }
    profileSel.addEventListener("change", build);

    // Stufe 6: im Terminal oder im Hintergrund, mit Rechte-Stufe (V11). Die letzte Wahl merkt sich der Kern.
    const LEVEL_HELP = {
      lesen: "Claude liest nur im Ordner und antwortet. Es wird nichts geändert.",
      bearbeiten: "Claude darf Dateien im Ordner lesen und ändern, aber keine Befehle ausführen.",
      befehle: "Claude darf zusätzlich Befehle ausführen. Riskante Befehle lehnt Claude Code selbst ab.",
    };
    let mode = cc.handoff_mode === "background" ? "background" : "terminal";
    const levelSel = el("select", { "aria-label": "Rechte im Hintergrund" },
      [["lesen", "Nur lesen"], ["bearbeiten", "Notizen bearbeiten"], ["befehle", "Mit Befehlen"]].map(([v, t]) =>
        el("option", { value: v, selected: v === (cc.handoff_level || "bearbeiten") }, t)));
    const levelHelp = el("p", { class: "help handoff-help" });
    const modeSeg = segmented([["terminal", "Im Terminal"], ["background", "Im Hintergrund"]], mode,
      (v) => { mode = v; drawMode(); }, null, "Art der Übergabe");
    function drawMode() {
      const bg = mode === "background";
      levelSel.hidden = !bg;
      levelHelp.textContent = bg ? LEVEL_HELP[levelSel.value] + " Was eine Rückfrage bräuchte, wird abgelehnt und danach aufgelistet."
        : "Claude Code startet sichtbar im Terminal; dort beantwortest du Rückfragen selbst.";
    }
    levelSel.addEventListener("change", drawMode);
    drawMode();
    const askBox = el("div", { class: "confirm", hidden: true });
    async function handoff(skipBackup) {
      askBox.hidden = true;
      const bg = mode === "background";
      status.textContent = bg ? (skipBackup ? "Claude startet im Hintergrund …" : "Sicherung und Start im Hintergrund …")
        : (skipBackup ? "Terminal wird geöffnet …" : "Sicherung und Terminal …");
      try {
        const r = await api("POST", vpath("plan/handoff?id=" + encodeURIComponent(plan.id)),
          { prompt: out.value, target: targetSel.value, skip_backup: skipBackup === true, mode, level: levelSel.value });
        if (r.ask === "too_large") {
          status.textContent = "";
          const mb = (r.size / 1024 / 1024).toLocaleString("de-DE", { maximumFractionDigits: 0 });
          askBox.replaceChildren(
            el("p", {}, `Die Sicherung wäre sehr groß (${mb} MB, ${r.count.toLocaleString("de-DE")} Dateien). Ohne Sicherung übergeben?`),
            el("div", { class: "row" },
              el("button", { type: "button", class: "btn danger", onclick: () => handoff(true) }, "Ohne Sicherung übergeben"),
              el("button", { type: "button", class: "btn", onclick: () => { askBox.hidden = true; } }, "Abbrechen")));
          askBox.hidden = false;
          return;
        }
        if (r.mode === "background") {
          if (ctx.runStarted) ctx.runStarted(r.run);
          location.hash = "#/lauf/" + encodeURIComponent(r.run);
          return;
        }
        status.textContent = "Claude Code startet im Terminal in „" + r.folder + "“." +
          (r.backup ? " Vorher gesichert (Sicherungen)." : "");
      } catch (e) { status.textContent = e.message; }
    }
    async function sharpen() {
      status.textContent = "Claude überarbeitet den Entwurf … das kann eine Minute dauern.";
      sharpenBtn.disabled = true;
      try {
        const r = await api("POST", "/api/claude/sharpen", { prompt: out.value });
        sharpenOut.value = r.text;
        sharpenBox.hidden = false;
        status.textContent = "Fertig (" + r.model + ").";
      } catch (e) { status.textContent = e.message; }
      finally { sharpenBtn.disabled = !settings.key; }
    }
    const sharpenBtn = el("button", { type: "button", class: "btn", disabled: !settings.key, onclick: sharpen,
      title: settings.key ? "Schickt den Entwurf an die Claude-API" : "Erst einen API-Schlüssel in den Einstellungen eintragen" }, "Mit Claude schärfen");
    view.replaceChildren(el("div", { class: "panel wide" },
      el("p", {}, el("a", { href: planHref }, "‹ Zur Planung")),
      el("div", { class: "row trash-head" }, el("h1", {}, "Prompt erzeugen"),
        el("a", { class: "help-q", href: "#/hilfe/vorplanung", title: "Hilfe: vom Gedanken zum Prompt", "aria-label": "Hilfe: vom Gedanken zum Prompt" }, "?")),
      el("p", { class: "lead" }, "Aus deiner Planung und einem Profil entsteht ein gegliederter Prompt: Ziel, Kontext, Aufgabe, Grenzen, Fertig wenn, Offene Punkte."),
      el("div", { class: "row" }, el("label", { class: "field inline" }, el("span", {}, "Profil"), profileSel),
        el("a", { href: "#/einstellungen/prompt", class: "help" }, "Profile anpassen")),
      out, info, sources,
      el("div", { class: "row" },
        el("button", { type: "button", class: "btn primary", onclick: () => copyText(out.value, "Prompt") }, "Kopieren"),
        sharpenBtn),
      el("h2", {}, "An Claude Code übergeben"),
      el("div", { class: "row handoff-row" }, modeSeg.node, levelSel, targetSel,
        el("button", { type: "button", class: "btn", onclick: () => handoff(false) }, "Übergeben")),
      levelHelp,
      settings.key ? null : el("p", { class: "help" }, "„Mit Claude schärfen“ braucht einen API-Schlüssel (Einstellungen → Prompt-Profile). Kopieren und Übergeben gehen ohne."),
      askBox, status, sharpenBox));
    build();
  }

  // --- Projektordner aus einer Planung ------------------------------------------------
  async function projectView(view, ctx, planId) {
    const { el, api, vpath, errorBox, toast } = ctx;
    let plan;
    try { plan = await api("GET", vpath("plan?id=" + encodeURIComponent(planId))); }
    catch (e) { view.replaceChildren(errorBox(e.message, false)); return; }
    const planHref = "#/vorplanung/" + encodeURIComponent(plan.id);
    ctx.setCrumbs(["Vorplanung", plan.title, "Projektordner"]);
    document.title = "Projektordner – " + plan.title;
    const name = el("input", { type: "text", class: "input", value: plan.title, "aria-label": "Name des Projektordners" });
    const skillBox = el("div", { class: "skill-list" });
    const files = el("div", { class: "file-preview" });
    const folderLine = el("p", { class: "lead" });
    const status = el("div", { class: "status", role: "status" });
    const createBtn = el("button", { type: "button", class: "btn primary", disabled: true }, "Anlegen");
    const chosen = new Set();
    let skillsDrawn = false;
    let timer = 0;
    const body = () => ({ name: name.value, skills: [...chosen] });

    async function refresh() {
      clearTimeout(timer);
      try {
        const pv = await api("POST", vpath("plan/project/preview?id=" + encodeURIComponent(plan.id)), body());
        if (!skillsDrawn) {
          skillBox.replaceChildren(...pv.skills.map((sk) => {
            const box = el("input", { type: "checkbox" });
            box.addEventListener("change", () => { if (box.checked) chosen.add(sk.name); else chosen.delete(sk.name); refresh(); });
            return el("label", { class: "check" }, box, el("span", {}, sk.title, " ", el("small", { class: "help" }, "(" + sk.source + ")")));
          }));
          skillsDrawn = true;
        }
        folderLine.textContent = pv.exists
          ? "Den Ordner „" + pv.folder + "“ gibt es schon. Bitte einen anderen Namen wählen."
          : "Neuer Ordner: „" + pv.folder + "“ mit " + pv.files.length + " Dateien. Erst „Anlegen“ schreibt sie.";
        folderLine.classList.toggle("warn", pv.exists);
        createBtn.disabled = pv.exists;
        files.replaceChildren(...pv.files.map((f) => el("details", { class: "file" },
          el("summary", {}, el("code", {}, f.path.slice(pv.folder.length + 1)), " ", el("small", { class: "help" }, f.source)),
          el("pre", {}, f.content))));
        status.textContent = "";
      } catch (e) { status.textContent = e.message; createBtn.disabled = true; }
    }
    name.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(refresh, 300); });
    createBtn.addEventListener("click", async () => {
      createBtn.disabled = true;
      status.textContent = "Wird angelegt …";
      try {
        const r = await api("POST", vpath("plan/project?id=" + encodeURIComponent(plan.id)), body());
        toast("Projektordner angelegt.");
        status.replaceChildren("Angelegt: „" + r.folder + "“. ",
          el("a", { href: planHref + "/prompt" }, "Weiter zum Prompt"));
        folderLine.textContent = "";
      } catch (e) { status.textContent = e.message; refresh(); }
    });
    view.replaceChildren(el("div", { class: "panel wide" },
      el("p", {}, el("a", { href: planHref }, "‹ Zur Planung")),
      el("h1", {}, "Projektordner anlegen"),
      el("p", { class: "help" }, "Aus der Planung entsteht ein Ordner mit CLAUDE.md, STATUS.md und einer Kopie der Planung (PLANUNG.md). Liegen im Vorlagen-Ordner „Projekt-CLAUDE.md“ oder „Projekt-STATUS.md“, nimmt die App diese. Vorhandenes wird nie überschrieben."),
      el("label", { class: "field" }, el("span", {}, "Name"), name),
      el("h2", {}, "Skills für Claude Code"),
      el("p", { class: "help" }, "Angekreuzte Skills landen in .claude/skills/. Eigene Skills legst du als Markdown-Datei in den Ordner „Skills“ im Vorlagen-Ordner."),
      skillBox,
      el("h2", {}, "Vorschau"), folderLine, files,
      el("div", { class: "row" }, createBtn), status));
    refresh();
  }

  // --- Einstellungen: Prompt-Profile und API ------------------------------------------
  async function settingsView(view, ctx) {
    const { el, api, toast, errorBox, settingsTabs } = ctx;
    ctx.setCrumbs(["Einstellungen", "Prompt-Profile"]);
    document.title = "Prompt-Profile – The Brain 2.0";
    let s;
    try { s = await api("GET", "/api/prompt"); } catch (e) { view.replaceChildren(errorBox(e.message, false)); return; }
    const status = el("div", { class: "status", role: "status" });
    const keyStatus = el("div", { class: "status", role: "status" });
    const list = el("div", { class: "profile-list" });
    let rows = [];
    const lines = (a) => (Array.isArray(a) ? a.join("\n") : a || "");

    function card(p, open) {
      const f = {
        name: el("input", { type: "text", value: p.name || "", maxlength: "80" }),
        intro: el("textarea", { rows: "3" }), limits: el("textarea", { rows: "3" }),
        done: el("textarea", { rows: "2" }), sources: el("textarea", { rows: "2", spellcheck: "false" }),
        outro: el("textarea", { rows: "2" }),
      };
      f.intro.value = p.intro || ""; f.limits.value = p.limits || ""; f.done.value = p.done || "";
      f.sources.value = lines(p.sources); f.outro.value = p.outro || "";
      const title = el("span", {}, p.name || "Neues Profil");
      f.name.addEventListener("input", () => { title.textContent = f.name.value || "Neues Profil"; });
      const row = { id: p.id, f };
      const node = el("details", { class: "profile", open: open || null },
        el("summary", {}, title),
        el("label", { class: "field" }, el("span", {}, "Name"), f.name),
        el("label", { class: "field" }, el("span", {}, "Vorspann"), f.intro, el("small", {}, "Steht ganz oben, z. B. die Rolle für Claude.")),
        el("label", { class: "field" }, el("span", {}, "Grenzen"), f.limits, el("small", {}, "Eine Regel je Zeile. Wird unter „Grenzen“ angehängt.")),
        el("label", { class: "field" }, el("span", {}, "Fertig, wenn …"), f.done, el("small", {}, "Ein Kriterium je Zeile.")),
        el("label", { class: "field" }, el("span", {}, "Quellen aus dem Tresor"), f.sources,
          el("small", {}, "Ein Pfad je Zeile, relativ zum Tresor, z. B. „CLAUDE.md“ oder „{projekt}/STATUS.md“. {projekt} steht für den Projektordner der Planung. Je Datei höchstens 20.000 Zeichen.")),
        el("label", { class: "field" }, el("span", {}, "Schluss"), f.outro),
        el("button", { type: "button", class: "btn danger", onclick: () => {
          if (rows.length <= 1) { toast("Ein Profil muss bleiben."); return; }
          rows = rows.filter((r) => r !== row); node.remove();
        } }, "Profil löschen"));
      row.node = node;
      return row;
    }
    function draw() {
      rows = s.profiles.map((p) => card(p, false));
      list.replaceChildren(...rows.map((r) => r.node));
    }
    draw();
    const model = el("input", { type: "text", value: s.model, spellcheck: "false" });

    async function save() {
      status.textContent = "Wird gespeichert …";
      try {
        s = await api("PUT", "/api/prompt", {
          model: model.value.trim(),
          profiles: rows.map((r) => ({ id: r.id, name: r.f.name.value, intro: r.f.intro.value, limits: r.f.limits.value,
            done: r.f.done.value, sources: r.f.sources.value, outro: r.f.outro.value })),
        });
        draw();
        status.textContent = "Gespeichert.";
      } catch (e) { status.textContent = e.message; }
    }
    function addProfile() {
      const r = card({ name: "", sources: [] }, true);
      rows.push(r); list.append(r.node); r.f.name.focus();
    }

    const keyIn = el("input", { type: "password", autocomplete: "off", spellcheck: "false", placeholder: "Schlüssel einfügen", "aria-label": "API-Schlüssel" });
    // Abnahme A8: deutlich zeigen, ob ein Schlüssel hinterlegt ist (grüner Haken), nie den Schlüssel selbst
    const showKey = () => {
      keyStatus.className = "key-state " + (s.key ? "on" : "off");
      keyStatus.replaceChildren(window.TBOverview.icon(s.key ? "check" : "dot"),
        el("span", {}, s.key ? "Schlüssel hinterlegt" : "Kein Schlüssel hinterlegt"));
    };
    showKey();
    async function setKey() {
      keyStatus.textContent = "Wird eingetragen …";
      try {
        const r = await api("PUT", "/api/claude/key", { key: keyIn.value });
        s.key = r.key;
        showKey();
      } catch (e) { keyStatus.textContent = e.message; }
      keyIn.value = "";
    }
    async function delKey() {
      try { const r = await api("DELETE", "/api/claude/key"); s.key = r.key; showKey(); }
      catch (e) { keyStatus.textContent = e.message; }
    }
    keyIn.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); setKey(); } });

    view.replaceChildren(el("div", { class: "panel" },
      el("h1", {}, "Einstellungen"),
      settingsTabs("prompt"),
      el("p", { class: "lead" }, "Profile bestimmen, was der Prompt-Generator um deine Planung herum ergänzt. Sie gelten für alle Tresore."),
      list,
      el("div", { class: "row" },
        el("button", { type: "button", class: "btn primary", onclick: save }, "Speichern"),
        el("button", { type: "button", class: "btn", onclick: addProfile }, "Neues Profil")),
      status,
      el("h2", {}, "Claude-API (wahlweise)"),
      el("p", { class: "help" }, "Nur für „Mit Claude schärfen“. Der Schlüssel liegt im macOS-Schlüsselbund unter „The Brain 2.0 – Claude API“, nie in einer Datei der App. Hier siehst du nur, ob einer eingetragen ist."),
      keyStatus,
      el("div", { class: "row" }, keyIn,
        el("button", { type: "button", class: "btn", onclick: setKey }, "Eintragen"),
        el("button", { type: "button", class: "btn danger", onclick: delKey }, "Entfernen")),
      el("label", { class: "field" }, el("span", {}, "Modell"), model,
        el("small", {}, "Standard: " + s.default_model + ". Ändern und oben „Speichern“ drücken."))));
  }

  window.TBPlanner = { list, edit, prompt: promptView, project: projectView, settings: settingsView };
})();
