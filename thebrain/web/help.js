/* The Brain 2.0 – Hilfe „Sinn, Ziel und Zweck“ in der App (#/hilfe).
   Der Inhalt steht nur in hilfe.html (eine Quelle für die App und die eigenständige Seite).
   Die Seite wird vom eigenen Server geladen, ohne Netz, und als fertige Knoten übernommen, ohne HTML-Zeichenketten. */
"use strict";

(function () {
  let cached = null;

  async function load() {
    if (cached) return cached;
    let r;
    try {
      r = await fetch("/static/hilfe.html", { cache: "no-cache" });
    } catch (e) {
      throw new Error("Die Hilfe konnte nicht geladen werden.");
    }
    if (!r.ok) throw new Error("Die Hilfe konnte nicht geladen werden.");
    const doc = new DOMParser().parseFromString(await r.text(), "text/html");
    const art = doc.querySelector("article.manual");
    if (!art) throw new Error("Die Hilfe ist unvollständig.");
    cached = art;
    return art;
  }

  // Sprungmarken (#m-…) würden die Navigation der App auslösen: stattdessen innerhalb der Seite scrollen
  function wireAnchors(art, scroller) {
    art.addEventListener("click", (e) => {
      const a = e.target.closest("a[href^='#m-']");
      if (!a) return;
      e.preventDefault();
      const id = a.getAttribute("href").slice(1);
      const target = id === "m-top" ? null : art.querySelector("[id='" + id.replace(/[^a-z0-9-]/gi, "") + "']");
      if (target) target.scrollIntoView({ block: "start" });
      else if (scroller) scroller.scrollTop = 0;
    });
  }

  // Stufe 8a (K6): #/hilfe/<abschnitt> springt direkt an die passende Stelle, z. B. aus der Löschliste
  const ALIAS = { "einrichtungs-prompt": "einrichtung", vorplanung: "prompt", "second-brain": "secondbrain" };
  function targetId(section) {
    const name = String(section || "").toLowerCase().replace(/[^a-z0-9-]/g, "");
    return name ? "m-" + (ALIAS[name] || name) : "";
  }

  async function page(view, scroller, section) {
    const art = document.importNode(await load(), true);
    wireAnchors(art, scroller);
    view.replaceChildren(art);
    if (scroller) scroller.scrollTop = 0;
    const id = targetId(section);
    const target = id ? art.querySelector("[id='" + id + "']") : null;
    // nach dem Aufbau der Seite springen (sonst verschiebt das Nachladen von Schrift und Grafik das Ziel)
    if (target) requestAnimationFrame(() => requestAnimationFrame(() => target.scrollIntoView({ block: "start", behavior: "instant" })));
  }

  window.TBHelp = { page, load, targetId };
})();
