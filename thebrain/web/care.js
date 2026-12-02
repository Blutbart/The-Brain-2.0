/* The Brain 2.0 – Stufe 7: Seite „Pflege“ (Strukturprüfung ohne KI) und Sammelseite „Offene Widersprüche“.
   Die Prüfung liest nur und ändert nichts. Ohne Fremdbibliotheken, Texte nur über textContent (el). */
"use strict";

(function () {
  const fmt = (x) => Number(x || 0).toLocaleString("de-DE");

  // Volle Monate zwischen zwei Daten (JJJJ-MM-TT), nie negativ. „Heute“ kommt von außen.
  function monthsBetween(oldIso, today) {
    const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(oldIso || "");
    if (!m) return null;
    let n = (today.getFullYear() - Number(m[1])) * 12 + (today.getMonth() + 1 - Number(m[2]));
    if (today.getDate() < Number(m[3])) n -= 1;
    return Math.max(0, n);
  }
  // K6: „aktualisiert vor 14 Monaten“, wenn das Datum älter als die Frist ist; sonst null
  function staleText(n, today) {
    if (!n || !n.updated) return null;
    const months = monthsBetween(n.updated, today || new Date());
    if (months === null || months < (n.stale_months || 12)) return null;
    const y = Math.floor(months / 12);
    const span = months < 24 ? months + " Monaten" : y + " Jahren";
    return "aktualisiert vor " + span;
  }

  const LISTS = [
    ["conflicts", "Offene Widersprüche", "Abschnitte, deren Überschrift das Suchwort enthält. Leer oder „Keine“ zählt nicht."],
    ["duplicates", "Doppelte Titel", "Gleicher Titel (ohne Groß/Klein) in mehreren Notizen."],
    ["missing", "Kopf-Felder fehlen", "Pflichtfelder legst du in den Einstellungen fest."],
    ["stale", "Veraltet", "Datumsfeld älter als die Frist. Notizen ohne das Feld zählen nicht."],
    ["empty", "Leere Notizen", "Weniger als 20 Zeichen Text ohne Kopf."],
    ["broken", "Verweise ins Leere", "Verweise auf Notizen, die es nicht gibt."],
    ["ambiguous", "Mehrdeutige Verweise", "Der Name passt auf mehrere Notizen."],
    ["orphans", "Ohne Rückverweis", "Keine andere Notiz verweist hierher."],
  ];

  function noteLink(ctx, r, extra) {
    return [ctx.el("a", { href: ctx.noteHref(r.id), title: r.id }, r.title || r.id),
      extra ? ctx.el("span", { class: "help" }, " " + extra) : null];
  }
  function commentLink(ctx, r, line) {
    if (!ctx.commentHref) return null;
    return ctx.el("a", { class: "care-com", href: ctx.commentHref(r.id, line), title: "Kommentar zu dieser Stelle schreiben" }, "Kommentieren");
  }

  function rows(ctx, kind, data) {
    const el = ctx.el;
    const items = data.items || [];
    if (kind === "duplicates") {
      return items.map((g) => el("li", {}, el("b", {}, g.title), " ",
        el("span", { class: "help" }, `(${g.notes.length})`),
        el("ul", {}, g.notes.map((n) => el("li", {}, noteLink(ctx, n, n.id))))));
    }
    if (kind === "missing") return items.map((n) => el("li", {}, noteLink(ctx, n, "fehlt: " + n.missing.join(", ")), commentLink(ctx, n)));
    if (kind === "stale") return items.map((n) => el("li", {}, noteLink(ctx, n, `${window.TBPages ? window.TBPages.fmtDate(n.date) : n.date} · vor ${n.months} Monaten`), commentLink(ctx, n)));
    if (kind === "empty") return items.map((n) => el("li", {}, noteLink(ctx, n, n.chars + " Zeichen"), markBtn(ctx, n)));
    if (kind === "conflicts") return items.map((c) => conflictItem(ctx, c));
    if (kind === "broken") return items.map((r) => el("li", {}, noteLink(ctx, r, "→ " + r.target)));
    if (kind === "ambiguous") return items.map((r) => el("li", {}, noteLink(ctx, r, `→ ${r.target}: gewählt ${r.chosen}`)));
    if (kind === "orphans") return items.map((r) => el("li", {}, noteLink(ctx, r), markBtn(ctx, r)));
    return items.map((r) => el("li", {}, noteLink(ctx, r)));
  }

  // Stufe 8a (K1): Löschkandidaten vormerken. Gelöscht wird erst in der Löschliste nach Bestätigung.
  function markBtn(ctx, n) {
    if (!ctx.markIds) return null;
    const on = ctx.isTrashMarked(n.id);
    return ctx.el("button", { type: "button", class: "link-btn care-mark", disabled: on || null,
      title: "Zum Löschen vormerken (ändert nichts an der Notiz)",
      onclick: (e) => { ctx.markIds([n.id]); e.target.disabled = true; e.target.textContent = "Vorgemerkt"; } }, on ? "Vorgemerkt" : "Vormerken");
  }
  function markAll(ctx, kind, data) {
    if (!ctx.markIds || !data || data.off || !(data.items || []).length || (kind !== "empty" && kind !== "orphans")) return null;
    return ctx.el("button", { type: "button", class: "btn care-mark-all",
      title: "Alle Notizen dieser Liste zum Löschen vormerken. Gelöscht wird erst in der Löschliste.",
      onclick: () => { ctx.markIds(data.items.map((n) => n.id)); } }, "Alle vormerken");
  }

  function conflictItem(ctx, c) {
    const el = ctx.el;
    const jump = ctx.noteHref(c.id) + "?z=" + c.line;
    return el("li", { class: "care-conflict" },
      el("div", {}, el("a", { href: jump, title: "Zur Stelle springen" }, c.title), " · ",
        el("span", { class: "help" }, c.heading), commentLink(ctx, c, c.line)),
      c.items.length ? el("ul", {}, c.items.map((t) => el("li", {}, t))) : null);
  }

  function section(ctx, kind, title, help, data, open) {
    const el = ctx.el;
    const off = data && data.off;
    const count = off ? "aus" : fmt(data ? data.count : 0);
    const items = data ? rows(ctx, kind, data) : [];
    const more = data && data.count > items.length && !off
      ? el("p", { class: "help" }, `Die ersten ${fmt(items.length)} von ${fmt(data.count)}.`) : null;
    return el("details", { class: "care-sec", id: "care-" + kind, open: open || null },
      el("summary", {}, el("span", {}, title), el("span", { class: "chip" + (data && data.count && !off ? " warn" : "") }, count)),
      el("p", { class: "help" }, off ? "Aus: In den Einstellungen sind keine Pflichtfelder eingetragen." : help),
      markAll(ctx, kind, data),
      off ? el("a", { href: "#/einstellungen", class: "btn" }, "Einstellungen") :
        items.length ? el("ul", { class: "care-list" }, items) : el("p", { class: "help" }, "Keine."),
      more);
  }

  // --- Seite #/pflege -----------------------------------------------------------------
  async function page(view, ctx, open) {
    const el = ctx.el;
    ctx.setCrumbs(["Pflege"]);
    document.title = "Pflege – The Brain 2.0";
    let d;
    try { d = await ctx.api("GET", ctx.vpath("care")); }
    catch (e) { view.replaceChildren(ctx.errorBox(e.message, e.status === 409)); return; }
    const top = el("div", { class: "care-top" });
    view.replaceChildren(el("div", { class: "panel care" },
      el("h1", {}, "Pflege"),
      el("p", { class: "lead" }, "Was im Tresor aufgeräumt werden könnte. Die Prüfung liest nur und ändert nichts. Ändern läuft über Kommentare."),
      top,
      el("div", { class: "row" },
        el("a", { href: "#/pflege/widersprueche", class: "btn" }, `Sammelseite Widersprüche (${fmt(d.conflicts.count)})`),
        el("a", { href: "#/einstellungen", class: "btn" }, "Einstellungen der Pflege")),
      LISTS.map(([k, t, h]) => d[k] ? section(ctx, k, t, h, d[k], open === k) : null)));
    if (ctx.checkPanel) ctx.checkPanel(top);
    if (open) {
      const s = document.getElementById("care-" + open);
      if (s) s.scrollIntoView({ block: "start" });
    }
  }

  // --- Sammelseite #/pflege/widersprueche (V5) ----------------------------------------
  async function conflicts(view, ctx) {
    const el = ctx.el;
    ctx.setCrumbs(["Pflege", "Offene Widersprüche"]);
    document.title = "Offene Widersprüche – The Brain 2.0";
    let d;
    try { d = await ctx.api("GET", ctx.vpath("care/conflicts")); }
    catch (e) { view.replaceChildren(ctx.errorBox(e.message, e.status === 409)); return; }
    const more = d.count > d.items.length ? el("p", { class: "help" }, `Die ersten ${fmt(d.items.length)} von ${fmt(d.count)}.`) : null;
    view.replaceChildren(el("div", { class: "panel care" },
      el("h1", {}, "Offene Widersprüche"),
      el("p", { class: "lead" }, `${fmt(d.count)} Abschnitte, deren Überschrift „${d.word}“ enthält. Das Suchwort stellst du unter Einstellungen → Pflege ein.`),
      d.items.length ? el("ul", { class: "care-list wide" }, d.items.map((c) => conflictItem(ctx, c)))
        : el("p", { class: "help" }, "Keine offenen Widersprüche gefunden."),
      more,
      el("p", {}, el("a", { href: "#/pflege" }, "‹ Zur Seite Pflege"))));
  }

  // --- Einstellungen → Tresor → Pflege (V4) --------------------------------------------
  function settingsFields(el, v) {
    const f = {
      required: el("input", { type: "text", value: (v.care_required || []).join(", "), placeholder: "z. B. status, typ" }),
      updated: el("input", { type: "text", value: v.care_updated_field || "aktualisiert" }),
      months: el("input", { type: "number", min: "1", max: "60", value: String(v.care_stale_months || 12) }),
      word: el("input", { type: "text", value: v.care_conflict_word || "Widerspr" }),
      comments: el("input", { type: "text", value: v.comment_dir || "Kommentare" }),
      checkMax: el("input", { type: "number", min: "5", max: "100", value: String(v.check_max || 20) }),
    };
    const node = el("div", { class: "care-settings" },
      el("h2", { id: "pflege" }, "Pflege"),
      el("p", { class: "help" }, "Gilt für die Seite Pflege und die Kacheln im Überblick. Die Prüfung ändert nie etwas."),
      el("label", { class: "field" }, el("span", {}, "Pflichtfelder im Kopf"), f.required,
        el("small", {}, "Mit Komma getrennt. Leer = Prüfung aus.")),
      el("div", { class: "row" },
        el("label", { class: "field" }, el("span", {}, "Feld für „aktualisiert“"), f.updated),
        el("label", { class: "field" }, el("span", {}, "Veraltet nach (Monaten)"), f.months)),
      el("label", { class: "field" }, el("span", {}, "Suchwort für Widerspruchs-Abschnitte"), f.word,
        el("small", {}, "Teil der Überschrift, ohne Groß/Klein. „Widerspr“ findet „Offene Widersprüche“ und „widersprüchlich“.")),
      el("label", { class: "field" }, el("span", {}, "Ordner für Kommentare"), f.comments,
        el("small", {}, "Wird nicht eingelesen und beim ersten Kommentar angelegt.")),
      el("label", { class: "field" }, el("span", {}, "Höchstens so viele Notizen je KI-Prüfung"), f.checkMax,
        el("small", {}, "5 bis 100.")));
    function values() {
      return {
        care_required: f.required.value.split(",").map((x) => x.trim()).filter(Boolean),
        care_updated_field: f.updated.value, care_stale_months: parseInt(f.months.value, 10),
        care_conflict_word: f.word.value, comment_dir: f.comments.value, check_max: parseInt(f.checkMax.value, 10),
      };
    }
    return { node, values };
  }

  window.TBCare = { page, conflicts, staleText, monthsBetween, settingsFields };
})();
