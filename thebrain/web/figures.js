/* The Brain 2.0 – Figuren für die Mitte der Wolke, alle selbst auf Canvas gezeichnet.
   Übernommen aus der Skizze (docs/skizzen/stufe-3-wolke.html). Ohne Fremdbibliotheken.
   Aufruf: TBFigures.draw(name, ctx, cx, cy, size, t, dark, glow, motion)
   name: ship | brain | reaper | core, glow: orange | blue, t in Sekunden. */
"use strict";

(function () {
  const mk = (s) => () => (s = s * 16807 % 2147483647) / 2147483647;
  const COL = {
    blue: { base: [96, 170, 255], hi: [215, 236, 255], deep: [40, 90, 200] },
    orange: { base: [255, 140, 50], hi: [255, 226, 185], deep: [200, 90, 20] },
  };
  const rgba = (c, a) => `rgba(${c[0]},${c[1]},${c[2]},${a})`;
  const mix = (a, b, t) => a.map((v, i) => Math.round(v + (b[i] - v) * t));

  // ---------- Raumschiff (Draufsicht, Bug nach oben, schwebt und neigt sich leicht)
  const SHIP = {
    hull: "M100 4C107 18 112 40 114 62L118 92C128 100 134 116 134 136L134 182C134 194 126 204 114 208H86C74 204 66 194 66 182V136C66 116 72 100 82 92L86 62C88 40 93 18 100 4Z",
    wingL: "M70 124C46 128 24 142 10 166C6 174 9 184 18 183L42 177C52 175 62 177 70 184Z",
    wingR: "M130 124C154 128 176 142 190 166C194 174 191 184 182 183L158 177C148 175 138 177 130 184Z",
    spikeL: "M13 170L9 122C9 119 14 119 14 122L21 167Z", spikeR: "M187 170L191 122C191 119 186 119 186 122L179 167Z",
    canardL: "M86 70L68 84L71 90L85 84Z", canardR: "M114 70L132 84L129 90L115 84Z",
    ridge: "M96 80H104L106 200H94Z",
    canopy: "M100 38C106 46 108 60 107 76C106 84 94 84 93 76C92 60 94 46 100 38Z",
    panels: "M84 110L80 200M116 110L120 200M70 150H84M116 150H130M72 168H82M118 168H128M30 160L66 150M170 160L134 150M24 172L66 168M176 172L134 168M88 96H112",
    greebles: [[74, 140, 6, 10], [120, 140, 6, 10], [74, 176, 6, 8], [120, 176, 6, 8], [88, 186, 7, 6], [105, 186, 7, 6]],
    seams: "M68 138V184M132 138V184M44 150L66 142M156 150L134 142",
    engines: [[100, 208, 11], [78, 206, 7], [122, 206, 7]],
    lights: [[11, 121], [189, 121], [100, 6]],
  };
  const shipCache = new Map();
  function shipSprite(col, sc, D) {
    const key = col + "|" + Math.round(sc * 20) + "|" + D;
    if (shipCache.has(key)) return shipCache.get(key);
    if (shipCache.size > 24) shipCache.clear();
    const C = COL[col], pad = 24, w = Math.ceil(200 * sc + pad * 2), h = Math.ceil(224 * sc + pad * 2);
    const cv = document.createElement("canvas");
    cv.width = w; cv.height = h;
    const g = cv.getContext("2d");
    g.translate(pad, pad); g.scale(sc, sc); g.lineJoin = "round";
    const P = (k) => new Path2D(SHIP[k]);
    const M = D ? [[70, 82, 108], [34, 42, 62], [14, 18, 30]] : [[246, 248, 252], [200, 208, 222], [150, 160, 180]];
    const lin = (x0, y0, x1, y1, stops) => { const gr = g.createLinearGradient(x0, y0, x1, y1); stops.forEach(([o, c]) => gr.addColorStop(o, c)); return gr; };
    const rim = D ? rgba(C.base, 0.95) : rgba(C.deep, 0.85);
    const bevel = (p, lw) => {
      g.save(); g.clip(p); g.lineWidth = lw; g.translate(-1.2, -1.2);
      g.strokeStyle = D ? "rgba(255,255,255,.22)" : "rgba(255,255,255,.9)"; g.stroke(p);
      g.translate(2.4, 2.4); g.strokeStyle = D ? "rgba(0,0,0,.55)" : "rgba(40,50,70,.25)"; g.stroke(p); g.restore();
    };
    const part = (k, fill, lw) => { const p = P(k); g.fillStyle = fill; g.fill(p); bevel(p, 3); g.strokeStyle = rim; g.lineWidth = lw || 1.2; g.stroke(p); return p; };
    // Flügel und Spitzen
    part("spikeL", rgba(M[1], 1)); part("spikeR", rgba(M[1], 1));
    for (const [k, f] of [["wingL", 0], ["wingR", 1]]) {
      const p = part(k, lin(f ? 130 : 70, 130, f ? 190 : 10, 180, [[0, rgba(M[0], 1)], [0.55, rgba(M[1], 1)], [1, rgba(M[2], 1)]]), 1.4);
      g.save(); g.clip(p); g.fillStyle = D ? rgba(C.base, 0.12) : rgba(C.deep, 0.07);
      g.beginPath(); g.moveTo(f ? 200 : 0, 168); g.lineTo(100, 150); g.lineTo(100, 190); g.lineTo(f ? 200 : 0, 190); g.fill(); g.restore();
    }
    // Schatten des Rumpfs auf den Flügeln
    g.save(); g.filter = "blur(4px)"; g.fillStyle = "rgba(0,0,0," + (D ? 0.55 : 0.22) + ")"; g.translate(3, 4); g.fill(P("hull")); g.restore();
    // Rumpf
    const hull = P("hull");
    g.fillStyle = lin(66, 0, 134, 0, [[0, rgba(M[1], 1)], [0.22, rgba(M[0], 1)], [0.5, rgba(mix(M[0], M[1], 0.5), 1)], [0.78, rgba(M[1], 1)], [1, rgba(M[2], 1)]]);
    g.fill(hull);
    g.save(); g.clip(hull);
    g.fillStyle = lin(0, 4, 0, 212, [[0, "rgba(255,255,255," + (D ? 0.12 : 0.4) + ")"], [0.45, "rgba(255,255,255,0)"], [1, D ? rgba(C.base, 0.16) : rgba(C.deep, 0.08)]]);
    g.fillRect(0, 0, 200, 224);
    const sp = g.createRadialGradient(90, 70, 2, 90, 70, 46);
    sp.addColorStop(0, "rgba(255,255,255," + (D ? 0.22 : 0.6) + ")"); sp.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = sp; g.fillRect(40, 20, 100, 120);
    g.restore(); bevel(hull, 4); g.strokeStyle = rim; g.lineWidth = 1.6; g.stroke(hull);
    part("canardL", rgba(M[1], 1), 1); part("canardR", rgba(M[1], 1), 1);
    // Rückengrat
    const rd = P("ridge");
    g.fillStyle = lin(94, 0, 106, 0, [[0, rgba(M[0], 1)], [1, rgba(M[2], 1)]]); g.fill(rd); bevel(rd, 2);
    g.fillStyle = D ? rgba(C.base, 0.9) : rgba(C.deep, 0.75);
    for (let y = 96; y < 196; y += 12) g.fillRect(98.5, y, 3, 5);
    // Plattenlinien, Kleinteile, Leuchtnähte
    g.strokeStyle = D ? "rgba(255,255,255,.09)" : "rgba(20,30,50,.16)"; g.lineWidth = 0.8; g.stroke(P("panels"));
    for (const [x, y, ww, hh] of SHIP.greebles) {
      g.fillStyle = D ? "rgba(0,0,0,.45)" : "rgba(60,70,90,.25)"; g.fillRect(x, y, ww, hh);
      g.fillStyle = D ? "rgba(255,255,255,.12)" : "rgba(255,255,255,.8)"; g.fillRect(x, y, ww, 1);
    }
    g.strokeStyle = D ? rgba(C.base, 0.95) : rgba(C.deep, 0.8); g.lineWidth = 1.6; g.lineCap = "round"; g.stroke(P("seams"));
    // Kanzel
    const can = P("canopy");
    g.fillStyle = lin(0, 38, 0, 84, [[0, rgba(C.hi, 1)], [0.4, rgba(C.base, 1)], [1, rgba(C.deep, 1)]]); g.fill(can);
    g.save(); g.clip(can); g.fillStyle = "rgba(255,255,255,.6)"; g.beginPath(); g.ellipse(97.4, 54, 1.7, 11, -0.08, 0, 7); g.fill();
    g.fillStyle = "rgba(0,0,0,.25)"; g.fillRect(93, 72, 14, 14); g.restore();
    g.strokeStyle = D ? "rgba(255,255,255,.4)" : rgba(C.deep, 0.6); g.lineWidth = 1.1; g.stroke(can);
    // Düsen mit Ring
    for (const [x, y, r] of SHIP.engines) {
      g.fillStyle = D ? "#05070c" : "#4a5468"; g.beginPath(); g.ellipse(x, y, r, r * 0.5, 0, 0, 7); g.fill();
      g.strokeStyle = rim; g.lineWidth = 1.4; g.stroke();
      g.strokeStyle = D ? "rgba(255,255,255,.25)" : "rgba(255,255,255,.7)"; g.lineWidth = 0.8;
      g.beginPath(); g.ellipse(x, y, r * 0.62, r * 0.3, 0, 0, 7); g.stroke();
    }
    const res = { cv, w, h, pad };
    shipCache.set(key, res);
    return res;
  }

  function drawShip(ctx, cx, cy, size, t, D, col, mot) {
    const C = COL[col], sc = size / 250, sp = shipSprite(col, sc, D);
    const bob = mot ? Math.sin(t * 1.1) * size * 0.018 : 0, bank = mot ? Math.sin(t * 0.45) * 0.07 : 0;
    const ox = cx - 100 * sc, oy = cy - 112 * sc + bob;
    const hg = ctx.createRadialGradient(cx, cy, 0, cx, cy, size * 0.6);
    hg.addColorStop(0, D ? rgba(C.base, 0.16) : rgba(C.base, 0.08)); hg.addColorStop(1, rgba(C.base, 0));
    ctx.fillStyle = hg; ctx.beginPath(); ctx.arc(cx, cy, size * 0.6, 0, 7); ctx.fill();
    ctx.save(); ctx.translate(cx, cy + bob); ctx.rotate(bank * 0.35); ctx.scale(1 - Math.abs(bank) * 0.6, 1); ctx.translate(-cx, -cy - bob);
    const prev = ctx.globalCompositeOperation;
    if (D) ctx.globalCompositeOperation = "lighter";
    for (const [i, [x, y, r]] of SHIP.engines.entries()) {
      const fl = mot ? 0.86 + 0.1 * Math.sin(t * 23 + i * 1.7) + 0.06 * Math.sin(t * 7.3 + i) : 1;
      const L = (r > 8 ? 78 : 52) * sc * fl, ex = ox + x * sc, ey = oy + y * sc, rw = r * sc * 0.92;
      const pg = ctx.createLinearGradient(ex, ey, ex, ey + L);
      pg.addColorStop(0, D ? "rgba(255,255,255,.95)" : rgba(C.base, 0.9)); pg.addColorStop(0.15, rgba(C.hi, D ? 0.9 : 0.6));
      pg.addColorStop(0.4, rgba(C.base, D ? 0.55 : 0.4)); pg.addColorStop(1, rgba(C.base, 0));
      ctx.fillStyle = pg; ctx.beginPath(); ctx.moveTo(ex - rw, ey);
      ctx.bezierCurveTo(ex - rw * 0.8, ey + L * 0.5, ex - rw * 0.15, ey + L, ex, ey + L);
      ctx.bezierCurveTo(ex + rw * 0.15, ey + L, ex + rw * 0.8, ey + L * 0.5, ex + rw, ey); ctx.closePath(); ctx.fill();
      const eg = ctx.createRadialGradient(ex, ey, 0, ex, ey, rw * 3.2);
      eg.addColorStop(0, rgba(D ? C.hi : C.base, D ? 0.85 : 0.45)); eg.addColorStop(1, rgba(C.base, 0));
      ctx.fillStyle = eg; ctx.beginPath(); ctx.arc(ex, ey, rw * 3.2, 0, 7); ctx.fill();
    }
    ctx.globalCompositeOperation = prev;
    if (D) { ctx.shadowColor = rgba(C.base, 0.5); ctx.shadowBlur = size * 0.05; }
    ctx.drawImage(sp.cv, ox - sp.pad, oy - sp.pad); ctx.shadowBlur = 0;
    for (const [i, [x, y]] of SHIP.lights.entries()) {
      const on = !mot || ((t + i * 0.4) % 2.4) < 0.2;
      if (!on && i < 2) continue;
      const lx = ox + x * sc, ly = oy + y * sc, lr = (i < 2 ? 5.5 : 4) * sc;
      const lg = ctx.createRadialGradient(lx, ly, 0, lx, ly, lr * 2.2);
      lg.addColorStop(0, i < 2 ? "rgba(255,255,255,1)" : rgba(C.hi, 1)); lg.addColorStop(0.4, rgba(C.base, 0.7)); lg.addColorStop(1, rgba(C.base, 0));
      ctx.fillStyle = lg; ctx.beginPath(); ctx.arc(lx, ly, lr * 2.2, 0, 7); ctx.fill();
    }
    ctx.restore();
  }

  // ---------- Gehirn (Punktwolke, dreht sich langsam). Punkte erst beim ersten Zeichnen berechnen.
  let BR = null;
  function brainPoints() {
    const r = mk(4242), pts = [];
    for (let i = 0; i < 26000; i++) {
      const u = r() * Math.PI * 2, v = Math.acos(2 * r() - 1);
      const sx = Math.sin(v) * Math.cos(u), sy = Math.cos(v), sz = Math.sin(v) * Math.sin(u);
      const fold = Math.sin(13 * u + 3.2 * Math.sin(7 * v)) * Math.sin(11 * v + 2.6 * Math.sin(6 * u));
      const rr = 1 + 0.06 * fold;
      let x = sx * 1.02 * rr, y = sy * 0.74 * rr, w = sz * 0.66 * rr;
      if (Math.abs(w) < 0.07 && y > -0.1) { w = Math.sign(w || 1) * (0.07 + Math.abs(w) * 0.4); y -= 0.06; }
      if (y < -0.2) y = -0.2 + (y + 0.2) * 0.7;
      if (x > 0.35 && y < -0.1) y -= 0.08 * (x - 0.35);
      const line = Math.abs(fold) < 0.075;
      if (line || r() < 0.06) pts.push({ x, y, w, b: line ? 1 : 0.32, k: 0 });
    }
    const NB = pts.length;
    for (let i = 0; i < 4000; i++) {
      const u = r() * Math.PI * 2, v = Math.acos(2 * r() - 1);
      const x = -0.62 + Math.sin(v) * Math.cos(u) * 0.3, y = -0.4 + Math.cos(v) * 0.18, w = Math.sin(v) * Math.sin(u) * 0.5;
      const st = Math.abs(Math.sin(y * 80 + x * 6)) < 0.2;
      if (st || r() < 0.05) pts.push({ x, y, w, b: st ? 0.85 : 0.3, k: 1 });
    }
    for (let i = 0; i < 180; i++) {
      const t = r(), a = r() * Math.PI * 2;
      pts.push({ x: -0.28 + t * 0.1 + Math.cos(a) * 0.09, y: -0.45 - t * 0.5, w: Math.sin(a) * 0.09, b: 0.5, k: 2 });
    }
    for (let i = 0; i < 400; i++) {
      const u = r() * Math.PI * 2, v = Math.acos(2 * r() - 1), q = Math.cbrt(r()) * 0.8;
      pts.push({ x: Math.sin(v) * Math.cos(u) * q, y: Math.cos(v) * 0.6 * q, w: Math.sin(v) * Math.sin(u) * 0.55 * q, b: 0.18, k: 3 });
    }
    const pairs = [];
    for (let i = 0; i < 500 && pairs.length < 90; i++) {
      const a = pts[Math.floor(r() * NB)], b = pts[Math.floor(r() * NB)];
      const d = Math.hypot(a.x - b.x, a.y - b.y, a.w - b.w);
      if (d < 0.38 && d > 0.12) pairs.push([a, b]);
    }
    return { pts, pairs };
  }

  function drawBrain(ctx, cx, cy, size, t, D, col, mot) {
    if (!BR) BR = brainPoints();
    const C = COL[col], S = size * 0.42, psi = (mot ? Math.sin(t * 0.18) * 0.55 : 0) + 0.35, cs = Math.cos(psi), sn = Math.sin(psi);
    const hg = ctx.createRadialGradient(cx, cy, 0, cx, cy, size * 0.62);
    hg.addColorStop(0, D ? rgba(C.base, 0.22) : rgba(C.base, 0.10)); hg.addColorStop(1, rgba(C.base, 0));
    ctx.fillStyle = hg; ctx.beginPath(); ctx.arc(cx, cy, size * 0.62, 0, 7); ctx.fill();
    if (D) {
      ctx.save(); ctx.translate(cx, cy); ctx.scale(1, 0.72);
      const vg = ctx.createRadialGradient(0, 0, 0, 0, 0, S * 1.05);
      vg.addColorStop(0, rgba(C.base, 0.30)); vg.addColorStop(0.7, rgba(C.base, 0.12)); vg.addColorStop(1, rgba(C.base, 0));
      ctx.fillStyle = vg; ctx.beginPath(); ctx.arc(0, 0, S * 1.05, 0, 7); ctx.fill(); ctx.restore();
    }
    const prev = ctx.globalCompositeOperation;
    if (D) ctx.globalCompositeOperation = "lighter";
    const pr = (p) => { const X = p.x * cs + p.w * sn, Z = -p.x * sn + p.w * cs; return [cx + X * S, cy - (p.y + Z * 0.1) * S, (Z + 0.8) / 1.6]; };
    ctx.lineWidth = Math.max(0.5, size / 400);
    for (const [a, b] of BR.pairs) {
      const A = pr(a), B = pr(b);
      ctx.strokeStyle = D ? rgba(C.hi, 0.16 * (A[2] + B[2])) : rgba(C.deep, 0.2);
      ctx.beginPath(); ctx.moveTo(A[0], A[1]); ctx.lineTo(B[0], B[1]); ctx.stroke();
    }
    const ps = Math.max(0.8, size / 230);
    let gi = 0;
    for (const p of BR.pts) {
      const [x, y, d] = pr(p);
      const a = (p.k === 3 ? 0.25 : 0.25 + 0.75 * d) * p.b;
      const c = D ? (p.b > 0.85 && d > 0.5 ? C.hi : C.base) : C.deep;
      ctx.fillStyle = rgba(c, D ? a : a * 0.8);
      const s = ps * (0.6 + 0.9 * d) * (p.k === 3 ? 0.8 : 1);
      ctx.fillRect(x - s / 2, y - s / 2, s, s);
      if (D && p.b > 0.9 && (gi++ % 5 === 0)) { ctx.fillStyle = rgba(C.base, 0.07 * d); ctx.fillRect(x - s * 2.5, y - s * 2.5, s * 5, s * 5); }
    }
    for (const [a] of BR.pairs.slice(0, 30)) {
      const A = pr(a);
      ctx.fillStyle = D ? rgba(C.hi, 0.9) : rgba(C.deep, 0.9);
      ctx.beginPath(); ctx.arc(A[0], A[1], ps * 1.3, 0, 7); ctx.fill();
    }
    ctx.globalCompositeOperation = prev;
  }

  // ---------- Reaper (Leuchtpartikel, Umhang zerfasert unten wie Rauch). Punkte erst bei Bedarf.
  let RP = null;
  function reaperPoints() {
    const cloak = new Path2D("M120 18C100 20 84 34 80 58C77 76 80 92 78 106C66 116 56 134 52 160C48 190 44 214 36 244L50 236L58 250L72 238L84 252L98 240L112 254L126 240L140 252L154 238L168 250L180 236L196 246C190 214 186 188 182 160C178 134 170 116 160 106C158 92 162 76 160 58C156 34 140 20 120 18Z");
    const face = new Path2D("M120 46C104 46 96 62 97 80C98 98 108 110 120 110C132 110 142 98 143 80C144 62 136 46 120 46Z");
    const blade = new Path2D("M189 21C162 2 106 2 62 40C57 45 56 50 61 50C104 25 150 23 185 37Z");
    const staff = new Path2D();
    {
      const a = [70, 258], b = [187, 18], dx = b[0] - a[0], dy = b[1] - a[1], L = Math.hypot(dx, dy), nx = -dy / L * 2.8, ny = dx / L * 2.8;
      staff.moveTo(a[0] + nx, a[1] + ny); staff.lineTo(b[0] + nx, b[1] + ny); staff.lineTo(b[0] - nx, b[1] - ny); staff.lineTo(a[0] - nx, a[1] - ny); staff.closePath();
    }
    const folds = new Path2D("M100 120C96 160 88 200 80 246M120 114C120 160 118 205 112 250M140 120C146 160 154 200 160 246M92 112C82 140 70 180 62 236");
    const sleeve = new Path2D("M152 102C164 112 162 130 148 136L132 130C138 120 144 110 152 102Z");
    const g = document.createElement("canvas").getContext("2d");
    g.lineWidth = 2.4;
    const r = mk(777), pts = [];
    const inP = (p, x, y) => g.isPointInPath(p, x, y);
    const edge = (p, x, y, d) => !(inP(p, x + d, y) && inP(p, x - d, y) && inP(p, x, y + d) && inP(p, x, y - d));
    for (let y = 10; y < 258; y += 1.6) {
      for (let x = 30; x < 200; x += 1.6) {
        const jx = x + (r() - 0.5) * 1.6, jy = y + (r() - 0.5) * 1.6;
        if (inP(blade, jx, jy)) { const e = edge(blade, jx, jy, 2); if (r() < (e ? 0.95 : 0.35)) pts.push({ x: jx, y: jy, k: "blade", e }); continue; }
        if (inP(staff, jx, jy)) { if (r() < 0.55) pts.push({ x: jx, y: jy, k: "staff", e: true }); continue; }
        if (inP(sleeve, jx, jy)) { const e = edge(sleeve, jx, jy, 2); if (r() < (e ? 0.9 : 0.3)) pts.push({ x: jx, y: jy, k: "cloak", e }); continue; }
        if (inP(face, jx, jy)) { if (edge(face, jx, jy, 3.5) && r() < 0.85) pts.push({ x: jx, y: jy, k: "rim", e: true }); continue; }
        if (inP(cloak, jx, jy) && g.isPointInStroke(folds, jx, jy)) {
          const top = Math.max(0, 1 - (jy - 100) / 160);
          if (r() < 0.45 + 0.4 * top) pts.push({ x: jx, y: jy, k: "cloak", e: true, f: 1, ph: r() * 6.3, sp: 0.4 + r() * 0.8 });
          continue;
        }
        if (inP(cloak, jx, jy)) {
          const e = edge(cloak, jx, jy, 3);
          const fold = 0.5 + 0.5 * Math.cos((jx - 120) / 7 + Math.sin(jy / 40) * 1.5);
          const top = Math.max(0, 1 - (jy - 40) / 200);
          const p = e ? 0.97 : (0.12 + 0.30 * fold * (0.4 + 0.6 * top));
          if (r() < p) pts.push({ x: jx, y: jy, k: "cloak", e, f: fold, ph: r() * 6.3, sp: 0.4 + r() * 0.8 });
        }
      }
    }
    return { pts };
  }

  function drawReaper(ctx, cx, cy, size, t, D, col, mot) {
    if (!RP) RP = reaperPoints();
    const C = COL[col], S = size / 250, ox = cx - 120 * S, oy = cy - 136 * S;
    const hg = ctx.createRadialGradient(cx, cy, 0, cx, cy, size * 0.6);
    hg.addColorStop(0, D ? rgba(C.base, 0.2) : rgba(C.base, 0.08)); hg.addColorStop(1, rgba(C.base, 0));
    ctx.fillStyle = hg; ctx.beginPath(); ctx.arc(cx, cy, size * 0.6, 0, 7); ctx.fill();
    const prev = ctx.globalCompositeOperation;
    if (D) ctx.globalCompositeOperation = "lighter";
    const ps = Math.max(0.8, size / 240);
    let gi = 0;
    for (const p of RP.pts) {
      let x = p.x, y = p.y, a;
      if (p.k === "cloak") {
        a = p.e ? 0.9 : 0.3 + 0.45 * (p.f || 0);
        if (p.y > 196) {
          const ramp = Math.min(1, (p.y - 196) / 50), drift = mot ? ramp * ((t * p.sp * 5 + p.ph * 10) % 26) : 0;
          y += drift; x += Math.sin(p.ph + t * 0.5) * drift * 0.2; a *= Math.max(0, 1 - ramp * 0.5 - drift / 40);
        }
      } else if (p.k === "blade") a = p.e ? 1 : 0.45;
      else if (p.k === "staff") a = 0.75;
      else a = 0.6;
      const c = D ? ((p.k === "blade" && p.e) || p.k === "rim" ? C.hi : C.base) : C.deep;
      ctx.fillStyle = rgba(c, D ? a : a * 0.85);
      const s = ps * (p.e ? 1.1 : 0.9);
      ctx.fillRect(ox + x * S - s / 2, oy + y * S - s / 2, s, s);
      if (D && p.e && (gi++ % 4 === 0)) { ctx.fillStyle = rgba(C.base, 0.06 * a); ctx.fillRect(ox + x * S - s * 3, oy + y * S - s * 3, s * 6, s * 6); }
    }
    // Augen
    const pulse = mot ? 0.75 + 0.25 * Math.sin(t * 1.6) : 1;
    for (const ex of [109, 131]) {
      const x = ox + ex * S, y = oy + 80 * S;
      const eg = ctx.createRadialGradient(x, y, 0, x, y, 7 * S);
      eg.addColorStop(0, D ? `rgba(255,255,255,${pulse})` : rgba(C.deep, 1)); eg.addColorStop(0.35, rgba(D ? C.base : C.deep, 0.8 * pulse)); eg.addColorStop(1, rgba(C.base, 0));
      ctx.fillStyle = eg; ctx.beginPath(); ctx.arc(x, y, 7 * S, 0, 7); ctx.fill();
    }
    ctx.globalCompositeOperation = prev;
  }

  // ---------- Atomkern (leuchtender Kern mit drei kreisenden Bahnen)
  function drawCore(c, x, y, size, t, D, glow) {
    const r = size;
    const col = glow === "orange" ? (D ? "255,170,80" : "210,110,20") : (D ? "130,195,255" : "40,90,200");
    const g = c.createRadialGradient(x, y, 0, x, y, r * 0.55);
    g.addColorStop(0, D ? "#fff" : `rgba(${col},.9)`); g.addColorStop(0.35, `rgba(${col},.95)`); g.addColorStop(1, `rgba(${col},0)`);
    c.fillStyle = g; c.beginPath(); c.arc(x, y, r * 0.55, 0, 7); c.fill();
    for (let i = 0; i < 3; i++) {
      const a = t * (0.25 + i * 0.12) * (i % 2 ? -1 : 1), tilt = 0.35 + i * 0.18;
      c.save(); c.translate(x, y); c.rotate(i * 1.05); c.scale(1, tilt);
      c.strokeStyle = `rgba(${col},${0.55 - i * 0.1})`; c.lineWidth = 1.4 / tilt * 0.6;
      c.beginPath(); c.arc(0, 0, r * (0.75 + i * 0.17), 0, 7); c.stroke();
      c.fillStyle = `rgba(${col},1)`; c.beginPath();
      c.arc(Math.cos(a) * r * (0.75 + i * 0.17), Math.sin(a) * r * (0.75 + i * 0.17), 3 / tilt * 0.7, 0, 7); c.fill();
      c.restore();
    }
  }

  const DRAW = { ship: drawShip, brain: drawBrain, reaper: drawReaper };
  // Größe je Figur relativ zum freien Kreis um die Mitte (Skizze: Kreis 150, Raumschiff 370)
  const SIZE = { ship: 370 / 150, brain: 340 / 150, reaper: 370 / 150, core: 0.62 };

  window.TBFigures = {
    names: ["ship", "brain", "reaper", "core"],
    labels: { ship: "Raumschiff", brain: "Gehirn", reaper: "Reaper", core: "Atomkern", custom: "Eigenes Bild" },
    /** Zeichnet die Figur. size ist der Radius des freien Kreises in Bildschirm-Pixeln. */
    draw(name, ctx, cx, cy, clearR, t, dark, glow, motion) {
      const col = glow === "blue" ? "blue" : "orange";
      if (name === "core") return drawCore(ctx, cx, cy, clearR * SIZE.core, t, dark, col);
      const fn = DRAW[name];
      if (fn) fn(ctx, cx, cy, clearR * SIZE[name], t, dark, col, motion);
    },
    /** Zeichnet die Figur so, dass sie etwa in ein Quadrat der Kantenlänge box passt (Vorschau, Schichten). */
    drawBox(name, ctx, cx, cy, box, t, dark, glow, motion) {
      const clearR = name === "core" ? box * 0.37 / SIZE.core : box / SIZE[name] || box / 2.5;
      this.draw(name, ctx, cx, cy, clearR, t, dark, glow, motion);
    },
  };
})();
