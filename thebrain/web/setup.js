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
      step(5, "Vorschau", "Danach wird der Tresor eingebunden und eingelesen. Dabei legt die App den Katalog INDEX.md an (abschaltbar in den Einstellungen).",
        rootLine, items, el("div", { class: "row" }, go), status)));
    refresh();
  }

  window.TBSetup = { show };
})();
