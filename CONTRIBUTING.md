# Mithelfen

Danke, dass du The Brain 2.0 besser machen willst! *English version below.*

## Wie du helfen kannst

- **Fehler melden:** unter *Issues → New issue → Fehler melden*. Bitte App-Version, macOS-Version, Schritte und den Text der Meldung angeben.
- **Wünsche und Ideen:** konkrete Vorschläge als Issue *Wunsch oder Idee*, lose Ideen und Fragen in den **Discussions**.
- **Zeig deinen Tresor:** Bildschirmfotos deiner Wolke oder deines Aufbaus in den Discussions helfen anderen beim Einstieg.
- **Code und Doku:** Pull Requests sind willkommen. Bei größeren Änderungen bitte vorher ein Issue oder eine Diskussion eröffnen, damit wir die Richtung abstimmen.

**Keine persönlichen Daten:** Notizinhalte, Namen, Zugangsdaten, Tokens und Server-Adressen gehören nicht in Issues, Bildschirmfotos oder Commits. Sicherheitslücken bitte privat melden (Reiter *Security*).

## Grundsätze der App

Änderungen sollten zu diesen Grundsätzen passen:

1. **Markdown ist die einzige Wahrheit.** Landkarte, Suche und Überblick sind abgeleitet und jederzeit neu erzeugbar. Die App schreibt nur nach einem Klick und sichert vorher. Gelöscht wird nur, was in der Löschliste bestätigt ist, und nur in den macOS-Papierkorb.
2. **Lokal.** Keine Cloud, kein Konto, kein Abo. Alles läuft auf dem Mac.
3. **Externe Dienste nur lesen.** Paperless, Kalender usw. werden gelesen, nie geändert. Senden an andere Dienste ist bewusst nicht vorgesehen.
4. **Der Mensch entscheidet, die KI liefert.** KI-Vorschläge erscheinen als Vorher/Nachher und werden erst nach Freigabe übernommen.
5. **Nur macOS 14 oder neuer mit Apple-Chip.**
6. **Einfache Technik.** Kern nur mit der Python-Standardbibliothek (ab 3.11), Oberfläche ohne Fremdbibliotheken und ohne Build-Schritt, Hülle in einer Swift-Datei. Neue Abhängigkeiten bitte nur nach Absprache.
7. **Schlüssel nur im Schlüsselbund.** Zugangsdaten nie in Dateien, Einstellungen oder Protokolle.

## Entwickeln

```
git clone https://github.com/Blutbart/The-Brain-2.0.git
cd The-Brain-2.0
python3 -m unittest discover -s tests -v   # Tests
python3 -m thebrain serve --open           # Oberfläche im Browser
sh mac/build.sh install                    # App bauen (Command Line Tools nötig)
```

Für einen Pull Request:

- Tests ergänzen und alle Tests grün halten. Tests dürfen nicht von Uhrzeit oder Datum abhängen.
- Neue Funktionen in der README und in der Hilfe (`thebrain/web/hilfe.html`) beschreiben.
- Commit-Nachrichten kurz und aussagekräftig, gern auf Deutsch.
- Mit deinem Beitrag stimmst du zu, dass er unter der [MIT-Lizenz](LICENSE) steht.

---

# Contributing (English)

Thanks for helping to improve The Brain 2.0! The app and its documentation are mainly in German, but issues, discussions and pull requests in English are welcome.

- **Bugs:** *Issues → New issue → Bug report*, with app version, macOS version, steps and the on-screen message.
- **Ideas:** concrete proposals as a *Feature request*, loose ideas and questions in **Discussions**.
- **Code:** pull requests are welcome; for larger changes please open an issue or discussion first.
- **No personal data** in issues, screenshots or commits. Report security issues privately (*Security* tab).

Principles: Markdown files are the single source of truth; the app runs locally without cloud or account; external services are read-only; AI only proposes, the user decides; macOS 14+ on Apple silicon only; Python standard library only, no build step for the UI; credentials only in the macOS Keychain.

Run the tests with `python3 -m unittest discover -s tests -v` (Python 3.11+). Tests must not depend on the current date or time. By contributing you agree that your contribution is licensed under the [MIT License](LICENSE).
