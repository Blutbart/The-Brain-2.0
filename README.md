# The Brain 2.0

**Deutsch** · [English](README.en.md)

Lokale Second-Brain-App für Markdown-Tresore auf dem Mac. Sie liest einen Ordner mit Notizen ein, zeigt sie mit Tabellen, Bildern, Verweisen und Rückverweisen an und findet sie über eine Stichwortsuche (⌥⌘K von überall, ⌘K im Fenster) – ohne Cloud und ohne Netz. Dazu kommen Schnellerfassung, Vorplanung und ein Prompt-Generator für Claude. Die Notizen bleiben gewöhnliche Markdown-Dateien. Die App schreibt nur nach einem Klick, legt dabei nur neue Dateien an (Ausnahmen: ihre eigenen Planungen, das Zurückholen aus einer Sicherung, die Zeile der Wiedervorlage, das Abhaken von Aufgaben und eingearbeitete Einträge; vorher sichert sie jeweils). Gelöscht wird nur, was du in der Löschliste bestätigst, und nur in den macOS-Papierkorb.

Voraussetzung: Mac mit Apple-Chip (M1 oder neuer), macOS 14 oder neuer.

![Überblick als Wolke: jede Notiz ein Punkt, die Bereiche als farbige Nebel um den Tresor](docs/bilder/wolke.webp)

| Suchen von überall | Lesen mit Tabellen und Bildern |
|---|---|
| ![Suche mit ⌘K und hervorgehobenen Treffern](docs/bilder/suche.webp) | ![Leseansicht einer Notiz mit Tabelle, Bild und Gliederung](docs/bilder/lesen.webp) |
| **Sauber bleiben** | **Hilfe in der App** |
| ![Seite Pflege mit KI-Prüfung und Listen zum Aufräumen](docs/bilder/pflege.webp) | ![Hilfe-Seite über Sinn, Ziel und Zweck der App](docs/bilder/hilfe.webp) |

<sub>Die Bilder zeigen einen Beispiel-Tresor ohne echte Daten.</sub>

## Installation

1. Auf GitHub unter **Releases** die Datei `The Brain 2.0-<version>.zip` laden.
2. Doppelklick auf die ZIP-Datei, dann **The Brain 2.0** in den Ordner **Programme** ziehen.
3. Erster Start (die App ist nicht von Apple beglaubigt):
   - **macOS 15 und neuer:** Die App per Doppelklick öffnen, den Hinweis schließen. Dann *Systemeinstellungen → Datenschutz & Sicherheit* öffnen, nach unten scrollen und bei „The Brain 2.0“ auf **Trotzdem öffnen** klicken, danach mit dem Passwort bestätigen.
   - **macOS 14:** Rechtsklick auf die App → **Öffnen** → **Öffnen**.
4. Beim ersten Start „Ordner wählen …“ klicken (oder den Notizordner aus dem Finder aufs Fenster ziehen) und „Einbinden und einlesen“ drücken.

Danach öffnet die App normal per Doppelklick. Über das App-Menü lässt sie sich mit „Beim Anmelden starten“ automatisch starten.

## Bedienung

| Kürzel | Wirkung |
|---|---|
| ⌥⌘K | aus jeder App: The Brain nach vorn holen und suchen |
| ⌥⌘J | aus jeder App: Schnellerfassung in den Posteingang |
| ⌘N | neue Planung |
| ⇧⌘P | Vorplanung |
| ⇧⌘R | zufällige Notiz |
| ⌘K | Suche im Fenster (Notizen, PDFs, Bilder, Paperless) |
| ⌘F | in der geöffneten Notiz suchen (↩ / ⇧↩ springen) |
| ⌘D | Tagesnotiz anlegen oder öffnen |
| ⌥⌘E | Notiz im Standardprogramm für Markdown öffnen |
| ⇧⌘E | Eintrag in die geöffnete Notiz schreiben (mit KI einarbeiten oder unten anhängen) |
| ⌘R | Tresor neu einlesen |
| ⌘[ / ⌘] | zurück / vor (auch die Seitentasten der Maus) |
| ⌘+ / ⌘− / ⌘0 | ganze Ansicht größer / kleiner / Originalgröße (wird gemerkt) |

Beendet man die App von außen (Aktivitätsanzeige, `kill`, Abmelden), räumt sie wie bei ⌘Q auf; der Kern beendet sich auch dann, wenn die App abstürzt.

Die App liest den Tresor beim Start, per ⌘R und wenn das Fenster nach vorn kommt (höchstens einmal pro Minute) neu ein. Ausschlüsse, Bereiche des Überblicks und den Katalog stellst du unter **Einstellungen → Tresor** ein.

Weitere Ordner bindest du ein, indem du sie aus dem Finder aufs Fenster oder aufs Dock-Symbol ziehst. Es öffnet sich die Einrichtung mit fertigem Pfad; eingebunden wird erst, wenn du „Einbinden und einlesen“ drückst. Ein schon eingebundener Ordner wechselt nur zu diesem Tresor.

## Schreiben in den Tresor (ab 0.4)

Unter **Einstellungen → Tresor → Ordner für die App** legst du fest, wohin die App schreibt: Posteingang, Vorplanung, Projekte und Vorlagen (Pfade relativ zum Tresor, z. B. `00 Posteingang`). Fehlt ein Ordner, legt die App ihn beim ersten Mal an. Regeln:

- geschrieben wird nur nach einem Klick (Ablegen, Anlegen, automatisches Speichern einer offenen Planung);
- nur neue Dateien; eine vorhandene Datei gleichen Namens bekommt nie neuen Inhalt, die neue Datei heißt dann „… 2“;
- überschrieben werden nur Planungen der App (`typ: vorplanung` im Kopf) und nur, wenn die Datei seit dem Laden unverändert ist. Sonst erscheint ein Hinweis, dass die Datei außerhalb der App geändert wurde, mit der Wahl, die eigene Fassung als Kopie zu speichern oder neu zu laden;
- seit 0.5/0.6 ändert die App vorhandene Notizen auch an genau festgelegten Stellen: Zeile der Wiedervorlage, Kästchen einer Aufgabe, übernommener Eintrag. Immer erst nach einem Klick, nur wenn die Datei seit dem Anzeigen unverändert ist, und mit Sicherung vorher;
- gelöscht wird nur, was du vorgemerkt und in der Löschliste bestätigt hast, und nur in den macOS-Papierkorb, mit Sicherung vorher (ab 0.8).

**Schnellerfassung** (⌥⌘J oder „Erfassen“ in der Seitenleiste): kleines Fenster, Text tippen, Screenshots mit ⌘V einfügen, ⌘↩ legt ab. Es entsteht `<Posteingang>/<JJJJ-MM-TT HHMM> <erste Wörter>.md`, Bilder im Ordner `…-bilder` daneben.

**Vorplanung** (⇧⌘P): Vorhaben in Blöcken durchdenken: Überschrift, Text, Tabelle, Bild, Code. Neue Planungen beginnen mit Ziel, Kontext, Aufgabe, Grenzen, Fertig wenn und Offene Punkte. Screenshots per ⌘V oder Ziehen, Blöcke mit dem Griff oder ↑/↓ verschieben. Gespeichert wird 1,5 Sekunden nach der letzten Änderung als normales Markdown.

**Prompt erzeugen**: Aus der Planung und einem Profil entsteht ein gegliederter Prompt. Profile (Vorspann, Grenzen, Fertig-Kriterien, Quellen aus dem Tresor wie `CLAUDE.md` oder `{projekt}/STATUS.md`, Schluss) passt du unter **Einstellungen → Prompt-Profile** an. Danach:

- **Kopieren** in die Zwischenablage;
- **An Claude Code übergeben**: öffnet das Terminal im Projekt- oder Tresor-Ordner und startet `claude` mit dem Prompt (Claude Code muss installiert sein);
- **Mit Claude schärfen** (wahlweise): schickt den Entwurf an die Claude-API und zeigt den Vorschlag daneben. Den API-Schlüssel trägst du unter Einstellungen → Prompt-Profile ein; er liegt nur im macOS-Schlüsselbund („The Brain 2.0 – Claude API“), nie in einer Datei der App.

**Projektordner**: Aus einer Planung entsteht `<Projekte>/<Name>/` mit CLAUDE.md, STATUS.md, einer Kopie der Planung und angekreuzten Skills in `.claude/skills/`. Liegen im Vorlagen-Ordner `Projekt-CLAUDE.md` oder `Projekt-STATUS.md` (Platzhalter `{{titel}}`, `{{ziel}}`, `{{aufgabe}}`, `{{datum}}`), nimmt die App diese; eigene Skills liegen als `<Vorlagen>/Skills/<name>.md`. Erst „Anlegen“ schreibt; einen vorhandenen Ordner fasst die App nicht an.

**Einrichtungs-Assistent** (Tresor einbinden → Einrichtungs-Assistent): neuen Tresor anlegen oder vorhandenen Ordner ergänzen, mit den Vorlagen Second Brain, Einfach oder Leer. Vorschau aller Ordner und Dateien, dann Anlegen und Einbinden.

**Neues Wissensgebiet** (*Einstellungen → Tresor*, Menü *Ablage* oder ⌘K „Wissensgebiet“): ein weiteres Second Brain im Tresor anlegen oder einen vorhandenen Ordner ergänzen: `raw/`, `wiki/` mit Startseite, Index, Log und Arbeitsregeln, `AGENTS.md` mit den Regeln für die KI (Aufnahmeregel, Wissen über Personen) und `CLAUDE.md` mit `@AGENTS.md`. Vorschau vor dem Anlegen, nichts wird überschrieben.

**Startmeldung statt leerem Fenster:** Startet der Kern nicht oder lädt die Oberfläche nicht, zeigt die App den Grund mit „Neu starten“, „Protokoll kopieren“ (Startbericht mit Version, System, Quarantäne und Protokollende) und einem Hinweis auf die Quarantäne von macOS.

**Automatisch neu einlesen**: Die App schaut alle vier Sekunden auf die Änderungszeiten im Tresor und liest neu ein, wenn sich etwas geändert hat (je Tresor abschaltbar).

**Kleinigkeiten**: Stern für Favoriten, „Zuletzt geöffnet“ in der Seitenleiste, Wortzahl und Lesezeit im Notizkopf, „Pfad kopieren“, „Verweis kopieren“ (`[[Name]]`), „Im Finder zeigen“ und die Seite **Waisen** mit Notizen ohne Verweis darauf.

## Sicherung, Wiedervorlage, PDFs (ab 0.5)

**Sicherung vor Claude Code**: Vor jedem „An Claude Code übergeben“ kopiert die App alle Markdown-Dateien des Ordners, in dem Claude Code startet (Projektordner oder ganzer Tresor), in die App-Daten: `~/Library/Application Support/The Brain 2.0/sicherungen/<Tresor>/`. Nie in den Tresor, keine Bilder und PDFs, keine Verknüpfungen, dieselben Ausschlüsse wie beim Einlesen. Es bleiben die letzten 10 Stände (einstellbar 3–50 unter **Einstellungen → Tresor → Sicherung**, dort auch an/aus und „Jetzt sichern“). Über 300 MB oder 20.000 Dateien fragt die App, ob ohne Sicherung übergeben werden soll.

**Seite Sicherungen**: Liste der Stände; ein Klick zeigt geänderte, fehlende und neue Dateien, je Datei eine Gegenüberstellung (rot entfernt, grün neu). **Zurückholen** je Datei oder „Alle geänderten zurückholen“, immer mit Bestätigung. Vorher sichert die App den jetzigen Stand dieser Dateien. Wurde eine Datei seit dem Anzeigen geändert, holt die App sie nicht zurück und meldet „inzwischen geändert“. Von Claude neu angelegte Dateien bleiben, wie sie sind.

**Wiedervorlage**: Knopf „Wiedervorlage“ im Notizkopf: morgen, in 1 Woche, in 1 Monat, Datum wählen, entfernen. Die App schreibt genau eine Zeile `wiedervorlage: JJJJ-MM-TT` in den Kopf der Notiz (legt ihn an, wenn es keinen gibt); der Rest der Datei bleibt Byte für Byte gleich. Vorher sichert sie die Notiz. Das Feld kannst du auch von Hand oder von Claude eintragen lassen; der Feldname ist einstellbar. In der Seitenleiste steht die Zahl der fälligen Notizen, die Seite **Wiedervorlage** zeigt überfällig, heute und die nächsten 14 Tage mit „Erledigt“ und „+1 Woche“.

**PDF-Suche**: PDFs mit Textebene findet ⌘K mit „Seite N“; ein Klick öffnet das PDF in Vorschau. Den Text liest die App über macOS (PDFKit) aus und merkt ihn sich in den App-Daten; neu gelesen werden nur neue oder geänderte PDFs (bis 50 MB, 500 Seiten). Nicht geladene iCloud-Dateien werden übergangen (gescannte PDFs: siehe Texterkennung ab 0.6). Je Tresor abschaltbar.

**Hinweis auf neue Versionen**: Höchstens einmal am Tag fragt die App bei GitHub nach der neuesten Version (ohne Anmeldung). Gibt es eine neuere, erscheint ein Punkt am Profil unten links und unter **Profil & Darstellung** ein Hinweis mit Link zur Release-Seite und „Diese Version überspringen“. Die App lädt und installiert nichts selbst. Abschaltbar.

**Kleine Helfer**: Tagesnotiz (⌘D, Datei `JJJJ-MM-TT.md` im Posteingang oder einem eigenen Ordner; gibt es `<Vorlagen>/Tagesnotiz.md`, wird sie mit `{{datum}}` genommen), Zahl der Notizen im Posteingang neben „Erfassen“, Seite **Aufgaben** mit allen offenen `- [ ]` (ab 0.6 mit Abhaken, ein Klick auf den Text springt zur Stelle), ⌘F in der Notiz, Vorschau beim Darüberfahren über einen Verweis, Seite **Zuletzt geändert** (1, 7 oder 30 Tage), „Im Editor öffnen“ (⌥⌘E) und „Schriftgröße Lesetext“ (Klein, Mittel, Groß) unter Profil & Darstellung.

## Paperless, KI-Einträge, Hintergrund (ab 0.6)

**Eintrag mit KI einarbeiten** (⇧⌘E oder „＋ Eintrag“ im Notizkopf): Text schreiben, dann „Mit KI einarbeiten“ (⌘↩). Claude schlägt vor, wo die neuen Zeilen in die Notiz passen. Die Vorher/Nachher-Ansicht zeigt nur grüne neue Zeilen; bestehende Zeilen bleiben unverändert. Erst „Übernehmen“ schreibt, vorher sichert die App die Notiz. Wurde die Notiz inzwischen woanders geändert, schreibt die App nichts und meldet das. „Unten anhängen“ geht ohne KI, wahlweise mit vorangestellter Uhrzeit. Die KI ist Claude Code mit deinem Abo auf diesem Mac oder wahlweise die Claude-API (**Einstellungen → Claude Code**).

**Aufträge im Hintergrund**: Bei „An Claude Code übergeben“ wählst du „Im Terminal“ (wie bisher) oder „Im Hintergrund“. Im Hintergrund läuft Claude Code ohne Terminal, die Seite **Läufe** zeigt Claudes Text, geänderte Dateien, abgelehnte Aktionen und „Vorher/Nachher ansehen“ (über die Sicherung vor dem Lauf). Rechte je Lauf:

- **Nur lesen**: Claude liest im Ordner und antwortet, ändert nichts;
- **Notizen bearbeiten**: Claude darf Dateien im Ordner lesen und ändern, aber keine Befehle ausführen;
- **Mit Befehlen**: Claude darf zusätzlich Befehle ausführen; riskante Befehle lehnt Claude Code selbst ab.

Was die gewählte Stufe nicht erlaubt, lehnt Claude Code ohne Rückfrage ab; es steht dann unter „abgelehnt“. Es läuft immer nur ein Auftrag. Über das Antwortfeld geht es in derselben Sitzung weiter, „Im Terminal fortsetzen“ öffnet sie im Terminal. Nach der eingestellten Höchstdauer (Standard 30 Minuten) bricht die App den Lauf ab. Beim Beenden während eines Laufs fragt die App nach. Ist die App im Hintergrund, wenn ein Lauf endet, hüpft das Dock-Symbol und zeigt eine Marke, wenn erlaubt auch eine Mitteilung.

**Paperless-ngx (nur lesen)**: Unter **Einstellungen → Paperless** trägst du die Adresse deines Paperless-Servers und einen API-Token ein (in Paperless unter *Profil → API-Token*). Der Token liegt nur im macOS-Schlüsselbund („The Brain 2.0 – Paperless“), nie in einer Datei der App. Unverschlüsseltes `http://` erlaubt die App nur für Adressen im Heimnetz. Danach:

- ⌘K zeigt nach den Notizen eine Gruppe „Paperless“ (ab 3 Zeichen);
- die Seite **Paperless** (Seitenleiste oder *Gehe zu → Paperless*) sucht und zeigt den Posteingang mit Zahl;
- ein Dokument öffnet sich in der App mit Vorschau, Daten, Notizen und ähnlichen Dokumenten; „In Vorschau öffnen“ lädt das PDF in einen eigenen Zwischenspeicher der App;
- „Verweis kopieren“ ergibt `[Titel](Adresse)`; ein Klick auf so einen Verweis in einer Notiz öffnet das Dokument in der App.

Die App ändert in Paperless nichts und lädt nichts hoch. Ist der Server nicht erreichbar, läuft alles andere normal weiter.

**Texterkennung**: Gescannte PDFs ohne Textebene und Bilder (PNG, JPG ab 30 KB) liest die App mit der Texterkennung von macOS (Apple Vision), ganz auf dem Mac. Treffer zeigt ⌘K mit „Seite N · erkannt“ bzw. „Bild · erkannt“. Erkannt werden höchstens 50 Seiten je PDF. Je Tresor abschaltbar (**Einstellungen → Tresor → Text in Scans und Bildern erkennen**).

**Aufgaben abhaken**: Auf der Seite **Aufgaben** und in der Notiz selbst lassen sich offene Kästchen anklicken. In der Datei wird aus `[ ]` ein `[x]`, sonst bleibt sie Byte für Byte gleich. Vorher sichert die App die Notiz. Steht die Aufgabe nicht mehr in derselben Zeile, schreibt die App nichts.

## Pflege, Kommentare, KI-Prüfung, Kalender (ab 0.7)

**Pflege** (Seitenleiste oder *Gehe zu → Pflege*): Die Seite zeigt, was im Tresor aufgeräumt werden könnte: doppelte Titel, fehlende Kopf-Felder, veraltete Seiten, leere Notizen, offene Widersprüche, Verweise ins Leere, mehrdeutige Verweise und Notizen ohne Rückverweis. Die Prüfung liest nur und ändert nichts. Pflichtfelder, das Datumsfeld für „aktualisiert“ (Standard `aktualisiert`), die Frist (Standard 12 Monate) und das Suchwort für Widerspruchs-Abschnitte (Standard „Widerspr“) stellst du unter **Einstellungen → Tresor → Pflege** ein. Die Sammelseite „Widersprüche“ zeigt alle Abschnitte, deren Überschrift das Suchwort enthält; Abschnitte mit „Keine“ zählen nicht. Ist eine Seite älter als die Frist, steht „aktualisiert vor … Monaten“ im Notizkopf.

**Kommentieren statt Bearbeiten**: Text markieren und „Kommentieren“ wählen (auch ⌥⌘M, Rechtsklick oder *Bearbeiten → Kommentieren*), Kommentar schreiben, mit ⌘↩ speichern. Die Stelle wird gelb markiert, die Zahl im Notizkopf steigt. Die Notiz selbst bleibt unverändert. Kommentare liegen als Markdown im Tresor im Ordner `Kommentare/` unter demselben Pfad wie die Notiz (Ordner unter *Einstellungen → Tresor → Pflege* änderbar). Jeder Kommentar ist ein Abschnitt `## JJJJ-MM-TT HH:MM · offen · k-xxxx` mit Stelle, Zitat und Text; Status `offen`, `erledigt` oder `verworfen`. Die App löscht nie einen Kommentar. Der Kommentar-Ordner wird nicht eingelesen und zählt in Suche, Katalog und Pflege nicht mit. Die Seite **Kommentare** zeigt alle offenen Kommentare.

**Kommentare umsetzen**: „Umsetzen“ (ein Kommentar) oder „Kommentare umsetzen (N)“ schickt die Notiz mit den Kommentaren an Claude. Claude schlägt Ersetzungen nur in dieser Notiz vor, die App zeigt Vorher/Nachher mit wortgenauer Hervorhebung. Erst „Übernehmen“ schreibt, vorher sichert die App die Notiz; danach sind die umgesetzten Kommentare erledigt. „Als Auftrag im Hintergrund …“ übergibt die Kommentare an einen Lauf, der auch andere Notizen anpassen darf, wenn die Regeln des Tresors es verlangen; danach markierst du die Kommentare auf der Lauf-Seite selbst als erledigt. Nach jedem Schreiben bietet die App fünf Minuten lang „Zurücknehmen“ an.

**KI-Prüfung auf Widersprüche**: Auf der Seite Pflege prüft „Geändertes prüfen (N Notizen)“ alle Notizen, die seit der letzten Prüfung geändert wurden (höchstens 20 je Durchgang, einstellbar), im Notizkopf prüft „Auf Widersprüche prüfen“ nur diese Notiz. Vorher zeigt die App eine Schätzung (Anfragen, Zeichen, bei der API ungefähre Kosten). Claude vergleicht jede Notiz mit bis zu fünf verwandten Notizen (Verweise, dann ähnliche Notizen im selben Bereich). Im Bericht erscheinen nur Funde, deren beide Zitate wörtlich in den Notizen stehen. Je Fund: „Als Kommentar übernehmen“ legt einen Kommentar an der Stelle an, „Kein Widerspruch“ blendet den Fund künftig aus („Ausgeblendete Funde“ auf der Seite Pflege, dort „wieder zeigen“). „Als Markdown kopieren“ kopiert den Bericht. Die Prüfung läuft im Hintergrund, eine Notiz nach der anderen, und ist abbrechbar. Sie schreibt nie in den Tresor; Berichte liegen in den App-Daten (die letzten 20).

**Aufgaben wieder öffnen**: Auf der Seite **Aufgaben** zeigt „Erledigte zeigen“ die abgehakten Aufgaben. Häkchen entfernen macht aus `[x]` wieder `[ ]`, vorher sichert die App die Notiz.

**Posteingang einsortieren**: Bei einer Notiz im Posteingang zeigt der Notizkopf „Passt zu: …“ mit bis zu drei passenden Notizen (ohne KI, über seltene gemeinsame Wörter). Ein Klick öffnet die Zielnotiz mit dem Text im Eintragsfeld.

**Kalender (nur lesen)**: Unter **Einstellungen → Kalender** einschalten und „Zugriff erlauben“; macOS fragt einmal nach. Danach zeigt die Tagesnotiz (Name `JJJJ-MM-TT.md`) oben die Termine des Tages, „Als Liste einfügen“ hängt sie als `- HH:MM Titel` an (vorher gesichert). ⌘K zeigt nach den Notizen eine Gruppe „Termine“ (30 Tage zurück bis 90 Tage voraus). Die App liest nur Titel, Zeit, Ort und Kalender, nie Teilnehmer oder Notizen, und ändert nichts im Kalender. Die Termine liegen nur im Arbeitsspeicher. Ohne Erlaubnis bleibt alles wie bisher; ändern unter *Systemeinstellungen → Datenschutz & Sicherheit → Kalender*. Weil die App nicht bei Apple signiert ist, fragt macOS nach einem Update vermutlich erneut.

**Neue Kürzel**: ⌥⌘M Kommentieren, ⌘↩ Kommentar speichern. *Gehe zu → Pflege* und *Gehe zu → Kommentare*.

## Löschliste, Einrichtungs-Prompt, Sternenhimmel (ab 0.8)

**Zum Löschen vormerken**: Im Notizkopf „Zum Löschen vormerken“, mit ⌥⌘⌫, per Rechtsklick im Baum, über ⌘K oder auf der Seite Pflege (leere Notizen und Notizen ohne Rückverweis, auch „Alle vormerken“). Vormerken ändert nichts an der Notiz; die Vormerkung liegt wie die Favoriten in den App-Daten. Vorgemerkte Notizen zeigen ein Band im Notizkopf und erscheinen in der Wolke blass mit Kreuz.

**Löschliste** (Seitenleiste „Zum Löschen“ oder *Gehe zu → Löschliste*): Tabelle mit Titel, Ordner, Größe, Änderungsdatum und Zahl der Verweise hierher. „Ausgewählte löschen …“ zeigt vorher ein Fenster mit allen Namen, auf Wunsch mit Anhängen, die nur diese Notizen nutzen. Erst „In den Papierkorb“ löscht: Die App legt eine Sicherung an („Vor dem Löschen“) und legt die Dateien über macOS in den Papierkorb. Wurde eine Datei seit dem Anzeigen geändert, bleibt sie liegen. Fünf Minuten lang bietet die App „Zurücknehmen“ an; danach holst du Dateien aus dem Papierkorb oder unter **Sicherungen** zurück. Liegt der Tresor in iCloud Drive, löscht macOS die Datei auch auf deinen anderen Geräten. Löschen geht nur in der Mac-App.

**Einrichtungs-Prompt** (*Einstellungen → Tresor*, nach dem Einrichtungs-Assistenten oder ⌘K „Einrichtungs-Prompt“): Die App beschreibt Ordnerstruktur, Kopf-Felder, häufige Schlagwörter und vorhandene Regeln (CLAUDE.md, AGENTS.md) ohne Notiztexte und baut daraus einen Auftrag für Claude: Struktur ansehen, Anweisungen und Arbeitsordner vorschlagen, nichts anlegen ohne deine Bestätigung je Punkt. Zwei Arten: Erst-Einrichtung und Nachjustieren. Der Text ist vor dem Kopieren bearbeitbar; „In Claude Code öffnen“ übergibt ihn wie die Vorplanung ans Terminal (mit Sicherung vorher).

**Sternenhimmel**: Die Sterne im Überblick füllen jetzt jeden Bildschirm, auch breite Monitore und beim Herauszoomen. Unter *Profil & Darstellung* wählst du wenige, normal oder viele Sterne und schaltest die gelegentliche Sternschnuppe ab.

**Hilfe**: neuer Abschnitt „Was ist ein Second Brain?“, ausführlicher Abschnitt zum Prompt-Generator, Glossar mit Sprungzeile. „?“ neben Löschliste, Vorplanung und Einrichtungs-Prompt springt an die passende Stelle.

**Neue Kürzel**: ⌥⌘⌫ Zum Löschen vormerken (auch *Bearbeiten → Zum Löschen vormerken*), *Gehe zu → Löschliste*.

## Pflege schärfen, Aufnahmeregel, Heute, Satelliten (ab 0.9)

**Gebrauchsdateien** (*Einstellungen → Tresor → Pflege*, Vorgabe `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `STATUS.md`, `README.md`, `UEBERGABE.md`, `ENTSCHEIDUNGEN.md`, `IDEEN.md`): bleiben durchsuchbar, erscheinen aber in keiner Pflege-Liste und sind in der Löschliste „geschützt“. **Pflege-Ausschlüsse** (gleiche Schreibweise wie die Ausschlussregeln, etwa `raw/`) blenden Ordner oder Dateien nur aus der Pflege aus; Suche, Karte und Sicherung sehen sie weiter.

**Neue Pflege-Listen**: dünne Hauptseiten (weniger als 400 Zeichen Text bei mindestens 5 Rückverweisen), fehlende Seiten (Verweisziele ohne Notiz, auf die mindestens 3 Notizen zeigen), tote Quellenangaben (Einträge im Kopf-Feld `quellen`, die wie Pfade aussehen und weder neben der Notiz noch in einem Ordner darüber bis zur Tresor-Wurzel zu finden sind) und „Projektwissen nicht nachgeführt“ (Projektordner mit `STATUS.md`, zu denen keine Brain-Seite außerhalb des Ordners verweist oder deren Statusdatei mehr als einen Tag neuer ist). Alle Grenzen und Namen sind einstellbar, leer schaltet die Prüfung ab. Jeder Fund lässt sich **ausblenden** (gemerkt in den App-Daten, „wieder zeigen“ je Liste).

**Verwaiste Kommentare**: Beim Löschen verwirft die App offene Kommentare zu den gelöschten Notizen mit (Häkchen, Standard an); „Zurücknehmen“ öffnet sie wieder. In der Kommentarliste räumt „Alle verwerfen“ Kommentare zu fehlenden Notizen auf. Kommentar-Dateien werden nie gelöscht.

**Aufnahmeregel**: Gibt es in der nächstgelegenen `CLAUDE.md` oder `AGENTS.md` über dem Ziel einen Abschnitt „Was ins Brain gehört“ (Überschrift einstellbar), zeigt die App ihn beim Einarbeiten und bei der Schnellerfassung aufklappbar an und gibt ihn Claude mit. Claude meldet dann auch „passt nicht ins Brain, weil …“, als Hinweis, nicht als Sperre.

**Quellen im Leser**: Die Einträge im Kopf-Feld `quellen` erscheinen über dem Text als Verweise (Notiz, Datei oder „fehlt“).

**Heute**: Die App merkt sich in den App-Daten (`growth.json`), wann sie eine Notiz zuerst gesehen hat, und Tageszahlen. Die Tafel in der Wolke zeigt neue und geänderte Notizen, den Wörter-Zuwachs, den Verlauf nach Stunden und die letzten 14 Tage. Auf Wunsch leuchten heute neue Notizen gold, geänderte bekommen einen Ring. Der erste Lauf gilt als Ausgangsstand.

**Satelliten**: Skills (`.claude/skills/*/SKILL.md` im Tresor, in Unterordnern wie Projektordnern und im Benutzerordner, auch als Verknüpfung) und MCP-Server (`.mcp.json` im Tresor, `~/.claude.json`, Konfiguration der Claude-App) kreisen als kleine Zeichen um die Mitte der Wolke. Gelesen werden nur Namen und Beschreibungen, nie Befehle, Argumente oder Umgebungsvariablen. Darüberfahren oder Klick zeigt Name, Art und Herkunft. Abschaltbar unter *Profil & Darstellung*.

## Hilfe

Die Seite **Hilfe** erklärt Sinn, Ziel und Zweck der App für alle, die sie noch nicht kennen: Grundsätze, Ablauf, Kernaufgaben, Rolle der KI, Datenablage, erste Schritte, Kürzel, Begriffe und häufige Fragen. Sie öffnet über das Menü *Hilfe → The Brain 2.0 Hilfe* (⌘?), das Fragezeichen unten in der Seitenleiste oder den Hinweis auf der Willkommensseite und funktioniert ohne Internet.

Der Inhalt steht nur in `thebrain/web/hilfe.html` und `hilfe.css`. Zum Weitergeben schreibt `python3 -m thebrain hilfe <ordner-oder-datei>` daraus eine einzelne HTML-Datei, die in jedem Browser läuft.

## Überblick

Die Startseite zeigt den Tresor in drei Ansichten, umschaltbar oben rechts. Die zuletzt gewählte Ansicht merkt sich die App.

- **Wolke** (Standard): jede Notiz ist ein leuchtender Punkt. In der Mitte steht der Tresor selbst als Wolke in der Leuchtfarbe mit feinem Ring (dort liegen die Notizen direkt im Tresor bzw. ohne Tag; ihre Größe richtet sich wie bei jedem Bereich nach der Zahl dieser Notizen). Die Bereiche umkreisen ihn als farbige Nebel. Die Lage berechnet der Kern fest; nach dem Neu-Einlesen steht jede Notiz an derselben Stelle. Große Punkte haben viele Rückverweise.
  - Form der Wolke (Auswahl oben rechts oder unter *Profil & Darstellung*): **Ring** (Standard), **Nebelband** (alles auf einem Band wie eine Milchstraße, der Tresor als heller Kern), **Gehirn** (die Bereiche als Felder in einer Gehirn-Silhouette, der Tresor glüht innen, Satelliten kreisen ums Gehirn) oder **Sternbilder** (Ring mit lockeren Haufen, die acht wichtigsten Notizen je Bereich verbunden). Beim Umschalten wandern die Sterne an den neuen Platz. Nur der Ring wird als `layout.json` gespeichert; die anderen Formen berechnet der Kern bei Bedarf, ebenfalls fest.
  - Maus über einem Punkt: Titel und Bereich. Maus über der Tresor-Wolke: Kennzahlen des Tresors.
  - Klick: Vorschau rechts mit Anfang der Notiz und Verweisen in beide Richtungen. Doppelklick oder „In Leseansicht öffnen“: Leseansicht; ⌘[ führt an dieselbe Stelle der Wolke zurück.
  - Mausrad zoomt um den Zeiger, Ziehen verschiebt, Doppelklick ins Leere zeigt wieder alles. Tasten: `+` / `-` / `0` zoomen, Esc schließt die Vorschau.
- **Schichten**: Zusammenfassung mit Wissensbereichen als Kugel-Säulen (Klick springt zum Bereich in der Wolke), häufigsten Tags, Pflege (ins Leere, mehrdeutig, ohne Rückverweis, Anhänge), Anweisungen für Claude (`CLAUDE.md`, `AGENTS.md`, `SKILL.md`, Vorlagen-Ordner), Anbindungen (Stand auf diesem Mac, grüner Haken = eingerichtet) und Fundament. Jede Kachel klappt beim Klick eine Liste auf.
- **Liste**: die Bereiche als Karten mit den meistverlinkten Notizen.

Unter **Einstellungen → Darstellung** (gilt für alle Tresore):

- Leiste „Schichten · Wolke · Liste“ steht immer oben, auch in der Leseansicht: ein Klick oder ⌘1 · ⌘2 · ⌘3 springt direkt in die Übersicht, die Wolke steht wieder an derselben Stelle.
- Erscheinung System · Hell · Dunkel unter „Profil & Darstellung“ (Knopf unten links mit eigenem Profilbild). Hell zeigt die Wolke auf hellem Grund ohne Sterne.
- Figur als Schmuck oben in der Seitenleiste und im Fundament der Schichten: Raumschiff, Gehirn, Reaper, Atomkern oder ein eigenes Bild (PNG oder SVG bis 2 MB, liegt in den App-Daten, nie im Tresor).
- Leuchtfarbe Orange oder Blau (auch die Farbe der Tresor-Wolke), Stil Nebel oder Sternbild, Bewegung an oder aus.
- Zahlen in der Wolke an oder aus (Standard aus): Anzahl der Notizen hinter den Bereichsnamen. Die Zahlen stehen ohnehin in der Seitenleiste neben den Ordnern.
- Ist macOS auf „Bewegung reduzieren“ gestellt oder das Fenster verdeckt, steht die Wolke still.

In den Tresor-Einstellungen lässt sich wählen, ob Bereiche nach **Ordnern** oder nach **Tags** gebildet werden. Anhänge wie PDF öffnen per Klick im Standardprogramm (Vorschau).

Einzige Datei, die die App in den Tresor schreibt, ist der Katalog `INDEX.md` – und nur, wenn er eingeschaltet ist. Eine vorhandene fremde `INDEX.md` wird nie überschrieben. Alles andere (Landkarte `graph.json`, Anordnung der Wolke `layout.json`, Suchdatenbank, Einstellungen, Protokoll) liegt unter `~/Library/Application Support/The Brain 2.0`.

## Selbst bauen

Nötig sind nur die Command Line Tools (`xcode-select --install`), kein Xcode.

```
sh mac/build.sh install
```

Das Skript lädt ein festes Python (python-build-standalone, Version und Prüfsumme in `mac/python.env`), baut die Hülle mit `swiftc`, signiert ad hoc und kopiert die App nach `/Applications`. Gebaut wird außerhalb von iCloud unter `~/Library/Caches/thebrain-build/`. Mit `--zip` entsteht zusätzlich die ZIP-Datei; `sh mac/smoke.sh` prüft die gebaute App.

Eine neue Version erscheint, wenn ein Tag wie `v0.3.0` gepusht wird, der zu `__version__` in `thebrain/__init__.py` passt. GitHub Actions baut dann die ZIP-Datei und legt sie unter Releases ab.

## Kommandozeile

Der Kern läuft auch ohne Oberfläche. Mit dem Python aus der App:

```
PY="/Applications/The Brain 2.0.app/Contents/Resources/python/bin/python3"
"$PY" -I -m thebrain vault add <pfad> [--name NAME]          # Ordner als Tresor einbinden
"$PY" -I -m thebrain vault list                              # eingebundene Tresore zeigen
"$PY" -I -m thebrain vault exclude <id> --add "/Archiv/"     # Ausschluss ergänzen (--remove entfernt)
"$PY" -I -m thebrain vault remove <id>                       # Tresor austragen, Ordner bleibt unverändert
"$PY" -I -m thebrain index <id>                              # einlesen, Landkarte, Suche, Katalog erzeugen
"$PY" -I -m thebrain search <id> <suchtext>                  # im Tresor suchen
"$PY" -I -m thebrain serve --open                            # Oberfläche im Browser (zum Entwickeln)
"$PY" -I -m thebrain hilfe ~/Desktop                         # Hilfe als eigenständige HTML-Seite schreiben
```

Aus dem Quellordner geht es genauso mit `python3 -m thebrain …` (Python 3.11 oder neuer). Die Kennung (`<id>`) entsteht aus dem Namen: aus „AI OS“ wird `ai-os`.

Rückgabewerte: 0 = Erfolg, 1 = Fehler, 2 = Katalog-Konflikt.

## Ausschlussregeln

- `/Archiv/` – Ordner ab der Tresor-Wurzel
- `.git/` – Ordnername, überall ausgeschlossen
- `*.tmp.md` – Dateimuster auf den Dateinamen

Regeln mit `..` oder `\` werden abgelehnt.

## Entwicklung

Nur Python-Standardbibliothek, Oberfläche ohne Fremdbibliotheken und ohne Build-Schritt (`thebrain/web/`), Hülle in einer Swift-Datei (`mac/Sources/main.swift`).

Tests: `python3 -m unittest discover -s tests -v`

## Mitmachen

Fehler und Wünsche bitte über die Vorlagen unter **Issues** melden, Fragen und Ideen in den **Discussions**. Wie du mithelfen kannst und welche Grundsätze gelten, steht in [CONTRIBUTING.md](CONTRIBUTING.md).

## Lizenz

The Brain 2.0 ist freie Software unter der [MIT-Lizenz](LICENSE). Das App-Paket enthält zusätzlich eine Python-Laufzeit mit eigenen, ebenfalls freien Lizenzen; Einzelheiten stehen in [DRITTANBIETER.md](DRITTANBIETER.md).

## Unterstützen

Die App kostet nichts. Wer die Entwicklung unterstützen möchte, kann das über [GitHub Sponsors](https://github.com/sponsors/Blutbart) tun. Danke!
