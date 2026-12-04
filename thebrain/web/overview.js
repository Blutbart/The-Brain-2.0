/* The Brain 2.0 – Überblick mit drei Ansichten: Schichten, Wolke, Liste.
   Die Wolke zeichnet nur, was der Kern berechnet hat (/overview). Schmuck (Sterne, Nebel, Staub) entsteht
   aus einem Zufallsgenerator mit festem Startwert aus der Kennung, sieht also bei jedem Öffnen gleich aus.
   Titel und Namen gehen nur über textContent bzw. fillText in die Seite, nie als HTML. */
"use strict";

(function () {
  const DARK = ["#4fd1ff", "#a78bfa", "#f472b6", "#fbbf24", "#a3e635", "#2dd4bf", "#fb923c", "#60a5fa", "#fb7185", "#4ade80", "#c084fc", "#facc15"];
  const LIGHT = ["#0b7fb3", "#6d4fd8", "#c42f86", "#b7790a", "#5f8f12", "#0f8f80", "#c8580f", "#2a62d6", "#c93a52", "#1e8f4a", "#8b3fd1", "#a68406"];
  const EL = 1.3, EU = 1.15;          // Nebel längs des Rings und in Richtung Mitte gestreckt (wie layout.py)
  const DUST_MAX = 20000;             // Staubkörner insgesamt
  // Sternenhimmel: eine Kachel in Bildschirm-Koordinaten, nahtlos wiederholt, füllt jede Fenstergröße
  const TILE = 1024;                  // Kantenlänge der Kachel in Bildpunkten
  const STAR_AREA = 2500;             // etwa ein Stern je 2.500 Bildpunkte² (Dichte „normal“)
  const STAR_DENSITY = { few: 0.5, normal: 1, many: 2 };
  const STARS_MAX = 4000;             // höchstens so viele Sterne je Bild
  const STAR_PARALLAX = 0.15;         // Kachel wandert beim Ziehen leicht mit, der Zoom ändert die Sterne nicht
  const FPS = 30;
  const MODES = [["layers", "Schichten"], ["cloud", "Wolke"], ["list", "Liste"]];
  const memory = new Map();           // Tresor -> Ausschnitt, Zoom und Auswahl, für die Sitzung
  let todayOpen = true;               // Stufe 8b: Tafel „Heute“ offen oder eingeklappt (für die Sitzung)
  const SAT_SPEED = 0.025;            // Umlauf der Satelliten (Bogenmaß je Sekunde)
  const fmt = (n) => Number(n || 0).toLocaleString("de-DE");

  function hash(str) {
    let h = 2166136261;
    for (let i = 0; i < str.length; i++) { h ^= str.charCodeAt(i); h = Math.imul(h, 16777619); }
    return (h >>> 0) % 2147483646 + 1;
  }
  function rng(seedText) {
    let s = hash(seedText);
    return () => (s = s * 16807 % 2147483647) / 2147483647;
  }
  // replaceChildren ohne leere Einträge (null, false), sonst stünde „null“ als Text da
  function fill(node, ...children) {
    node.replaceChildren(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
  }
  const svgNS = "http://www.w3.org/2000/svg";
  const ICONS = {
    tag: [["path", { d: "M3 12V4h8l10 10-8 8z" }], ["circle", { cx: 7.5, cy: 8, r: 1.5 }]],
    link: [["path", { d: "M10 14a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-1 1" }], ["path", { d: "M14 10a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l1-1" }]],
    broken: [["path", { d: "M10 14a5 5 0 0 0 7 0l1-1M14 10a5 5 0 0 0-7 0l-1 1M4 4l16 16" }]],
    orphan: [["circle", { cx: 12, cy: 12, r: 4 }], ["path", { d: "M12 2v3M12 19v3M2 12h3M19 12h3" }]],
    twin: [["circle", { cx: 8, cy: 12, r: 4 }], ["circle", { cx: 16, cy: 12, r: 4 }]],
    img: [["rect", { x: 3, y: 4, width: 18, height: 16, rx: 2 }], ["circle", { cx: 9, cy: 10, r: 2 }], ["path", { d: "M21 17l-5-5-9 8" }]],
    doc: [["path", { d: "M6 2h9l5 5v15H6z" }], ["path", { d: "M14 2v6h6M9 13h8M9 17h6" }]],
    spark: [["path", { d: "M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5L18 18M6 18l2.5-2.5M15.5 8.5L18 6" }]],
    tpl: [["rect", { x: 4, y: 3, width: 16, height: 18, rx: 2 }], ["path", { d: "M8 8h8M8 12h8M8 16h4" }]],
    term: [["rect", { x: 3, y: 4, width: 18, height: 16, rx: 2 }], ["path", { d: "M7 9l3 3-3 3M12 15h5" }]],
    api: [["path", { d: "M4 15a4 4 0 0 1 2-7.5A6 6 0 0 1 17.5 9 3.5 3.5 0 0 1 18 16H6" }]],
    paper: [["path", { d: "M5 3h10l4 4v14H5z" }], ["path", { d: "M8 10h8M8 14h8M8 18h5" }]],
    key: [["circle", { cx: 8, cy: 15, r: 4 }], ["path", { d: "M11 12l9-9M17 6l3 3M15 8l2 2" }]],
    // Seitenleiste und Kopfleiste
    plus: [["path", { d: "M12 5v14M5 12h14" }]],
    trash: [["path", { d: "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v6M14 11v6" }]],
    plan: [["rect", { x: 4, y: 3, width: 16, height: 18, rx: 2 }], ["path", { d: "M8 8l1.5 1.5L12 7M8 14l1.5 1.5L12 13M14 8.5h2M14 14.5h2" }]],
    dice: [["rect", { x: 4, y: 4, width: 16, height: 16, rx: 3 }], ["circle", { cx: 9, cy: 9, r: 1 }], ["circle", { cx: 15, cy: 15, r: 1 }], ["circle", { cx: 12, cy: 12, r: 1 }]],
    star: [["path", { d: "M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z" }]],
    clock: [["circle", { cx: 12, cy: 12, r: 8.5 }], ["path", { d: "M12 7.5V12l3 2" }]],
    collapse: [["path", { d: "M7 4l5 5 5-5M7 20l5-5 5 5" }]],
    expand: [["path", { d: "M7 9l5-5 5 5M7 15l5 5 5-5" }]],
    cloud: [["circle", { cx: 12, cy: 12, r: 3 }], ["circle", { cx: 5, cy: 7, r: 1.6 }], ["circle", { cx: 19, cy: 8, r: 1.6 }], ["circle", { cx: 17, cy: 18, r: 1.6 }], ["circle", { cx: 6, cy: 17, r: 1.6 }], ["path", { d: "M6.4 8l3.2 2.3M17.6 9l-3.1 1.8M16 16.7l-2-2.2M7.3 16l2.4-2" }]],
    layers: [["path", { d: "M12 3l9 5-9 5-9-5z" }], ["path", { d: "M3 13l9 5 9-5" }], ["path", { d: "M3 17.5l9 5 9-5" }]],
    list: [["path", { d: "M8 6h13M8 12h13M8 18h13" }], ["circle", { cx: 4, cy: 6, r: 1 }], ["circle", { cx: 4, cy: 12, r: 1 }], ["circle", { cx: 4, cy: 18, r: 1 }]],
    gear: [["circle", { cx: 12, cy: 12, r: 3 }], ["path", { d: "M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1" }]],
    check: [["circle", { cx: 12, cy: 12, r: 9 }], ["path", { d: "M7.5 12.5l3 3 6-6.5" }]],
    dot: [["circle", { cx: 12, cy: 12, r: 8 }]],
    // Stufe 5
    shield: [["path", { d: "M12 3l8 3v6c0 4.5-3.4 8-8 9-4.6-1-8-4.5-8-9V6z" }], ["path", { d: "M8.5 12l2.5 2.5 4.5-5" }]],
    bell: [["path", { d: "M6 16V11a6 6 0 0 1 12 0v5l2 2H4z" }], ["path", { d: "M10 20a2 2 0 0 0 4 0" }]],
    task: [["rect", { x: 4, y: 4, width: 16, height: 16, rx: 3 }], ["path", { d: "M8 12l3 3 5-6" }]],
    history: [["path", { d: "M4 12a8 8 0 1 0 2.3-5.6L4 8.7" }], ["path", { d: "M4 4v4.7h4.7M12 8v4l3 2" }]],
    day: [["rect", { x: 3.5, y: 5, width: 17, height: 15, rx: 2 }], ["path", { d: "M3.5 10h17M8 3v4M16 3v4" }]],
    pdf: [["path", { d: "M6 2h9l5 5v15H6z" }], ["path", { d: "M14 2v6h6" }], ["path", { d: "M9 17v-4h1.5a1.3 1.3 0 0 1 0 2.6H9" }]],
    // Stufe 7
    care: [["path", { d: "M14 3l-6 9M5 13h8l-1 8H6z" }], ["path", { d: "M8 17h4" }]],
    comment: [["path", { d: "M4 5h16v11H9l-5 4z" }], ["path", { d: "M8 9h8M8 12h5" }]],
    warn: [["path", { d: "M12 3l10 18H2z" }], ["path", { d: "M12 10v5M12 18v.5" }]],
    empty: [["rect", { x: 5, y: 3, width: 14, height: 18, rx: 2, "stroke-dasharray": "3 2" }]],
    cal: [["rect", { x: 3.5, y: 5, width: 17, height: 15, rx: 2 }], ["path", { d: "M3.5 10h17M8 3v4M16 3v4M8 14h2M12 14h2M8 17h2" }]],
    // Hilfe
    help: [["circle", { cx: 12, cy: 12, r: 9 }], ["path", { d: "M9.6 9.4a2.5 2.5 0 1 1 3.4 2.4c-.6.3-1 .8-1 1.5v.7M12 17v.5" }]],
  };
  function icon(name) {
    const s = document.createElementNS(svgNS, "svg");
    s.setAttribute("viewBox", "0 0 24 24");
    s.setAttribute("aria-hidden", "true");
    for (const [tag, attrs] of ICONS[name] || []) {
      const e = document.createElementNS(svgNS, tag);
      for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, String(v));
      s.append(e);
    }
    return s;
  }

  function mount(root, host) {
    const { el, api, vpath } = host;
    const vid = host.vaultId;
    const st = {
      mode: host.ui().overview_mode || "cloud",
      data: null, layers: null, alive: true,
      view: null, W: 0, H: 0, dpr: 1, fitK: 1,
      sel: -1, hov: -1, hovMid: false, raf: 0, lastFrame: 0, t0: performance.now(), t: 0,
      staticBase: "", staticView: null, staticTimer: 0, lastInteract: 0, previewSeq: 0, customBroken: false,
      growth: null, newIdx: [], chIdx: [], sats: [], satPos: [], hovSat: -1, todayList: false,
    };

    // --- Gerüst ---------------------------------------------------------------
    const canvas = el("canvas", { class: "ov-canvas", role: "img", "aria-label": "Wolke aller Notizen" });
    const ctx = canvas.getContext("2d");
    const stat = document.createElement("canvas");
    const sctx = stat.getContext("2d");
    const tip = el("div", { class: "ov-tip", hidden: true });
    const panel = el("aside", { class: "ov-panel", hidden: true, "aria-label": "Vorschau" });
    const empty = el("div", { class: "ov-empty", hidden: true });
    const todayBox = el("div", { class: "ov-today", hidden: true, "aria-label": "Wissenszuwachs heute" });
    const todayBtn = el("button", { type: "button", class: "ov-today-btn", hidden: true,
      onclick: () => { todayOpen = true; renderToday(); } });
    const stage = el("div", { class: "ov-stage" }, canvas, tip, panel, empty, todayBox, todayBtn);
    const layersPane = el("div", { class: "ov-pane ov-layers", hidden: true });
    const listPane = el("div", { class: "ov-pane ov-list", hidden: true });
    const box = el("div", { class: "ov" }, stage, layersPane, listPane);
    fill(root, box);

    const stats = el("span", { class: "ov-stats" });
    const modeSeg = host.modeNav || { set() {} };  // die Leiste „Schichten · Wolke · Liste“ gehört der App
    // Form der Wolke direkt in der Leiste (dieselbe Einstellung wie unter Einstellungen → Darstellung)
    const shapePick = host.cloudShapes ? el("select", { class: "ov-shape", "aria-label": "Form der Wolke", title: "Form der Wolke" },
      host.cloudShapes.map(([v, label]) => el("option", { value: v }, label))) : null;
    if (shapePick) {
      shapePick.value = host.appearance().shape || "ring";
      shapePick.addEventListener("change", () => host.setAppearance({ shape: shapePick.value }));
    }
    fill(host.barTools, stats, shapePick);

    const scr = (x, y) => [st.view.x + x * st.view.k, st.view.y + y * st.view.k];
    const appearance = () => host.appearance();
    const motion = () => host.motion();

    // --- Daten ----------------------------------------------------------------
    function prepare(o) {
      const nodes = o.nodes, clusters = o.clusters;
      const out = nodes.map(() => []), back = nodes.map(() => []);
      for (const [i, j] of o.edges) { if (nodes[i] && nodes[j]) { out[i].push(j); back[j].push(i); } }
      const idx = new Map(nodes.map((n, i) => [n.id, i]));
      clusters.forEach((c) => { c.members = []; });
      nodes.forEach((n, i) => { if (clusters[n.c]) clusters[n.c].members.push(i); });
      clusters.forEach((c) => c.members.sort((a, b) => (nodes[b].in - nodes[a].in) || (nodes[a].id < nodes[b].id ? -1 : 1)));
      const center = o.center_r || 120;
      const mid = clusters.find((c) => c.center) || null;
      const shape = o.shape || "ring", free = shape === "band" || shape === "brain";
      let world = center * 1.6, cx0 = 0, cy0 = 0;
      clusters.forEach((c) => { world = Math.max(world, Math.hypot(c.x, c.y) + c.r * 1.5 + 60); });
      if (free) {
        // Band und Gehirn liegen nicht rund um die Mitte: Ausschnitt nach dem umschließenden Rechteck
        let x0 = -center, y0 = -center, x1 = center, y1 = center;
        const grow = (x, y, m) => { x0 = Math.min(x0, x - m); y0 = Math.min(y0, y - m); x1 = Math.max(x1, x + m); y1 = Math.max(y1, y + m); };
        nodes.forEach((n) => grow(n.x, n.y, 30));
        clusters.forEach((c) => { if (c.lx != null) grow(c.lx, c.ly, 70); });
        if (o.sat_r) grow(0, 0, o.sat_r + 14);
        cx0 = (x0 + x1) / 2; cy0 = (y0 + y1) / 2;
        world = Math.max((x1 - x0) / 2, (y1 - y0) / 2);
      }
      // Schmuck: Nebelflecken und Staub je Bereich, Startwert aus der Bereichs-Kennung
      // Die Tresor-Wolke in der Mitte sieht aus wie ein Bereich (nur rund statt gestreckt, in der Leuchtfarbe)
      const dustWant = (c) => Math.round(c.count * 2.2 + 60);
      const want = clusters.reduce((s, c) => s + dustWant(c), 0);
      const dustScale = want > DUST_MAX ? DUST_MAX / want : 1;
      clusters.forEach((c) => {
        const r = rng("nebel:" + c.id), a = c.angle;
        const el2 = c.center ? 1 : EL, eu2 = c.center ? 1 : EU, spread = c.center ? 1.0 : 1.2;
        const map = (lx, ly) => [-Math.sin(a) * lx * el2 + Math.cos(a) * ly * eu2, Math.cos(a) * lx * el2 + Math.sin(a) * ly * eu2];
        if (shape !== "ring" && !c.center && c.members.length) {
          // andere Formen: Nebelflecken folgen den Notizen des Bereichs statt einem Kreis um den Mittelpunkt
          const m = c.members, step = Math.max(1, Math.floor(m.length / 12)), rb = Math.max(14, c.r * (free ? 0.42 : 0.5));
          c.blobs = [];
          for (let q = 0; q < m.length; q += step) {
            const n = nodes[m[q]];
            c.blobs.push({ dx: n.x - c.x, dy: n.y - c.y, r: rb * (0.75 + r() * 0.5), a: "30" });
          }
        } else {
          c.blobs = [{ dx: 0, dy: 0, r: c.r * 1.5, a: "14" }];
          for (let k = 0; k < 10; k++) {
            const [dx, dy] = map((r() - 0.5) * c.r * spread, (r() - 0.5) * c.r * spread * 0.92);
            c.blobs.push({ dx, dy, r: c.r * (0.5 + r() * 0.4), a: "36" });
          }
        }
        const pool = c.blobs.length > 1 && c.blobs[0].a === "14" ? c.blobs.slice(1) : c.blobs;
        const nd = Math.round(dustWant(c) * dustScale);
        c.dust = new Array(nd);
        for (let k = 0; k < nd; k++) {
          const b = pool[Math.floor(r() * pool.length)], u = r() * 2 * Math.PI, v = Math.sqrt(r()) * b.r * 0.95;
          c.dust[k] = { x: c.x + b.dx + Math.cos(u) * v, y: c.y + b.dy + Math.sin(u) * v, a: 0.25 + r() * 0.6, s: 0.5 + r() * 0.7 };
        }
        c.lineStar = null; // Sternbild-Linien erst bei Bedarf
      });
      const sr = rng("sterne:" + vid);
      const perTile = Math.round(TILE * TILE / STAR_AREA * STAR_DENSITY.many);
      const stars = new Array(perTile);  // Reihenfolge zufällig, „wenige/normal“ nehmen den Anfang
      for (let k = 0; k < perTile; k++) {
        stars[k] = { x: sr() * TILE, y: sr() * TILE, a: 0.15 + sr() ** 2 * 0.75, s: 0.4 + sr() ** 3 * 1.4, ph: sr() * 6.3 };
      }
      const nerves = shape === "brain" ? nerveLines(nodes) : [];
      return { ...o, shape, out, back, idx, world, cx0, cy0, center, mid, stars, nerves };
    }

    // Gehirn: feine Nervenbahnen, jede Notiz zu ihren zwei nächsten Nachbarn im selben Bereich (Raster statt alle Paare)
    function nerveLines(nodes) {
      if (nodes.length < 2) return [];
      let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
      nodes.forEach((n) => { x0 = Math.min(x0, n.x); y0 = Math.min(y0, n.y); x1 = Math.max(x1, n.x); y1 = Math.max(y1, n.y); });
      const cell = Math.max(4, Math.sqrt(((x1 - x0) * (y1 - y0) * 0.7) / nodes.length) * 1.8), grid = new Map();
      const key = (gx, gy) => gx * 100003 + gy;
      nodes.forEach((n, i) => {
        const k = key(Math.floor(n.x / cell), Math.floor(n.y / cell));
        if (!grid.has(k)) grid.set(k, []);
        grid.get(k).push(i);
      });
      const pairs = [];
      nodes.forEach((n, i) => {
        const gx = Math.floor(n.x / cell), gy = Math.floor(n.y / cell), near = [];
        for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) {
          for (const j of grid.get(key(gx + dx, gy + dy)) || []) {
            if (j === i || nodes[j].c !== n.c) continue;
            const d = (nodes[j].x - n.x) ** 2 + (nodes[j].y - n.y) ** 2;
            if (d < cell * cell) near.push([d, j]);
          }
        }
        near.sort((a, b) => a[0] - b[0]);
        for (const [, j] of near.slice(0, 2)) if (i < j) pairs.push([i, j]);
      });
      return pairs;
    }

    // Sternbilder: die acht meistverlinkten Notizen eines Bereichs, jede an die nächste schon verbundene
    function topLines(c) {
      if (c.topStar) return c.topStar;
      const N = st.data.nodes, top = c.members.slice(0, 8), pairs = [];
      for (let q = 1; q < top.length; q++) {
        let best = top[0], bd = Infinity;
        for (let p = 0; p < q; p++) {
          const d = (N[top[p]].x - N[top[q]].x) ** 2 + (N[top[p]].y - N[top[q]].y) ** 2;
          if (d < bd) { bd = d; best = top[p]; }
        }
        pairs.push([top[q], best]);
      }
      c.topStar = pairs;
      return pairs;
    }

    function starLines(c) {
      // Sternbild: jede Notiz an die nächstgelegene schon gesetzte Notiz desselben Bereichs (bei großen Bereichen gedeckelt)
      if (c.lineStar) return c.lineStar;
      const N = st.data.nodes, m = c.members, pairs = [];
      for (let i = 1; i < m.length; i++) {
        const n = N[m[i]];
        let best = -1, bd = Infinity;
        for (let k = Math.max(0, i - 200); k < i; k++) {
          const q = N[m[k]], d = (q.x - n.x) ** 2 + (q.y - n.y) ** 2;
          if (d < bd) { bd = d; best = m[k]; }
        }
        pairs.push([m[i], best]);
      }
      c.lineStar = pairs;
      return pairs;
    }

    function statsText(s) {
      if (!s) return "";
      return `${fmt(s.notes)} Notizen · ${fmt(s.edges)} Verweise · ${fmt(s.clusters)} Bereiche` +
        (s.broken ? ` · ${fmt(s.broken)} ins Leere` : "");
    }

    // --- Ausschnitt -------------------------------------------------------------
    function fit() {
      // Rand für die Beschriftung links und rechts der Bereiche
      const k = Math.min(Math.max(st.W - 180, st.W * 0.6), Math.max(st.H - 30, st.H * 0.8)) / (2 * st.data.world);
      st.fitK = k;
      st.view = { x: st.W / 2 - st.data.cx0 * k, y: st.H / 2 - st.data.cy0 * k, k };
    }
    function remember() {
      if (!st.view || !st.W) return;
      memory.set(vid, {
        shape: st.data.shape,
        wx: (st.W / 2 - st.view.x) / st.view.k, wy: (st.H / 2 - st.view.y) / st.view.k, k: st.view.k,
        sel: st.sel >= 0 ? st.data.nodes[st.sel].id : "",
      });
    }
    function restore() {
      const m = memory.get(vid);
      fit();
      if (!m || m.shape !== st.data.shape) return "";
      st.view = { k: m.k, x: st.W / 2 - m.wx * m.k, y: st.H / 2 - m.wy * m.k };
      return m.sel;
    }
    function resize() {
      const r = stage.getBoundingClientRect();
      if (r.width < 2 || r.height < 2) return;
      const old = st.view && st.W ? { wx: (st.W / 2 - st.view.x) / st.view.k, wy: (st.H / 2 - st.view.y) / st.view.k } : null;
      st.W = r.width; st.H = r.height; st.dpr = window.devicePixelRatio || 1;
      canvas.width = Math.round(st.W * st.dpr); canvas.height = Math.round(st.H * st.dpr);
      stat.width = canvas.width; stat.height = canvas.height;
      st.staticView = null;
      if (!st.data) return;
      if (!st.view) {
        const selId = restore();
        if (selId && st.data.idx.has(selId)) select(st.data.idx.get(selId), true);
      } else if (old) {
        st.fitK = Math.min(Math.max(st.W - 180, st.W * 0.6), Math.max(st.H - 30, st.H * 0.8)) / (2 * st.data.world);
        st.view.x = st.W / 2 - old.wx * st.view.k; st.view.y = st.H / 2 - old.wy * st.view.k;
      }
      requestDraw();
    }
    const kBounds = () => [st.fitK * 0.4, Math.max(8, st.fitK * 60)];
    function zoomAt(mx, my, f) {
      const [lo, hi] = kBounds();
      const k2 = Math.min(Math.max(st.view.k * f, lo), hi), q = k2 / st.view.k;
      st.view.x = mx - (mx - st.view.x) * q; st.view.y = my - (my - st.view.y) * q; st.view.k = k2;
      st.lastInteract = performance.now();
      requestDraw();
    }
    function focusCluster(ci) {
      const c = st.data.clusters[ci];
      if (!c) return;
      const k = Math.min(st.W, st.H) / (c.r * 4.2);
      st.view = { k, x: st.W / 2 - c.x * k, y: st.H / 2 - c.y * k };
      if (c.members.length) select(c.members[0]);
      requestDraw();
    }

    // --- Zeichnen ----------------------------------------------------------------
    function isDark() { return host.dark(); }
    function glowRGB(D) {
      return appearance().glow === "orange" ? (D ? "255,160,70" : "230,120,30") : (D ? "110,180,255" : "60,110,220");
    }
    // Farbe eines Bereichs als #rrggbb; die Tresor-Wolke in der Mitte leuchtet in der Leuchtfarbe
    function colorOf(c, D) {
      if (c.center) return "#" + glowRGB(D).split(",").map((v) => Number(v).toString(16).padStart(2, "0")).join("");
      return (D ? DARK : LIGHT)[c.color % 12];
    }
    const zs = () => Math.max(0.7, Math.min(1.8, st.view.k * 2.2));

    // Zwischenspeicher für Nebel, Staub und Punkte. Während Ziehen oder Zoomen wird das letzte Bild nur verschoben
    // bzw. skaliert; neu gezeichnet wird, sobald die Bewegung kurz ruht. Rückgabe: Umrechnung oder null.
    function ensureStatic(D) {
      const base = [st.W, st.H, st.dpr, D, appearance().style].join("|");
      const v = st.view, sv = st.staticView;
      if (sv && base === st.staticBase && sv.x === v.x && sv.y === v.y && sv.k === v.k) return null;
      if (sv && base === st.staticBase && performance.now() - st.lastInteract < 140) {
        clearTimeout(st.staticTimer);
        st.staticTimer = setTimeout(requestDraw, 160);
        const q = v.k / sv.k;
        return { q, ox: v.x - sv.x * q, oy: v.y - sv.y * q };
      }
      drawStatic(D);
      st.staticBase = base;
      st.staticView = { x: v.x, y: v.y, k: v.k };
      return null;
    }

    function drawStatic(D) {
      const a = appearance();
      const g = sctx, d = st.data, pal = D ? DARK : LIGHT, k = st.view.k, W = st.W, H = st.H;
      g.setTransform(1, 0, 0, 1, 0, 0);
      g.clearRect(0, 0, stat.width, stat.height);
      g.setTransform(st.dpr, 0, 0, st.dpr, 0, 0);
      const vis = (x, y, m) => x > -m && y > -m && x < W + m && y < H + m;
      // feine Linien vom Rand der Tresor-Wolke zu den Bereichen
      g.lineWidth = 1;
      g.strokeStyle = D ? "rgba(200,210,230,.22)" : "rgba(40,50,70,.18)";
      const C = d.center * 1.15; // ab dem feinen Ring um die Mitte
      const ringLike = d.shape === "ring" || d.shape === "constellation";
      d.clusters.forEach((c) => {
        if (c.center || !ringLike) return;
        const dd = Math.hypot(c.x, c.y) || 1, ux = c.x / dd, uy = c.y / dd;
        const [x1, y1] = scr(ux * C, uy * C), [x2, y2] = scr(c.x - ux * c.r * 0.6, c.y - uy * c.r * 0.6);
        const [mx, my] = scr((ux * C + c.x) / 2 - uy * 20, (uy * C + c.y) / 2 + ux * 20);
        g.beginPath(); g.moveTo(x1, y1); g.quadraticCurveTo(mx, my, x2, y2); g.stroke();
      });
      // Gehirn: Umriss und Nervenbahnen
      if (d.outline) {
        g.strokeStyle = `rgba(${glowRGB(D)},${D ? 0.28 : 0.35})`; g.lineWidth = 1.3;
        d.outline.forEach((poly) => {
          g.beginPath();
          poly.forEach(([x, y], i) => { const [sx, sy] = scr(x, y); if (i) g.lineTo(sx, sy); else g.moveTo(sx, sy); });
          g.closePath(); g.stroke();
        });
      }
      if (d.nerves.length) {
        g.lineWidth = 0.7;
        d.clusters.forEach((c, ci) => {
          g.strokeStyle = colorOf(c, D) + (D ? "38" : "40"); g.beginPath();
          for (const [i, j] of d.nerves) {
            if (d.nodes[i].c !== ci) continue;
            const [x1, y1] = scr(d.nodes[i].x, d.nodes[i].y), [x2, y2] = scr(d.nodes[j].x, d.nodes[j].y);
            g.moveTo(x1, y1); g.lineTo(x2, y2);
          }
          g.stroke();
        });
      }
      // Nebel oder Sternbild
      g.globalCompositeOperation = D ? "lighter" : "source-over";
      d.clusters.forEach((c) => {
        const col = colorOf(c, D);
        const [cx, cy] = scr(c.x, c.y);
        if (!vis(cx, cy, c.r * k * 2.5)) return;
        if (a.style === "nebula") {
          c.blobs.forEach((b) => {
            const [x, y] = scr(c.x + b.dx, c.y + b.dy), r = Math.max(0.5, b.r * k);
            const gr = g.createRadialGradient(x, y, 0, x, y, r);
            gr.addColorStop(0, col + (D ? b.a : "18")); gr.addColorStop(1, col + "00");
            g.fillStyle = gr; g.beginPath(); g.arc(x, y, r, 0, 7); g.fill();
          });
          if (d.shape === "constellation" && !c.center) {
            g.strokeStyle = col + (D ? "99" : "aa"); g.lineWidth = 1; g.beginPath();
            for (const [i, j] of topLines(c)) {
              const [x1, y1] = scr(d.nodes[i].x, d.nodes[i].y), [x2, y2] = scr(d.nodes[j].x, d.nodes[j].y);
              g.moveTo(x1, y1); g.lineTo(x2, y2);
            }
            g.stroke();
          }
        } else {
          const r = Math.max(0.5, c.r * k * 1.15);
          const gr = g.createRadialGradient(cx, cy, 0, cx, cy, r);
          gr.addColorStop(0, col + (D ? "18" : "12")); gr.addColorStop(1, col + "00");
          g.fillStyle = gr; g.beginPath(); g.arc(cx, cy, r, 0, 7); g.fill();
          g.strokeStyle = col + (D ? "55" : "66"); g.lineWidth = 0.8; g.beginPath();
          for (const [i, j] of starLines(c)) {
            const [x1, y1] = scr(d.nodes[i].x, d.nodes[i].y), [x2, y2] = scr(d.nodes[j].x, d.nodes[j].y);
            g.moveTo(x1, y1); g.lineTo(x2, y2);
          }
          g.stroke();
        }
      });
      // Staub
      const ds = Math.max(0.8, k * 1.4);
      d.clusters.forEach((c) => {
        const col = colorOf(c, D);
        const [cx, cy] = scr(c.x, c.y);
        if (!vis(cx, cy, c.r * k * 2.5)) return;
        for (const p of c.dust) {
          const [x, y] = scr(p.x, p.y);
          if (!vis(x, y, 3)) continue;
          g.fillStyle = D ? (p.a > 0.6 ? "rgba(255,255,255," + (p.a * 0.7).toFixed(2) + ")" : col + Math.round(p.a * 200).toString(16).padStart(2, "0")) : col + "55";
          g.beginPath(); g.arc(x, y, p.s * ds, 0, 7); g.fill();
        }
      });
      // Punkte, nur sichtbare; zum Löschen vorgemerkte blass mit kleinem Kreuz (K2)
      const z = zs();
      const marked = new Set(host.trashMarks ? host.trashMarks() : []);
      const flare = d.shape === "constellation";
      d.nodes.forEach((n) => {
        const [x, y] = scr(n.x, n.y);
        if (!vis(x, y, 12)) return;
        const r = n.s * z, col = colorOf(d.clusters[n.c], D);
        if (marked.has(n.id)) {
          g.fillStyle = col + "44"; g.beginPath(); g.arc(x, y, r, 0, 7); g.fill();
          g.strokeStyle = D ? "rgba(255,255,255,.55)" : "rgba(20,30,50,.5)"; g.lineWidth = 1;
          const q = Math.max(2, r * 0.7);
          g.beginPath(); g.moveTo(x - q, y - q); g.lineTo(x + q, y + q); g.moveTo(x + q, y - q); g.lineTo(x - q, y + q); g.stroke();
          return;
        }
        if (D) {
          g.fillStyle = col + "1c"; g.beginPath(); g.arc(x, y, r * 2.4, 0, 7); g.fill();
          g.fillStyle = col + "dd"; g.beginPath(); g.arc(x, y, r, 0, 7); g.fill();
          if (n.in > 8) { g.fillStyle = "rgba(255,255,255,.8)"; g.beginPath(); g.arc(x, y, r * 0.45, 0, 7); g.fill(); }
          if (flare && n.in > 12) {  // Sternbilder: Strahlen an den hellsten Sternen
            const q = r * 4.5;
            g.strokeStyle = "rgba(255,255,255,.5)"; g.lineWidth = 0.8; g.beginPath();
            g.moveTo(x - q, y); g.lineTo(x + q, y); g.moveTo(x, y - q); g.lineTo(x, y + q); g.stroke();
          }
        } else {
          g.fillStyle = col + "cc"; g.beginPath(); g.arc(x, y, r, 0, 7); g.fill();
        }
      });
      g.globalCompositeOperation = "source-over";
    }

    // Sterne der Kachel; Anzahl nach Dichte und Fensterfläche, gedeckelt auf STARS_MAX je Bild
    function starCount(W, H, dens) {
      const n = Math.round(TILE * TILE / STAR_AREA * (STAR_DENSITY[dens] || 1));
      const visible = n * W * H / (TILE * TILE);
      return visible > STARS_MAX ? Math.max(1, Math.floor(n * STARS_MAX / visible)) : n;
    }
    function drawStars(d, W, H, mot, t) {
      const n = Math.min(d.stars.length, starCount(W, H, appearance().stars));
      const mod = (v) => ((v % TILE) + TILE) % TILE;
      const ox = mod(st.view.x * STAR_PARALLAX), oy = mod(st.view.y * STAR_PARALLAX);
      for (let k = 0; k < n; k++) {
        const s = d.stars[k];
        const tw = mot ? 0.75 + 0.25 * Math.sin(t * 0.5 + s.ph) : 1;
        ctx.fillStyle = `rgba(225,232,255,${(s.a * tw).toFixed(3)})`;
        for (let x = s.x + ox - TILE; x < W + 2; x += TILE) {
          if (x < -2) continue;
          for (let y = s.y + oy - TILE; y < H + 2; y += TILE) {
            if (y < -2) continue;
            ctx.beginPath(); ctx.arc(x, y, s.s, 0, 7); ctx.fill();
          }
        }
      }
    }
    // Sternschnuppe: etwa alle 40–90 Sekunden, Zufall mit festem Startwert, Zeit aus der Bewegungs-Uhr (st.t)
    function drawShooting(W, H, t) {
      const sh = st.shoot || (st.shoot = { r: rng("schnuppe:" + vid), at: 0, cur: null });
      if (!sh.at) sh.at = t + 40 + sh.r() * 50;
      if (!sh.cur && t >= sh.at) {
        const ang = (0.15 + sh.r() * 0.35) * Math.PI * (sh.r() < 0.5 ? 1 : -1);
        sh.cur = { x: W * (0.15 + sh.r() * 0.7), y: H * (0.05 + sh.r() * 0.4), ang, len: 140 + sh.r() * 120, t0: t, dur: 1.1 + sh.r() * 0.6 };
      }
      if (!sh.cur) return;
      const p = (t - sh.cur.t0) / sh.cur.dur;
      if (p >= 1 || p < 0) { sh.cur = null; sh.at = t + 40 + sh.r() * 50; return; }
      const c = sh.cur, dist = p * 520, dx = Math.cos(c.ang) * (c.ang > 0 ? 1 : -1), dy = Math.abs(Math.sin(c.ang));
      const hx = c.x + dx * dist, hy = c.y + dy * dist, tx = hx - dx * c.len, ty = hy - dy * c.len;
      const alpha = Math.sin(Math.PI * p);
      const g = ctx.createLinearGradient(tx, ty, hx, hy);
      g.addColorStop(0, "rgba(255,255,255,0)"); g.addColorStop(1, `rgba(235,242,255,${(0.85 * alpha).toFixed(3)})`);
      ctx.strokeStyle = g; ctx.lineWidth = 1.6; ctx.lineCap = "round";
      ctx.beginPath(); ctx.moveTo(tx, ty); ctx.lineTo(hx, hy); ctx.stroke();
    }

    // Wechsel der Form: die Sterne wandern etwa 1,4 s von der alten an die neue Stelle, danach das volle Bild
    const MORPH_MS = 1400;
    function drawMorph(D) {
      const m = st.morph, p = (performance.now() - m.t0) / MORPH_MS;
      if (p >= 1) { st.morph = null; st.view = m.view1; st.staticView = null; requestDraw(); return false; }
      const e = p < 0.5 ? 4 * p * p * p : 1 - (-2 * p + 2) ** 3 / 2, d = st.data;
      const v0 = m.view0, v1 = m.view1;
      st.view = { x: v0.x + (v1.x - v0.x) * e, y: v0.y + (v1.y - v0.y) * e, k: v0.k + (v1.k - v0.k) * e };
      const z = zs();
      ctx.globalCompositeOperation = D ? "lighter" : "source-over";
      for (const it of m.items) {
        const n = d.nodes[it.i], x = it.fx + (n.x - it.fx) * e, y = it.fy + (n.y - it.fy) * e;
        const [sx, sy] = scr(x, y);
        if (sx < -10 || sy < -10 || sx > st.W + 10 || sy > st.H + 10) continue;
        const col = colorOf(d.clusters[n.c], D), r = n.s * z;
        if (D) { ctx.fillStyle = col + "22"; ctx.beginPath(); ctx.arc(sx, sy, r * 2.4, 0, 7); ctx.fill(); }
        ctx.fillStyle = col + (D ? "dd" : "cc"); ctx.beginPath(); ctx.arc(sx, sy, r, 0, 7); ctx.fill();
      }
      ctx.globalCompositeOperation = "source-over";
      if (!running()) requestAnimationFrame(() => { if (st.alive) draw(); });
      return true;
    }

    function draw() {
      if (!st.alive || !st.data || !st.view || st.mode !== "cloud" || !st.W) return;
      const D = isDark(), k = st.view.k, W = st.W, H = st.H, d = st.data, mot = motion();
      const t = mot ? st.t : 2;
      const T = ensureStatic(D);
      ctx.setTransform(st.dpr, 0, 0, st.dpr, 0, 0);
      const [cx, cy] = scr(0, 0);
      if (D) {
        ctx.fillStyle = "#000"; ctx.fillRect(0, 0, W, H);
        drawStars(d, W, H, mot, t);
        if (mot && appearance().shooting) drawShooting(W, H, t);
      } else {
        const bg = ctx.createRadialGradient(cx, cy, 0, cx, cy, Math.max(W, H));
        bg.addColorStop(0, "#ffffff"); bg.addColorStop(1, "#e6ebf4");
        ctx.fillStyle = bg; ctx.fillRect(0, 0, W, H);
      }
      // sanftes Leuchten der Tresor-Wolke, reicht nicht über CENTER_CLEAR (layout.py) hinaus
      const pulse = mot ? 0.5 + 0.5 * Math.sin(t * 1.1) : 0.5, hr = d.center * k * 1.35, hc = glowRGB(D);
      const hg = ctx.createRadialGradient(cx, cy, 0, cx, cy, Math.max(1, hr));
      hg.addColorStop(0, `rgba(${hc},${D ? 0.14 + 0.06 * pulse : 0.09 + 0.03 * pulse})`); hg.addColorStop(1, `rgba(${hc},0)`);
      ctx.fillStyle = hg; ctx.beginPath(); ctx.arc(cx, cy, Math.max(1, hr), 0, 7); ctx.fill();
      // feiner Ring hebt die Mitte als Tresor hervor (beim Gehirn liegt der Tresor innen, dort ohne Ring)
      if (d.shape !== "brain") {
        ctx.strokeStyle = `rgba(${hc},${D ? 0.35 : 0.4})`; ctx.lineWidth = 1;
        ctx.beginPath(); ctx.arc(cx, cy, Math.max(2, d.center * k * 1.15), 0, 7); ctx.stroke();
      }
      if (st.morph && drawMorph(D)) return;
      // Nebel, Staub, Punkte aus dem Zwischenspeicher
      if (T) ctx.setTransform(T.q, 0, 0, T.q, T.ox * st.dpr, T.oy * st.dpr);
      else ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.drawImage(stat, 0, 0);
      ctx.setTransform(st.dpr, 0, 0, st.dpr, 0, 0);
      const z = zs();
      // Stufe 8b (3): heute neue Notizen leuchten golden, heute geänderte bekommen einen feinen Ring
      if (appearance().today !== false && st.growth) {
        const pulse2 = mot ? 0.65 + 0.35 * Math.sin(t * 2.2) : 0.8;
        for (const i of st.newIdx) {
          const n = d.nodes[i], [x, y] = scr(n.x, n.y);
          if (x < -20 || y < -20 || x > W + 20 || y > H + 20) continue;
          const r = n.s * z, gr2 = Math.max(14, r * 6);
          const gl = ctx.createRadialGradient(x, y, 0, x, y, gr2);
          gl.addColorStop(0, `rgba(255,214,110,${(D ? 0.6 : 0.5) * pulse2})`); gl.addColorStop(1, "rgba(255,214,110,0)");
          ctx.fillStyle = gl; ctx.beginPath(); ctx.arc(x, y, gr2, 0, 7); ctx.fill();
          ctx.fillStyle = D ? "#ffe39a" : "#c58a00"; ctx.beginPath(); ctx.arc(x, y, Math.max(1.5, r * 0.9), 0, 7); ctx.fill();
        }
        ctx.lineWidth = 1.2;
        ctx.strokeStyle = D ? "rgba(255,226,150,.75)" : "rgba(170,110,0,.7)";
        for (const i of st.chIdx) {
          const n = d.nodes[i], [x, y] = scr(n.x, n.y);
          if (x < -20 || y < -20 || x > W + 20 || y > H + 20) continue;
          ctx.beginPath(); ctx.arc(x, y, n.s * z + 3.5, 0, 7); ctx.stroke();
        }
      }
      // Stufe 8b (4): Skills und MCP-Server als Satelliten auf dem feinen Ring um die Mitte
      st.satPos = [];
      if (appearance().satellites !== false && st.sats.length) {
        const R = Math.max(14, (d.sat_r || d.center * 1.15) * k), n = st.sats.length;
        const base = (mot ? st.t : 0) * SAT_SPEED - Math.PI / 2;
        st.sats.forEach((sat, i) => {
          const a2 = base + i * 2 * Math.PI / n, x = cx + Math.cos(a2) * R, y = cy + Math.sin(a2) * R;
          st.satPos.push([x, y]);
          if (x < -10 || y < -10 || x > W + 10 || y > H + 10) return;
          const hot = i === st.hovSat;
          const sz = hot ? 5 : 3.6;
          const col = sat.kind === "skill" ? (D ? "#ffd479" : "#b7790a") : (D ? "#7fe3ff" : "#0b7fb3");
          ctx.fillStyle = col; ctx.strokeStyle = col; ctx.lineWidth = 1;
          ctx.save(); ctx.translate(x, y);
          if (D) { ctx.shadowColor = col; ctx.shadowBlur = hot ? 10 : 6; }
          if (sat.kind === "skill") {
            ctx.rotate(Math.PI / 4); ctx.fillRect(-sz * 0.75, -sz * 0.75, sz * 1.5, sz * 1.5);
          } else {
            ctx.rotate(a2); ctx.fillRect(-sz * 0.6, -sz * 0.6, sz * 1.2, sz * 1.2);
            ctx.shadowBlur = 0;
            ctx.beginPath(); ctx.moveTo(-sz * 2.2, 0); ctx.lineTo(-sz * 0.8, 0); ctx.moveTo(sz * 0.8, 0); ctx.lineTo(sz * 2.2, 0); ctx.stroke();
          }
          ctx.restore();
        });
      }
      // Auswahl mit Verweislinien
      if (st.sel >= 0) {
        const n = d.nodes[st.sel], [x, y] = scr(n.x, n.y);
        ctx.lineWidth = 1.2;
        ctx.strokeStyle = D ? "rgba(255,255,255,.55)" : "rgba(20,30,50,.45)";
        for (const j of d.out[st.sel].concat(d.back[st.sel])) {
          const m = d.nodes[j], [ax, ay] = scr(m.x, m.y);
          const mx = (x + ax) / 2 + (cy - (y + ay) / 2) * 0.12, my = (y + ay) / 2 + ((x + ax) / 2 - cx) * 0.12;
          ctx.beginPath(); ctx.moveTo(x, y); ctx.quadraticCurveTo(mx, my, ax, ay); ctx.stroke();
          ctx.beginPath(); ctx.arc(ax, ay, m.s * z + 2.5, 0, 7); ctx.stroke();
        }
        ctx.strokeStyle = D ? "#fff" : "#111"; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(x, y, n.s * z + 5, 0, 7); ctx.stroke();
      }
      if (st.hov >= 0 && st.hov !== st.sel) {
        const n = d.nodes[st.hov], [x, y] = scr(n.x, n.y);
        ctx.strokeStyle = D ? "rgba(255,255,255,.8)" : "rgba(0,0,0,.6)"; ctx.lineWidth = 1.5;
        ctx.beginPath(); ctx.arc(x, y, n.s * z + 4, 0, 7); ctx.stroke();
      }
      // Beschriftung der Bereiche
      ctx.font = "600 13px -apple-system,BlinkMacSystemFont,sans-serif"; ctx.textBaseline = "middle";
      ctx.lineWidth = 4;
      d.clusters.forEach((c) => {
        if (c.center) return;
        const dist = c.r * EU + 18;
        const [x, y] = c.lx != null ? scr(c.lx, c.ly) : scr(c.x + Math.cos(c.angle) * dist, c.y + Math.sin(c.angle) * dist);
        if (x < -300 || y < -20 || x > W + 300 || y > H + 20) return;
        const ca = Math.cos(c.angle);
        ctx.textAlign = c.lx != null ? "center" : ca > 0.3 ? "left" : ca < -0.3 ? "right" : "center";
        const txt = appearance().counts ? c.label + "  " + fmt(c.count) : c.label;
        ctx.strokeStyle = D ? "rgba(3,6,15,.85)" : "rgba(243,245,250,.9)"; ctx.strokeText(txt, x, y);
        ctx.fillStyle = D ? "rgba(235,242,255,.9)" : "#1c2533"; ctx.fillText(txt, x, y);
      });
      // Name des Tresors knapp unter der Tresor-Wolke
      if (d.mid) {
        const [x, y0] = scr(0, d.name_y != null ? d.name_y : d.mid.r * 1.15), y = y0 + 13;
        if (x > -300 && x < W + 300 && y > -20 && y < H + 20) {
          ctx.font = "700 16px -apple-system,BlinkMacSystemFont,sans-serif"; ctx.textAlign = "center";
          const txt = appearance().counts ? d.mid.label + "  " + fmt(d.stats ? d.stats.notes : d.mid.count) : d.mid.label;
          ctx.strokeStyle = D ? "rgba(3,6,15,.85)" : "rgba(243,245,250,.9)"; ctx.strokeText(txt, x, y);
          ctx.fillStyle = D ? "#fff" : "#101826"; ctx.fillText(txt, x, y);
        }
      }
    }

    // Bewegung: höchstens FPS Bilder pro Sekunde; steht still bei „Bewegung aus“, verdecktem Fenster oder anderer Ansicht
    function running() { return st.alive && motion() && !document.hidden && st.mode === "cloud" && st.data; }
    function frame(now) {
      st.raf = 0;
      if (!running()) return;
      if (now - st.lastFrame >= 1000 / FPS - 2) {
        st.lastFrame = now;
        st.t = (now - st.t0) / 1000;
        draw();
      }
      st.raf = requestAnimationFrame(frame);
    }
    function requestDraw() {
      if (st.raf) return; // läuft ohnehin oder ist schon angefordert
      if (running()) { st.raf = requestAnimationFrame(frame); return; }
      st.raf = requestAnimationFrame(() => { st.raf = 0; draw(); });
    }
    function restartLoop() {
      if (st.raf) { cancelAnimationFrame(st.raf); st.raf = 0; }
      requestDraw();
    }

    // --- Bedienung ---------------------------------------------------------------
    function hit(mx, my) {
      const d = st.data, z = zs();
      let best = -1, bd = Infinity;
      for (let i = 0; i < d.nodes.length; i++) {
        const n = d.nodes[i], x = st.view.x + n.x * st.view.k, y = st.view.y + n.y * st.view.k;
        const dd = (x - mx) ** 2 + (y - my) ** 2, lim = (n.s * z + 6) ** 2;
        if (dd < lim && dd < bd) { bd = dd; best = i; }
      }
      return best;
    }
    function satHit(mx, my) {
      if (appearance().satellites === false) return -1;
      let best = -1, bd = 81;
      st.satPos.forEach(([x, y], i) => { const dd = (x - mx) ** 2 + (y - my) ** 2; if (dd < bd) { bd = dd; best = i; } });
      return best;
    }
    const satKind = (s) => s.kind === "skill" ? "Skill" : "MCP-Server" + (s.desc ? " (" + s.desc + ")" : "");
    function showSatellite(sat) {
      st.sel = -1;
      tip.hidden = true;
      const close = el("button", { type: "button", class: "ov-x", "aria-label": "Schließen", onclick: () => select(-1) }, "×");
      const skills = st.sats.filter((x) => x.kind === "skill").length, mcp = st.sats.length - skills;
      fill(panel, close, el("h3", {}, sat.name),
        el("div", { class: "ov-chips" }, el("span", { class: "ov-chip" }, satKind(sat)), el("span", { class: "ov-chip" }, sat.origin)),
        sat.kind === "skill" ? el("p", { class: "ov-excerpt" }, sat.desc || "Ohne Beschreibung.") : null,
        el("p", { class: "ov-meta" }, `${fmt(skills)} Skills und ${fmt(mcp)} MCP-Server kreisen um diesen Tresor. ` +
          "The Brain liest nur Namen und Beschreibungen und ändert hier nichts."),
        el("p", { class: "ov-meta" }, sat.kind === "skill"
          ? (sat.origin === "Tresor" ? "Liegt im Tresor unter .claude/skills." : "Liegt in deinem Benutzerordner unter ~/.claude/skills.")
          : "Eingetragen in der Konfiguration von " + sat.origin + "."));
      panel.hidden = false;
      requestDraw();
    }
    function local(e) {
      const r = stage.getBoundingClientRect();
      return [e.clientX - r.left, e.clientY - r.top];
    }
    function showTip(mx, my, title, small) {
      fill(tip, el("span", {}, title), small ? el("small", {}, small) : null);
      tip.hidden = false;
      const w = tip.offsetWidth || 200;
      tip.style.left = Math.max(4, Math.min(mx + 14, st.W - w - 8)) + "px";
      tip.style.top = Math.min(my + 14, st.H - 40) + "px";
    }

    let down = null, moved = false;
    canvas.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      down = { x: e.clientX, y: e.clientY, vx: st.view.x, vy: st.view.y };
      moved = false;
      canvas.setPointerCapture(e.pointerId);
      stage.classList.add("drag");
    });
    canvas.addEventListener("pointerup", (e) => {
      down = null;
      stage.classList.remove("drag");
      if (canvas.hasPointerCapture(e.pointerId)) canvas.releasePointerCapture(e.pointerId);
    });
    canvas.addEventListener("pointercancel", () => { down = null; stage.classList.remove("drag"); });
    canvas.addEventListener("pointerleave", () => {
      tip.hidden = true;
      if (st.hov >= 0) { st.hov = -1; requestDraw(); }
    });
    canvas.addEventListener("pointermove", (e) => {
      if (!st.data || !st.view) return;
      const [mx, my] = local(e);
      if (down) {
        const dx = e.clientX - down.x, dy = e.clientY - down.y;
        if (Math.abs(dx) + Math.abs(dy) > 4) moved = true;
        if (moved) {
          st.view.x = down.vx + dx; st.view.y = down.vy + dy;
          st.lastInteract = performance.now();
          tip.hidden = true;
          requestDraw();
          return;
        }
      }
      const si = satHit(mx, my);
      if (si !== st.hovSat) { st.hovSat = si; requestDraw(); }
      if (si >= 0) {
        const sat = st.sats[si];
        stage.classList.add("hot");
        if (st.hov >= 0) { st.hov = -1; requestDraw(); }
        showTip(mx, my, sat.name, satKind(sat) + " · " + sat.origin + (sat.kind === "skill" && sat.desc ? " · " + sat.desc : ""));
        return;
      }
      const h = hit(mx, my);
      const [fx, fy] = scr(0, 0);
      st.hovMid = h < 0 && !!st.data.mid && Math.hypot(mx - fx, my - fy) < st.data.center * st.view.k;
      if (h !== st.hov) { st.hov = h; requestDraw(); }
      stage.classList.toggle("hot", h >= 0);
      if (st.hovMid) {
        const m = st.data.mid;
        showTip(mx, my, m.label, statsText(st.data.stats) +
          (m.count ? ` · ${fmt(m.count)} direkt im Tresor` : ""));
      } else if (h >= 0) {
        const n = st.data.nodes[h];
        showTip(mx, my, n.title, st.data.clusters[n.c].label + " · " + fmt(n.in) + " Rückverweise");
      } else {
        tip.hidden = true;
      }
    });
    canvas.addEventListener("click", (e) => {
      if (moved || !st.data) return;
      const [mx, my] = local(e);
      const si = satHit(mx, my);
      if (si >= 0) { showSatellite(st.sats[si]); return; }
      const h = hit(mx, my);
      select(h);
    });
    canvas.addEventListener("dblclick", (e) => {
      if (!st.data) return;
      const [mx, my] = local(e);
      const h = hit(mx, my);
      if (h >= 0) host.openNote(st.data.nodes[h].id);
      else { fit(); select(-1); }
    });
    canvas.addEventListener("wheel", (e) => {
      if (!st.view) return;
      e.preventDefault();
      const [mx, my] = local(e);
      const unit = e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? 400 : 1;
      zoomAt(mx, my, Math.exp(-e.deltaY * unit * (e.ctrlKey ? 0.01 : 0.0015)));
    }, { passive: false });

    function onKey(e) {
      if (st.mode !== "cloud" || !st.view || e.metaKey || e.ctrlKey || e.altKey) return;
      const tag = (e.target && e.target.tagName) || "";
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || host.searchOpen()) return;
      if (e.key === "Escape" && !panel.hidden) { e.preventDefault(); select(-1); }
      else if (e.key === "+" || e.key === "=") { e.preventDefault(); zoomAt(st.W / 2, st.H / 2, 1.25); }
      else if (e.key === "-") { e.preventDefault(); zoomAt(st.W / 2, st.H / 2, 0.8); }
      else if (e.key === "0") { e.preventDefault(); fit(); requestDraw(); }
    }
    document.addEventListener("keydown", onKey);
    function onVisible() { restartLoop(); }
    document.addEventListener("visibilitychange", onVisible);
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const mqMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    function onScheme() { appearanceChanged(); }
    mq.addEventListener("change", onScheme);
    mqMotion.addEventListener("change", onScheme);
    const ro = new ResizeObserver(() => resize());
    ro.observe(stage);

    // --- Vorschau -----------------------------------------------------------------
    function select(i, keepView) {
      st.sel = i;
      if (i < 0) { panel.hidden = true; requestDraw(); return; }
      const n = st.data.nodes[i];
      if (!keepView) {
        const [sx, sy] = scr(n.x, n.y);
        if (st.W > 720 && sx > st.W - 380) st.view.x -= sx - (st.W - 420);
        if (sx < 20 || sy < 20 || sy > st.H - 20) { st.view.x += st.W / 2 - sx; st.view.y += st.H / 2 - sy; }
      }
      tip.hidden = true;
      requestDraw();
      showPreview(n);
    }
    async function showPreview(n) {
      const seq = ++st.previewSeq;
      const close = el("button", { type: "button", class: "ov-x", "aria-label": "Vorschau schließen", onclick: () => select(-1) }, "×");
      fill(panel, close, el("h3", {}, n.title), el("p", { class: "ov-meta" }, "Wird geladen …"));
      panel.hidden = false;
      let p;
      try {
        p = await api("GET", vpath("preview?id=" + encodeURIComponent(n.id)));
      } catch (e) {
        if (seq !== st.previewSeq) return;
        fill(panel, close, el("h3", {}, n.title), el("p", {}, e.message),
          e.status === 404 ? el("button", { type: "button", class: "btn", onclick: () => host.reindex() }, "Neu einlesen") : null);
        return;
      }
      if (seq !== st.previewSeq || !st.alive) return;
      const col = colorOf(st.data.clusters[n.c], host.dark());
      const dot = el("i", { class: "ov-dot" });
      dot.style.background = col;
      const links = (list) => list.length
        ? list.slice(0, 8).map((x) => el("button", { type: "button", class: "ov-lnk", title: x.id, onclick: () => goTo(x.id) }, x.title))
        : [el("small", { class: "ov-meta" }, "keine")];
      fill(panel, close,
        el("h3", {}, p.title),
        el("div", { class: "ov-meta" }, p.path),
        el("div", { class: "ov-chips" }, el("span", { class: "ov-chip" }, dot, p.cluster),
          p.tags.map((t) => el("span", { class: "ov-chip" }, "#" + t))),
        el("p", { class: "ov-excerpt" }, p.excerpt || "Kein Text am Anfang der Notiz."),
        el("h5", {}, `Verweist auf (${p.out.length})`), ...links(p.out),
        el("h5", {}, `Rückverweise (${p.back.length})`), ...links(p.back),
        el("button", { type: "button", class: "ov-primary", onclick: () => host.openNote(p.id) }, "In Leseansicht öffnen"));
    }
    function goTo(id) {
      const i = st.data.idx.get(id);
      if (i === undefined) { host.openNote(id); return; }
      if (st.mode !== "cloud") setMode("cloud");
      select(i);
    }

    // --- Schichten -----------------------------------------------------------------
    function item(ic, label, value, opts) {
      const o = opts || {};
      const tag = o.onclick ? "button" : "div";
      return el(tag, { class: "ov-it" + (o.off ? " off" : "") + (o.onclick ? " click" : ""), type: o.onclick ? "button" : null, onclick: o.onclick || null, title: o.title || null },
        icon(ic), value instanceof Node ? value : el("b", {}, String(value)), el("span", {}, label));
    }
    function layer(color, title, sub, ...body) {
      const s = el("section", { class: "ov-layer" + (title ? "" : " top") },
        title ? el("h6", {}, title, el("small", {}, sub)) : null, ...body);
      s.style.setProperty("--lc", color);
      return s;
    }
    async function showLayers() {
      fill(layersPane, el("p", { class: "ov-meta ov-pad" }, "Wird geladen …"));
      let L;
      try {
        L = st.layers || await api("GET", vpath("layers"));
      } catch (e) {
        fill(layersPane, host.errorBox(e.message, false));
        return;
      }
      if (!st.alive) return;
      st.layers = L;
      if (!L.indexed) { fill(layersPane, host.errorBox("Dieser Tresor ist noch nicht eingelesen.", true)); return; }
      const D = isDark(), pal = D ? DARK : LIGHT;
      const cs = D ? ["#4fd1ff", "#a78bfa", "#fb923c", "#4ade80", "#60a5fa"] : ["#0b7fb3", "#6d4fd8", "#c8580f", "#1e8f4a", "#2a62d6"];
      const glow = appearance().glow === "orange" ? (D ? "#ff9a3c" : "#c4620c") : (D ? "#7cb4ff" : "#2a56b8");
      const bub = el("canvas", { class: "ov-bub", role: "img", "aria-label": "Wissensbereiche als Kugel-Säulen" });
      const lists = L.lists || {};
      // Jede Kachel klappt darunter eine Liste auf (zweiter Klick schließt sie wieder)
      function expander() {
        const box = el("div", { class: "ov-carelist", hidden: true });
        return {
          box,
          toggle(kind, title, rows, total, footer) {
            if (!box.hidden && box.dataset.kind === kind) { box.hidden = true; return; }
            box.dataset.kind = kind;
            fill(box, el("h6", {}, title),
              rows.length ? el("ul", {}, rows.map((r) => el("li", {}, r))) : el("p", { class: "ov-meta" }, "Keine."),
              total > rows.length ? el("p", { class: "ov-meta" }, `Die ersten ${fmt(rows.length)} von ${fmt(total)}.`) : null,
              footer || null);
            box.hidden = false;
          },
        };
      }
      const noteLink = (r, extra) => [el("a", { href: host.noteHref(r.id), title: r.id }, r.title || r.id),
        extra ? el("span", { class: "ov-meta" }, extra) : null];
      const fileLink = (path) => el("a", { class: "file", href: vpath("file/" + path.split("/").map(encodeURIComponent).join("/")), title: "Mit dem passenden Programm öffnen" }, path);
      const tagX = expander(), careX = expander(), insX = expander(), conX = expander();
      const tagLists = lists.tags || {};
      const showTag = (t, n) => tagX.toggle("tag:" + t, `Notizen mit #${t} (${fmt(n)})`, (tagLists[t] || []).map((r) => noteLink(r)), n);
      function showCare(kind) {
        const total = L.care[kind === "orphans" ? "orphans" : kind];
        if (kind === "broken") careX.toggle(kind, `Verweise ins Leere (${fmt(total)})`,
          (lists.broken || []).map((r) => noteLink(r, " → " + r.target)), total);
        if (kind === "orphans") careX.toggle(kind, `Notizen ohne Rückverweis (${fmt(total)})`,
          (lists.orphans || []).map((r) => noteLink(r)), total);
        if (kind === "ambiguous") careX.toggle(kind, `Mehrdeutige Verweise (${fmt(total)})`,
          (lists.ambiguous || []).map((r) => noteLink(r, ` → ${r.target}: gewählt ${r.chosen} (von ${r.candidates.length})`)), total);
        if (kind === "assets") careX.toggle(kind, `Anhänge (${fmt(total)})`, (lists.assets || []).map(fileLink), total,
          el("p", { class: "ov-meta" }, "Klick öffnet die Datei mit dem passenden Programm."));
        const more = el("p", {}, el("a", { href: "#/pflege?l=" + kind, class: "ov-go" }, "Zur Seite Pflege ›"));
        if (kind === "duplicates") careX.toggle(kind, `Doppelte Titel (${fmt(total)})`,
          (lists.duplicates || []).map((g) => [el("b", {}, g.title), el("span", { class: "ov-meta" }, " " + g.notes.map((n) => n.id).join(" · "))]), total, more);
        if (kind === "missing") careX.toggle(kind, `Kopf-Felder fehlen (${fmt(total)})`,
          (lists.missing || []).map((r) => noteLink(r, "  fehlt: " + r.missing.join(", "))), total, more);
        if (kind === "stale") careX.toggle(kind, `Veraltet (${fmt(total)})`,
          (lists.stale || []).map((r) => noteLink(r, `  vor ${r.months} Monaten`)), total, more);
        if (kind === "empty") careX.toggle(kind, `Leere Notizen (${fmt(total)})`, (lists.empty || []).map((r) => noteLink(r)), total, more);
        if (kind === "thin") careX.toggle(kind, `Dünne Hauptseiten (${fmt(total)})`,
          (lists.thin || []).map((r) => noteLink(r, `  ${fmt(r.chars)} Zeichen · ${fmt(r.mentions)} Rückverweise`)), total, more);
        if (kind === "missing_pages") careX.toggle(kind, `Fehlende Seiten (${fmt(total)})`,
          (lists.missing_pages || []).map((g) => [el("b", {}, g.target), el("span", { class: "ov-meta" }, `  ${fmt(g.count)} Notizen verweisen darauf`)]), total, more);
        if (kind === "sources") careX.toggle(kind, `Tote Quellenangaben (${fmt(total)})`,
          (lists.sources || []).map((r) => noteLink(r, "  fehlt: " + r.source)), total, more);
        if (kind === "flow") careX.toggle(kind, `Projektwissen nicht nachgeführt (${fmt(total)})`,
          (lists.flow || []).map((p) => noteLink({ id: p.id, title: p.title }, p.kind === "no_page" ? "  keine Brain-Seite" : `  ${p.days} Tage neuer als die Brain-Seite`)), total, more);
        if (kind === "conflicts") careX.toggle(kind, `Offene Widersprüche (${fmt(total)})`,
          (lists.conflicts || []).map((r) => noteLink(r, "  " + r.heading)), total,
          el("p", {}, el("a", { href: "#/pflege/widersprueche", class: "ov-go" }, "Zur Sammelseite ›")));
      }
      // Stufe 7: weitere Kacheln nur, wenn eingeschaltet bzw. größer als 0 (V3)
      const extra = (ic, kind, label, title) => (L.care[kind] ? item(ic, label, fmt(L.care[kind]), { onclick: () => showCare(kind), title }) : null);
      const INS = { claude_md: "CLAUDE.md", agents_md: "AGENTS.md", skills: "Skills (SKILL.md)", templates: "Vorlagen" };
      const insLists = lists.instructions || {};
      const showIns = (k) => insX.toggle(k, `${INS[k]} (${fmt(L.instructions[k])})`,
        (insLists[k] || []).map((r) => noteLink(r, r.title !== r.path ? "  " + r.path : "")), L.instructions[k]);
      const conIcon = (c) => c.ok === true ? el("b", { class: "ov-ok", title: "eingerichtet" }, icon("check"))
        : c.ok === false ? el("b", { class: "ov-no", title: "nicht eingerichtet" }, icon("dot")) : el("b", { class: "ov-na" }, "–");
      function showCon(c) {
        conX.toggle("con:" + c.name, c.name, [el("span", {}, conIcon(c), " ", c.status)], 1,
          c.href ? el("p", {}, el("a", { href: c.href, class: "ov-go" }, "Zur Einstellung ›")) : null);
      }
      const care = L.care;
      const ins = L.instructions;
      const baseFig = el("canvas", { class: "ov-basefig", width: 280, height: 220, role: "img", "aria-label": "Figur" });
      fill(layersPane,
        el("div", { class: "ov-lay-h" }, el("b", {}, host.vaultName()), el("small", {}, "Schichtenansicht · alles aus dem letzten Einlesen")),
        layer(cs[0], "", "", el("h6", { class: "ov-lay-title" }, "Wissensbereiche",
          el("small", {}, "Jede Kugel ist eine Notiz, große Kugeln haben viele Rückverweise. Klick öffnet den Bereich in der Wolke.")), bub),
        layer(cs[1], "Tags", "häufigste · Klick zeigt die Notizen", el("div", { class: "ov-items" },
          L.tags.length ? L.tags.map(([t, n]) => item("tag", "#" + t, fmt(n), { onclick: () => showTag(t, n), title: "Notizen mit diesem Tag zeigen" }))
            : el("p", { class: "ov-meta" }, "Keine Tags gefunden.")), tagX.box),
        layer(cs[2], "Pflege", "Zustand des Tresors · Klick zeigt die Notizen", el("div", { class: "ov-items" },
          item("link", "Verweise", fmt(care.edges)),
          item("broken", "ins Leere", fmt(care.broken), { onclick: () => showCare("broken"), title: "Betroffene Notizen zeigen" }),
          item("twin", "mehrdeutig", fmt(care.ambiguous), { onclick: () => showCare("ambiguous"), title: "Betroffene Verweise zeigen" }),
          item("orphan", "ohne Rückverweis", fmt(care.orphans), { onclick: () => showCare("orphans"), title: "Betroffene Notizen zeigen" }),
          item("img", "Anhänge", fmt(care.assets), { onclick: () => showCare("assets"), title: "Anhänge zeigen" }),
          extra("twin", "duplicates", "doppelte Titel", "Gleiche Titel zeigen"),
          extra("doc", "missing", "Kopf-Felder fehlen", "Betroffene Notizen zeigen"),
          extra("clock", "stale", "veraltet", "Betroffene Notizen zeigen"),
          extra("empty", "empty", "leer", "Leere Notizen zeigen"),
          extra("warn", "conflicts", "Widersprüche", "Offene Widerspruchs-Abschnitte zeigen"),
          extra("doc", "thin", "dünne Hauptseiten", "Seiten mit wenig Text und vielen Rückverweisen zeigen"),
          extra("broken", "missing_pages", "fehlende Seiten", "Verweisziele ohne Seite zeigen"),
          extra("paper", "sources", "tote Quellen", "Quellenangaben ohne Datei zeigen"),
          extra("history", "flow", "Projektwissen offen", "Projekte zeigen, deren Statusdatei neuer ist")), careX.box),
        layer(cs[3], "Anweisungen", "für Claude, im Tresor gefunden", el("div", { class: "ov-items" },
          item("doc", "CLAUDE.md", fmt(ins.claude_md), { onclick: () => showIns("claude_md"), title: "Dateien zeigen" }),
          item("doc", "AGENTS.md", fmt(ins.agents_md), { onclick: () => showIns("agents_md"), title: "Dateien zeigen" }),
          item("spark", "Skills", fmt(ins.skills), { onclick: () => showIns("skills"), title: "Dateien zeigen" }),
          item("tpl", "Vorlagen", fmt(ins.templates), { onclick: () => showIns("templates"), title: "Dateien zeigen" })), insX.box),
        layer(cs[4], "Anbindungen", "Stand auf diesem Mac", el("div", { class: "ov-items" },
          L.connections.map((c) => item({ "Claude Code": "term", "Claude API": "api", "Schlüsselbund": "key", "Paperless": "paper" }[c.name] || "api",
            c.name, conIcon(c), { onclick: () => showCon(c), title: c.status, off: c.ok === null && !c.href }))), conX.box),
        layer(glow, "", "", el("div", { class: "ov-base" }, baseFig, el("div", {},
          el("h6", { class: "ov-lay-title" }, "Fundament: Markdown-Tresor"),
          el("p", { class: "ov-meta" }, `${fmt(L.base.notes)} Notizen in ${fmt(L.base.clusters)} Bereichen · Markdown ist die einzige Wahrheit · die App schreibt nur, wenn du es auslöst, und löscht nur nach Bestätigung in den Papierkorb`)))));
      drawColumns(bub, L.clusters, pal, D);
      const bg = baseFig.getContext("2d");
      const a = appearance();
      if (a.figure === "custom" && !st.customBroken) {
        const im = new Image();
        im.onload = () => { const s = Math.min(200 / im.width, 200 / im.height); bg.drawImage(im, 140 - im.width * s / 2, 110 - im.height * s / 2, im.width * s, im.height * s); };
        im.onerror = () => window.TBFigures.drawBox("brain", bg, 140, 112, 190, 2, D, a.glow, false);
        im.src = host.figureUrl();
      } else {
        window.TBFigures.drawBox(a.figure === "custom" ? "brain" : a.figure, bg, 140, 112, 190, 2, D, a.glow, false);
      }
    }

    function drawColumns(cv, clusters, pal, D) {
      const W2 = cv.clientWidth || 600, n = clusters.length;
      const colW = n ? Math.max(14, Math.min(70, (W2 - 20) / n - 8)) : 70;
      const rotate = colW < 48;
      const H2 = cv.clientHeight || 230, foot = rotate ? 64 : 26, base = H2 - foot;
      const dpr = window.devicePixelRatio || 1;
      cv.width = Math.round(W2 * dpr); cv.height = Math.round(H2 * dpr);
      const g = cv.getContext("2d");
      g.setTransform(dpr, 0, 0, dpr, 0, 0);
      if (!n) { g.fillStyle = D ? "#c9d3e4" : "#3a4555"; g.font = "13px -apple-system,sans-serif"; g.fillText("Keine Bereiche.", 10, 30); return; }
      const gap = Math.max(4, (W2 - n * colW) / (n + 1));
      const lay1 = (c, x0, rr) => {
        const out = [];
        let y = base, x = x0, rowH = 0;
        for (const inn of c.in) {
          const r = (2.8 + Math.min(6.5, Math.sqrt(inn) * 1.9)) * rr;
          if (x + 2 * r > x0 + colW + 0.5) { x = x0; y -= rowH * 0.86; rowH = 0; }
          out.push([x + r, y - r, r]);
          x += 2 * r * 0.92; rowH = Math.max(rowH, 2 * r);
        }
        return out;
      };
      // Kugelgröße so wählen, dass auch die höchste Säule hineinpasst
      let rr = Math.max(0.6, Math.min(1.15, colW / 52));
      for (let k = 0; k < 12; k++) {
        const top = clusters.reduce((m, c) => Math.min(m, ...lay1(c, 0, rr).map((q) => q[1] - q[2])), base);
        if (top >= 10) break;
        rr *= Math.max(0.5, Math.sqrt((base - 10) / (base - top)));
      }
      const cols = [];
      clusters.forEach((c, ci) => {
        const x0 = gap + ci * (colW + gap);
        cols.push([x0, x0 + colW, c]);
        const oc = st.data && st.data.clusters.find((q) => q.id === c.id);
        const col = oc ? colorOf(oc, D) : pal[ci % 12];
        for (const [bx, by, r] of lay1(c, x0, rr)) {
          const gr = g.createRadialGradient(bx - r * 0.35, by - r * 0.4, r * 0.1, bx, by, r);
          gr.addColorStop(0, D ? "#ffffffcc" : "#ffffff"); gr.addColorStop(0.35, col); gr.addColorStop(1, col + (D ? "88" : "aa"));
          if (D && r > 1.5) { g.fillStyle = col + "30"; g.beginPath(); g.arc(bx, by, r * 1.6, 0, 7); g.fill(); }
          g.fillStyle = gr; g.beginPath(); g.arc(bx, by, r, 0, 7); g.fill();
        }
        g.fillStyle = D ? "#c9d3e4" : "#3a4555";
        g.font = "12px -apple-system,BlinkMacSystemFont,sans-serif";
        const label = c.label.length > 14 ? c.label.slice(0, 13) + "…" : c.label;
        if (rotate) {
          g.save(); g.translate(x0 + colW / 2, base + 10); g.rotate(-Math.PI / 4); g.textAlign = "right"; g.fillText(label, 0, 0); g.restore();
        } else {
          g.textAlign = "center";
          g.fillText(c.label.length > 11 ? c.label.slice(0, 10) + "…" : c.label, x0 + colW / 2, H2 - 8);
        }
      });
      g.strokeStyle = D ? "rgba(255,255,255,.12)" : "rgba(0,0,0,.12)";
      g.beginPath(); g.moveTo(gap * 0.5, base + 2); g.lineTo(W2 - gap * 0.5, base + 2); g.stroke();
      const pick = (e) => {
        const r = cv.getBoundingClientRect(), mx = e.clientX - r.left;
        return cols.find(([a, b]) => mx >= a - gap / 2 && mx <= b + gap / 2);
      };
      cv.onclick = (e) => {
        const h = pick(e);
        if (!h || !st.data) return;
        const ci = st.data.clusters.findIndex((q) => q.id === h[2].id);
        setMode("cloud");
        resize();
        if (ci >= 0) focusCluster(ci);
      };
      cv.onmousemove = (e) => {
        const h = pick(e);
        cv.title = h ? `${h[2].label}: ${fmt(h[2].count)} Notizen` : "";
        cv.classList.toggle("hot", !!h);
      };
    }

    // --- Ansichten ----------------------------------------------------------------
    function setMode(m, initial) {
      if (!MODES.some(([v]) => v === m)) m = "cloud";
      st.mode = m;
      modeSeg.set(m);
      stage.hidden = m !== "cloud";
      layersPane.hidden = m !== "layers";
      listPane.hidden = m !== "list";
      if (shapePick) shapePick.hidden = m !== "cloud";
      tip.hidden = true;
      if (m === "layers") showLayers();
      if (m === "list") host.renderList(listPane);
      if (m === "cloud") { resize(); restartLoop(); }
      renderToday();
      if (!initial && host.ui().overview_mode !== m) { host.ui().overview_mode = m; host.saveUi(); }
    }

    const shapeWanted = () => appearance().shape || "ring";
    function appearanceChanged() {
      if (st.data && st.data.shape !== shapeWanted() && !st.loading) { load(true); return; }
      if (shapePick) shapePick.value = shapeWanted();
      st.staticView = null;
      st.customBroken = false;
      if (st.growth) renderToday();
      if (st.mode === "layers" && st.layers) showLayers();
      restartLoop();
    }

    async function load(morph) {
      let o;
      const shape = shapeWanted();
      st.loading = true;
      try {
        o = await api("GET", vpath("overview") + "?shape=" + encodeURIComponent(shape));
      } catch (e) {
        st.loading = false;
        fill(stage, host.errorBox(e.message, false));
        return;
      }
      st.loading = false;
      if (!st.alive) return;
      const old = st.data, oldView = st.view;
      if (!o.indexed) {
        fill(root, host.errorBox("Dieser Tresor ist noch nicht eingelesen.", true));
        return;
      }
      st.data = prepare(o);
      if (old) {  // andere Form: Ausschnitt neu, Auswahl bleibt; mit Bewegung wandern die Sterne hinüber
        const selId = st.sel >= 0 && old.nodes[st.sel] ? old.nodes[st.sel].id : "";
        st.sel = -1; st.hov = -1; panel.hidden = true;
        if (st.W) fit();
        st.staticView = null;
        if (morph && motion() && oldView && st.view) {
          const items = st.data.nodes.map((n, i) => {
            const j = old.idx.get(n.id), q = j !== undefined ? old.nodes[j] : null;
            return { i, fx: q ? q.x : 0, fy: q ? q.y : 0 };
          });
          st.morph = { t0: performance.now(), items, view0: oldView, view1: { ...st.view } };
        }
        if (selId && st.data.idx.has(selId)) select(st.data.idx.get(selId), true);
        if (st.growth) {
          const idxOf = (list) => (list || []).map((x) => st.data.idx.get(x.id)).filter((i) => i !== undefined);
          st.newIdx = idxOf(st.growth.new); st.chIdx = idxOf(st.growth.changed);
        }
        if (shapePick) shapePick.value = shape;
        restartLoop();
        if (shapeWanted() !== shape) load(true);  // während des Ladens schon wieder umgestellt
        return;
      }
      stats.textContent = statsText(o.stats);
      if (!o.nodes.length) {
        // Leerer Tresor (z. B. gleich nach Assistent oder Installation): deutlich in der Mitte statt nur Sterne
        fill(empty,
          el("h3", {}, "Noch keine Notizen"),
          el("p", {}, `„${host.vaultName()}“ ist eingebunden, enthält aber noch keine Markdown-Notizen. ` +
            "Sobald du eine anlegst, erscheint sie hier als Stern."),
          el("div", { class: "ov-empty-acts" },
            el("a", { class: "btn primary", href: "#/erfassen" }, "Erste Notiz erfassen"),
            el("button", { type: "button", class: "btn", onclick: () => host.reindex() }, "Neu einlesen (⌘R)"),
            el("a", { class: "btn", href: "#/hilfe" }, "Hilfe")));
        empty.hidden = false;
      }
      appearanceChanged();
      setMode(st.mode, true);
      loadExtras();
    }

    // --- Stufe 8b: Wissenszuwachs und Satelliten (nachgeladen, die Wolke steht schon) -------------
    async function loadExtras() {
      const [g, s2] = await Promise.all([
        api("GET", vpath("growth")).catch(() => null),
        api("GET", vpath("satellites")).catch(() => null)]);
      if (!st.alive || !st.data) return;
      st.growth = g;
      const idxOf = (list) => (list || []).map((x) => st.data.idx.get(x.id)).filter((i) => i !== undefined);
      st.newIdx = g ? idxOf(g.new) : [];
      st.chIdx = g ? idxOf(g.changed) : [];
      st.sats = s2 && Array.isArray(s2.items) ? s2.items : [];
      renderToday();
      requestDraw();
    }
    const signed = (n) => (n > 0 ? "+" : n < 0 ? "−" : "±") + fmt(Math.abs(n));
    function renderToday() {
      const g = st.growth;
      if (!g || !g.tracked || st.mode !== "cloud" || !(st.data && st.data.nodes.length)) { todayBox.hidden = true; todayBtn.hidden = true; return; }
      if (!todayOpen) {
        todayBox.hidden = true;
        todayBtn.hidden = false;
        todayBtn.textContent = `Heute ${signed(g.new_count)} neu · ${fmt(g.changed_count)} geändert`;
        return;
      }
      todayBtn.hidden = true;
      const hours = el("canvas", { role: "img", "aria-label": "Änderungen heute nach Stunden" });
      const days = el("canvas", { role: "img", "aria-label": "Neue Notizen der letzten 14 Tage" });
      const glowOn = appearance().today !== false;
      const list = st.todayList ? el("ul", {},
        g.new.slice(0, 50).map((n) => el("li", {}, "✦ ", el("a", { href: host.noteHref(n.id), title: n.id }, n.title))),
        g.changed.slice(0, 50).map((n) => el("li", {}, "○ ", el("a", { href: host.noteHref(n.id), title: n.id }, n.title)))) : null;
      fill(todayBox,
        el("button", { type: "button", class: "x", "aria-label": "Tafel einklappen", onclick: () => { todayOpen = false; renderToday(); } }, "✕"),
        el("h4", {}, "Heute"),
        el("div", { class: "nums" },
          el("div", {}, el("b", {}, signed(g.new_count)), el("span", {}, "neu")),
          el("div", {}, el("b", {}, fmt(g.changed_count)), el("span", {}, "geändert")),
          el("div", {}, el("b", {}, signed(g.words_delta)), el("span", {}, "Wörter"))),
        hours, el("div", { class: "lbl" }, el("span", {}, "0 Uhr"), el("span", {}, "12"), el("span", {}, "24")),
        days, el("div", { class: "lbl" }, el("span", {}, "vor 13 Tagen"), el("span", {}, "neu je Tag"), el("span", {}, "heute")),
        el("div", { class: "row2" },
          el("button", { type: "button", onclick: () => { host.setAppearance({ today: !glowOn }); } },
            glowOn ? "Leuchten aus" : "Leuchten an"),
          (g.new_count || g.changed_count) ? el("button", { type: "button", onclick: () => { st.todayList = !st.todayList; renderToday(); } },
            st.todayList ? "Liste zu" : "Liste") : null),
        list);
      todayBox.hidden = false;
      requestAnimationFrame(() => {
        bars(hours, g.hours, null);
        bars(days, g.days.map((x) => x.new), g.days.map((x) => x.notes === null));
      });
    }
    function bars(cv, values, gaps) {
      const W2 = cv.clientWidth || 220, H2 = cv.clientHeight || 38, dpr = window.devicePixelRatio || 1;
      cv.width = Math.round(W2 * dpr); cv.height = Math.round(H2 * dpr);
      const g = cv.getContext("2d");
      g.setTransform(dpr, 0, 0, dpr, 0, 0);
      const n = values.length, max = Math.max(1, ...values), bw = W2 / n;
      const D = isDark();
      values.forEach((v, i) => {
        const h = v ? Math.max(2, (H2 - 2) * v / max) : 1;
        g.fillStyle = gaps && gaps[i] ? "rgba(127,127,127,.25)" : v ? (D ? "#ffd479" : "#c58a00") : "rgba(127,127,127,.35)";
        g.fillRect(i * bw + 1, H2 - h, Math.max(1, bw - 2), h);
      });
    }

    load();

    return {
      appearanceChanged,
      marksChanged: appearanceChanged,
      setMode,
      unmount() {
        remember();
        st.alive = false;
        if (st.raf) cancelAnimationFrame(st.raf);
        st.raf = 0;
        clearTimeout(st.staticTimer);
        ro.disconnect();
        document.removeEventListener("keydown", onKey);
        document.removeEventListener("visibilitychange", onVisible);
        mq.removeEventListener("change", onScheme);
        mqMotion.removeEventListener("change", onScheme);
        fill(host.barTools);
      },
    };
  }

  window.TBOverview = { mount, MODES, icon };
})();
