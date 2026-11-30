/* The Brain 2.0 – Stufe 7 (K9): Kalender nur lesen. Einstellungen, Terminkasten in der Tagesnotiz, Tagesansicht.
   Die Termine kommen von der Mac-Hülle (EventKit) und liegen nur im Speicher des Kerns. Ohne Hülle, ohne Erlaubnis
   oder ausgeschaltet bleiben die Kalender-Teile einfach weg. Texte nur über textContent (el). */
"use strict";

(function () {
  const STATUS = {
    unavailable: "Nur in der Mac-App verfügbar.",
    off: "Aus.",
    ok: "Erlaubt (nur lesen).",
    denied: "Nicht erlaubt. Ändern unter Systemeinstellungen → Datenschutz & Sicherheit → Kalender.",
    notDetermined: "Noch nicht erlaubt. Mit „Zugriff erlauben“ fragt macOS einmal nach.",
    error: "Lesen fehlgeschlagen.",
  };
  // „2030-05-06“ → „Mittwoch, 6. Mai 2030“ (Datum ohne Zeitzonen-Umrechnung)
  function longDate(iso) {
    const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || "");
    if (!m) return String(iso || "");
    const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
    return d.toLocaleDateString("de-DE", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  }
  // Uhrzeit aus „…THH:MM…“ (Ortszeit, wie von der Hülle geliefert)
  function timeOf(e) {
    if (e.allDay) return "ganztägig";
    const m = /T(\d{2}):(\d{2})/.exec(e.start || "");
    const n = /T(\d{2}):(\d{2})/.exec(e.end || "");
    return m ? m[1] + ":" + m[2] + (n && e.end.slice(0, 10) === e.start.slice(0, 10) && e.end !== e.start ? "–" + n[1] + ":" + n[2] : "") : "";
  }
  function dot(el, color) {
    const d = el("span", { class: "cal-dot", "aria-hidden": "true" });
    if (color) d.style.setProperty("--cal", color);
    return d;
  }
  function eventList(el, events) {
    return el("ul", { class: "cal-list" }, events.map((e) => el("li", {},
      dot(el, e.color), el("span", { class: "cal-time" }, timeOf(e)), el("span", { class: "cal-title" }, e.title),
      e.location ? el("span", { class: "muted" }, " · " + e.location) : null)));
  }

  // --- Terminkasten in der Tagesnotiz (V28) ---------------------------------------------------
  // Nur eine Anzeige. „Als Liste einfügen“ hängt die Termine unten an (Einzelsicherung, erst nach dem Klick).
  function dayBox(ctx, n, dayIso, after) {
    const { el, api, vpath } = ctx;
    const box = el("section", { class: "cal-box", hidden: true, "aria-label": "Termine" });
    api("GET", "/api/calendar/day?date=" + encodeURIComponent(dayIso)).then((d) => {
      if (d.status !== "ok" || !d.events.length) return;
      const status = el("span", { class: "status", role: "status" });
      box.hidden = false;
      box.replaceChildren(
        el("div", { class: "cal-head" }, el("b", {}, "Termine am " + longDate(dayIso)),
          el("button", { type: "button", class: "act-btn", title: "Termine als Liste „- HH:MM Titel“ unten in die Notiz schreiben (vorher gesichert)", onclick: async (ev) => {
            ev.target.disabled = true;
            try {
              const r = await api("POST", vpath("calendar/append?id=" + encodeURIComponent(n.id)), { date: dayIso, expected: n.fp });
              if (ctx.undoToast) ctx.undoToast("Termine eingefügt. Vorher gesichert.", r); else ctx.toast("Termine eingefügt.");
              if (after) after();
            } catch (e) { status.textContent = e.message; ev.target.disabled = false; }
          } }, "Als Liste einfügen")),
        eventList(el, d.events), status);
    }).catch(() => { /* ohne Kalender keine Anzeige */ });
    return box;
  }

  // --- Tagesansicht #/termine/<Datum> (⌘K ohne Tagesnotiz, V29) ---------------------------------
  async function dayPage(view, ctx, dayIso) {
    const { el, api } = ctx;
    ctx.setCrumbs(["Termine", longDate(dayIso)]);
    document.title = "Termine – The Brain 2.0";
    let d;
    try { d = await api("GET", "/api/calendar/day?date=" + encodeURIComponent(dayIso)); }
    catch (e) { view.replaceChildren(ctx.errorBox(e.message, false)); return; }
    view.replaceChildren(el("div", { class: "panel" },
      el("h1", {}, "Termine"),
      el("p", { class: "lead" }, longDate(dayIso)),
      d.status !== "ok" ? el("p", { class: "help" }, STATUS[d.status] || "")
        : d.events.length ? eventList(el, d.events) : el("p", { class: "help" }, "Keine Termine an diesem Tag."),
      ctx.shell ? el("div", { class: "row" }, el("button", { type: "button", class: "btn", onclick: () => ctx.shell.postMessage({ cmd: "openCalendar" }) }, "Im Kalender öffnen")) : null));
  }

  // --- Einstellungen → Kalender (V27) ---------------------------------------------------------
  async function settings(view, ctx) {
    const { el, api, errorBox, settingsTabs } = ctx;
    ctx.setCrumbs(["Einstellungen", "Kalender"]);
    document.title = "Kalender – The Brain 2.0";
    let s;
    try { s = await api("GET", "/api/calendar/settings"); } catch (e) { view.replaceChildren(errorBox(e.message, false)); return; }
    const status = el("div", { class: "status", role: "status" });
    const on = el("input", { type: "checkbox", checked: s.on ? true : null, disabled: s.status === "unavailable" ? true : null });
    const state = el("div", { class: "key-state" });
    const list = el("div", { class: "cal-choose" });
    function draw() {
      state.className = "key-state " + (s.status === "ok" && s.on ? "on" : "off");
      state.replaceChildren(window.TBOverview.icon(s.status === "ok" && s.on ? "check" : "dot"),
        el("span", {}, s.on || s.status === "unavailable" ? (STATUS[s.status] || s.status) : STATUS.off));
      const ids = new Set(s.ids || []);
      list.replaceChildren(...(s.calendars.length ? [
        el("p", { class: "help" }, "Angezeigt werden die angehakten Kalender. Keiner angehakt = alle."),
        ...s.calendars.map((c) => {
          const box = el("input", { type: "checkbox", checked: ids.has(c.id) ? true : null });
          box.addEventListener("change", () => {
            const next = s.calendars.filter((x) => (x.id === c.id ? box.checked : ids.has(x.id))).map((x) => x.id);
            save({ ids: next });
          });
          return el("label", { class: "check" }, box, dot(el, c.color), el("span", {}, c.title));
        })] : []));
    }
    async function save(body) {
      status.textContent = "Wird gespeichert …";
      try { s = await api("PUT", "/api/calendar/settings", body); draw(); status.textContent = "Gespeichert."; }
      catch (e) { status.textContent = e.message; }
    }
    on.addEventListener("change", () => save({ on: on.checked }));
    const ask = ctx.shell && s.status !== "unavailable" ? el("button", { type: "button", class: "btn", onclick: () => {
      status.textContent = "macOS fragt nach der Erlaubnis …";
      if (ctx.onCalendarAccess) ctx.onCalendarAccess(async (granted) => {
        status.textContent = granted ? "Zugriff erlaubt." : "Zugriff nicht erlaubt.";
        try { s = await api("GET", "/api/calendar/settings"); draw(); } catch (e) { /* bleibt */ }
      });
      ctx.shell.postMessage({ cmd: "calendarAccess" });
    } }, "Zugriff erlauben") : null;
    draw();
    view.replaceChildren(el("div", { class: "panel" },
      el("h1", {}, "Einstellungen"),
      settingsTabs("calendar"),
      el("p", { class: "lead" }, "The Brain zeigt deine Termine in der Tagesnotiz und in der Suche (⌘K). Es liest nur Titel, Zeit, Ort und Kalender, nie Teilnehmer oder Notizen, und ändert nichts im Kalender. Die Termine liegen nur im Arbeitsspeicher."),
      el("label", { class: "check" }, on, el("span", {}, "Kalender anzeigen")),
      state,
      ask ? el("div", { class: "row" }, ask) : null,
      el("h2", {}, "Kalender"),
      list,
      status));
  }

  window.TBCalendar = { dayBox, dayPage, settings, longDate, timeOf, STATUS };
})();
