/* The Brain 2.0 – Stufe 6: Paperless-ngx lesend (Einstellungen, Seite, Dokument).
   Ohne Fremdbibliotheken. Texte nur über textContent (el), nie als HTML.
   Die Oberfläche sieht nie den Token: alles läuft über den Kern (/api/paperless/…). */
"use strict";

(function () {
  const enc = encodeURIComponent;

  // --- Einstellungen → Paperless (V20) ---------------------------------------------------
  async function settings(view, ctx) {
    const { el, api, errorBox, settingsTabs } = ctx;
    ctx.setCrumbs(["Einstellungen", "Paperless"]);
    document.title = "Paperless – The Brain 2.0";
    let s;
    try { s = await api("GET", "/api/paperless/settings"); } catch (e) { view.replaceChildren(errorBox(e.message, false)); return; }
    const status = el("div", { class: "status", role: "status" });
    const result = el("div", { class: "key-state" });
    const enabled = el("input", { type: "checkbox", checked: s.enabled });
    const url = el("input", { type: "text", value: s.url, placeholder: "nas.local:8000", spellcheck: "false", "aria-label": "Adresse von Paperless" });
    const tokenIn = el("input", { type: "password", autocomplete: "off", spellcheck: "false", placeholder: "Token einfügen", "aria-label": "Paperless-Token" });
    const tokenState = el("div", { class: "key-state" });
    const httpNote = el("p", { class: "help" }, "Im Heimnetz geht der Token unverschlüsselt (http) über das Netz. Außerhalb des Heimnetzes nur https.");
    function draw() {
      tokenState.className = "key-state " + (s.token ? "on" : "off");
      tokenState.replaceChildren(window.TBOverview.icon(s.token ? "check" : "dot"),
        el("span", {}, s.token ? "Token hinterlegt" : "Kein Token hinterlegt"));
      httpNote.hidden = !s.http;
    }
    draw();
    async function save() {
      status.textContent = "Wird gespeichert …";
      try {
        s = await api("PUT", "/api/paperless/settings", { url: url.value.trim(), enabled: enabled.checked });
        url.value = s.url;
        draw();
        status.textContent = "Gespeichert.";
        if (ctx.paperlessChanged) ctx.paperlessChanged();
      } catch (e) { status.textContent = e.message; }
    }
    async function setToken() {
      status.textContent = "Wird eingetragen …";
      try {
        s = await api("PUT", "/api/paperless/token", { token: tokenIn.value });
        draw();
        status.textContent = "Token im Schlüsselbund.";
        if (ctx.paperlessChanged) ctx.paperlessChanged();
      }
      catch (e) { status.textContent = e.message; }
      tokenIn.value = "";
    }
    async function delToken() {
      try {
        s = await api("DELETE", "/api/paperless/token");
        draw();
        status.textContent = "Token entfernt.";
        if (ctx.paperlessChanged) ctx.paperlessChanged();
      }
      catch (e) { status.textContent = e.message; }
    }
    async function check() {
      result.className = "key-state off";
      result.replaceChildren(el("span", {}, "Wird geprüft …"));
      try {
        const r = await api("POST", "/api/paperless/check", {});
        result.className = "key-state on";
        result.replaceChildren(window.TBOverview.icon("check"),
          el("span", {}, "Verbunden" + (r.version ? " mit Paperless " + r.version : "") + ": " +
            Number(r.count).toLocaleString("de-DE") + " Dokumente."));
      } catch (e) {
        result.className = "key-state off";
        result.replaceChildren(window.TBOverview.icon("dot"), el("span", {}, e.message));
      }
    }
    tokenIn.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); setToken(); } });
    view.replaceChildren(el("div", { class: "panel" },
      el("h1", {}, "Einstellungen"),
      settingsTabs("paperless"),
      el("p", { class: "lead" }, "The Brain liest aus Paperless-ngx: Suche, Dokumente ansehen, Posteingang. Es schickt nichts dorthin und ändert dort nichts."),
      el("label", { class: "check" }, enabled, el("span", {}, "Paperless anbinden")),
      el("label", { class: "field" }, el("span", {}, "Adresse"), url,
        el("small", {}, "So, wie du Paperless im Browser öffnest, ohne /api am Ende. Ohne Angabe gilt http (nur im Heimnetz).")),
      httpNote,
      el("div", { class: "row" }, el("button", { type: "button", class: "btn primary", onclick: save }, "Speichern")),
      el("h2", {}, "Token"),
      el("p", { class: "help" }, "In Paperless unter „Mein Profil“ → „API-Token“ erzeugen. Der Token liegt im macOS-Schlüsselbund unter „The Brain 2.0 – Paperless“, nie in einer Datei der App."),
      tokenState,
      el("div", { class: "row" }, tokenIn,
        el("button", { type: "button", class: "btn", onclick: setToken }, "Eintragen"),
        el("button", { type: "button", class: "btn danger", onclick: delToken }, "Entfernen")),
      el("h2", {}, "Verbindung"),
      el("div", { class: "row" }, el("button", { type: "button", class: "btn", onclick: check }, "Verbindung prüfen")),
      result,
      status));
  }

  // Eine Zeile in Trefferlisten
  function docRow(el, d) {
    const fmtDate = window.TBPages ? window.TBPages.fmtDate : (x) => x;
    return el("li", { class: "pl-row" },
      el("a", { class: "pl-title", href: "#/paperless/" + enc(d.id) }, d.title || "Ohne Titel"),
      el("span", { class: "muted" }, [d.created ? fmtDate(d.created) : "", d.correspondent, d.document_type].filter(Boolean).join(" · ")),
      d.tags && d.tags.length ? el("span", { class: "pl-tags" }, d.tags.map((t) => el("span", { class: "chip" }, t))) : null,
      d.snippet ? el("p", { class: "pl-snip" }, d.snippet) : null);
  }

  // --- Seite #/paperless (V24): Suche, ohne Suche der Posteingang -------------------------
  async function page(view, ctx, q) {
    const { el, api } = ctx;
    ctx.setCrumbs(["Paperless"]);
    document.title = "Paperless – The Brain 2.0";
    const input = el("input", { type: "search", value: q || "", placeholder: "In Paperless suchen (ab 3 Zeichen)", "aria-label": "In Paperless suchen", autocomplete: "off" });
    const head = el("p", { class: "help" });
    const list = el("ul", { class: "plain-list pl-list" });
    const more = el("button", { type: "button", class: "btn", hidden: true }, "Weitere laden");
    const status = el("div", { class: "status", role: "status" });
    let pageNo = 1;
    let current = (q || "").trim();
    let seq = 0;
    async function load(reset) {
      const my = ++seq;
      if (reset) { pageNo = 1; list.replaceChildren(); }
      status.textContent = "Wird geladen …";
      more.hidden = true;
      try {
        const r = current.length >= 3
          ? await api("GET", "/api/paperless/search?page=" + pageNo + "&q=" + enc(current))
          : await api("GET", "/api/paperless/inbox?page=" + pageNo);
        if (my !== seq) return;
        status.textContent = "";
        head.textContent = current.length >= 3
          ? r.count.toLocaleString("de-DE") + (r.count === 1 ? " Treffer" : " Treffer") + " für „" + current + "“"
          : "Posteingang in Paperless: " + r.count.toLocaleString("de-DE") + (r.count === 1 ? " Dokument" : " Dokumente");
        list.append(...r.results.map((d) => docRow(el, d)));
        if (!r.results.length && pageNo === 1) list.append(el("li", { class: "help" }, current.length >= 3 ? "Keine Treffer." : "Der Posteingang ist leer."));
        more.hidden = !r.more;
      } catch (e) {
        if (my !== seq) return;
        status.textContent = e.status === 409 ? e.message : e.status === 502 ? "Paperless ist nicht erreichbar. Die Notizen funktionieren normal weiter." : e.message;
      }
    }
    let timer = 0;
    input.addEventListener("input", () => {
      clearTimeout(timer);
      timer = setTimeout(() => {
        const v = input.value.trim();
        if (v === current || (v.length > 0 && v.length < 3)) return;
        current = v;
        history.replaceState(null, "", "#/paperless" + (v ? "?q=" + enc(v) : ""));
        load(true);
      }, 300);
    });
    if (ctx.onLeave) ctx.onLeave(() => clearTimeout(timer));
    more.addEventListener("click", () => { pageNo += 1; load(false); });
    view.replaceChildren(el("div", { class: "panel wide" },
      el("h1", {}, "Paperless"),
      el("p", { class: "lead" }, "Dokumente aus Paperless-ngx. Nur lesen: The Brain ändert dort nichts."),
      el("div", { class: "row" }, input),
      head, status, list, el("div", { class: "row" }, more)));
    input.focus();
    load(true);
  }

  // --- Seite #/paperless/<id> (V25, K4, K5) ----------------------------------------------
  async function doc(view, ctx, id) {
    const { el, api, errorBox } = ctx;
    const fmtDate = window.TBPages ? window.TBPages.fmtDate : (x) => x;
    let d;
    try { d = await api("GET", "/api/paperless/doc/" + enc(id)); }
    catch (e) { view.replaceChildren(errorBox(e.status === 502 ? "Paperless ist nicht erreichbar." : e.message, false)); return; }
    ctx.setCrumbs(["Paperless", d.title || "Dokument"]);
    document.title = (d.title || "Dokument") + " – Paperless – The Brain 2.0";
    const status = el("div", { class: "status", role: "status" });
    const field = (label, value) => value || value === 0 ? el("div", { class: "pl-field" }, el("dt", {}, label), el("dd", {}, String(value))) : null;
    const similar = el("ul", { class: "plain-list pl-list" }, el("li", { class: "help" }, "Wird gesucht …"));
    const frame = el("iframe", { class: "pl-preview", src: "/api/paperless/doc/" + enc(id) + "/preview", title: "Vorschau" });
    const text = el("pre", { class: "pl-text", hidden: true }, d.content || "Kein erkannter Text.");
    const seg = ctx.segmented([["preview", "Vorschau"], ["text", "Erkannter Text"]], "preview", (v) => {
      frame.hidden = v !== "preview";
      text.hidden = v !== "text";
    }, null, "Ansicht");
    async function openPreview() {
      status.textContent = "Wird geladen …";
      try { await api("POST", "/api/paperless/doc/" + enc(id) + "/open", {}); status.textContent = ""; }
      catch (e) { status.textContent = e.message; }
    }
    view.replaceChildren(el("div", { class: "panel wide pl-doc" },
      el("div", { class: "pl-side" },
        el("h1", {}, d.title || "Ohne Titel"),
        el("dl", { class: "pl-fields" },
          field("Datum", d.created ? fmtDate(d.created) : ""),
          field("Korrespondent", d.correspondent),
          field("Dokumenttyp", d.document_type),
          field("ASN", d.asn),
          field("Hinzugefügt", d.added ? fmtDate(d.added) : ""),
          field("Datei", d.original_file_name)),
        d.tags.length ? el("div", { class: "pl-tags" }, d.tags.map((t) => el("span", { class: "chip" }, t))) : null,
        el("div", { class: "row pl-actions" },
          el("a", { class: "btn ext", href: d.link, rel: "noopener" }, "In Paperless öffnen"),
          el("button", { type: "button", class: "btn", onclick: openPreview }, "In Vorschau öffnen"),
          el("button", { type: "button", class: "btn", onclick: () => ctx.copyText(d.copy_link, "Verweis") }, "Verweis kopieren")),
        status,
        d.notes.length ? el("div", {}, el("h2", {}, "Notizen in Paperless"),
          el("ul", { class: "plain-list pl-notes" }, d.notes.map((n) => el("li", {},
            el("p", {}, n.note), el("span", { class: "muted" }, [n.created ? fmtDate(n.created) : "", n.user].filter(Boolean).join(" · ")))))) : null,
        el("h2", {}, "Ähnliche Dokumente"), similar),
      el("div", { class: "pl-main" }, seg.node, frame, text)));
    try {
      const r = await api("GET", "/api/paperless/doc/" + enc(id) + "/similar");
      const rows = r.results.filter((x) => String(x.id) !== String(id)).map((x) => docRow(el, x));
      similar.replaceChildren(...(rows.length ? rows : [el("li", { class: "help" }, "Keine gefunden.")]));
    } catch (e) { similar.replaceChildren(el("li", { class: "help" }, "Nicht verfügbar.")); }
  }

  window.TBPaperless = { settings, page, doc, docRow };
})();
