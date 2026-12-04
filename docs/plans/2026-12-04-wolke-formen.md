# Plan: Sternenwolke in Formen (umschaltbar)

Stand 4.12.2026. Entschieden: Sven wählte „Umschaltbar in Einstellungen“. Skizze: https://claude.ai/artifact/MkuBgh4hGq8RkEo7J8bWHy

## Rahmen
- Bau erst, wenn Stufe 8b (PR #15) auf main ist. Eigener Zweig, eigener Draft-PR.
- Einstellungen → Darstellung → „Form der Wolke“: Ring (heute, Standard), Nebelband, Gehirn, Sternbilder.
- Markdown bleibt Wahrheit; die Lage bleibt abgeleitet, fest berechnet, ohne Zufall und ohne Uhr (wie layout.py heute). Gleiche Notizen ergeben immer dasselbe Bild.
- Sternschnuppe bleibt unverändert. Satelliten (8b) kreisen um den Kern, bei „Gehirn“ um das ganze Gehirn.
- Kein Bild von Pixabay o. Ä. im Paket, alles gezeichnet. DRITTANBIETER.md bleibt unverändert.

## Umsetzung
1. `thebrain/layout.py`: VERSION 3, `compute_layout(graph, shape)` mit vier Formen. Die Ausgabe enthält zusätzlich `shape`, `core` (Lage der Tresor-Mitte), `sat_r`, Lage der Namen je Bereich und bei Gehirn den Umriss.
   - Ring: wie heute (keine Änderung im Ergebnis, damit bestehende Tests grün bleiben).
   - Nebelband: S-Kurve, Bereiche in ring_order entlang des Bands, Fasern quer dazu, Kern am oberen Ende.
   - Gehirn: Umriss aus Großhirn, Kleinhirn und Hirnstamm; gleichmäßig verteilte Plätze (feste Folge statt Zufall), Tresor innen, Bereiche als Sektoren; Größe wächst mit der Notizzahl.
   - Sternbilder: Ring, aber lockere Haufen; Sternbild-Linien zwischen den 8 meistverlinkten Notizen je Bereich.
   - Zufall nur über Hash der Notiz-id bzw. Bereichs-id (wie `_jitter`).
2. `/overview` liefert die Form aus den Einstellungen; Zwischenspeicher je Form.
3. `web/overview.js`: Nebel folgt den Notizen (Flecken entlang der Mitglieder statt um den Mittelpunkt), Gehirn-Umriss und Nervenbahnen, Strahlen bei Sternbildern, Namen an der gelieferten Stelle. Weicher Übergang beim Umschalten (Sterne wandern, etwa 1,4 s, aus bei „Bewegung reduzieren“).
4. Einstellungen-Dialog: Auswahl „Form der Wolke“ mit kleiner Vorschau.
5. Hilfe (`hilfe.html`) ergänzen.
6. Tests: jede Form gleichbleibend (zweimal gleiches Ergebnis, Reihenfolge der Notizen egal), keine Überlappung der Bereiche im Ring, Gehirn: alle Punkte innerhalb des Umrisses, leerer Tresor und 1 Notiz je Form, keine Uhr- oder Datumsabhängigkeit.
7. Version 0.10.0, Bericht `stufe-wolke-formen-bericht.md`.

## Offen (klärt Sven bei der Abnahme)
- Gehirn bei sehr kleinem Tresor (unter etwa 50 Notizen): trotzdem anbieten oder Hinweis zeigen.
- Soll die Form je Tresor gespeichert werden oder für alle gleich? Vorschlag: je Tresor.

## Von Hand zu prüfen
- Optik in der echten App mit Svens Tresoren (hell und dunkel), Ruckeln bei großen Tresoren.

## Umsetzung: Abweichungen vom Plan (4.12.)
- `layout.py` bleibt VERSION 2: Der Ring ist unverändert, `layout.json` muss nicht neu geschrieben werden. Die anderen Formen berechnet der Kern bei Bedarf (`/overview?shape=…`) und merkt sie sich im Speicher, bis sich `graph.json` ändert.
- Die Form gilt für alle Tresore (wie die übrige Darstellung), nicht je Tresor.
- Zusätzlich: Auswahl der Form direkt oben rechts in der Wolke, damit man den Übergang sieht.
- Hilfe: eigener Abschnitt „7. Die Wolke“ (was man sieht, Bedienung, vier Formen, gut zu wissen) statt eines Listenpunkts.
