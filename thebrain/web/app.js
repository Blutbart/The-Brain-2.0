/* The Brain 2.0 – Oberfläche. Ohne Fremdbibliotheken, ohne Build-Schritt. */
"use strict";

(function () {
  const $ = (id) => document.getElementById(id);
  const shell = window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.thebrain;
  const REINDEX_GAP_MS = 60 * 1000;

  const S = {
    vaults: [],
    active: "",
    ui: { active_vault: "", recent: {}, appearance: {}, overview_mode: "cloud" },
    tree: null,
    titles: new Map(),
    open: new Set(),
    current: null,
    lastReindex: 0,
    overview: null,      // laufender Überblick (Wolke/Schichten/Liste)
    pendingSetup: null,  // Pfad für die Einrichtung (Ordner gewählt oder hineingezogen)
    figureVersion: 0,
    avatarVersion: 0,
    sideOpen: { fav: true, recent: false },
    gen: {},             // Tresor -> zuletzt gesehener Einlese-Lauf (für automatisches Neu-Einlesen)
    busy: false,         // true, solange eine Planung bearbeitet wird: dann nichts von außen neu zeichnen
    counts: { review: 0, inbox: 0, paperless: 0, comments: 0 }, // Zahlen im Menü der Seitenleiste
    paperless: { enabled: false }, // Stufe 6: Paperless an? (nur der Schalter, nie Token oder Adresse)
    update: null,        // Hinweis auf neue Version (GitHub), vom Kern höchstens einmal am Tag geprüft
    entry: null,         // Eintrag-Feld der offenen Notiz (entry.js)
  };
  // Form der Wolke (state.py APPEARANCE["shape"]); auch die Auswahl oben in der Wolke nutzt diese Liste
  const CLOUD_SHAPES = [["ring", "Ring"], ["band", "Nebelband"], ["brain", "Gehirn"], ["constellation", "Sternbilder"]];
  const APPEARANCE_DEFAULT = { theme: "system", figure: "brain", glow: "orange", style: "nebula", motion: true, counts: false, random: false, reading: "medium", hidden: [], stars: "normal", shooting: true, today: true, satellites: true, shape: "ring" };
  const mqDark = window.matchMedia("(prefers-color-scheme: dark)");
  const mqReduce = window.matchMedia("(prefers-reduced-motion: reduce)");

  // --- Hilfen -----------------------------------------------------------------
  function el(tag, attrs, ...children) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === null || v === undefined || v === false) continue;
      if (k === "class") e.className = v;
      else if (k === "text") e.textContent = v;
      else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
      else e.setAttribute(k, v === true ? "" : v);
    }
    for (const c of children.flat()) {
      if (c === null || c === undefined || c === false) continue;
      e.append(c instanceof Node ? c : document.createTextNode(String(c)));
    }
    return e;
  }

  async function api(method, path, body) {
    const opts = { method, headers: {} };
    if (method !== "GET") opts.headers["X-TheBrain"] = "1";
    if (body !== undefined) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    let res;
    try {
      res = await fetch(path, opts);
    } catch (e) {
      throw new Error("Keine Verbindung zum Kern. Bitte die App neu starten.");
    }
    if (res.status === 401) throw new Error("Bitte über die App öffnen.");
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const err = new Error(data.error || "Unbekannter Fehler.");
      err.status = res.status;
      throw err;
    }
    return data;
  }

  const vpath = (sub) => "/api/v/" + encodeURIComponent(S.active) + "/" + sub;
  const noteHref = (id) => "#/n/" + id.split("/").map(encodeURIComponent).join("/");
  const basename = (id) => id.slice(id.lastIndexOf("/") + 1);
  const titleOf = (id) => S.titles.get(id) || basename(id);

  let toastTimer = 0;
  function toast(msg) {
    const t = $("tb-toast");
    t.textContent = msg;
    t.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { t.hidden = true; }, 2600);
  }

  // K5: „Übernommen · Zurücknehmen“, 5 Minuten lang (Uhr der Oberfläche). info: {backup, path, fp, comments?}
  let undoTimer = 0;
  function undoToast(msg, info, after) {
    let box = $("tb-undo");
    if (!box) { box = el("div", { id: "tb-undo", class: "undo-toast", role: "status" }); document.body.append(box); }
    clearTimeout(undoTimer);
    if (!info || !info.backup || !info.fp) { toast(msg); return; }
    const vid = S.active;
    const hide = () => { box.hidden = true; clearTimeout(undoTimer); };
    box.replaceChildren(el("span", {}, msg),
      el("button", { type: "button", class: "link-btn", onclick: async () => {
        hide();
        try {
          const r = await api("POST", "/api/v/" + encodeURIComponent(vid) + "/undo",
            { backup: info.backup, path: info.path, fp: info.fp, comments: info.done || info.comments || [] });
          toast(r.reopened && r.reopened.length ? "Zurückgenommen. Kommentare sind wieder offen." : "Zurückgenommen.");
          if (after) after(); else { S.current = null; route(); }
        } catch (e) { toast(e.message); }
      } }, "Zurücknehmen"),
      el("button", { type: "button", class: "act-btn", "aria-label": "Hinweis schließen", onclick: hide }, "✕"));
    box.hidden = false;
    undoTimer = setTimeout(hide, 5 * 60 * 1000);
  }

  // Text in die Zwischenablage. In der Hülle über NSPasteboard (zuverlässig), sonst über den Browser.
  async function copyText(text, what) {
    let ok = false;
    if (shell) {
      shell.postMessage({ cmd: "copy", text });
      ok = true;
    } else {
      try { await navigator.clipboard.writeText(text); ok = true; } catch (e) { ok = false; }
      if (!ok) {
        const ta = el("textarea", { class: "visually-hidden" });
        ta.value = text;
        document.body.append(ta);
        ta.select();
        try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
        ta.remove();
      }
    }
    toast(ok ? (what || "Text") + " kopiert." : "Kopieren hat nicht geklappt.");
  }

  function saveUi() {
    return api("PUT", "/api/state", S.ui).then((s) => { S.ui = s; }).catch(() => {});
  }

  // Umschalter aus einzeln klickbaren Feldern. options: [[wert, beschriftung], …]
  function segmented(options, value, onChange, cls, label) {
    const buttons = options.map(([v, text]) => el("button", {
      type: "button", "data-v": v, "aria-pressed": v === value ? "true" : "false",
      onclick: () => { set(v); onChange(v); },
    }, text));
    const node = el("div", { class: "seg" + (cls ? " " + cls : ""), role: "group", "aria-label": label || null }, buttons);
    function set(v) { buttons.forEach((b) => b.setAttribute("aria-pressed", b.dataset.v === v ? "true" : "false")); }
    return { node, set };
  }

  // --- Darstellung ----------------------------------------------------------------
  function appearance() {
    return Object.assign({}, APPEARANCE_DEFAULT, S.ui.appearance || {});
  }
  function isDark() {
    const t = appearance().theme;
    return t === "dark" || (t === "system" && mqDark.matches);
  }
  function motionOn() {
    return appearance().motion && !mqReduce.matches;
  }
  const figureUrl = () => "/api/figure?v=" + S.figureVersion;
  function applyAppearance() {
    const a = appearance();
    const root = document.documentElement;
    root.dataset.theme = a.theme;
    root.dataset.glow = a.glow;
    root.dataset.reading = a.reading;
    if (shell) shell.postMessage({ cmd: "setAppearance", theme: a.theme });
    if (S.overview) S.overview.appearanceChanged();
    drawEmblem();
    renderProfile();
  }
  // Ausdehnung der eigentlichen Figur (deutlich deckende Punkte), null wenn leer
  function emblemBounds(g, w, h) {
    const d = g.getImageData(0, 0, w, h).data;
    let x0 = w, y0 = h, x1 = -1, y1 = -1;
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        if (d[(y * w + x) * 4 + 3] > 90) {  // weichen Schein dahinter nicht mitzählen
          if (x < x0) x0 = x;
          if (x > x1) x1 = x;
          if (y < y0) y0 = y;
          y1 = y;
        }
      }
    }
    return x1 < 0 ? null : { x: x0, y: y0, w: x1 - x0 + 1, h: y1 - y0 + 1 };
  }
  // Die Figur ist Schmuck: ruhig oben in der Seitenleiste (nicht in der Wolke; die Mitte gehört dem Tresor)
  function drawEmblem() {
    const box = $("tb-emblem");
    if (!box) return;
    const a = appearance(), D = isDark();
    const ship = () => {
      const w = box.clientWidth || 200, h = box.clientHeight || 90, dpr = window.devicePixelRatio || 1;
      const cv = el("canvas", { class: "side-emblem-fig" });
      cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
      const name = a.figure === "custom" ? "brain" : a.figure;
      // Erst auf eine hohe Hilfsfläche zeichnen, Ausdehnung messen und dann ganz in den Kasten einpassen:
      // hohe Figuren (Reaper, Raumschiff) ragen sonst oben oder unten heraus
      const off = document.createElement("canvas");
      off.width = cv.width; off.height = cv.height * 3;
      const og = off.getContext("2d");
      og.setTransform(dpr, 0, 0, dpr, 0, 0);
      window.TBFigures.drawBox(name, og, w / 2, h * 1.5, Math.min(w * 0.62, h * 1.25), 2, D, a.glow, false);
      const fit = emblemBounds(og, off.width, off.height);
      const g = cv.getContext("2d");
      if (fit) {
        const pad = 2 * dpr;
        const sc = Math.min(1, (cv.height - 2 * pad) / fit.h, (cv.width - 2 * pad) / fit.w);
        // ganze Hilfsfläche verkleinert übertragen (der weiche Schein darf über den Rand auslaufen)
        const dx = cv.width / 2 - (fit.x + fit.w / 2) * sc, dy = cv.height / 2 - (fit.y + fit.h / 2) * sc;
        g.drawImage(off, dx, dy, off.width * sc, off.height * sc);
      }
      box.replaceChildren(cv);
    };
    if (a.figure === "custom") {
      const im = el("img", { class: "side-emblem-fig", alt: "" });
      im.addEventListener("error", ship);
      im.src = figureUrl();
      box.replaceChildren(im);
    } else {
      ship();
    }
  }
  // macOS oder die Hülle hat Hell/Dunkel umgestellt. Bei „System“ kommt das erst nach der Nachricht an die
  // Hülle an, deshalb hier alles neu zeichnen, was vom Schema abhängt (sonst bleibt die Figur im alten Licht).
  function schemeChanged() {
    drawEmblem();
    if (S.overview) S.overview.appearanceChanged();
    if (S.previews) S.previews();
  }
  // Profil unten links: eigenes Bild (Avatar) oder Anfangsbuchstabe, Klick öffnet die Einstellungen (dort auch Profil & Darstellung)
  const avatarUrl = () => "/api/avatar?v=" + S.avatarVersion;
  function avatarNode(cls) {
    const p = S.ui.profile || {};
    const letter = el("span", { class: cls + " avatar-letter", "aria-hidden": "true" },
      (p.name || "").trim().charAt(0).toUpperCase() || "◎");
    if (!p.avatar) return letter;
    const im = el("img", { class: cls, alt: "" });
    im.addEventListener("error", () => im.replaceWith(letter));
    im.src = avatarUrl();
    return im;
  }
  function renderProfile() {
    const btn = $("tb-profile");
    if (!btn) return;
    const p = S.ui.profile || {};
    const upd = S.update && S.update.available;
    btn.replaceChildren(el("span", { class: "profile-av-wrap" }, avatarNode("profile-avatar"),
      upd ? el("span", { class: "update-dot", title: "Neue Version " + S.update.version + " verfügbar" }) : null),
      el("span", { class: "profile-text" }, el("b", {}, p.name || "Profil"),
        el("small", {}, upd ? "Neue Version " + S.update.version : "Einstellungen")));
    const help = $("tb-help");
    if (help && !help.firstChild) help.append(sideIcon("help"));
  }
  function setAppearance(changes) {
    S.ui.appearance = Object.assign(appearance(), changes);
    applyAppearance();
    saveUi();
  }

  // --- Tresore und Baum ---------------------------------------------------------
  async function loadVaults() {
    S.vaults = await api("GET", "/api/vaults");
    const ids = S.vaults.map((v) => v.id);
    if (!ids.includes(S.active)) S.active = ids.includes(S.ui.active_vault) ? S.ui.active_vault : (ids[0] || "");
    renderVaultPicker();
  }

  function renderVaultPicker() {
    const sel = $("tb-vault");
    sel.replaceChildren(
      ...S.vaults.map((v) => el("option", { value: v.id, selected: v.id === S.active }, v.name)),
      el("option", { value: "__add" }, "Tresor hinzufügen …"),
    );
  }

  async function loadTree() {
    S.tree = null;
    S.titles.clear();
    if (S.openFor !== S.active) {  // anderer Tresor: dessen gemerkte aufgeklappte Ordner
      S.open = new Set((S.ui.open_folders && S.ui.open_folders[S.active]) || []);
      S.openFor = S.active;
    }
    if (!S.active) { renderTree(); return; }
    try {
      S.tree = await api("GET", vpath("tree"));
      (function walk(n) {
        n.notes.forEach((x) => S.titles.set(x.id, x.title));
        n.folders.forEach(walk);
      })(S.tree);
    } catch (e) {
      S.tree = null;
    }
    S.counts.inbox = (S.tree && S.tree.inbox_count) || 0;
    renderTree();
    renderQuick();
    refreshCounts();
  }

  // --- Seitenleiste: Schnellzugriffe, Favoriten, Zuletzt geöffnet ------------------------
  function favorites() { return (S.ui.favorites && S.ui.favorites[S.active]) || []; }
  function isFavorite(id) { return favorites().includes(id); }
  function toggleFavorite(id) {
    if (!S.ui.favorites) S.ui.favorites = {};
    const list = favorites().filter((x) => x !== id);
    if (list.length === favorites().length) list.unshift(id);
    S.ui.favorites[S.active] = list;
    saveUi();
    renderSideLists();
    return list.includes(id);
  }

  // Stufe 8a: „Zum Löschen vormerken“ wie Favoriten, nur in den App-Daten (ui-state.json). Die Notiz bleibt unverändert.
  function trashMarks() { return (S.ui.trash_marks && S.ui.trash_marks[S.active]) || []; }
  function isTrashMarked(id) { return trashMarks().includes(id); }
  function setTrashMarks(list) {
    if (!S.ui.trash_marks) S.ui.trash_marks = {};
    S.ui.trash_marks[S.active] = list;
    saveUi();
    renderSideLists();
    renderTree();
    if (S.overview && S.overview.marksChanged) S.overview.marksChanged();
  }
  function toggleTrashMark(id) {
    const list = trashMarks().filter((x) => x !== id);
    if (list.length === trashMarks().length) list.unshift(id);
    setTrashMarks(list);
    const on = list.includes(id);
    toast(on ? `„${titleOf(id)}“ zum Löschen vorgemerkt.` : "Vormerkung aufgehoben.");
    if (S.current && S.current.id === id) markNoteHead(id);
    return on;
  }
  function markIds(ids) {  // K1: mehrere auf einmal vormerken
    const list = trashMarks().slice();
    let added = 0;
    for (const id of ids) if (!list.includes(id)) { list.push(id); added++; }
    setTrashMarks(list);
    toast(added ? `${added} zum Löschen vorgemerkt.` : "Schon alle vorgemerkt.");
  }
  function unmarkIds(ids) {
    const drop = new Set(ids);
    setTrashMarks(trashMarks().filter((x) => !drop.has(x)));
  }
  // Knopf und Band im Notizkopf an die Vormerkung anpassen
  function markNoteHead(id) {
    const on = isTrashMarked(id);
    const b = document.querySelector(".note-act.trash-mark");
    if (b) { b.setAttribute("aria-pressed", on ? "true" : "false"); b.lastChild.textContent = on ? "Vorgemerkt" : "Löschen vormerken"; }
    const band = document.querySelector(".trash-band");
    if (band) band.hidden = !on;
  }
  // Kleines Menü per Rechtsklick auf eine Notiz in der Seitenleiste
  function noteMenu(ev, id) {
    ev.preventDefault();
    closeNoteMenu();
    const item = (label, fn) => el("button", { type: "button", role: "menuitem", onclick: () => { closeNoteMenu(); fn(); } }, label);
    const m = el("div", { class: "ctx-menu", role: "menu", id: "tb-ctx" },
      item(isTrashMarked(id) ? "Vormerkung aufheben" : "Zum Löschen vormerken", () => toggleTrashMark(id)),
      item(isFavorite(id) ? "Kein Favorit mehr" : "Als Favorit", () => toggleFavorite(id)),
      item("Öffnen", () => { location.hash = noteHref(id); }));
    m.style.left = Math.min(ev.clientX, window.innerWidth - 220) + "px";
    m.style.top = Math.min(ev.clientY, window.innerHeight - 120) + "px";
    document.body.append(m);
    setTimeout(() => document.addEventListener("click", closeNoteMenu, { once: true }), 0);
  }
  function closeNoteMenu() { const m = $("tb-ctx"); if (m) m.remove(); }

  function randomNote() {
    const ids = [...S.titles.keys()];
    if (!ids.length) { toast("Keine Notizen."); return; }
    let id = ids[Math.floor(Math.random() * ids.length)];
    if (ids.length > 1 && S.current && id === S.current.id) id = ids[(ids.indexOf(id) + 1) % ids.length];
    location.hash = noteHref(id);
  }

  function renderQuick() {
    const box = $("tb-quick");
    if (!box) return;
    const r = parseHash();
    const btn = (ic, label, title, onclick, active, count, wide) => el("button", {
      type: "button", class: "quick-btn q-" + ic + (active ? " active" : "") + (wide ? " wide" : ""), title, onclick,
    }, sideIcon(ic), el("span", {}, label), count ? el("span", { class: "q-count" }, String(count)) : null);
    const hidden = new Set(appearance().hidden || []);
    const show = (key, b) => hidden.has(key) ? null : b;
    box.replaceChildren(...[
      show("capture", btn("plus", "Erfassen", "Text oder Screenshot in den Posteingang (⌥⌘J). Zahl: Notizen im Posteingang", () => { location.hash = "#/erfassen"; }, r.view === "capture", S.counts.inbox)),
      show("daily", btn("day", "Tagesnotiz", "Notiz für heute anlegen oder öffnen (⌘D)", dailyNote)),
      show("review", btn("bell", "Wiedervorlage", "Übersicht der Notizen mit Wiedervorlage. Das Datum setzt du in der Notiz über den Knopf „Wiedervorlage“.", () => { location.hash = "#/wiedervorlage"; }, r.view === "review", S.counts.review, true)),
      show("plans", btn("plan", "Vorplanung", "Vorhaben planen und Prompt erzeugen (⇧⌘P)", () => { location.hash = "#/vorplanung"; }, r.view === "plans" || r.view === "plan" || r.view === "prompt")),
      show("tasks", btn("task", "Aufgaben", "Alle offenen „- [ ]“ im Tresor", () => { location.hash = "#/aufgaben"; }, r.view === "tasks")),
      show("recent", btn("history", "Geändert", "Zuletzt geänderte Notizen", () => { location.hash = "#/zuletzt"; }, r.view === "recent")),
      show("orphans", btn("orphan", "Waisen", "Notizen ohne Verweis darauf", () => { location.hash = "#/waisen"; }, r.view === "orphans")),
      show("comments", btn("comment", "Kommentare", "Alle Kommentare des Tresors. Zahl: offene Kommentare", () => { location.hash = "#/kommentare"; }, r.view === "comments", S.counts.comments, true)),
      show("care", btn("care", "Pflege", "Strukturprüfung: doppelte Titel, Kopf-Felder, veraltet, Widersprüche (nur lesen)", () => { location.hash = "#/pflege"; }, r.view === "care" || r.view === "conflicts")),
      show("backups", btn("shield", "Sicherungen", "Stände vor Änderungen durch Claude Code, Vorher/Nachher", () => { location.hash = "#/sicherungen"; }, r.view === "backups")),
      S.paperless.enabled ? show("paperless", btn("paper", "Paperless", "Dokumente aus Paperless suchen und ansehen (nur lesen). Zahl: Posteingang in Paperless", () => { location.hash = "#/paperless"; }, r.view === "paperless" || r.view === "paperlessDoc", S.counts.paperless)) : null,
      appearance().random ? btn("dice", "Zufällig", "Zufällige Notiz öffnen (⇧⌘R)", randomNote) : null,
    ].filter(Boolean));
  }

  function renderSideLists() {
    const box = $("tb-lists");
    if (!box) return;
    const cur = S.current && S.current.id;
    const item = (id) => el("li", {}, el("a", {
      class: "t-row" + (id === cur ? " current" : ""), href: noteHref(id), title: id,
    }, el("span", { class: "t-label" }, titleOf(id))));
    const section = (key, ic, title, ids, emptyText) => {
      const open = S.sideOpen[key] !== false;
      const d = el("details", { class: "side-list side-" + key, open: open || null },
        el("summary", {}, sideIcon(ic), el("span", {}, title), el("span", { class: "t-count" }, String(ids.length))),
        ids.length ? el("ul", {}, ids.map(item)) : el("p", { class: "help t-row" }, emptyText));
      d.addEventListener("toggle", () => { S.sideOpen[key] = d.open; });
      return d;
    };
    const favs = favorites().filter((id) => S.titles.has(id));
    const recent = (S.ui.recent[S.active] || []).filter((id) => S.titles.has(id)).slice(0, 8);
    const marks = trashMarks().filter((id) => S.titles.has(id));
    let trash = null;
    if (marks.length) {  // nur, wenn etwas vorgemerkt ist (V7)
      trash = section("trash", "trash", "Zum Löschen", marks.slice(0, 3), "");  // kurz halten, damit der Baum Platz behält
      trash.classList.add("side-trash");
      trash.append(el("a", { class: "t-row side-more", href: "#/loeschen" }, "Löschliste öffnen …"));
    }
    box.replaceChildren(...[
      section("fav", "star", "Favoriten", favs, "Stern an einer Notiz setzen."),
      trash,
      section("recent", "clock", "Zuletzt geöffnet", recent, "Noch nichts geöffnet.")].filter(Boolean));
  }

  // Aufgeklappte Ordner je Tresor merken (gesammelt, damit schnelles Klicken nicht jedes Mal speichert)
  let openTimer = 0;
  function rememberOpen() {
    if (!S.active) return;
    if (!S.ui.open_folders) S.ui.open_folders = {};
    S.ui.open_folders[S.active] = [...S.open];
    clearTimeout(openTimer);
    openTimer = setTimeout(saveUi, 400);
  }
  function allFolderPaths(node, out) {
    node.folders.forEach((f) => { out.push(f.path); allFolderPaths(f, out); });
    return out;
  }
  function setAllFolders(open) {
    S.open = new Set(open && S.tree ? allFolderPaths(S.tree, []) : []);
    rememberOpen();
    renderTree();
  }
  function sideIcon(name) { return window.TBOverview.icon(name); }
  function renderTreeTools() {
    const box = $("tb-tree-tools");
    if (!box) return;
    const tool = (ic, label, onclick) => el("button", { type: "button", class: "tree-tool", title: label, "aria-label": label, onclick },
      sideIcon(ic));
    box.replaceChildren(
      tool("collapse", "Alles einklappen", () => setAllFolders(false)),
      tool("expand", "Alles ausklappen", () => setAllFolders(true)));
    box.hidden = !S.tree;
  }

  function countNotes(f) {
    return f.notes.length + f.folders.reduce((a, x) => a + countNotes(x), 0);
  }

  function renderTree() {
    renderSideLists();
    renderTreeTools();
    const box = $("tb-tree");
    if (!S.tree) {
      box.replaceChildren(el("p", { class: "help t-row" }, S.active ? "Noch nicht eingelesen." : ""));
      return;
    }
    const cur = S.current && S.current.id;
    const marked = new Set(trashMarks());
    function folder(f) {
      const li = el("li", { class: S.open.has(f.path) ? "open" : "" });
      const btn = el("button", {
        type: "button", class: "t-row t-folder", "aria-expanded": S.open.has(f.path) ? "true" : "false",
        onclick: () => {
          if (S.open.has(f.path)) S.open.delete(f.path); else S.open.add(f.path);
          rememberOpen();
          renderTree();
        },
      }, el("span", { class: "t-caret", "aria-hidden": "true" }, "›"), el("span", { class: "t-label" }, f.name),
        el("span", { class: "t-count" }, String(countNotes(f))));
      li.append(btn);
      if (S.open.has(f.path)) li.append(list(f));
      return li;
    }
    function list(node) {
      return el("ul", {},
        node.folders.map(folder),
        node.notes.map((n) => el("li", {}, el("a", {
          class: "t-row" + (n.id === cur ? " current" : "") + (marked.has(n.id) ? " marked" : ""), href: noteHref(n.id),
          title: marked.has(n.id) ? n.id + " · zum Löschen vorgemerkt" : n.id,
          "aria-current": n.id === cur ? "page" : null, oncontextmenu: (ev) => noteMenu(ev, n.id),
        }, el("span", { class: "t-label" }, n.title)))));
    }
    box.replaceChildren(list(S.tree));
    const c = box.querySelector(".current");
    if (c) c.scrollIntoView({ block: "nearest" });
  }

  function expandTo(id) {
    const parts = id.split("/");
    const before = S.open.size;
    for (let i = 1; i < parts.length; i++) S.open.add(parts.slice(0, i).join("/"));
    if (S.open.size !== before) rememberOpen();
  }

  // --- Navigation -------------------------------------------------------------
  function parseHash() {
    const h = location.hash || "#/";
    if (h.startsWith("#/n/")) {
      const rest = h.slice(4);
      const q = rest.indexOf("?");
      const raw = q >= 0 ? rest.slice(0, q) : rest;
      const params = new URLSearchParams(q >= 0 ? rest.slice(q + 1) : "");
      let id;
      try { id = raw.split("/").map(decodeURIComponent).join("/"); } catch (e) { id = raw; }
      return { view: "note", id, anchor: params.get("a") || "", find: params.get("f") || "", line: parseInt(params.get("z") || "0", 10) || 0,
        comment: params.has("k") ? (parseInt(params.get("k") || "0", 10) || 0) : null };
    }
    if (h.startsWith("#/einstellungen/darstellung")) return { view: "appearance" };
    if (h.startsWith("#/einstellungen/prompt")) return { view: "promptSettings" };
    if (h.startsWith("#/einstellungen/claude")) return { view: "claudeSettings" };
    if (h.startsWith("#/einstellungen/paperless")) return { view: "paperlessSettings" };
    if (h.startsWith("#/einstellungen/kalender")) return { view: "calendarSettings" };
    if (/^#\/termine\/\d{4}-\d{2}-\d{2}$/.test(h)) return { view: "calendarDay", date: h.slice("#/termine/".length) };
    if (h.startsWith("#/einstellungen")) return { view: "settings" };
    if (h.startsWith("#/einrichtungs-prompt")) return { view: "setupPrompt" };
    if (h.startsWith("#/einrichtung/assistent")) return { view: "wizard" };
    if (h.startsWith("#/einrichtung")) return { view: "setup" };
    if (h.startsWith("#/hilfe")) return { view: "help", section: h.startsWith("#/hilfe/") ? h.slice("#/hilfe/".length) : "" };
    if (h.startsWith("#/waisen")) return { view: "orphans" };
    if (h.startsWith("#/pflege/widersprueche")) return { view: "conflicts" };
    if (h.startsWith("#/pruefung/")) {
      const raw = h.slice("#/pruefung/".length);
      let id;
      try { id = decodeURIComponent(raw); } catch (e) { id = raw; }
      return { view: "checkReport", id };
    }
    if (h.startsWith("#/kommentare")) {
      const qi = h.indexOf("?");
      return { view: "comments", status: qi >= 0 ? (new URLSearchParams(h.slice(qi + 1)).get("s") || "") : "" };
    }
    if (h.startsWith("#/pflege")) {
      const qi = h.indexOf("?");
      return { view: "care", open: qi >= 0 ? (new URLSearchParams(h.slice(qi + 1)).get("l") || "") : "" };
    }
    if (h.startsWith("#/wiedervorlage")) return { view: "review" };
    if (h.startsWith("#/aufgaben")) return { view: "tasks" };
    if (h.startsWith("#/zuletzt")) return { view: "recent" };
    if (h.startsWith("#/loeschen")) return { view: "trash" };
    if (h.startsWith("#/sicherungen")) {
      const rest = h.slice("#/sicherungen".length).replace(/^\//, "");
      let id = "";
      try { id = decodeURIComponent(rest); } catch (e) { id = rest; }
      return { view: "backups", id };
    }
    if (h.startsWith("#/erfassen")) return { view: "capture", mini: h.includes("klein") };
    if (h.startsWith("#/laeufe")) return { view: "runs" };
    if (h.startsWith("#/paperless")) {
      const rest = h.slice("#/paperless".length);
      const m = /^\/(\d{1,12})/.exec(rest);
      if (m) return { view: "paperlessDoc", id: m[1] };
      const qi = rest.indexOf("?");
      return { view: "paperless", q: qi >= 0 ? (new URLSearchParams(rest.slice(qi + 1)).get("q") || "") : "" };
    }
    if (h.startsWith("#/lauf/")) {
      const raw = h.slice("#/lauf/".length);
      let id;
      try { id = decodeURIComponent(raw); } catch (e) { id = raw; }
      return { view: "run", id };
    }
    if (h.startsWith("#/vorplanung/")) {
      const parts = h.slice("#/vorplanung/".length).split("/");
      let id;
      try { id = decodeURIComponent(parts[0]); } catch (e) { id = parts[0]; }
      const sub = parts[1] || "";
      return { view: sub === "prompt" ? "prompt" : sub === "projekt" ? "project" : "plan", id };
    }
    if (h.startsWith("#/vorplanung")) return { view: "plans" };
    return { view: "home" };
  }

  // Einfügen (⌘V) gehört der jeweiligen Seite; beim Seitenwechsel wird es abgemeldet.
  let pageCleanup = [];
  function onPage(target, type, fn) {
    target.addEventListener(type, fn);
    pageCleanup.push(() => target.removeEventListener(type, fn));
  }
  // Aufräumen beim Verlassen der Seite (z. B. Abfrage-Zeitgeber)
  function onLeave(fn) { pageCleanup.push(fn); }

  async function route() {
    const r = parseHash();
    if (S.entry && !(r.view === "note" && S.current && S.current.id === r.id)) { S.entry.close(); S.entry = null; }
    if (S.comments && !(r.view === "note" && S.current && S.current.id === r.id)) { S.comments.dispose(); S.comments = null; }
    pageCleanup.forEach((f) => f());
    pageCleanup = [];
    S.busy = false;
    document.documentElement.classList.toggle("mini", r.view === "capture" && !!r.mini);
    renderQuick();
    renderModeNav(r);
    setOutline([]);
    document.querySelectorAll(".side-link").forEach((a) => {
      a.classList.toggle("active", (a.id === "tb-help" && r.view === "help") ||
        (a.id === "tb-profile" && (r.view === "appearance" || r.view === "settings" || r.view === "promptSettings" || r.view === "claudeSettings" || r.view === "paperlessSettings" || r.view === "calendarSettings")));
    });
    if (r.view !== "home") stopOverview();
    S.onFolderPicked = null;
    S.previews = null;
    if (!S.vaults.length && r.view !== "setup" && r.view !== "wizard" && r.view !== "help") { location.replace("#/einrichtung"); return; }
    if (r.view === "note") {
      if (S.current && S.current.id === r.id) {
        scrollToAnchor(r.anchor); scrollToLine(r.line); if (r.find) openFind(r.find);
        if (r.comment !== null && S.comments) S.comments.add(null, r.comment);
        return;
      }
      return showNote(r.id, r.anchor, r.find, r.line, r.comment);
    }
    S.current = null;
    renderTree();
    if (r.view === "help") return showHelp(r.section);
    if (r.view === "orphans") return showOrphans();
    if (r.view === "care" || r.view === "conflicts" || r.view === "checkReport") return showCare(r);
    if (r.view === "comments") { setView(el("p", { class: "help" }, "Wird geladen …")); return window.TBComments.page($("tb-view"), commentsCtx(), r.status); }
    if (r.view === "backups") return showPage("backups", r.id);
    if (r.view === "review") return showPage("review");
    if (r.view === "tasks") return showPage("tasks");
    if (r.view === "recent") return showPage("recent");
    if (r.view === "trash") return showPage("trashList");
    if (r.view === "capture") return showCapture(r.mini);
    if (r.view === "run" || r.view === "runs") return showRun(r);
    if (r.view === "paperless" || r.view === "paperlessDoc") {
      setView(el("p", { class: "help" }, "Wird geladen …"));
      return r.view === "paperless" ? window.TBPaperless.page($("tb-view"), paperlessCtx(), r.q)
        : window.TBPaperless.doc($("tb-view"), paperlessCtx(), r.id);
    }
    if (r.view === "plans" || r.view === "plan" || r.view === "prompt" || r.view === "project") return showPlanner(r);
    if (r.view === "settings") return showSettings();
    if (r.view === "appearance") return showAppearance();
    if (r.view === "promptSettings") return showPlanner(r);
    if (r.view === "claudeSettings") { setView(el("p", { class: "help" }, "Wird geladen …")); return window.TBEntry.settings($("tb-view"), entryCtx()); }
    if (r.view === "paperlessSettings") { setView(el("p", { class: "help" }, "Wird geladen …")); return window.TBPaperless.settings($("tb-view"), paperlessCtx()); }
    if (r.view === "calendarSettings") { setView(el("p", { class: "help" }, "Wird geladen …")); return window.TBCalendar.settings($("tb-view"), calendarCtx()); }
    if (r.view === "calendarDay") { setView(el("p", { class: "help" }, "Wird geladen …")); return window.TBCalendar.dayPage($("tb-view"), calendarCtx(), r.date); }
    if (r.view === "setup") return showSetup();
    if (r.view === "wizard") return showWizard();
    if (r.view === "setupPrompt") return window.TBSetup.promptPage($("tb-view"), pagesCtx());
    return showHome();
  }

  function setView(...nodes) {
    const v = $("tb-view");
    setFull(false);
    v.replaceChildren(...nodes);
    $("tb-scroller").scrollTop = 0;
  }

  // Der Überblick füllt den ganzen Bereich unter der Kopfzeile, ohne Rand und ohne Scrollen
  function setFull(on) {
    $("tb-scroller").classList.toggle("full", on);
    $("tb-view").classList.toggle("full", on);
  }

  function setCrumbs(parts) {
    const box = $("tb-crumbs");
    box.replaceChildren(...parts.map((p) => el("li", { title: typeof p === "string" ? p : null }, p)));
    box.title = parts.every((p) => typeof p === "string") ? parts.join(" / ") : "";
  }

  function errorBox(msg, withReindex) {
    return el("div", { class: "error-box" }, el("p", {}, msg), withReindex ? el("button", {
      type: "button", class: "btn", onclick: () => reindex(true),
    }, "Neu einlesen") : null);
  }

  // --- Notiz ------------------------------------------------------------------
  async function showNote(id, anchor, find, line, comment) {
    let n;
    try {
      n = await api("GET", vpath("note?id=" + encodeURIComponent(id)));
    } catch (e) {
      S.current = null;
      setCrumbs([basename(id)]);
      setView(errorBox(e.message, e.status === 404 || e.status === 409));
      return;
    }
    S.current = n;
    expandTo(n.id);
    renderTree();
    setCrumbs([...(n.folder ? n.folder.split("/") : []), n.title]);
    document.title = n.title + " – The Brain 2.0";

    const fmt = (x) => x.toLocaleString("de-DE");
    const star = el("button", {
      type: "button", class: "note-act star", "aria-pressed": isFavorite(n.id) ? "true" : "false",
      title: "Favorit", onclick: () => {
        const on = toggleFavorite(n.id);
        star.setAttribute("aria-pressed", on ? "true" : "false");
        star.textContent = on ? "★ Favorit" : "☆ Favorit";
      },
    }, isFavorite(n.id) ? "★ Favorit" : "☆ Favorit");
    const marked = isTrashMarked(n.id);
    const trashBtn = el("button", {
      type: "button", class: "note-act trash-mark", "aria-pressed": marked ? "true" : "false",
      title: "Zum Löschen vormerken (⌥⌘⌫). Ändert die Notiz nicht; gelöscht wird erst in der Löschliste nach Bestätigung.",
      onclick: () => toggleTrashMark(n.id),
    }, sideIcon("trash"), el("span", {}, marked ? "Vorgemerkt" : "Löschen vormerken"));
    const trashBand = el("div", { class: "trash-band", hidden: !marked || null },
      sideIcon("trash"), el("span", {}, "Zum Löschen vorgemerkt"), " · ",
      el("button", { type: "button", class: "hint-btn", onclick: () => toggleTrashMark(n.id) }, "Aufheben"), " · ",
      el("a", { href: "#/loeschen" }, "Löschliste"));
    const actions = el("div", { class: "note-actions" },
      el("span", { class: "note-read", title: "bei 200 Wörtern pro Minute" },
        `${fmt(n.words)} Wörter · ${n.minutes} Min. Lesezeit`),
      star,
      trashBtn,
      reviewControl(n),
      el("button", { type: "button", class: "note-act", onclick: () => copyText(n.abs_path, "Pfad") }, "Pfad kopieren"),
      el("button", { type: "button", class: "note-act", onclick: () => copyText(n.link, "Verweis " + n.link) }, "Verweis kopieren"),
      el("button", { type: "button", class: "note-act", onclick: async () => {
        try { await api("POST", vpath("reveal?id=" + encodeURIComponent(n.id))); } catch (e) { toast(e.message); }
      } }, "Im Finder zeigen"),
      el("button", { type: "button", class: "note-act", title: "Im Standardprogramm für Markdown öffnen (⌥⌘E)", onclick: openInEditor }, "Im Editor öffnen"),
      el("button", { type: "button", class: "note-act entry-btn", title: "Eintrag schreiben und mit KI einarbeiten oder unten anhängen (⇧⌘E)", onclick: () => openEntry() }, "＋ Eintrag"));
    // Stufe 7: KI-Prüfung nur dieser Notiz (V18), mit Schätzung vor dem Start
    const checkBox = el("div", { class: "confirm check-confirm", hidden: true });
    actions.append(el("button", { type: "button", class: "note-act", title: "Diese Notiz mit verwandten Notizen auf Widersprüche prüfen lassen (ändert nichts)",
      onclick: () => window.TBCheck.confirmStart(careCtx(), checkBox, { note: n.id }) }, "Auf Widersprüche prüfen"));
    const content = el("div", { class: "content" });
    // Stufe 7 (K9): Termine des Tages über der Tagesnotiz (nur Anzeige)
    const calBox = n.daily && window.TBCalendar
      ? window.TBCalendar.dayBox(calendarCtx(), n, basename(n.path).slice(0, 10), () => { S.current = null; showNote(n.id); }) : null;
    // Stufe 7: Kommentare (markieren → Kommentieren). Schreibt nur in die Kommentar-Datei, nie in die Notiz.
    if (S.comments) S.comments.dispose();
    S.comments = window.TBComments.forNote(commentsCtx(), n, content);
    actions.append(S.comments.addBtn, S.comments.count);
    // Eintrag-Feld (Stufe 6): KI schlägt nur Einfügungen vor, geschrieben wird erst nach „Übernehmen“
    S.entry = window.TBEntry.panel(entryCtx(), n, () => { S.current = null; showNote(n.id); });
    if (S.prefill && S.prefill.target === n.id) {
      const pre = S.prefill;
      S.prefill = null;
      setTimeout(() => { S.entry.open(pre.text); S.entry.node.scrollIntoView({ block: "nearest" }); }, 0);
    }
    // K7: Notiz im Posteingang → bis zu drei passende Zielnotizen, Eintrag dort vorausgefüllt
    const fits = el("div", { class: "note-fits", hidden: true });
    const inbox = ((S.vaults.find((x) => x.id === S.active) || {}).inbox_dir || "Posteingang").replace(/\/+$/, "") + "/";
    if (n.path.startsWith(inbox)) {
      api("GET", vpath("suggest-target?note=" + encodeURIComponent(n.id))).then((r) => {
        if (!r.notes.length || !fits.isConnected) return;
        fits.hidden = false;
        fits.replaceChildren(el("span", { class: "muted" }, "Passt zu: "), ...r.notes.flatMap((t, i) => [i ? " · " : "",
          el("a", { href: noteHref(t.id), title: "Öffnet „" + t.title + "“ mit diesem Text im Eintragsfeld" + (r.cut ? " (gekürzt auf 10.000 Zeichen)" : ""),
            onclick: () => { S.prefill = { target: t.id, text: r.text }; } }, t.title)]));
      }).catch(() => {});
    }
    const staleHint = window.TBCare.staleText(n, new Date());
    const meta = el("div", { class: "note-meta" },
      staleHint ? el("span", { class: "chip stale", title: `Feld „${n.updated_field}“: ${window.TBPages.fmtDate(n.updated)}. Frist ${n.stale_months} Monate.` }, staleHint) : null,
      n.tags.map((t) => el("span", { class: "chip" }, "#" + t)));
    // Stufe 8b (b): Quellen aus dem Kopf als Verweise (Notiz öffnen, Anhang öffnen, fehlt)
    const srcs = (n.sources || []).filter((x) => x.kind !== "text");
    const sources = srcs.length ? el("div", { class: "note-sources" }, el("span", { class: "muted" }, "Quellen: "),
      srcs.flatMap((x, i) => [i ? " · " : "",
        x.kind === "note" ? el("a", { href: noteHref(x.id), title: x.id }, x.text)
          : x.kind === "file" ? el("a", { class: "file", href: vpath("file/" + x.path.split("/").map(encodeURIComponent).join("/")), title: "Mit dem passenden Programm öffnen" }, x.text)
          : x.kind === "found" ? el("span", { title: "Gibt es (" + x.path + "), wird aber nicht eingelesen" }, x.text)
          : el("span", { class: "chip warn", title: "Diesen Pfad gibt es im Tresor nicht (mehr)" }, x.text + " fehlt")])) : null;
    const props = n.properties.length ? el("details", { class: "props" },
      el("summary", {}, "Eigenschaften (" + n.properties.length + ")"),
      el("dl", {}, n.properties.flatMap(([k, v]) => [el("dt", {}, k), el("dd", {}, v)]))) : null;
    content.innerHTML = n.html; // vom Kern erzeugt und bereinigt (render.py)
    const first = content.firstElementChild;
    if (first && first.tagName === "H1" && first.textContent.trim() === n.title.trim()) first.remove();
    window.TBPages.enableTasks(content, n, pagesCtx());
    const back = el("section", { class: "backlinks" },
      el("h2", {}, n.backlinks.length ? "Verweise auf diese Notiz (" + n.backlinks.length + ")" : "Keine Verweise auf diese Notiz"),
      n.backlinks.length ? el("ul", {}, n.backlinks.map((b) => el("li", {}, el("a", { href: noteHref(b.id) }, b.title)))) : null);
    setView(el("article", { class: "note" }, trashBand, el("h1", { class: "note-title" }, n.title), actions, fits, checkBox, S.entry.node, S.comments.node, meta, sources, props, calBox, content, back));
    setOutline(n.headings);
    scrollToAnchor(anchor);
    scrollToLine(line);
    if (comment !== null && comment !== undefined) S.comments.add(null, comment);
    remember(n.id);
    if (find) openFind(find);
  }

  // K4: Suchen in der Notiz (⌘F). Markiert nur in der Anzeige, die Datei bleibt unberührt.
  const find = { hits: [], at: -1, bar: null };
  function clearFind() {
    document.querySelectorAll("mark.find-hit").forEach((m) => {
      const parent = m.parentNode;
      parent.replaceChild(document.createTextNode(m.textContent), m);
      parent.normalize();
    });
    find.hits = [];
    find.at = -1;
  }
  function markFind(q) {
    clearFind();
    const box = document.querySelector(".note .content");
    if (!box || !q) return;
    const needle = q.toLocaleLowerCase("de-DE");
    const walker = document.createTreeWalker(box, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    for (const node of nodes) {
      let rest = node;
      for (;;) {
        const i = rest.nodeValue.toLocaleLowerCase("de-DE").indexOf(needle);
        if (i < 0) break;
        const hit = rest.splitText(i);
        rest = hit.splitText(q.length);
        const m = el("mark", { class: "find-hit" });
        hit.parentNode.replaceChild(m, hit);
        m.append(hit);
        find.hits.push(m);
      }
    }
  }
  function stepFind(dir) {
    if (!find.hits.length) return;
    if (find.at >= 0) find.hits[find.at].classList.remove("current");
    find.at = (find.at + dir + find.hits.length) % find.hits.length;
    const m = find.hits[find.at];
    m.classList.add("current");
    m.scrollIntoView({ block: "center" });
  }
  function openFind(initial) {
    if (!S.current) { toast("Erst eine Notiz öffnen."); return; }
    let bar = find.bar;
    if (!bar || !bar.isConnected) {
      const input = el("input", { type: "search", class: "find-input", placeholder: "In dieser Notiz suchen", "aria-label": "In dieser Notiz suchen" });
      const count = el("span", { class: "find-count" });
      const close = () => { clearFind(); bar.remove(); };
      const update = () => {
        markFind(input.value.trim());
        stepFind(1);
        count.textContent = input.value.trim() ? (find.hits.length ? `${find.at + 1} von ${find.hits.length}` : "keine Treffer") : "";
      };
      input.addEventListener("input", update);
      input.addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          stepFind(e.shiftKey ? -1 : 1);
          if (find.hits.length) count.textContent = `${find.at + 1} von ${find.hits.length}`;
        } else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(); }
      });
      bar = el("div", { class: "find-bar", role: "search" }, input, count,
        el("button", { type: "button", class: "act-btn", title: "Voriger (⇧↩)", onclick: () => { stepFind(-1); count.textContent = find.hits.length ? `${find.at + 1} von ${find.hits.length}` : ""; } }, "↑"),
        el("button", { type: "button", class: "act-btn", title: "Nächster (↩)", onclick: () => { stepFind(1); count.textContent = find.hits.length ? `${find.at + 1} von ${find.hits.length}` : ""; } }, "↓"),
        el("button", { type: "button", class: "act-btn", title: "Schließen (Esc)", onclick: close }, "✕"));
      bar.update = update;
      bar.input = input;
      find.bar = bar;
      const note = document.querySelector(".note");
      if (note) note.prepend(bar);
    }
    if (typeof initial === "string" && initial) { bar.input.value = initial; bar.update(); }
    bar.input.focus();
    bar.input.select();
  }

  // K6: Vorschau beim Darüberfahren über einen Verweis (nach 0,4 s): Titel und Anfang der Notiz
  const peek = { timer: 0, box: null, cache: new Map(), link: null };
  function hidePeek() {
    clearTimeout(peek.timer);
    peek.link = null;
    if (peek.box) peek.box.hidden = true;
  }
  function showPeek(a) {
    const id = a.dataset.note;
    if (!id || !S.active) return;
    clearTimeout(peek.timer);
    peek.link = a;
    peek.timer = setTimeout(async () => {
      let d = peek.cache.get(S.active + "\n" + id);
      if (!d) {
        try { d = await api("GET", vpath("peek?id=" + encodeURIComponent(id))); } catch (e) { return; }
        peek.cache.set(S.active + "\n" + id, d);
        if (peek.cache.size > 200) peek.cache.delete(peek.cache.keys().next().value);
      }
      if (peek.link !== a || !a.isConnected) return;
      if (!peek.box) { peek.box = el("div", { class: "peek", role: "tooltip" }); document.body.append(peek.box); }
      peek.box.replaceChildren(el("b", {}, d.title), el("p", {}, d.text || "Leer."));
      peek.box.hidden = false;
      const r = a.getBoundingClientRect();
      const w = Math.min(360, window.innerWidth - 24);
      peek.box.style.setProperty("--peek-x", Math.max(12, Math.min(r.left, window.innerWidth - w - 12)) + "px");
      const below = r.bottom + 8 + peek.box.offsetHeight < window.innerHeight;
      peek.box.style.setProperty("--peek-y", (below ? r.bottom + 6 : Math.max(8, r.top - peek.box.offsetHeight - 6)) + "px");
    }, 400);
  }

  // K1: Tagesnotiz (⌘D). Der Kern legt sie an oder findet sie und liest gleich ein.
  async function dailyNote() {
    if (!S.active) return;
    try {
      const r = await api("POST", vpath("daily"));
      await loadTree();
      if (r.created) toast("Tagesnotiz angelegt.");
      location.hash = noteHref(r.id);
    } catch (e) { toast(e.message); }
  }
  // Stufe 6: Eintrag schreiben (⇧⌘E)
  function entryCtx() {
    return { el, api, vpath, toast, segmented, setCrumbs, errorBox, settingsTabs, onPage, undoToast };
  }
  function openEntry() {
    if (!S.current || !S.entry) { toast("Erst eine Notiz öffnen."); return; }
    S.entry.open();
    S.entry.node.scrollIntoView({ block: "nearest" });
  }
  // K8: Notiz im Standardprogramm für Markdown öffnen (⌥⌘E)
  async function openInEditor() {
    if (!S.current) { toast("Erst eine Notiz öffnen."); return; }
    try { await api("POST", vpath("edit?id=" + encodeURIComponent(S.current.id))); } catch (e) { toast(e.message); }
  }

  // Wiedervorlage im Notizkopf: kleine Auswahl. Ändert nur die eine Kopfzeile (Kern sichert vorher).
  function reviewControl(n) {
    const label = () => n.review ? "⏰ " + window.TBPages.fmtDate(n.review) : "Wiedervorlage";
    const sum = el("summary", { class: "note-act" + (n.review ? " on" : ""), title: "Wiedervorlage setzen (Feld „" + n.review_field + "“ im Kopf)" }, label());
    const pop = el("details", { class: "pop" }, sum);
    async function setTo(when) {
      pop.open = false;
      try {
        const r = await api("POST", vpath("review?id=" + encodeURIComponent(n.id)), { when, fp: n.fp });
        n.review = r.review;
        n.fp = r.fp;
        sum.textContent = label();
        sum.classList.toggle("on", !!n.review);
        toast(n.review ? "Wiedervorlage am " + window.TBPages.fmtDate(n.review) + "." : "Wiedervorlage entfernt.");
        setTimeout(refreshCounts, 1500);
      } catch (e) {
        toast(e.status === 409 ? "Die Notiz wurde inzwischen geändert. Bitte neu laden." : e.message);
      }
    }
    const date = el("input", { type: "date", class: "input", "aria-label": "Datum wählen", value: n.review || "" });
    date.addEventListener("change", () => { if (date.value) setTo(date.value); });
    const item = (when, text) => el("button", { type: "button", class: "pop-item", onclick: () => setTo(when) }, text);
    pop.append(el("div", { class: "pop-menu" },
      item("morgen", "Morgen"), item("woche", "In 1 Woche"), item("monat", "In 1 Monat"),
      el("label", { class: "pop-item pop-date" }, el("span", {}, "Datum"), date),
      n.review ? item("entfernen", "Entfernen") : null));
    onPage(document, "click", (e) => { if (pop.open && !pop.contains(e.target)) pop.open = false; });
    return pop;
  }

  // Sprung zu einer Zeile der Datei: Block mit der größten Startzeile data-l ≤ line
  function scrollToLine(line) {
    if (!line) return;
    let best = null;
    document.querySelectorAll(".note .content [data-l]").forEach((b) => {
      const l = parseInt(b.dataset.l, 10);
      if (l <= line && (!best || l >= parseInt(best.dataset.l, 10))) best = b;
    });
    if (!best) return;
    best.scrollIntoView({ block: "center" });
    best.classList.add("flash");
    setTimeout(() => best.classList.remove("flash"), 1600);
  }

  function scrollToAnchor(anchor) {
    if (!anchor) return;
    const target = document.getElementById("h-" + anchor); // Überschriften-ids tragen das Präfix h-
    if (target) target.scrollIntoView({ block: "start" });
  }

  function setOutline(headings) {
    const box = $("tb-outline");
    const app = document.querySelector(".app");
    if (!headings || headings.length < 2) {
      box.replaceChildren();
      app.classList.remove("has-outline");
      return;
    }
    app.classList.add("has-outline");
    box.replaceChildren(el("h2", {}, "Gliederung"), ...headings.map(([lv, text, slug]) => el("a", {
      class: "lv" + lv, href: "#", onclick: (ev) => { ev.preventDefault(); scrollToAnchor(slug); },
    }, text)));
  }

  function remember(id) {
    const list = (S.ui.recent[S.active] || []).filter((x) => x !== id);
    list.unshift(id);
    S.ui.recent[S.active] = list.slice(0, 20);
    S.ui.active_vault = S.active;
    saveUi();
  }

  // --- Überblick: Schichten, Wolke, Liste --------------------------------------
  // Die Leiste „Schichten · Wolke · Liste“ steht immer oben: ein Klick springt aus jeder Seite direkt
  // in die gewählte Übersicht. Die Wolke merkt sich Ausschnitt und Zoom (remember im Überblick).
  function showOverview(m) {
    if (!window.TBOverview.MODES.some(([v]) => v === m)) return;
    if (!S.active) return;
    if (S.overview && parseHash().view === "home") { S.overview.setMode(m); return; }
    if (S.ui.overview_mode !== m) { S.ui.overview_mode = m; saveUi(); }
    if (parseHash().view === "home") route(); else location.hash = "#/";
  }
  function renderModeNav(r) {
    const box = $("tb-ov-nav");
    if (!box) return;
    if (!S.modeNav) {
      S.modeNav = segmented(window.TBOverview.MODES, "", showOverview, "ov-modes", "Übersicht");
      S.modeNav.node.querySelectorAll("button").forEach((b, i) => { b.title = `${b.textContent} (⌘${i + 1})`; });
      box.replaceChildren(S.modeNav.node);
    }
    box.hidden = !S.active || r.view === "setup" || r.view === "wizard";
    S.modeNav.set(r.view === "home" ? S.ui.overview_mode || "cloud" : "");
  }
  function stopOverview() {
    if (S.overview) { S.overview.unmount(); S.overview = null; }
    $("tb-bar-tools").replaceChildren();
  }

  function showHome() {
    document.title = "The Brain 2.0";
    const v = S.vaults.find((x) => x.id === S.active);
    setCrumbs([v ? v.name : ""]);
    stopOverview();
    const view = $("tb-view");
    view.replaceChildren();
    setFull(true);
    $("tb-scroller").scrollTop = 0;
    S.overview = window.TBOverview.mount(view, {
      el, api, vpath, noteHref, toast, segmented, errorBox,
      cloudShapes: CLOUD_SHAPES,
      vaultId: S.active,
      vaultName: () => (S.vaults.find((x) => x.id === S.active) || {}).name || "",
      barTools: $("tb-bar-tools"),
      modeNav: S.modeNav,
      ui: () => S.ui,
      saveUi,
      appearance,
      setAppearance,
      dark: isDark,
      motion: motionOn,
      trashMarks,
      figureUrl,
      openNote: (id) => { location.hash = noteHref(id); },
      reindex: () => reindex(true, false),
      searchOpen: () => !$("tb-search").hidden,
      renderList,
    });
  }

  // Liste: die Bereichs-Karten aus Stufe 2
  async function renderList(box) {
    box.replaceChildren(el("p", { class: "help" }, "Wird geladen …"));
    let h;
    try {
      h = await api("GET", vpath("home"));
    } catch (e) {
      box.replaceChildren(errorBox(e.message, false));
      return;
    }
    if (!h.indexed) {
      box.replaceChildren(errorBox("Dieser Tresor ist noch nicht eingelesen.", true));
      return;
    }
    const recent = (S.ui.recent[S.active] || []).filter((id) => S.titles.has(id)).slice(0, 12);
    box.replaceChildren(el("div", { class: "home" },
      recent.length ? el("section", { class: "recent" }, el("h2", {}, "Zuletzt geöffnet"),
        el("ul", {}, recent.map((id) => el("li", {}, el("a", { href: noteHref(id) }, titleOf(id)))))) : null,
      h.clusters.length ? el("div", { class: "home-grid" }, h.clusters.map((c) => el("section", { class: "cluster" },
        el("h2", {}, c.label, el("span", {}, String(c.count))),
        el("ol", {}, c.top.map((n) => el("li", {},
          el("a", { href: noteHref(n.id), title: n.id }, n.title),
          el("span", { class: "in", title: "Verweise auf diese Notiz" }, String(n.in)))))))) :
        el("p", { class: "help" }, "In diesem Tresor gibt es noch keine Notizen.")));
  }

  // --- Bilder aus der Zwischenablage oder per Ziehen ------------------------------------
  // Liefert [{type, b64, url}] aus einem paste- oder drop-Ereignis (nur PNG und JPEG).
  async function imagesFrom(dataTransfer) {
    const files = [];
    if (!dataTransfer) return files;
    for (const item of dataTransfer.items || []) {
      if (item.kind === "file" && /^image\/(png|jpeg)$/.test(item.type)) {
        const f = item.getAsFile();
        if (f) files.push(f);
      }
    }
    if (!files.length) for (const f of dataTransfer.files || []) if (/^image\/(png|jpeg)$/.test(f.type)) files.push(f);
    const out = [];
    for (const f of files) {
      if (f.size > 10 * 1024 * 1024) { toast("Ein Bild ist größer als 10 MB."); continue; }
      const url = await new Promise((res, rej) => {
        const r = new FileReader();
        r.onload = () => res(r.result);
        r.onerror = rej;
        r.readAsDataURL(f);
      });
      out.push({ type: f.type, url, b64: String(url).slice(String(url).indexOf(",") + 1), file: f });
    }
    return out;
  }

  // --- Schnellerfassung -------------------------------------------------------------
  function showCapture(mini) {
    document.title = "Erfassen – The Brain 2.0";
    setCrumbs(["Erfassen"]);
    const images = [];
    const vaultSel = el("select", { class: "capture-vault", "aria-label": "Tresor" },
      S.vaults.map((v) => el("option", { value: v.id, selected: v.id === S.active }, v.name)));
    const text = el("textarea", { class: "capture-text", placeholder: "Gedanke, Notiz, Link … (⌘V fügt auch Screenshots ein)", rows: mini ? 6 : 10 });
    const thumbs = el("div", { class: "capture-thumbs" });
    const status = el("div", { class: "status", role: "status" });
    const inboxOf = () => (S.vaults.find((v) => v.id === vaultSel.value) || {}).inbox_dir || "Posteingang";
    const where = el("small", { class: "help" });
    const drawWhere = () => { where.textContent = "Landet in „" + inboxOf() + "“ als neue Notiz."; };
    // Stufe 8b (9): Aufnahmeregel des Tresors als aufklappbarer Hinweis (nicht im kleinen Fenster)
    const intakeBox = el("details", { class: "intake-box", hidden: true });
    const loadIntake = () => {
      if (mini) return;
      api("GET", "/api/v/" + encodeURIComponent(vaultSel.value) + "/intake")
        .then((r) => window.TBEntry.fillIntake(el, intakeBox, r)).catch(() => { intakeBox.hidden = true; });
    };
    vaultSel.addEventListener("change", () => { drawWhere(); loadIntake(); });
    drawWhere();
    loadIntake();
    function drawThumbs() {
      thumbs.replaceChildren(...images.map((im, i) => el("figure", {},
        el("img", { src: im.url, alt: "Bild " + (i + 1) }),
        el("button", { type: "button", class: "link-btn", "aria-label": "Bild entfernen",
          onclick: () => { images.splice(i, 1); drawThumbs(); } }, "Entfernen"))));
    }
    async function addFrom(dt, ev) {
      const got = await imagesFrom(dt);
      if (!got.length) return false;
      if (ev) ev.preventDefault();
      images.push(...got);
      drawThumbs();
      return true;
    }
    onPage(document, "paste", (ev) => {
      const has = [...(ev.clipboardData && ev.clipboardData.items || [])].some((i) => i.kind === "file");
      if (has) { ev.preventDefault(); addFrom(ev.clipboardData); }
    });
    onPage(document, "dragover", (ev) => { ev.preventDefault(); });
    onPage(document, "drop", (ev) => { ev.preventDefault(); addFrom(ev.dataTransfer); });
    const close = () => { if (shell) shell.postMessage({ cmd: "closeCapture" }); else history.back(); };
    const save = el("button", { type: "button", class: "btn primary" }, "Ablegen ", el("kbd", {}, "⌘↩"));
    async function submit() {
      if (!text.value.trim() && !images.length) { status.textContent = "Bitte Text eingeben oder einen Screenshot einfügen."; return; }
      save.disabled = true;
      status.textContent = "Wird abgelegt …";
      try {
        const r = await api("POST", "/api/v/" + encodeURIComponent(vaultSel.value) + "/capture",
          { text: text.value, images: images.map((im) => im.b64) });
        text.value = "";
        images.length = 0;
        drawThumbs();
        status.textContent = "Abgelegt: " + r.path;
        toast("Im Posteingang abgelegt.");
        if (mini) setTimeout(close, 600);
      } catch (e) {
        status.textContent = e.message;
      } finally {
        save.disabled = false;
      }
    }
    save.addEventListener("click", submit);
    onPage(document, "keydown", (ev) => {
      if (ev.metaKey && ev.key === "Enter") { ev.preventDefault(); submit(); }
      else if (mini && ev.key === "Escape") { ev.preventDefault(); close(); }
    });
    setView(el("div", { class: "panel capture" + (mini ? " capture-mini" : "") },
      mini ? null : el("h1", {}, "Erfassen"),
      mini ? null : el("p", { class: "lead" }, "Schnell etwas festhalten. Es landet als neue Notiz im Posteingang, sortieren kannst du später. Überall erreichbar mit ⌥⌘J."),
      el("div", { class: "row capture-head" }, mini ? el("strong", {}, "In den Posteingang") : null, vaultSel),
      intakeBox, text, thumbs,
      el("div", { class: "row" }, save, mini ? el("button", { type: "button", class: "btn", onclick: close }, "Schließen") : null, where),
      status));
    text.focus();
  }

  // --- Vorplanung, Prompt, Projektordner (planner.js) ----------------------------------
  function plannerCtx() {
    return {
      el, api, vpath, toast, errorBox, segmented, setCrumbs, onPage, imagesFrom, copyText, shell, settingsTabs,
      setBusy: (b) => { S.busy = b; },
      vault: () => S.vaults.find((x) => x.id === S.active) || {},
      vaultId: S.active,
      reindex: () => reindex(true, true),
      runStarted: (id) => { if (S.runWatch) S.runWatch.started(id); },
    };
  }
  async function showPlanner(r) {
    const view = $("tb-view");
    setView(el("p", { class: "help" }, "Wird geladen …"));
    const P = window.TBPlanner;
    if (r.view === "plans") return P.list(view, plannerCtx());
    if (r.view === "plan") return P.edit(view, plannerCtx(), r.id);
    if (r.view === "prompt" && P.prompt) return P.prompt(view, plannerCtx(), r.id);
    if (r.view === "project" && P.project) return P.project(view, plannerCtx(), r.id);
    if (r.view === "promptSettings") return P.settings(view, plannerCtx());
    setView(errorBox("Diese Seite gibt es noch nicht.", false));
  }

  // --- Seiten der Stufe 5 (pages.js) ----------------------------------------------
  function pagesCtx() {
    return {
      el, api, vpath, toast, errorBox, segmented, setCrumbs, copyText, shell, noteHref, onPage, undoToast,
      vault: () => S.vaults.find((x) => x.id === S.active) || {},
      vaultId: S.active,
      refresh: () => refreshCounts(),
      // Stufe 8a: Löschliste
      trashMarks, markIds, unmarkIds, isTrashMarked, titleOf, shellPresent: !!shell,
      syncState: async () => {
        try { S.ui = await api("GET", "/api/state"); } catch (e) { /* bleibt */ }
        await loadTree();
        if (S.overview && S.overview.marksChanged) S.overview.marksChanged();
      },
    };
  }
  async function showPage(name, arg) {
    const view = $("tb-view");
    setView(el("p", { class: "help" }, "Wird geladen …"));
    const fn = window.TBPages && window.TBPages[name];
    if (!fn) { setView(errorBox("Diese Seite gibt es noch nicht.", false)); return; }
    return fn(view, pagesCtx(), arg);
  }
  async function refreshCounts() {
    if (!S.active) { S.counts.review = 0; return; }
    try {
      const d = await api("GET", vpath("review"));
      if (S.counts.review !== d.count) { S.counts.review = d.count; renderQuick(); }
    } catch (e) { /* noch nicht eingelesen: keine Zahl */ }
    commentCount();
  }

  // --- Pflege (care.js, Stufe 7) -----------------------------------------------------------
  function careCtx() {
    const ctx = Object.assign(pagesCtx(), { onLeave, commentHref: (id, line) => noteHref(id) + "?k=" + (line || 0),
      checkStarted: (id) => { if (S.checkWatch) S.checkWatch.started(id); } });
    ctx.checkPanel = (box) => window.TBCheck.panel(ctx, box);
    // Stufe 8b (a): Pflege-Funde ausblenden, gemerkt in den App-Daten (ui-state.json, je Tresor)
    const hiddenList = () => (S.ui.care_hidden && S.ui.care_hidden[S.active]) || [];
    ctx.hideFinding = async (kind, key) => {
      if (!S.ui.care_hidden) S.ui.care_hidden = {};
      const k = kind + "|" + key;
      if (!hiddenList().includes(k)) S.ui.care_hidden[S.active] = hiddenList().concat([k]);
      await saveUi();
      toast("Ausgeblendet. Unter der Liste kannst du es wieder zeigen.");
    };
    ctx.unhideKind = async (kind) => {
      if (!S.ui.care_hidden) S.ui.care_hidden = {};
      S.ui.care_hidden[S.active] = hiddenList().filter((h) => !h.startsWith(kind + "|"));
      await saveUi();
    };
    ctx.reload = () => route();
    return ctx;
  }
  // Ende einer KI-Prüfung: Meldung in der App, Hinweis der Hülle wie bei Läufen (K8, V22)
  function checkEnded(rep, notify) {
    const n = (rep.findings || []).length;
    const word = window.TBCheck.STATUS[rep.status] || rep.status;
    const msg = `${n} ${n === 1 ? "Fund" : "Funde"}, ${rep.done} von ${rep.total} Notizen`;
    if (parseHash().view !== "checkReport") toast(`KI-Prüfung ${word}: ${msg}.`);
    if (shell) shell.postMessage({ cmd: "runDone", head: "Prüfung fertig", title: "KI-Prüfung auf Widersprüche", status: `${word}, ${msg}`, notify: !!notify });
    if (parseHash().view === "care") route();
  }
  // --- Kommentare (comments.js, Stufe 7) --------------------------------------------------
  function commentsCtx() {
    return Object.assign(pagesCtx(), {
      onLeave, refreshComments: commentCount,
      reloadNote: () => { if (S.current) { const id = S.current.id; S.current = null; showNote(id); } },
      runStarted: (id) => { if (S.runWatch) S.runWatch.started(id); },
    });
  }
  async function commentCount() {
    if (!S.active) { S.counts.comments = 0; return; }
    try {
      const d = await api("GET", vpath("comments/all?status=offen"));
      if (S.counts.comments !== d.open) { S.counts.comments = d.open; renderQuick(); }
    } catch (e) { /* ohne Tresor keine Zahl */ }
  }
  function commentSelection() {
    if (!S.current || !S.comments) { toast("Erst eine Notiz öffnen."); return; }
    S.comments.add();
  }
  function showCare(r) {
    setView(el("p", { class: "help" }, "Wird geladen …"));
    if (r.view === "conflicts") return window.TBCare.conflicts($("tb-view"), careCtx());
    if (r.view === "checkReport") return window.TBCheck.report($("tb-view"), careCtx(), r.id);
    return window.TBCare.page($("tb-view"), careCtx(), r.open);
  }

  // --- Hintergrund-Läufe (runs.js) -------------------------------------------------------
  function runsCtx() {
    return Object.assign(pagesCtx(), {
      onLeave,
      runStarted: (id) => { if (S.runWatch) S.runWatch.started(id); },
      runChanged: () => { if (S.runWatch) S.runWatch.check(); },
    });
  }
  function showRun(r) {
    setView(el("p", { class: "help" }, "Wird geladen …"));
    if (r.view === "runs") return window.TBRuns.list($("tb-view"), runsCtx());
    return window.TBRuns.page($("tb-view"), runsCtx(), r.id);
  }
  // Ende eines Laufs: Meldung in der App; die Hülle zeigt Marke, Hüpfen und Mitteilung (K8)
  function runEnded(run, notify) {
    const word = window.TBRuns.STATUS[run.status] || run.status;
    if (parseHash().view !== "run") toast("Claude: „" + run.title + "“ " + word + ".");
    if (shell) shell.postMessage({ cmd: "runDone", title: String(run.title || ""), status: word, notify: !!notify });
  }

  // --- Kalender (calendar.js, Stufe 7, K9) -------------------------------------------------
  function calendarCtx() {
    return Object.assign(pagesCtx(), { settingsTabs, onCalendarAccess: (fn) => { S.calendarAccess = fn; } });
  }
  // Fenster kommt nach vorn: Termine beim nächsten Abruf neu lesen (höchstens einmal je Minute)
  let calendarRefreshed = 0;
  function refreshCalendar() {
    if (Date.now() - calendarRefreshed < 60 * 1000) return;
    calendarRefreshed = Date.now();
    api("POST", "/api/calendar/refresh", {}).catch(() => {});
  }

  // --- Paperless (paperless.js) -----------------------------------------------------------
  function paperlessCtx() {
    return Object.assign(pagesCtx(), { settingsTabs, onLeave, paperlessChanged: loadPaperless });
  }
  // Schalter laden; Zahl im Posteingang alle 5 Minuten (K3), nur wenn Paperless an ist
  let paperlessTimer = 0;
  async function loadPaperless() {
    clearTimeout(paperlessTimer);
    try { S.paperless = { enabled: !!(await api("GET", "/api/paperless/settings")).enabled }; }
    catch (e) { S.paperless = { enabled: false }; }
    renderQuick();
    if (S.paperless.enabled) paperlessCount();
  }
  async function paperlessCount() {
    clearTimeout(paperlessTimer);
    try {
      const r = await api("GET", "/api/paperless/inbox/count");
      S.counts.paperless = r.enabled ? r.count : 0;
    } catch (e) { S.counts.paperless = 0; }
    renderQuick();
    if (S.paperless.enabled) paperlessTimer = setTimeout(paperlessCount, 5 * 60 * 1000);
  }

  // --- Waisen: Notizen ohne Verweis darauf -----------------------------------------
  async function showOrphans() {
    document.title = "Waisen – The Brain 2.0";
    setCrumbs(["Waisen"]);
    let d;
    try { d = await api("GET", vpath("orphans")); } catch (e) { setView(errorBox(e.message, false)); return; }
    if (!d.indexed) { setView(errorBox("Dieser Tresor ist noch nicht eingelesen.", true)); return; }
    let onlyLonely = false;
    const list = el("ul", { class: "plain-list" });
    const count = el("p", { class: "lead" });
    function draw() {
      const rows = d.orphans.filter((o) => !onlyLonely || o.out === 0);
      count.textContent = `${rows.length.toLocaleString("de-DE")} von ${d.total.toLocaleString("de-DE")} Notizen` +
        (onlyLonely ? " haben gar keine Verbindung." : " werden von keiner anderen Notiz verlinkt.");
      list.replaceChildren(...(rows.length ? rows.map((o) => el("li", {},
        el("a", { href: noteHref(o.id), title: o.id }, o.title),
        el("span", { class: "muted" }, o.id.includes("/") ? o.id.slice(0, o.id.lastIndexOf("/")) : ""),
        o.out ? el("span", { class: "in", title: "Verweise aus dieser Notiz" }, "→ " + o.out) : null))
        : [el("li", { class: "empty" }, "Keine. Alles ist verbunden.")]));
    }
    const seg = segmented([["in", "Ohne Verweis darauf"], ["none", "Ganz ohne Verbindung"]], "in",
      (v) => { onlyLonely = v === "none"; draw(); }, null, "Auswahl");
    draw();
    setView(el("div", { class: "panel wide" },
      el("h1", {}, "Waisen"),
      count,
      el("div", { class: "field" }, seg.node,
        el("small", {}, "Waisen findet man über Verweise nicht. Ein Verweis aus einer passenden Notiz macht sie auffindbar.")),
      list));
  }

  // --- Einrichtung ------------------------------------------------------------
  let setupPath = null;
  function showSetup() {
    document.title = "Tresor einbinden – The Brain 2.0";
    setCrumbs(["Tresor einbinden"]);
    const path = el("input", { type: "text", id: "tb-setup-path", placeholder: "/Pfad/zum/Ordner", readonly: shell ? true : null });
    setupPath = path;
    const name = el("input", { type: "text", id: "tb-setup-name", placeholder: "wird aus dem Ordnernamen gebildet" });
    if (S.pendingSetup) {
      path.value = S.pendingSetup;
      name.placeholder = basename(S.pendingSetup.replace(/\/+$/, "")) || name.placeholder;
      S.pendingSetup = null;
    }
    const cat = el("input", { type: "checkbox", id: "tb-setup-cat", checked: true });
    const status = el("div", { class: "status", role: "status" });
    const go = el("button", { type: "button", class: "btn primary" }, "Einbinden und einlesen");
    go.addEventListener("click", async () => {
      if (!path.value.trim()) { status.textContent = "Bitte zuerst einen Ordner wählen."; return; }
      go.disabled = true;
      status.textContent = "Wird eingebunden und eingelesen …";
      // Der neue Tresor ist schon während des Einlesens in /api/vaults sichtbar: an der neuen Kennung erkennen
      const known = new Set(S.vaults.map((x) => x.id));
      let found = "";
      const stop = watchProgress(async () => {
        if (!found) {
          const vs = await api("GET", "/api/vaults");
          const n = vs.find((x) => !known.has(x.id));
          found = n ? n.id : "";
        }
        return found;
      });
      try {
        const v = await api("POST", "/api/vaults", { path: path.value.trim(), name: name.value.trim() || null, catalog: cat.checked }).finally(stop);
        S.active = v.id;
        S.ui.active_vault = v.id;
        saveUi();
        await loadVaults();
        await loadTree();
        const r = v.report;
        toast(r ? `${r.notes} Notizen eingelesen.` : "Tresor eingebunden.");
        location.hash = "#/";
      } catch (e) {
        status.textContent = e.message;
        go.disabled = false;
      }
    });
    setView(el("div", { class: "panel" },
      el("h1", {}, S.vaults.length ? "Weiteren Tresor einbinden" : "Willkommen"),
      el("p", { class: "lead" }, "Wähle einen Ordner mit Markdown-Notizen. The Brain liest ihn ein und verändert dabei keine deiner Notizen."),
      S.vaults.length ? null : el("p", { class: "help" }, "Neu hier? ", el("a", { href: "#/hilfe" }, "Was The Brain 2.0 ist und wie es arbeitet"), "."),
      el("label", { class: "field" }, el("span", {}, "Ordner"),
        shell ? el("div", { class: "row" }, path, el("button", {
          type: "button", class: "btn", onclick: () => shell.postMessage({ cmd: "pickFolder" }),
        }, "Ordner wählen …")) : path),
      el("label", { class: "field" }, el("span", {}, "Name"), name),
      el("label", { class: "check" }, cat, el("span", {}, "Katalog INDEX.md im Tresor anlegen",
        el("br"), el("small", { class: "help" }, "Eine Übersichtsdatei mit allen Bereichen und wichtigen Notizen. Sie ist die einzige Datei, die The Brain in den Ordner schreibt. Eine vorhandene fremde INDEX.md wird nie überschrieben."))),
      el("div", { class: "row" }, go), status,
      el("h2", {}, "Neu anfangen?"),
      el("p", { class: "help" }, "Der Einrichtungs-Assistent legt einen neuen Tresor mit Ordnerstruktur und CLAUDE.md an oder ergänzt einen vorhandenen Ordner. Vorhandenes bleibt unverändert."),
      el("a", { class: "btn", href: "#/einrichtung/assistent" }, "Einrichtungs-Assistent öffnen")));
    if (shell) path.addEventListener("click", () => shell.postMessage({ cmd: "pickFolder" }));
  }

  // --- Hilfe (help.js, Inhalt in hilfe.html) ------------------------------------------
  function showHelp(section) {
    document.title = "Hilfe – The Brain 2.0";
    setCrumbs(["Hilfe"]);
    setView(el("p", { class: "help" }, "Wird geladen …"));
    return window.TBHelp.page($("tb-view"), $("tb-scroller"), section).catch((e) => setView(errorBox(e.message)));
  }

  // --- Einrichtungs-Assistent (setup.js) ----------------------------------------------
  function showWizard() {
    const view = $("tb-view");
    setView(el("p", { class: "help" }, "Wird geladen …"));
    return window.TBSetup.show(view, {
      el, api, errorBox, shell, segmented, setCrumbs, toast,
      onFolderPicked: (fn) => { S.onFolderPicked = fn; },
      vaultCreated: async (v) => {
        S.active = v.id;
        S.ui.active_vault = v.id;
        saveUi();
        await loadVaults();
        await loadTree();
        toast("Tresor „" + v.name + "“ angelegt und eingebunden.");
        location.hash = "#/einrichtungs-prompt";  // letzter Schritt: Vorschläge von Claude Code (Stufe 8a)
      },
    });
  }

  // --- Einstellungen ----------------------------------------------------------
  function settingsTabs(active) {
    return el("nav", { class: "tabs", "aria-label": "Einstellungen" },
      el("a", { href: "#/einstellungen", class: active === "vault" ? "active" : null, "aria-current": active === "vault" ? "page" : null }, "Tresor"),
      el("a", { href: "#/einstellungen/darstellung", class: active === "appearance" ? "active" : null, "aria-current": active === "appearance" ? "page" : null }, "Profil & Darstellung"),
      el("a", { href: "#/einstellungen/prompt", class: active === "prompt" ? "active" : null, "aria-current": active === "prompt" ? "page" : null }, "Prompt-Profile"),
      el("a", { href: "#/einstellungen/claude", class: active === "claude" ? "active" : null, "aria-current": active === "claude" ? "page" : null }, "Claude Code"),
      el("a", { href: "#/einstellungen/paperless", class: active === "paperless" ? "active" : null, "aria-current": active === "paperless" ? "page" : null }, "Paperless"),
      el("a", { href: "#/einstellungen/kalender", class: active === "calendar" ? "active" : null, "aria-current": active === "calendar" ? "page" : null }, "Kalender"));
  }

  async function showSettings() {
    document.title = "Einstellungen – The Brain 2.0";
    setCrumbs(["Einstellungen"]);
    try { await loadVaults(); } catch (e) { setView(errorBox(e.message, false)); return; }
    const v = S.vaults.find((x) => x.id === S.active);
    if (!v) { location.replace("#/einrichtung"); return; }
    let rules = v.exclude.slice();
    const status = el("div", { class: "status", role: "status" });
    const name = el("input", { type: "text", value: v.name });
    const depth = el("input", { type: "number", min: "1", max: "10", value: String(v.cluster_depth) });
    const minSize = el("input", { type: "number", min: "1", max: "1000", value: String(v.cluster_min_size) });
    const cat = el("input", { type: "checkbox", checked: v.catalog });
    const watchBox = el("input", { type: "checkbox", checked: v.watch !== false });
    const backupBox = el("input", { type: "checkbox", checked: v.backup !== false });
    const backupKeep = el("input", { type: "number", min: "3", max: "50", value: String(v.backup_keep || 10) });
    const pdfBox = el("input", { type: "checkbox", checked: v.pdf_search !== false });
    const ocrBox = el("input", { type: "checkbox", checked: v.ocr !== false });
    const reviewField = el("input", { type: "text", value: v.review_field || "wiedervorlage" });
    const dailyDir = el("input", { type: "text", value: v.daily_dir || "", placeholder: v.inbox_dir || "Posteingang" });
    const careFields = window.TBCare.settingsFields(el, v);
    const FOLDERS = [["inbox_dir", "Posteingang", "Hier landet die Schnellerfassung."],
      ["plan_dir", "Vorplanung", "Hier liegen deine Planungen, je eine Markdown-Datei mit Bilderordner."],
      ["project_dir", "Projekte", "Hier entstehen neue Projektordner aus einer Planung."],
      ["template_dir", "Vorlagen", "Liegen hier Projekt-CLAUDE.md oder Projekt-STATUS.md, nutzt die App sie für neue Projekte."]];
    const folderInputs = {};
    FOLDERS.forEach(([k]) => { folderInputs[k] = el("input", { type: "text", value: v[k] || "" }); });
    let clusterMode = v.cluster_mode || "folder";
    const modeSeg = segmented([["folder", "Ordnern"], ["tag", "Tags"]], clusterMode, (m) => {
      clusterMode = m;
      folderOpts.hidden = m !== "folder";
    }, null, "Bereiche bilden nach");
    const ruleList = el("ul", { class: "rules" });
    const newRule = el("input", { type: "text", class: "input", placeholder: "/Archiv/  oder  .git/  oder  *.tmp.md" });

    function drawRules() {
      ruleList.replaceChildren(...(rules.length ? rules.map((r) => el("li", {}, r, el("button", {
        type: "button", class: "link-btn", "aria-label": "Regel " + r + " entfernen",
        onclick: () => { rules = rules.filter((x) => x !== r); drawRules(); },
      }, "Entfernen"))) : [el("li", { class: "empty" }, "Keine Ausschlüsse.")]));
    }
    drawRules();
    function addRule() {
      const r = newRule.value.trim();
      if (r && !rules.includes(r)) rules.push(r);
      newRule.value = "";
      drawRules();
    }
    newRule.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); addRule(); } });

    async function save() {
      status.textContent = "Wird gespeichert …";
      try {
        await api("PATCH", "/api/v/" + encodeURIComponent(v.id), {
          name: name.value, exclude: rules, cluster_depth: parseInt(depth.value, 10),
          cluster_min_size: parseInt(minSize.value, 10), catalog: cat.checked, cluster_mode: clusterMode,
          watch: watchBox.checked, backup: backupBox.checked, backup_keep: parseInt(backupKeep.value, 10),
          pdf_search: pdfBox.checked, ocr: ocrBox.checked, review_field: reviewField.value, daily_dir: dailyDir.value,
          ...Object.fromEntries(FOLDERS.map(([k]) => [k, folderInputs[k].value])),
          ...careFields.values(),
        });
        status.textContent = "Gespeichert. Wird neu eingelesen …";
        await reindex(true, true);
        status.textContent = "Gespeichert und neu eingelesen.";
        showSettings();
      } catch (e) {
        status.textContent = e.message;
      }
    }

    const r = v.report;
    const report = r ? el("div", { class: "report" },
      el("div", {}, `${r.notes} Notizen, ${r.edges} Verweise, ${r.broken} ins Leere, ${r.ambiguous} mehrdeutig, ${r.skipped} übersprungen. Dauer ${r.seconds.toFixed(1)} s. Katalog: ${r.catalog}.`),
      r.warnings.length ? el("details", {}, el("summary", {}, `${r.warnings.length} Warnungen`),
        el("ul", {}, r.warnings.slice(0, 500).map((w) => el("li", {}, w)))) : null)
      : el("div", { class: "report" }, "Noch kein Bericht.");

    const confirmBox = el("div", { class: "confirm", hidden: true },
      el("p", {}, `„${v.name}“ wirklich entfernen? Die App vergisst den Tresor. Der Ordner und alle Notizen bleiben unverändert.`),
      el("div", { class: "row" },
        el("button", { type: "button", class: "btn danger solid", onclick: async () => {
          try {
            await api("DELETE", "/api/v/" + encodeURIComponent(v.id));
            delete S.ui.recent[v.id];
            S.active = "";
            await loadVaults();
            S.ui.active_vault = S.active;
            saveUi();
            await loadTree();
            toast("Tresor entfernt.");
            location.hash = S.vaults.length ? "#/" : "#/einrichtung";
          } catch (e) { status.textContent = e.message; }
        } }, "Endgültig entfernen"),
        el("button", { type: "button", class: "btn", onclick: () => { confirmBox.hidden = true; } }, "Abbrechen")));

    const folderOpts = el("div", { hidden: clusterMode !== "folder" },
      el("p", { class: "help" }, "Die Tiefe sagt, wie viele Ordnerebenen zählen. Kleinere Bereiche als die Mindestgröße gehen im übergeordneten Ordner auf."),
      el("div", { class: "row" },
        el("label", { class: "field" }, el("span", {}, "Ordnertiefe"), depth),
        el("label", { class: "field" }, el("span", {}, "Mindestgröße"), minSize)));

    setView(el("div", { class: "panel" },
      el("h1", {}, "Einstellungen"),
      settingsTabs("vault"),
      el("p", { class: "lead" }, "Gilt für den Tresor „" + v.name + "“."),
      el("label", { class: "field" }, el("span", {}, "Name"), name),
      el("div", { class: "field" }, el("span", {}, "Ordner"), el("small", {}, v.path)),
      el("h2", {}, "Einrichtungs-Prompt"),
      el("p", { class: "help" }, "Ein Auftrag an Claude Code: Tresor ansehen, Anweisungen, Ordner, Vorlagen und Skills vorschlagen. Ohne Notiztexte, Anlegen erst nach deinem Ja."),
      el("div", { class: "row" }, el("a", { class: "btn", href: "#/einrichtungs-prompt" }, "Einrichtungs-Prompt …")),
      el("h2", {}, "Ausschlüsse"),
      el("p", { class: "help" }, "Ausgeschlossene Ordner und Dateien werden nicht eingelesen. „/Archiv/“ meint einen Ordner direkt im Tresor, „.git/“ einen Ordnernamen überall, „*.tmp.md“ ein Muster für Dateinamen."),
      ruleList,
      el("div", { class: "row" }, newRule, el("button", { type: "button", class: "btn", onclick: addRule }, "Hinzufügen")),
      el("h2", {}, "Bereiche im Überblick"),
      el("div", { class: "field" }, el("span", {}, "Bereiche bilden nach"), modeSeg.node,
        el("small", {}, "Nach Tags: jede Notiz kommt in den Bereich ihres ersten Tags (alphabetisch), Notizen ohne Tag in einen eigenen Bereich.")),
      folderOpts,
      el("label", { class: "check" }, cat, el("span", {}, "Katalog INDEX.md im Tresor pflegen")),
      el("label", { class: "check" }, watchBox, el("span", {}, "Bei Dateiänderungen automatisch neu einlesen",
        el("br"), el("small", { class: "help" }, "Die App schaut alle paar Sekunden auf Änderungszeiten, ohne Inhalte zu lesen."))),
      el("h2", {}, "Ordner für die App"),
      el("p", { class: "help" }, "In diese Ordner schreibt die App, aber nur nach einem Klick von dir. Sie legt nur neue Dateien an. Gelöscht wird nur, was du in der Löschliste bestätigst, und nur in den Papierkorb. Fehlt ein Ordner, wird er beim ersten Mal angelegt. Pfade gelten relativ zum Tresor, z. B. „00 Posteingang“."),
      el("div", { class: "folder-grid" }, FOLDERS.map(([k, label, help]) => el("label", { class: "field" },
        el("span", {}, label), folderInputs[k], el("small", {}, help))),
        el("label", { class: "field" }, el("span", {}, "Tagesnotizen"), dailyDir,
          el("small", {}, "Hier legt ⌘D die Tagesnotiz an (JJJJ-MM-TT.md). Leer = Posteingang. Vorlage: „Tagesnotiz.md“ im Vorlagen-Ordner."))),
      el("h2", {}, "Sicherung"),
      el("label", { class: "check" }, backupBox, el("span", {}, "Vor „An Claude Code übergeben“ sichern",
        el("br"), el("small", { class: "help" }, "Kopiert die Markdown-Dateien des Ordners, in dem Claude Code startet, in die App-Daten (nie in den Tresor)."))),
      el("label", { class: "field" }, el("span", {}, "So viele Stände behalten"), backupKeep,
        el("small", {}, "3 bis 50. Der älteste fällt weg.")),
      el("div", { class: "row" },
        el("a", { class: "btn", href: "#/sicherungen" }, "Sicherungen ansehen"),
        el("button", { type: "button", class: "btn", onclick: async () => {
          status.textContent = "Wird gesichert …";
          try {
            const r = await api("POST", vpath("backups"), {});
            status.textContent = r.ask === "too_large" ? "Sehr groß: bitte unter „Sicherungen ansehen“ bestätigen." : `Gesichert: ${r.files.length} Dateien.`;
          } catch (e) { status.textContent = e.message; }
        } }, "Jetzt sichern"),
        el("button", { type: "button", class: "btn", onclick: async () => {
          try { await api("POST", vpath("backups/reveal")); } catch (e) { status.textContent = e.message; }
        } }, "Ordner im Finder zeigen")),
      el("h2", {}, "Wiedervorlage und PDFs"),
      el("label", { class: "field" }, el("span", {}, "Feld der Wiedervorlage im Kopf der Notiz"), reviewField,
        el("small", {}, "Standard „wiedervorlage“. Die App liest das Feld auch, wenn du oder Claude es von Hand eintragen.")),
      el("label", { class: "check" }, pdfBox, el("span", {}, "PDFs durchsuchen",
        el("br"), el("small", { class: "help" }, "Der Text bleibt in den App-Daten, nie im Tresor."))),
      el("label", { class: "check" }, ocrBox, el("span", {}, "Text in Scans und Bildern erkennen",
        el("br"), el("small", { class: "help" }, "Mit Apple Vision auf diesem Mac, nach dem normalen Auslesen und eine Datei nach der anderen. Höchstens 50 Seiten je PDF; Bilder unter 30 KB werden übersprungen."))),
      careFields.node,
      el("div", { class: "row" },
        el("button", { type: "button", class: "btn primary", onclick: save }, "Speichern und neu einlesen"),
        el("button", { type: "button", class: "btn", onclick: async () => {
          status.textContent = "Wird neu eingelesen …";
          await reindex(true, true);
          status.textContent = "Neu eingelesen.";
          showSettings();
        } }, "Neu einlesen")),
      status,
      el("h2", {}, "Letzter Lauf"), report,
      el("h2", {}, "Tresor entfernen"),
      el("button", { type: "button", class: "btn danger", onclick: () => { confirmBox.hidden = false; } }, "Tresor entfernen …"),
      confirmBox));
  }

  // --- Darstellung (gilt für alle Tresore) ----------------------------------------
  const FIGURES = [["brain", "Gehirn"], ["ship", "Raumschiff"], ["reaper", "Reaper"], ["core", "Atomkern"]];

  function showAppearance() {
    document.title = "Profil & Darstellung – The Brain 2.0";
    setCrumbs(["Einstellungen", "Profil & Darstellung"]);
    const a = appearance();
    const status = el("div", { class: "status", role: "status" });
    const figCards = [];

    // Profil: Anzeigename und eigenes Bild (PNG, JPEG oder SVG, höchstens 2 MB, nur in den App-Daten)
    const prof = S.ui.profile || {};
    const pStatus = el("div", { class: "status", role: "status" });
    const avatarBox = el("div", { class: "avatar-preview" });
    const drawAvatar = () => { avatarBox.replaceChildren(avatarNode("avatar-big")); avDel.hidden = !(S.ui.profile || {}).avatar; };
    const pName = el("input", { type: "text", class: "input", maxlength: "40", value: prof.name || "",
      placeholder: "z. B. Sven", "aria-label": "Anzeigename" });
    let nameTimer = 0;
    pName.addEventListener("input", () => {
      clearTimeout(nameTimer);
      nameTimer = setTimeout(() => {
        S.ui.profile = Object.assign({}, S.ui.profile, { name: pName.value });
        saveUi();
        renderProfile();
        drawAvatar();
      }, 300);
    });
    const avFile = el("input", { type: "file", accept: "image/png,image/jpeg,image/svg+xml,.png,.jpg,.jpeg,.svg", class: "visually-hidden", tabindex: "-1" });
    avFile.addEventListener("change", async () => {
      const f = avFile.files && avFile.files[0];
      avFile.value = "";
      if (!f) return;
      const low = f.name.toLowerCase();
      const type = f.type || (low.endsWith(".svg") ? "image/svg+xml" : low.endsWith(".png") ? "image/png" : "image/jpeg");
      if (f.size > 2 * 1024 * 1024) { pStatus.textContent = "Das Bild ist größer als 2 MB."; return; }
      pStatus.textContent = "Wird hochgeladen …";
      try {
        const res = await fetch("/api/avatar", { method: "PUT", headers: { "X-TheBrain": "1", "Content-Type": type }, body: f });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.error || "Das Bild konnte nicht gespeichert werden.");
        S.avatarVersion++;
        S.ui = await api("GET", "/api/state");
        renderProfile();
        drawAvatar();
        pStatus.textContent = "Profilbild gespeichert.";
      } catch (e) { pStatus.textContent = e.message; }
    });
    const avPick = el("button", { type: "button", class: "btn", onclick: () => avFile.click() }, "Bild wählen …");
    const avDel = el("button", { type: "button", class: "btn danger", onclick: async () => {
      try {
        await api("DELETE", "/api/avatar");
        S.avatarVersion++;
        S.ui = await api("GET", "/api/state");
        renderProfile();
        drawAvatar();
        pStatus.textContent = "Profilbild entfernt.";
      } catch (e) { pStatus.textContent = e.message; }
    } }, "Entfernen");
    const profileField = el("div", { class: "field profile-field" }, el("span", {}, "Profil"),
      el("div", { class: "profile-edit" }, avatarBox,
        el("div", { class: "profile-inputs" }, pName, el("div", { class: "row" }, avPick, avDel, avFile))),
      el("small", {}, "Name und Bild stehen unten links in der Seitenleiste. Bild: PNG, JPEG oder SVG, höchstens 2 MB. Es bleibt in den App-Daten, nie im Tresor."),
      pStatus);
    drawAvatar();
    function drawPreviews() {
      const cur = appearance();
      const D = isDark();
      figCards.forEach(({ name, canvas, card }) => {
        card.setAttribute("aria-pressed", cur.figure === name ? "true" : "false");
        if (!canvas) return;
        const g = canvas.getContext("2d");
        g.setTransform(1, 0, 0, 1, 0, 0);
        g.clearRect(0, 0, canvas.width, canvas.height);
        g.fillStyle = D ? "#000" : "#f3f5fa";
        g.fillRect(0, 0, canvas.width, canvas.height);
        window.TBFigures.drawBox(name, g, canvas.width / 2, canvas.height / 2, canvas.width * 0.72, 2, D, cur.glow, false);
      });
    }
    S.previews = drawPreviews;
    const pickFigure = (name) => { setAppearance({ figure: name }); drawPreviews(); };
    FIGURES.forEach(([name, label]) => {
      const canvas = el("canvas", { width: 220, height: 180, "aria-hidden": "true" });
      const card = el("button", { type: "button", class: "fig-card", "aria-pressed": "false", onclick: () => pickFigure(name) },
        canvas, el("span", {}, label));
      figCards.push({ name, canvas, card });
    });
    // Eigenes Bild: PNG oder SVG, höchstens 2 MB, wird in den App-Daten abgelegt (nie im Tresor)
    const customImg = el("img", { alt: "", class: "fig-custom" });
    const customCard = el("button", { type: "button", class: "fig-card", "aria-pressed": "false", onclick: () => {
      if (customImg.dataset.ok === "1") pickFigure("custom"); else file.click();
    } }, customImg, el("span", {}, "Eigenes Bild"));
    figCards.push({ name: "custom", canvas: null, card: customCard });
    function loadCustom() {
      customImg.dataset.ok = "0";
      customImg.onload = () => { customImg.dataset.ok = "1"; remove.hidden = false; };
      customImg.onerror = () => { customImg.dataset.ok = "0"; customImg.removeAttribute("src"); remove.hidden = true; };
      customImg.src = figureUrl();
    }
    const file = el("input", { type: "file", accept: "image/png,image/svg+xml,.png,.svg", class: "visually-hidden", tabindex: "-1" });
    file.addEventListener("change", async () => {
      const f = file.files && file.files[0];
      file.value = "";
      if (!f) return;
      const type = f.type || (f.name.toLowerCase().endsWith(".svg") ? "image/svg+xml" : "image/png");
      if (f.size > 2 * 1024 * 1024) { status.textContent = "Das Bild ist größer als 2 MB."; return; }
      status.textContent = "Wird hochgeladen …";
      try {
        const res = await fetch("/api/figure", { method: "PUT", headers: { "X-TheBrain": "1", "Content-Type": type }, body: f });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.error || "Das Bild konnte nicht gespeichert werden.");
        S.figureVersion++;
        S.ui = await api("GET", "/api/state"); // der Kern stellt die Figur auf „eigenes Bild“
        applyAppearance();
        loadCustom();
        drawPreviews();
        status.textContent = "Eigenes Bild gespeichert.";
      } catch (e) {
        status.textContent = e.message;
      }
    });
    const choose = el("button", { type: "button", class: "btn", onclick: () => file.click() }, "Bild wählen …");
    const remove = el("button", { type: "button", class: "btn danger", hidden: true, onclick: async () => {
      try {
        await api("DELETE", "/api/figure");
        S.figureVersion++;
        S.ui = await api("GET", "/api/state");
        applyAppearance();
        loadCustom();
        drawPreviews();
        status.textContent = "Eigenes Bild entfernt.";
      } catch (e) { status.textContent = e.message; }
    } }, "Entfernen");
    loadCustom();

    const themeS = segmented([["system", "System"], ["light", "Hell"], ["dark", "Dunkel"]], a.theme,
      (v) => { setAppearance({ theme: v }); drawPreviews(); }, null, "Erscheinung");
    const glowS = segmented([["orange", "Orange"], ["blue", "Blau"]], a.glow, (v) => { setAppearance({ glow: v }); drawPreviews(); }, null, "Leuchtfarbe");
    const styleS = segmented([["nebula", "Nebel"], ["stars", "Sternbild"]], a.style, (v) => setAppearance({ style: v }), null, "Stil");
    const shapeS = segmented(CLOUD_SHAPES, a.shape || "ring", (v) => setAppearance({ shape: v }), null, "Form der Wolke");
    const countsS = segmented([["on", "An"], ["off", "Aus"]], a.counts ? "on" : "off", (v) => setAppearance({ counts: v === "on" }), null, "Zahlen in der Wolke");
    const randomS = segmented([["on", "An"], ["off", "Aus"]], a.random ? "on" : "off",
      (v) => { setAppearance({ random: v === "on" }); renderQuick(); }, null, "Knopf „Zufällig“ in der Seitenleiste");
    const SIDEBAR = [["capture", "Erfassen"], ["daily", "Tagesnotiz"], ["review", "Wiedervorlage"], ["plans", "Vorplanung"],
      ["tasks", "Aufgaben"], ["recent", "Geändert"], ["orphans", "Waisen"], ["comments", "Kommentare"], ["care", "Pflege"], ["backups", "Sicherungen"], ["paperless", "Paperless"]];
    const sidebarChecks = el("div", { class: "check-grid" }, SIDEBAR.map(([key, text]) => {
      const box = el("input", { type: "checkbox", checked: !(a.hidden || []).includes(key) });
      box.addEventListener("change", () => {
        const hidden = new Set(appearance().hidden || []);
        if (box.checked) hidden.delete(key); else hidden.add(key);
        setAppearance({ hidden: [...hidden].sort() });
        renderQuick();
      });
      return el("label", { class: "check" }, box, el("span", {}, text));
    }));
    const readingS = segmented([["small", "Klein"], ["medium", "Mittel"], ["large", "Groß"]], a.reading,
      (v) => setAppearance({ reading: v }), null, "Schriftgröße Lesetext");
    const motionS = segmented([["on", "An"], ["off", "Aus"]], a.motion ? "on" : "off", (v) => setAppearance({ motion: v === "on" }), null, "Bewegung");
    const starsS = segmented([["few", "Wenige"], ["normal", "Normal"], ["many", "Viele"]], a.stars || "normal",
      (v) => setAppearance({ stars: v }), null, "Sterne");
    const shootingS = segmented([["on", "An"], ["off", "Aus"]], a.shooting === false ? "off" : "on",
      (v) => setAppearance({ shooting: v === "on" }), null, "Sternschnuppe");
    const todayS = segmented([["on", "An"], ["off", "Aus"]], a.today === false ? "off" : "on",
      (v) => setAppearance({ today: v === "on" }), null, "Heutiges hervorheben");
    const satS = segmented([["on", "An"], ["off", "Aus"]], a.satellites === false ? "off" : "on",
      (v) => setAppearance({ satellites: v === "on" }), null, "Satelliten");

    setView(el("div", { class: "panel" },
      el("h1", {}, "Einstellungen"),
      settingsTabs("appearance"),
      el("p", { class: "lead" }, "Gilt für alle Tresore."),
      profileField,
      el("div", { class: "field" }, el("span", {}, "Erscheinung"), themeS.node,
        el("small", {}, "„System“ folgt der Einstellung von macOS.")),
      el("div", { class: "field" }, el("span", {}, "Figur (Schmuck in der Seitenleiste und bei den Schichten)"),
        el("div", { class: "fig-grid" }, figCards.map((c) => c.card)),
        el("div", { class: "row" }, choose, remove, file),
        el("small", {}, "Eigenes Bild: PNG oder SVG mit durchsichtigem Hintergrund, höchstens 2 MB. Es bleibt in den App-Daten, nie im Tresor.")),
      el("div", { class: "field" }, el("span", {}, "Leuchtfarbe"), glowS.node),
      el("div", { class: "field" }, el("span", {}, "Stil der Wolke"), styleS.node),
      el("div", { class: "field" }, el("span", {}, "Form der Wolke"), shapeS.node,
        el("small", {}, "Ring: Bereiche kreisen um den Tresor. Nebelband: alles auf einem Band wie eine Milchstraße. Gehirn: die Bereiche als Felder in einer Gehirn-Silhouette. Sternbilder: Ring mit lockeren Haufen, die wichtigsten Notizen leuchten. Geht auch direkt in der Wolke oben rechts.")),
      el("div", { class: "field" }, el("span", {}, "Zahlen in der Wolke"), countsS.node,
        el("small", {}, "Notizen je Bereich hinter dem Namen. Sie stehen auch in der Seitenleiste neben den Ordnern.")),
      el("div", { class: "field" }, el("span", {}, "Knöpfe in der Seitenleiste"), sidebarChecks,
        el("small", {}, "Ausgeblendete Seiten bleiben über das Menü „Gehe zu“ und die Tastenkürzel erreichbar.")),
      el("div", { class: "field" }, el("span", {}, "Knopf „Zufällig“ in der Seitenleiste"), randomS.node,
        el("small", {}, "Öffnet eine zufällige Notiz zum Wiederentdecken. Geht auch ohne Knopf: Menü „Gehe zu“ oder ⇧⌘R.")),
      el("div", { class: "field" }, el("span", {}, "Schriftgröße Lesetext"), readingS.node,
        el("small", {}, "Gilt für den Text der Notizen. Die ganze Ansicht vergrößert ⌘+ (⌘− kleiner, ⌘0 normal); die App merkt sich das.")),
      updateSection(),
      el("div", { class: "field" }, el("span", {}, "Bewegung"), motionS.node,
        el("small", {}, mqReduce.matches
          ? "macOS ist auf „Bewegung reduzieren“ gestellt. Die Wolke bleibt deshalb ruhig."
          : "Sterne funkeln, die Tresor-Wolke leuchtet sanft. Bei „Aus“ zeichnet die Wolke nur nach einer Änderung neu.")),
      el("div", { class: "field" }, el("span", {}, "Sterne"), starsS.node,
        el("small", {}, "Wie dicht der Himmel hinter der Wolke im dunklen Modus ist.")),
      el("div", { class: "field" }, el("span", {}, "Sternschnuppe"), shootingS.node,
        el("small", {}, "Ab und zu zieht eine Sternschnuppe über den Himmel. Nur bei eingeschalteter Bewegung.")),
      el("div", { class: "field" }, el("span", {}, "Heute Neues in der Wolke hervorheben"), todayS.node,
        el("small", {}, "Heute neue Notizen leuchten golden, heute geänderte bekommen einen Ring. Die Tafel „Heute“ unten links zeigt die Zahlen.")),
      el("div", { class: "field" }, el("span", {}, "Skills und MCP-Server als Satelliten"), satS.node,
        el("small", {}, "Kleine Punkte auf dem Ring um die Mitte: Skills (Raute) und MCP-Server (Quadrat), die Claude auf diesem Mac kennt. Die App liest nur Namen und Beschreibungen.")),
      status));
    drawPreviews();
  }

  // --- Hinweis auf neue Versionen ------------------------------------------------
  async function checkUpdate() {
    try { S.update = await api("GET", "/api/update"); } catch (e) { S.update = null; }
    renderProfile();
    if (parseHash().view === "appearance" && S.drawUpdate) S.drawUpdate();
  }
  function updateSection() {
    const box = el("div", { class: "field" });
    const status = el("div", { class: "status", role: "status" });
    async function change(body) {
      try { S.update = await api("PUT", "/api/update", body); } catch (e) { status.textContent = e.message; }
      renderProfile();
      draw();
    }
    function draw() {
      const u = S.update || { enabled: true, available: false };
      const sw = segmented([["on", "An"], ["off", "Aus"]], u.enabled ? "on" : "off",
        (v) => change({ enabled: v === "on" }), null, "Nach Updates suchen");
      box.replaceChildren(el("span", {}, "Nach Updates suchen"), sw.node,
        u.available ? el("div", { class: "update-note" },
          el("b", {}, "Neue Version " + u.version + " verfügbar"), " (installiert: " + u.current + "). ",
          el("a", { class: "ext", href: u.url, target: "_blank", rel: "noopener" }, "Zur Release-Seite"), " ",
          el("button", { type: "button", class: "act-btn", onclick: () => change({ skip: u.version }) }, "Diese Version überspringen"))
          : null,
        el("small", {}, "Höchstens einmal am Tag fragt die App bei GitHub nach der neuesten Version (ohne Anmeldung). Sie lädt und installiert nichts selbst." +
          (u.current ? " Installiert: " + u.current + "." : "")),
        status);
    }
    S.drawUpdate = draw;
    draw();
    return box;
  }

  // --- Einlesen ---------------------------------------------------------------
  // Fragt alle 500 ms den Stand ab und zeigt ihn unten als Balken („412 von 932 Notizen“).
  // Gibt eine Funktion zurück, die das Abfragen beendet und den Balken ausblendet.
  function watchProgress(getVid) {
    let stopped = false;
    let timer = 0;
    const box = $("tb-progress");
    const fmt = (n) => n.toLocaleString("de-DE");
    async function tick() {
      try {
        const vid = await getVid();
        if (vid && !stopped) {
          const p = await api("GET", "/api/v/" + encodeURIComponent(vid) + "/progress");
          if (!stopped && p.running && p.total > 0) {
            $("tb-progress-bar").max = p.total;
            $("tb-progress-bar").value = p.done;
            $("tb-progress-text").textContent = `${fmt(p.done)} von ${fmt(p.total)} Notizen`;
            box.hidden = false;
          }
        }
      } catch (e) {
        // Die Anzeige ist nur eine Zugabe; Fehler meldet der eigentliche Aufruf.
      }
      if (!stopped) timer = setTimeout(tick, 500);
    }
    timer = setTimeout(tick, 500);
    return () => { stopped = true; clearTimeout(timer); box.hidden = true; };
  }

  let reindexing = false;
  async function reindex(force, quiet) {
    if (!S.active || reindexing) return;
    reindexing = true;
    S.lastReindex = Date.now();
    const vid = S.active;
    const stop = quiet ? () => {} : watchProgress(async () => vid);
    try {
      const res = await api("POST", vpath("index") + (force ? "?force=1" : "")).finally(stop);
      if (!res.skipped) {
        S.gen[vid] = undefined; // eigener Lauf: nächste Abfrage nimmt den Stand als Ausgang
        await loadTree();
        await loadVaults();
        if (!quiet) toast(`${res.report.notes} Notizen eingelesen.`);
        const r = parseHash();
        if (r.view === "home") showHome();
        if (r.view === "note" && !S.current) showNote(r.id, r.anchor);
      }
    } catch (e) {
      if (!quiet) toast(e.message);
    } finally {
      reindexing = false;
    }
  }

  // Automatisches Neu-Einlesen: der Kern liest bei Dateiänderungen selbst neu ein. Die Oberfläche fragt alle 4 s
  // (nur sichtbar), ob ein neuer Lauf fertig ist, und aktualisiert dann Seitenleiste und Überblick.
  let pollTimer = 0;
  function pollChanges() {
    clearTimeout(pollTimer);
    pollTimer = setTimeout(async () => {
      const vid = S.active;
      if (vid && !document.hidden && !reindexing) {
        try {
          const p = await api("GET", vpath("progress"));
          const seen = S.gen[vid];
          if (seen === undefined || p.gen < seen) S.gen[vid] = p.gen;
          else if (p.gen > seen && !p.running && vid === S.active) {
            S.gen[vid] = p.gen;
            await changedOutside();
          }
        } catch (e) { /* nur eine Zugabe */ }
      }
      pollChanges();
    }, 4000);
  }

  async function changedOutside() {
    await loadTree();
    await loadVaults();
    if (S.busy) return;
    const r = parseHash();
    if (r.view === "home") showHome();
    else if (r.view === "orphans") showOrphans();
    else if (r.view === "plans") route();
    else if (r.view === "note" && !S.titles.has(r.id)) showNote(r.id, r.anchor);
  }

  function maybeReindex() {
    if (Date.now() - S.lastReindex >= REINDEX_GAP_MS) reindex(false, true);
  }

  // --- Suche ------------------------------------------------------------------
  const search = { hits: [], sel: 0, timer: 0, seq: 0, plTimer: 0, calTimer: 0 };

  function openSearch() {
    if (!S.active) return;
    $("tb-search").hidden = false;
    const q = $("tb-q");
    q.value = "";
    showRecentHits();
    q.focus();
  }

  function closeSearch() {
    $("tb-search").hidden = true;
  }

  function showRecentHits() {
    const ids = (S.ui.recent[S.active] || []).filter((id) => S.titles.has(id)).slice(0, 10);
    $("tb-search-hint").textContent = ids.length ? "Zuletzt geöffnet" : "Tippe, um zu suchen.";
    drawHits(ids.map((id) => ({ id, title: titleOf(id), folder: id.includes("/") ? id.slice(0, id.lastIndexOf("/")) : "", snippet_html: "" })));
  }

  // Stufe 8a: Befehle in ⌘K. Treffer, wenn jedes Suchwort (ab 3 Zeichen) einen Wortanfang im Namen oder
  // in einem Stichwort trifft. Sie stehen nach den Notizen, damit Enter weiter die beste Notiz öffnet.
  const COMMAND_MIN_CHARS = 3;
  function commandHits(q) {
    const words = q.toLowerCase().split(/\s+/).filter(Boolean);
    if (!words.length || words.some((w) => w.length < COMMAND_MIN_CHARS)) return [];
    const cmds = [];
    if (S.current) {
      const id = S.current.id, on = isTrashMarked(id);
      cmds.push({ title: on ? "Vormerkung aufheben" : "Zum Löschen vormerken", keys: "löschen vormerken papierkorb", run: () => toggleTrashMark(id) });
    }
    cmds.push({ title: "Löschliste öffnen", keys: "löschen löschliste papierkorb vorgemerkt", run: () => { location.hash = "#/loeschen"; } });
    cmds.push(...extraCommands());
    return cmds.filter((c) => {
      const hay = (c.title + " " + c.keys).toLowerCase().split(/[\s\-.]+/);
      return words.every((w) => hay.some((h) => h.startsWith(w)));
    }).map((c) => ({ kind: "cmd", title: c.title, run: c.run, folder: "Befehl" }));
  }
  function extraCommands() {
    return [{ title: "Einrichtungs-Prompt", keys: "claude code einrichten anweisungen vorschläge claude.md", run: () => { location.hash = "#/einrichtungs-prompt"; } }];
  }

  function drawHits(hits) {
    search.hits = hits;
    search.sel = 0;
    clearTimeout(search.plTimer);
    const ul = $("tb-hits");
    ul.replaceChildren(...hits.map((h, i) => {
      const snip = el("div", { class: "hit-snip" });
      snip.innerHTML = h.snippet_html; // vom Kern escaped, nur <mark> eingefügt
      const pdf = h.kind === "pdf";
      const image = h.kind === "image";
      const marked = h.id && !h.kind && isTrashMarked(h.id);  // K2: vorgemerkte blasser
      return el("li", {
        role: "option", "aria-selected": i === 0 ? "true" : "false",
        class: [pdf ? "hit-pdf" : image ? "hit-pdf hit-image" : "", h.kind === "cmd" ? "hit-cmd" : "", marked ? "marked" : ""].filter(Boolean).join(" ") || null,
        title: marked ? "Zum Löschen vorgemerkt" : null,
        onmousemove: () => selectHit(i), onclick: () => chooseHit(i),
      }, pdf ? el("span", { class: "hit-icon", title: "PDF" }, sideIcon("pdf")) : null,
        image ? el("span", { class: "hit-icon", title: "Bild" }, sideIcon("img")) : null,
        el("span", { class: "hit-title" }, h.title),
        pdf ? el("span", { class: "hit-page" }, "Seite " + h.page + (h.ocr ? " · erkannt" : "")) : null,
        image ? el("span", { class: "hit-page" }, "Bild · erkannt") : null,
        h.folder ? el("span", { class: "hit-folder" }, h.folder) : null,
        h.snippet_html ? snip : null);
    }));
  }

  function selectHit(i) {
    const items = [...$("tb-hits").children].filter((li) => li.getAttribute("role") === "option");
    if (!items.length) return;
    search.sel = (i + items.length) % items.length;
    items.forEach((li, k) => li.setAttribute("aria-selected", k === search.sel ? "true" : "false"));
    items[search.sel].scrollIntoView({ block: "nearest" });
  }

  // Stufe 6 (V23): Paperless-Treffer als eigene Gruppe nach den Notizen. Ab 3 Zeichen, nach 300 ms Pause,
  // höchstens 5. Ein Fehler zeigt nur einen Hinweis; die Notiztreffer bleiben unberührt.
  function paperlessHits(q) {
    clearTimeout(search.plTimer);
    if (!S.paperless.enabled || q.trim().length < 3) return;
    const seq = search.seq;
    search.plTimer = setTimeout(async () => {
      const ul = $("tb-hits");
      const head = el("li", { role: "presentation", class: "hit-group" }, sideIcon("paper"), el("span", {}, "Paperless"));
      let r;
      try { r = await api("GET", "/api/paperless/search?limit=5&q=" + encodeURIComponent(q)); }
      catch (e) {
        if (seq !== search.seq) return;
        ul.append(head, el("li", { role: "presentation", class: "hit-note" }, e.status === 502 ? "Paperless nicht erreichbar." : e.message));
        return;
      }
      if (seq !== search.seq) return;
      const base = search.hits.length;
      const items = r.results.map((d) => ({ kind: "paperless", id: d.id, title: d.title, doc: d }));
      if (r.count) items.push({ kind: "paperless-all", q, title: "Alle " + r.count.toLocaleString("de-DE") + " Treffer in Paperless" });
      search.hits = search.hits.concat(items);
      ul.append(head, ...(items.length ? items.map((h, k) => {
        const i = base + k;
        if (h.kind === "paperless-all") {
          return el("li", { role: "option", "aria-selected": "false", class: "hit-all", onmousemove: () => selectHit(i), onclick: () => chooseHit(i) }, h.title);
        }
        const d = h.doc;
        return el("li", { role: "option", "aria-selected": "false", class: "hit-paperless", onmousemove: () => selectHit(i), onclick: () => chooseHit(i) },
          el("span", { class: "hit-icon", title: "Paperless" }, sideIcon("paper")),
          el("span", { class: "hit-title" }, d.title),
          el("span", { class: "hit-folder" }, [d.created ? window.TBPages.fmtDate(d.created) : "", d.correspondent].filter(Boolean).join(" · ")),
          d.snippet ? el("div", { class: "hit-snip" }, d.snippet) : null);
      }) : [el("li", { role: "presentation", class: "hit-note" }, "Keine Treffer in Paperless.")]));
      if (base === 0 && items.length) { search.sel = -1; selectHit(0); }
    }, 300);
  }

  // Stufe 7 (V29): Termine als eigene Gruppe, ab 3 Zeichen, höchstens 5. Aus oder ohne Erlaubnis: keine Gruppe.
  function calendarHits(q) {
    clearTimeout(search.calTimer);
    if (q.trim().length < 3) return;
    const seq = search.seq;
    search.calTimer = setTimeout(async () => {
      let r;
      try { r = await api("GET", "/api/calendar/search?vault=" + encodeURIComponent(S.active || "") + "&q=" + encodeURIComponent(q)); }
      catch (e) { return; }
      if (seq !== search.seq || !r.events.length) return;
      const ul = $("tb-hits");
      const base = search.hits.length;
      const items = r.events.map((e) => ({ kind: "event", title: e.title, event: e }));
      search.hits = search.hits.concat(items);
      ul.append(el("li", { role: "presentation", class: "hit-group" }, sideIcon("cal"), el("span", {}, "Termine")),
        ...items.map((h, k) => el("li", { role: "option", "aria-selected": "false", class: "hit-event", onmousemove: () => selectHit(base + k), onclick: () => chooseHit(base + k) },
          el("span", { class: "hit-title" }, h.title),
          el("span", { class: "hit-folder" }, [window.TBPages.fmtDate(h.event.start.slice(0, 10)), window.TBCalendar.timeOf(h.event), h.event.location].filter(Boolean).join(" · ")))));
      if (base === 0) { search.sel = -1; selectHit(0); }
    }, 300);
  }

  function chooseHit(i) {
    const h = search.hits[i];
    if (!h) return;
    closeSearch();
    if (h.kind === "cmd") { h.run(); return; }
    if (h.kind === "event") { location.hash = h.event.daily ? noteHref(h.event.daily) : "#/termine/" + h.event.start.slice(0, 10); return; }
    if (h.kind === "paperless") { location.hash = "#/paperless/" + encodeURIComponent(h.id); return; }
    if (h.kind === "paperless-all") { location.hash = "#/paperless?q=" + encodeURIComponent(h.q); return; }
    if (h.kind === "image" && h.note) { location.hash = noteHref(h.note); return; }  // K1: Notiz mit dem Bild
    if (h.kind === "pdf" || h.kind === "image") {  // im Standardprogramm (Vorschau); der Kern prüft den Pfad
      api("POST", vpath("open?path=" + encodeURIComponent(h.path))).then(
        () => toast(h.kind === "image" ? h.title : h.title + ": Seite " + h.page), (e) => toast(e.message));
      return;
    }
    location.hash = noteHref(h.id);
  }

  function onQuery() {
    clearTimeout(search.timer);
    const q = $("tb-q").value;
    if (!q.trim()) { showRecentHits(); return; }
    search.timer = setTimeout(async () => {
      const seq = ++search.seq;
      try {
        const found = await api("GET", vpath("search?q=" + encodeURIComponent(q)));
        if (seq !== search.seq) return;
        const hits = found.concat(commandHits(q));  // Befehle nach den Notizen (Stufe 8a)
        $("tb-search-hint").textContent = hits.length ? "" : (S.paperless.enabled ? "Keine Treffer in den Notizen." : "Keine Treffer.");
        drawHits(hits);
        paperlessHits(q);
        calendarHits(q);
      } catch (e) {
        if (seq !== search.seq) return;
        drawHits(commandHits(q));
        if (e.status === 409) {
          $("tb-search-hint").replaceChildren(e.message + " ", el("button", {
            type: "button", class: "hint-btn",
            onclick: async () => { closeSearch(); await reindex(true, false); },
          }, "Neu einlesen"));
        } else {
          $("tb-search-hint").textContent = e.message;
        }
      }
    }, 80);
  }

  // Anhänge wie PDF öffnen im Standardprogramm (macOS: Vorschau). Der Kern prüft den Pfad.
  async function openFile(a) {
    const url = new URL(a.href, location.href);
    const marker = "/file/";
    const at = url.pathname.indexOf(marker);
    if (at < 0) return;
    let rel;
    try { rel = decodeURIComponent(url.pathname.slice(at + marker.length)); } catch (e) { return; }
    try {
      await api("POST", vpath("open?path=" + encodeURIComponent(rel)));
    } catch (e) {
      toast(e.message);
    }
  }

  // --- Ereignisse --------------------------------------------------------------
  function bind() {
    $("tb-back").addEventListener("click", () => history.back());
    $("tb-fwd").addEventListener("click", () => history.forward());
    $("tb-search-btn").addEventListener("click", openSearch);
    $("tb-q").addEventListener("input", onQuery);
    $("tb-q").addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown") { e.preventDefault(); selectHit(search.sel + 1); }
      else if (e.key === "ArrowUp") { e.preventDefault(); selectHit(search.sel - 1); }
      else if (e.key === "Enter") { e.preventDefault(); chooseHit(search.sel); }
      else if (e.key === "Escape") { e.preventDefault(); closeSearch(); }
    });
    $("tb-search").addEventListener("click", (e) => { if (e.target.id === "tb-search") closeSearch(); });
    $("tb-lightbox").addEventListener("click", () => { $("tb-lightbox").hidden = true; });
    $("tb-vault").addEventListener("change", async (e) => {
      if (e.target.value === "__add") { renderVaultPicker(); location.hash = "#/einrichtung"; return; }
      S.active = e.target.value;
      S.ui.active_vault = S.active;
      S.open.clear();
      saveUi();
      await loadTree();
      location.hash = "#/";
      route();
    });
    $("tb-view").addEventListener("click", (e) => {
      const img = e.target.closest(".content img");
      if (img) {
        $("tb-lightbox-img").src = img.src;
        $("tb-lightbox-img").alt = img.alt;
        $("tb-lightbox").hidden = false;
        return;
      }
      const file = e.target.closest("a.file");
      if (file) {
        e.preventDefault();
        openFile(file);
        return;
      }
      const pl = e.target.closest("a.paperless[data-paperless]");
      if (pl) {  // K5: Verweis auf Paperless öffnet das Dokument in der App
        e.preventDefault();
        location.hash = "#/paperless/" + encodeURIComponent(pl.dataset.paperless);
        return;
      }
      const a = e.target.closest("a.ext");
      if (a && !shell) {
        e.preventDefault();
        window.open(a.href, "_blank", "noopener");
      }
    });
    document.addEventListener("keydown", (e) => {
      if (e.metaKey && !e.altKey && e.key.toLowerCase() === "k") { e.preventDefault(); openSearch(); }
      else if (e.metaKey && e.shiftKey && e.key.toLowerCase() === "r") { e.preventDefault(); randomNote(); }
      else if (e.metaKey && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "d" && !shell) { e.preventDefault(); dailyNote(); }
      else if (e.metaKey && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "f" && !shell && S.current) { e.preventDefault(); openFind(); }
      else if (e.metaKey && e.altKey && (e.code === "KeyE") && !shell) { e.preventDefault(); openInEditor(); }
      else if (e.metaKey && e.altKey && e.code === "KeyM" && !shell) { e.preventDefault(); commentSelection(); }
      else if (e.metaKey && e.altKey && e.key === "Backspace" && !shell && S.current) { e.preventDefault(); toggleTrashMark(S.current.id); }
      else if (e.metaKey && e.shiftKey && !e.altKey && e.code === "KeyE" && !shell && S.current) { e.preventDefault(); openEntry(); }
      else if (e.metaKey && ["1", "2", "3"].includes(e.key) && !e.shiftKey && !e.altKey) {
        e.preventDefault();
        showOverview(window.TBOverview.MODES[Number(e.key) - 1][0]);
      }
      else if (e.metaKey && e.key === "[") { e.preventDefault(); history.back(); }
      else if (e.metaKey && e.key === "]") { e.preventDefault(); history.forward(); }
      else if (e.key === "Escape") { closeSearch(); closeNoteMenu(); $("tb-lightbox").hidden = true; }
    });
    document.addEventListener("visibilitychange", () => { if (!document.hidden) maybeReindex(); });
    $("tb-view").addEventListener("mouseover", (e) => {
      const a = e.target.closest(".content a.wl[data-note]");
      if (a && a !== peek.link) showPeek(a);
    });
    $("tb-view").addEventListener("mouseout", (e) => {
      const a = e.target.closest(".content a.wl[data-note]");
      if (a && !a.contains(e.relatedTarget)) hidePeek();
    });
    window.addEventListener("hashchange", hidePeek);
    $("tb-scroller").addEventListener("scroll", hidePeek, { passive: true });
    mqDark.addEventListener("change", schemeChanged);
    window.addEventListener("hashchange", route);
  }

  // --- Schnittstelle für die Mac-Hülle ---------------------------------------
  window.TheBrain = {
    openSearch,
    reindex: () => reindex(true, false),
    windowFocused: () => { maybeReindex(); refreshCalendar(); },
    // Antwort der Hülle auf „Zugriff erlauben“ (Kalender, V27)
    calendarAccess(granted) {
      const fn = S.calendarAccess;
      S.calendarAccess = null;
      if (fn) fn(!!granted);
    },
    folderPicked(path) {
      if (S.onFolderPicked) { S.onFolderPicked(path); return; }
      if (parseHash().view !== "setup") { S.pendingSetup = path; location.hash = "#/einrichtung"; return; }
      if (setupPath) setupPath.value = path;
      const name = $("tb-setup-name");
      if (name && !name.value) name.placeholder = basename(path.replace(/\/+$/, ""));
    },
    // Ordner aus dem Finder aufs Fenster oder Dock-Symbol gezogen. note: Hinweis der Hülle (z. B. mehrere Ordner)
    async folderDropped(path, note) {
      await started;
      if (note) toast(note);
      const norm = (p) => String(p || "").normalize("NFC").replace(/\/+$/, "");
      let vaults = [];
      try { vaults = await api("GET", "/api/vaults"); } catch (e) { toast(e.message); return; }
      const known = vaults.find((v) => norm(v.path) === norm(path));
      if (known) {
        S.vaults = vaults;
        if (known.id !== S.active) {
          S.active = known.id;
          S.ui.active_vault = known.id;
          S.open.clear();
          saveUi();
          renderVaultPicker();
          await loadTree();
        }
        toast(`„${known.name}“ ist schon eingebunden.`);
        if (parseHash().view === "home") route(); else location.hash = "#/";
        return;
      }
      TheBrainApi.folderPicked(path);
    },
    notice(msg) { toast(String(msg || "")); },
    randomNote,
    showOverview,
    newPlan() { location.hash = "#/vorplanung"; },
    dailyNote,
    openInEditor,
    openEntry,
    findInNote: () => openFind(),
    comment: () => commentSelection(),
    trashMark() { if (S.current) toggleTrashMark(S.current.id); else toast("Erst eine Notiz öffnen."); },
    go(hash) { if (/^#\/[a-z]+$/.test(hash)) location.hash = hash; },
    focusCapture() { const t = document.querySelector(".capture-text"); if (t) t.focus(); },
  };
  const TheBrainApi = window.TheBrain;

  async function start() {
    bind();
    try {
      S.ui = await api("GET", "/api/state");
      applyAppearance();
      await loadVaults();
      await loadTree();
    } catch (e) {
      setView(errorBox(e.message, false));
      return;
    }
    S.lastReindex = Date.now(); // der Kern liest beim Start ohnehin alles ein
    route();
    if ($("tb-run") && window.TBRuns) S.runWatch = window.TBRuns.watcher(runsCtx(), $("tb-run"), runEnded);
    if ($("tb-check") && window.TBCheck) S.checkWatch = window.TBCheck.watcher(careCtx(), $("tb-check"), checkEnded);
    loadPaperless();
    checkUpdate();
    pollChanges();
  }

  let markStarted;
  const started = new Promise((res) => { markStarted = res; });
  document.addEventListener("DOMContentLoaded", () => start().finally(markStarted));
})();
