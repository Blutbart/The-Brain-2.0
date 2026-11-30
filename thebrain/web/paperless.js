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
      try { s = await api("PUT", "/api/paperless/token", { token: tokenIn.value }); draw(); status.textContent = "Token im Schlüsselbund."; }
      catch (e) { status.textContent = e.message; }
      tokenIn.value = "";
    }
    async function delToken() {
      try { s = await api("DELETE", "/api/paperless/token"); draw(); status.textContent = "Token entfernt."; }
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

  window.TBPaperless = { settings };
})();
