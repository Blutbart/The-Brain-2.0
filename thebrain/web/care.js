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
    ["empty", "Leere Notizen", "Weniger als 20 Zeichen Text ohne Kopf. Gebrauchsdateien wie CLAUDE.md zählen nie."],
    ["thin", "Dünne Hauptseiten", "Wenig Text, aber viele Notizen verweisen hierher. Grenzen stellst du in den Einstellungen ein."],
    ["missing_pages", "Fehlende Seiten", "Mehrere Notizen verweisen auf eine Seite, die es nicht gibt (z. B. eine Person oder ein Gerät)."],
    ["sources", "Tote Quellenangaben", "Pfade im Quellen-Feld, die es im Tresor nicht (mehr) gibt."],
    ["flow", "Projektwissen nicht nachgeführt", "Die Statusdatei eines Projekts ist neuer als die Brain-Seiten dazu, oder es gibt keine."],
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

  // Stufe 8b (a): jeder Fund lässt sich ausblenden
  function hideBtn(ctx, kind, item) {
    if (!ctx.hideFinding || !item || !item.hide) return null;
    return ctx.el("button", { type: "button", class: "link-btn care-hide", title: "Diesen Fund nicht mehr zeigen (merkt sich die App, ändert nichts im Tresor)",
      onclick: async () => { await ctx.hideFinding(kind, item.hide); if (ctx.reload) ctx.reload(); } }, "Ausblenden");
  }
  const fmtDays = (n) => n === 1 ? "1 Tag" : n + " Tage";

  function rows(ctx, kind, data) {
    return baseRows(ctx, kind, data).map((li, i) => {
      const b = hideBtn(ctx, kind, (data.items || [])[i]);
      if (b && li) li.append(b);
      return li;
    });
  }

  function baseRows(ctx, kind, data) {
    const el = ctx.el;
    const items = data.items || [];
    if (kind === "thin") return items.map((n) => el("li", {}, noteLink(ctx, n, `${fmt(n.chars)} Zeichen · ${fmt(n.mentions)} Rückverweise`), commentLink(ctx, n)));
    if (kind === "missing_pages") {
      return items.map((g) => el("li", {}, el("b", {}, g.target), " ",
        el("span", { class: "help" }, `(${fmt(g.count)} Notizen verweisen darauf)`),
        el("ul", {}, g.notes.map((n) => el("li", {}, noteLink(ctx, n))))));
    }
    if (kind === "sources") return items.map((n) => el("li", {}, noteLink(ctx, n, "fehlt: " + n.source), commentLink(ctx, n)));
    if (kind === "flow") {
      return items.map((p) => el("li", {}, el("b", {}, p.title), " ",
        el("a", { href: ctx.noteHref(p.id), title: p.id }, "Statusdatei"), " ",
        el("span", { class: "help" }, p.kind === "no_page" ? "· keine Brain-Seite gefunden"
          : `· ${fmtDays(p.days)} neuer als die Brain-Seite`),
        p.pages.length ? el("ul", {}, p.pages.map((n) => el("li", {}, noteLink(ctx, n)))) : null));
    }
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
      el("p", { class: "help" }, off ? OFF_TEXT[kind] || "Aus: in den Einstellungen abgeschaltet." : help),
      markAll(ctx, kind, data),
      off ? el("a", { href: "#/einstellungen", class: "btn" }, "Einstellungen") :
        items.length ? el("ul", { class: "care-list" }, items) : el("p", { class: "help" }, "Keine."),
      more,
      data && data.hidden && ctx.unhideKind ? el("p", { class: "help" }, `${fmt(data.hidden)} ausgeblendet · `,
        el("button", { type: "button", class: "link-btn", onclick: async () => { await ctx.unhideKind(kind); if (ctx.reload) ctx.reload(); } }, "wieder zeigen")) : null);
  }
  const OFF_TEXT = {
    missing: "Aus: In den Einstellungen sind keine Pflichtfelder eingetragen.",
    sources: "Aus: In den Einstellungen ist kein Feld für Quellen eingetragen.",
    flow: "Aus: In den Einstellungen ist keine Statusdatei eingetragen.",
  };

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
      // Stufe 8b
      usage: el("input", { type: "text", value: (v.usage_files || []).join(", "), placeholder: "CLAUDE.md, AGENTS.md, STATUS.md" }),
      careExclude: el("textarea", { rows: "3", placeholder: "/30 Brain/raw/\nraw/" }),
      thinChars: el("input", { type: "number", min: "50", max: "5000", value: String(v.care_thin_chars || 400) }),
      thinMentions: el("input", { type: "number", min: "2", max: "100", value: String(v.care_thin_mentions || 5) }),
      missingMin: el("input", { type: "number", min: "2", max: "50", value: String(v.care_missing_min || 3) }),
      sources: el("input", { type: "text", value: v.care_sources_field === undefined ? "quellen" : v.care_sources_field, placeholder: "leer = aus" }),
      status: el("input", { type: "text", value: v.status_file === undefined ? "STATUS.md" : v.status_file, placeholder: "leer = aus" }),
      intake: el("input", { type: "text", value: v.intake_heading === undefined ? "Was ins Brain gehört" : v.intake_heading, placeholder: "leer = aus" }),
    };
    f.careExclude.value = (v.care_exclude || []).join("\n");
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
        el("small", {}, "5 bis 100.")),
      el("label", { class: "field" }, el("span", {}, "Gebrauchsdateien"), f.usage,
        el("small", {}, "Dateinamen mit Komma getrennt. Sie bleiben durchsuchbar, erscheinen aber nie in der Pflege und lassen sich über die Löschliste nicht löschen.")),
      el("label", { class: "field" }, el("span", {}, "Nur aus der Pflege ausblenden"), f.careExclude,
        el("small", {}, "Eine Regel je Zeile, Schreibweise wie bei den Ausschlüssen („/Ordner/“, „raw/“, „*.tmp.md“). Bleibt in Suche, Karte und Sicherung.")),
      el("div", { class: "row" },
        el("label", { class: "field" }, el("span", {}, "Dünne Seite: weniger als … Zeichen"), f.thinChars),
        el("label", { class: "field" }, el("span", {}, "… bei mindestens … Rückverweisen"), f.thinMentions)),
      el("label", { class: "field" }, el("span", {}, "Fehlende Seite ab … verweisenden Notizen"), f.missingMin),
      el("div", { class: "row" },
        el("label", { class: "field" }, el("span", {}, "Feld für Quellen"), f.sources),
        el("label", { class: "field" }, el("span", {}, "Statusdatei in Projektordnern"), f.status)),
      el("p", { class: "help" }, "Quellen: Pfade in diesem Kopf-Feld prüft die Pflege und der Leser macht sie anklickbar. Statusdatei: ist sie mehr als einen Tag neuer als die Brain-Seiten zum Projekt, meldet die Pflege das."),
      el("h2", { id: "aufnahme" }, "Aufnahmeregel"),
      el("label", { class: "field" }, el("span", {}, "Überschrift der Aufnahmeregel"), f.intake,
        el("small", {}, "Die App sucht einen Abschnitt mit dieser Überschrift in der nächstgelegenen CLAUDE.md oder AGENTS.md, zeigt ihn beim Erfassen und Einarbeiten und gibt ihn der KI mit. Leer = aus.")));
    function values() {
      return {
        care_required: f.required.value.split(",").map((x) => x.trim()).filter(Boolean),
        care_updated_field: f.updated.value, care_stale_months: parseInt(f.months.value, 10),
        care_conflict_word: f.word.value, comment_dir: f.comments.value, check_max: parseInt(f.checkMax.value, 10),
        usage_files: f.usage.value.split(",").map((x) => x.trim()).filter(Boolean),
        care_exclude: f.careExclude.value.split("\n").map((x) => x.trim()).filter(Boolean),
        care_thin_chars: parseInt(f.thinChars.value, 10), care_thin_mentions: parseInt(f.thinMentions.value, 10),
        care_missing_min: parseInt(f.missingMin.value, 10), care_sources_field: f.sources.value,
        status_file: f.status.value, intake_heading: f.intake.value,
      };
    }
    return { node, values };
  }

  window.TBCare = { page, conflicts, staleText, monthsBetween, settingsFields };
})();
