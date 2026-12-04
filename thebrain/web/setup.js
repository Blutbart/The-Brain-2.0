/* The Brain 2.0 – Einrichtungs-Assistent für Tresore. Ohne Fremdbibliotheken. */
"use strict";

(function () {
  async function show(view, ctx) {
    const { el, api, errorBox, shell } = ctx;
    ctx.setCrumbs(["Tresor einbinden", "Assistent"]);
    document.title = "Einrichtungs-Assistent – The Brain 2.0";
    let templates;
    try { templates = (await api("GET", "/api/setup/templates")).templates; }
    catch (e) { view.replaceChildren(errorBox(e.message, false)); return; }

    let mode = "new";
    let template = templates[0].id;
    let claudeEdited = false;
    let timer = 0;
    const status = el("div", { class: "status", role: "status" });
    const path = el("input", { type: "text", class: "input", placeholder: "/Users/…/Schreibtisch", "aria-label": "Ordner" });
    const name = el("input", { type: "text", class: "input", placeholder: "z. B. Mein Wissen", "aria-label": "Name" });
    const claude = el("textarea", { class: "prompt-text setup-claude", spellcheck: "false", "aria-label": "CLAUDE.md" });
    const items = el("ul", { class: "plain-list setup-items" });
    const rootLine = el("p", { class: "lead" });
    const go = el("button", { type: "button", class: "btn primary", disabled: true }, "Anlegen");
    const pathLabel = el("span", {});
    const pathHelp = el("small", {});
    const nameField = el("label", { class: "field" }, el("span", {}, "Name"), name,
      el("small", {}, "So heißt der neue Ordner und der Tresor in der App."));

    const modeSeg = ctx.segmented([["new", "Neuen Tresor anlegen"], ["existing", "Vorhandenen Ordner einrichten"]], mode, (m) => {
      mode = m; drawMode(); schedule();
    }, null, "Weg");
    function drawMode() {
      pathLabel.textContent = mode === "new" ? "Ort" : "Ordner";
      pathHelp.textContent = mode === "new"
        ? "In diesem Ordner entsteht der neue Tresor als Unterordner."
        : "Dieser Ordner wird eingerichtet. Was es darin schon gibt, bleibt unverändert; es kommt nur Fehlendes dazu.";
      name.placeholder = mode === "new" ? "z. B. Mein Wissen" : "leer lassen: Name des Ordners";
    }
    drawMode();

    const cards = templates.map((t) => {
      const b = el("button", { type: "button", class: "tpl-card", "aria-pressed": t.id === template ? "true" : "false",
        onclick: () => { template = t.id; cards.forEach((c) => c.setAttribute("aria-pressed", c.dataset.id === template ? "true" : "false")); claudeEdited = false; schedule(); } },
        el("strong", {}, t.title), el("span", {}, t.desc),
        t.folders.length ? el("small", { class: "help" }, t.folders.join(" · ")) : null);
      b.dataset.id = t.id;
      return b;
    });
    claude.addEventListener("input", () => { claudeEdited = true; });

    const body = () => ({ mode, path: path.value.trim(), name: name.value.trim() || null, template,
      claude_md: claudeEdited ? claude.value : null });
    function schedule() { clearTimeout(timer); timer = setTimeout(refresh, 300); }
    async function refresh() {
      clearTimeout(timer);
      if (!path.value.trim() || (mode === "new" && !name.value.trim())) {
        rootLine.textContent = mode === "new" ? "Bitte Ort und Name angeben." : "Bitte einen Ordner wählen.";
        items.replaceChildren(); go.disabled = true; return;
      }
      try {
        const pv = await api("POST", "/api/setup/preview", body());
        if (!claudeEdited) claude.value = pv.claude_md;
        rootLine.textContent = (pv.new_root ? "Neuer Tresor: " : "Tresor: ") + pv.root;
        items.replaceChildren(...pv.items.map((i) => el("li", {},
          el("span", { class: "setup-kind" }, i.kind === "folder" ? "Ordner" : "Datei"),
          el("code", {}, i.path),
          el("span", { class: "muted" }, i.exists ? "vorhanden, bleibt unverändert" : "wird angelegt"))));
        go.disabled = false;
        status.textContent = "";
      } catch (e) {
        rootLine.textContent = e.message;
        items.replaceChildren();
        go.disabled = true;
      }
    }
    path.addEventListener("input", schedule);
    name.addEventListener("input", schedule);
    ctx.onFolderPicked((p) => { path.value = p; schedule(); });

    go.addEventListener("click", async () => {
      go.disabled = true;
      status.textContent = "Wird angelegt und eingelesen …";
      try {
        const v = await api("POST", "/api/setup/apply", body());
        status.textContent = (v.created.length ? v.created.length + " Einträge angelegt" : "Nichts angelegt") +
          (v.kept.length ? ", " + v.kept.length + " vorhandene unverändert." : ".");
        await ctx.vaultCreated(v);
      } catch (e) { status.textContent = e.message; go.disabled = false; }
    });

    const step = (n, title, help, ...content) => el("section", { class: "setup-step" },
      el("h2", {}, el("span", { class: "step-no" }, String(n)), title), help ? el("p", { class: "help" }, help) : null, ...content);
    view.replaceChildren(el("div", { class: "panel wide" },
      el("p", {}, el("a", { href: "#/einrichtung" }, "‹ Zurück")),
      el("h1", {}, "Einrichtungs-Assistent"),
      el("p", { class: "lead" }, "Legt einen Tresor mit einer sinnvollen Ordnerstruktur und einer CLAUDE.md an. Du siehst vorher alles, geschrieben wird erst nach „Anlegen“."),
      step(1, "Weg wählen", "Ganz neu anfangen oder einen Ordner nehmen, den es schon gibt.", modeSeg.node),
      step(2, "Ort und Name", null,
        el("label", { class: "field" }, pathLabel,
          shell ? el("div", { class: "row" }, path, el("button", { type: "button", class: "btn",
            onclick: () => shell.postMessage({ cmd: "pickFolder", purpose: "setup" }) }, "Ordner wählen …")) : path,
          pathHelp),
        nameField),
      step(3, "Vorlage", "Die Vorlage bestimmt die Ordner. Die App stellt danach ein, wohin Schnellerfassung, Planungen und Projekte gehen.",
        el("div", { class: "tpl-grid" }, cards)),
      step(4, "CLAUDE.md", "Diese Datei liest Claude Code zuerst. Sie beschreibt den Aufbau und die Regeln. Du kannst sie hier anpassen; gibt es schon eine, bleibt sie, wie sie ist.", claude),
      step(5, "Vorschau", "Danach wird der Tresor eingebunden und eingelesen. Dabei legt die App den Katalog INDEX.md an (abschaltbar in den Einstellungen). Zum Schluss bietet die App den Einrichtungs-Prompt für Claude Code an.",
        rootLine, items, el("div", { class: "row" }, go), status)));
    refresh();
  }


  // --- Einrichtungs-Prompt (Stufe 8a) ----------------------------------------------------
  // Die App sammelt lokal (ohne KI, ohne Notiztexte) einen Überblick und baut einen Auftrag an Claude Code.
  // Du siehst genau, was rausgeht, kannst ihn bearbeiten, kopieren oder im Terminal an Claude Code geben.
  async function promptPage(view, ctx) {
    const { el, api, vpath, segmented } = ctx;
    ctx.setCrumbs(["Einstellungen", "Einrichtungs-Prompt"]);
    document.title = "Einrichtungs-Prompt – The Brain 2.0";
    let mode = "first", timer = 0, edited = false;
    const intent = el("textarea", { class: "sp-intent", rows: "3", maxlength: "4000",
      placeholder: "Optional, z. B. „Ich will Rezepte, Reisen und Arbeitsnotizen getrennt sammeln.“" });
    const text = el("textarea", { class: "sp-text", rows: "22", spellcheck: "false", "aria-label": "Fertiger Prompt" });
    const count = el("span", { class: "muted" });
    const status = el("div", { class: "status", role: "status" });
    const lastBtn = el("button", { type: "button", class: "btn", hidden: true }, "Letzten Prompt zeigen");
    const modeSeg = segmented([["first", "Erst-Einrichtung"], ["followup", "Nachjustieren"]], mode,
      (m) => { mode = m; edited = false; refresh(); }, null, "Art des Prompts");
    function showCount() { count.textContent = text.value.length.toLocaleString("de-DE") + " Zeichen"; }
    async function refresh() {
      status.textContent = "Wird gesammelt …";
      try {
        const r = await api("POST", vpath("setup-prompt"), { mode, intent: intent.value });
        if (!edited) text.value = r.prompt;
        lastBtn.hidden = !r.has_last;
        showCount();
        status.textContent = r.cut ? "Der Überblick war sehr groß und wurde gekürzt." : "";
      } catch (e) { status.textContent = e.message; }
    }
    intent.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(() => { edited = false; refresh(); }, 400); });
    text.addEventListener("input", () => { edited = true; showCount(); });
    lastBtn.addEventListener("click", async () => {
      try {
        const r = await api("GET", vpath("setup-prompt/last"));
        if (!r.prompt) { status.textContent = "Noch kein Prompt gemerkt."; return; }
        text.value = r.prompt; edited = true; showCount();
        status.textContent = "Der zuletzt verwendete Prompt.";
      } catch (e) { status.textContent = e.message; }
    });
    const copy = el("button", { type: "button", class: "btn", onclick: async () => {
      await ctx.copyText(text.value, "Prompt");
      api("POST", vpath("setup-prompt/remember"), { prompt: text.value, mode }).then(() => { lastBtn.hidden = false; }, () => {});
    } }, "Kopieren");
    async function handoff(skip) {
      status.textContent = "Terminal wird geöffnet …";
      try {
        const r = await api("POST", vpath("setup-prompt/handoff"), { prompt: text.value, mode, skip_backup: !!skip });
        if (r.ask === "too_large") {
          status.replaceChildren(el("span", {}, "Die Sicherung vorher wäre sehr groß. "),
            el("button", { type: "button", class: "hint-btn", onclick: () => handoff(true) }, "Ohne Sicherung öffnen"));
          return;
        }
        lastBtn.hidden = false;
        status.textContent = "Claude Code startet im Terminal im Tresor-Ordner. Claude macht Vorschläge und legt erst nach deinem Ja etwas an.";
      } catch (e) { status.textContent = e.message; }
    }
    const open = el("button", { type: "button", class: "btn primary", onclick: () => handoff(false) }, "In Claude Code öffnen");
    const help = el("a", { class: "help-q", href: "#/hilfe/einrichtungs-prompt", title: "Hilfe zum Einrichtungs-Prompt", "aria-label": "Hilfe zum Einrichtungs-Prompt" }, "?");
    view.replaceChildren(el("div", { class: "panel wide" },
      el("p", {}, el("a", { href: "#/einstellungen" }, "‹ Einstellungen")),
      el("div", { class: "row trash-head" }, el("h1", {}, "Einrichtungs-Prompt"), help),
      el("p", { class: "lead" }, "Ein Auftrag an Claude Code: den Tresor ansehen und Anweisungen, Ordner, Vorlagen, Skills und Einstellungen vorschlagen. Claude legt erst etwas an, wenn du zustimmst."),
      el("div", { class: "field" }, el("span", {}, "Art"), modeSeg.node,
        el("small", {}, "Erst-Einrichtung: Tresor neu oder unaufgeräumt. Nachjustieren: vorhandene CLAUDE.md und AGENTS.md prüfen und verbessern (ihr Text geht dann mit).")),
      el("label", { class: "field" }, el("span", {}, "Was ich vorhabe"), intent),
      el("div", { class: "field" }, el("span", {}, "Vorschau (bearbeitbar)"), text,
        el("small", {}, "Enthält keine Notiztexte, nur Ordner, Namen, Zahlen und Einstellungen. Keine Zugangsdaten.")),
      el("div", { class: "row" }, count, el("span", { class: "spacer" }), lastBtn, copy, open),
      status));
    refresh();
  }

  // --- Neues Wissensgebiet (0.10.1) -----------------------------------------------------
  // Ein weiteres Second Brain im Tresor: raw/, wiki/ mit Start, Index, Log und Arbeitsregeln, AGENTS.md mit den
  // Regeln (Aufnahmeregel, Personenwissen 6a) und CLAUDE.md mit „@AGENTS.md“. Erst Vorschau, dann „Anlegen“.
  async function areaPage(view, ctx) {
    const { el, api, vpath, segmented, shell } = ctx;
    ctx.setCrumbs(["Einstellungen", "Wissensgebiete"]);
    document.title = "Wissensgebiete – The Brain 2.0";
    let info;
    try { info = await api("GET", vpath("areas")); }
    catch (e) { view.replaceChildren(ctx.errorBox(e.message, false)); return; }

    let mode = "new", kind = "privat", agentsEdited = false, timer = 0;
    const listId = "tb-area-folders";
    const datalist = el("datalist", { id: listId }, info.folders.map((f) => el("option", { value: f })));
    const parent = el("input", { type: "text", class: "input", list: listId, placeholder: "leer = direkt im Tresor", "aria-label": "Ort im Tresor" });
    const folder = el("input", { type: "text", class: "input", list: listId, placeholder: "z. B. 40 Second Brain Verein", "aria-label": "Ordner im Tresor" });
    const name = el("input", { type: "text", class: "input", placeholder: "z. B. 40 Second Brain Verein", "aria-label": "Name" });
    const purpose = el("input", { type: "text", class: "input", maxlength: "300", placeholder: "z. B. Alles rund um den Sportverein: Mitglieder, Termine, Kasse." });
    const areas = el("input", { type: "text", class: "input", placeholder: "z. B. Mitglieder, Termine und Fristen, Kasse" });
    const hideRaw = el("input", { type: "checkbox", checked: true });
    const hideRawLine = el("label", { class: "check" }, hideRaw, el("span", {}, "Originale (raw/) aus der Pflege ausblenden",
      el("br"), el("small", { class: "help" }, "Die Pflege-Listen zeigen dann nur das Wiki. Gesucht und angezeigt wird raw/ weiterhin.")));
    const agents = el("textarea", { class: "prompt-text setup-claude", spellcheck: "false", "aria-label": "AGENTS.md" });
    const items = el("ul", { class: "plain-list setup-items" });
    const rootLine = el("p", { class: "lead" });
    const status = el("div", { class: "status", role: "status" });
    const go = el("button", { type: "button", class: "btn primary", disabled: true }, "Anlegen");
    const newFields = el("div", {},
      el("label", { class: "field" }, el("span", {}, "Ort im Tresor"), parent,
        el("small", {}, "Ordner, in dem das Wissensgebiet entsteht. Leer lassen für direkt im Tresor.")),
      el("label", { class: "field" }, el("span", {}, "Name"), name,
        el("small", {}, "So heißt der neue Ordner. Eine Nummer davor hält die Reihenfolge im Finder fest.")));
    const pickBtn = shell ? el("button", { type: "button", class: "btn",
      onclick: () => shell.postMessage({ cmd: "pickFolder", purpose: "area", start: info.root }) }, "Ordner wählen …") : null;
    const existingFields = el("label", { class: "field", hidden: true }, el("span", {}, "Ordner im Tresor"),
      pickBtn ? el("div", { class: "row" }, folder, pickBtn) : folder,
      el("small", {}, "Was es darin schon gibt (auch eine eigene AGENTS.md), bleibt unverändert. Es kommt nur Fehlendes dazu."));

    const modeSeg = segmented([["new", "Neu anlegen"], ["existing", "Vorhandenen Ordner ergänzen"]], mode, (m) => {
      mode = m; newFields.hidden = m !== "new"; existingFields.hidden = m !== "existing"; schedule();
    }, null, "Weg");
    const kindSeg = segmented([["privat", "Privat"], ["dienstlich", "Dienstlich"], ["allgemein", "Allgemein"]], kind, (k) => {
      kind = k; agentsEdited = false; schedule();
    }, null, "Art");

    // Ordner aus dem Dialog: nur innerhalb des Tresors
    ctx.onFolderPicked((p) => {
      const root = String(info.root || "").replace(/\/+$/, "");
      const norm = String(p || "").normalize("NFC");
      if (!root || !norm.startsWith(root.normalize("NFC") + "/")) {
        status.textContent = "Bitte einen Ordner innerhalb des Tresors wählen. Ordner außerhalb bindest du als eigenen Tresor ein.";
        return;
      }
      folder.value = norm.slice(root.length + 1).replace(/\/+$/, "");
      status.textContent = "";
      schedule();
    });

    const body = () => ({ mode, kind, parent: parent.value.trim(), name: name.value.trim(), folder: folder.value.trim(),
      purpose: purpose.value, areas: areas.value, hide_raw: hideRaw.checked, agents_md: agentsEdited ? agents.value : null });
    function schedule() { clearTimeout(timer); timer = setTimeout(refresh, 300); }
    async function refresh() {
      clearTimeout(timer);
      if (mode === "new" ? !name.value.trim() : !folder.value.trim()) {
        rootLine.textContent = mode === "new" ? "Bitte einen Namen angeben." : "Bitte einen Ordner im Tresor wählen.";
        items.replaceChildren(); go.disabled = true; return;
      }
      try {
        const pv = await api("POST", vpath("areas/preview"), body());
        if (!agentsEdited) agents.value = pv.agents_md;
        rootLine.textContent = (pv.new_root ? "Neues Wissensgebiet: " : "Wissensgebiet: ") + pv.rel;
        hideRawLine.hidden = pv.care_covered;
        items.replaceChildren(...pv.items.map((i) => el("li", {},
          el("span", { class: "setup-kind" }, i.kind === "folder" ? "Ordner" : "Datei"),
          el("code", {}, i.path),
          el("span", { class: "muted" }, i.exists ? "vorhanden, bleibt unverändert" : "wird angelegt"))));
        go.disabled = false;
        status.textContent = "";
      } catch (e) {
        rootLine.textContent = e.message;
        items.replaceChildren();
        go.disabled = true;
      }
    }
    [parent, name, folder, purpose, areas].forEach((i) => i.addEventListener("input", () => {
      if (i === purpose || i === areas || i === name) agentsEdited = false;
      schedule();
    }));
    agents.addEventListener("input", () => { agentsEdited = true; });

    go.addEventListener("click", async () => {
      go.disabled = true;
      status.textContent = "Wird angelegt und eingelesen …";
      try {
        const r = await api("POST", vpath("areas/apply"), body());
        await ctx.syncState();
        ctx.toast("Wissensgebiet „" + r.title + "“ angelegt.");
        status.replaceChildren(el("span", {}, (r.created.length ? r.created.length + " Einträge angelegt" : "Nichts angelegt") +
          (r.kept.length ? ", " + r.kept.length + " vorhandene unverändert" : "") + (r.care_added ? ", raw/ aus der Pflege ausgeblendet. " : ". ")),
          el("a", { href: ctx.noteHref(r.start_id) }, "Startseite öffnen"));
      } catch (e) { status.textContent = e.message; go.disabled = false; }
    });

    const known = info.areas.length
      ? el("ul", { class: "plain-list area-list" }, info.areas.map((a) => el("li", {},
          a.start_id ? el("a", { href: ctx.noteHref(a.start_id) }, a.rel) : el("span", {}, a.rel),
          el("span", { class: "muted" }, " · Regeln in " + a.rules + (a.start_id ? "" : " · ohne wiki/start.md")))))
      : el("p", { class: "help" }, "Noch keins gefunden. Gesucht werden Ordner mit AGENTS.md oder CLAUDE.md und einem Unterordner wiki/.");

    const step = (n, title, help, ...content) => el("section", { class: "setup-step" },
      el("h2", {}, el("span", { class: "step-no" }, String(n)), title), help ? el("p", { class: "help" }, help) : null, ...content);
    const helpLink = el("a", { class: "help-q", href: "#/hilfe/wissensgebiete", title: "Hilfe zu Wissensgebieten", "aria-label": "Hilfe zu Wissensgebieten" }, "?");
    view.replaceChildren(el("div", { class: "panel wide" },
      el("p", {}, el("a", { href: "#/einstellungen" }, "‹ Einstellungen")),
      el("div", { class: "row trash-head" }, el("h1", {}, "Wissensgebiete"), helpLink),
      el("p", { class: "lead" }, "Ein Wissensgebiet ist ein eigenes Second Brain im Tresor: Originale in raw/, das Wissen in wiki/, die Regeln für die KI in AGENTS.md. Du siehst vorher alles, geschrieben wird erst nach „Anlegen“."),
      el("h2", {}, "Vorhanden im Tresor"), known, datalist,
      step(1, "Weg wählen", null, modeSeg.node),
      step(2, "Ort und Name", null, newFields, existingFields),
      step(3, "Worum es geht", "Steht in AGENTS.md und auf der Startseite. Die Art bestimmt, was hineindarf und wie die KI mit Wissen über Personen umgeht.",
        el("div", { class: "field" }, el("span", {}, "Art"), kindSeg.node),
        el("label", { class: "field" }, el("span", {}, "Zweck in einem Satz"), purpose),
        el("label", { class: "field" }, el("span", {}, "Bereiche im Wiki"), areas,
          el("small", {}, "Durch Komma getrennt, werden zu Ordnern in wiki/. „quellen“ und „archiv“ kommen immer dazu. Weitere legt die KI bei Bedarf selbst an.")),
        hideRawLine),
      step(4, "AGENTS.md", "Die Regeln für die KI, mit Aufnahmeregel und Regel 6a für Wissen über Personen. Du kannst sie hier anpassen; gibt es schon eine, bleibt sie, wie sie ist.", agents),
      step(5, "Vorschau", "Danach liest die App den Tresor neu ein.", rootLine, items, el("div", { class: "row" }, go), status)));
    refresh();
  }

  window.TBSetup = { show, promptPage, areaPage };
})();
