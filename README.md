# Ausschreibungen – lokale App

Organisiert Anfragen/Ausschreibungen: Vorgänge, Anbieter, Angebote, Anforderungen,
Bewertungsmatrix, Dateien, Vorlagen für Anschreiben und Fristen.
Alles läuft lokal; Daten liegen in einer SQLite-Datei.

## Installation (Windows)
Unter **Releases** die neueste `Ausschreibungen-Setup.exe` herunterladen und ausführen.
Der Installer fragt nach Programm- und Datenordner (Standard: `Dokumente\Ausschreibungen`),
legt Startmenü-Einträge an und startet die App. Kein Python nötig.

Alternativ `Ausschreibungen-portable.exe`: ohne Installation, Daten liegen im Ordner `data` daneben.

Die App öffnet sich in einem eigenen Programmfenster; Schließen beendet sie. Druckansichten und PDFs
erscheinen in einem zweiten Fenster. Fehlt die Windows-Komponente *Microsoft Edge WebView2* (ab Windows 11
vorhanden), öffnet sich die App stattdessen im Browser. Dasselbe erzwingt `AUSSCHREIBUNG_BROWSER=1`.

## Updates
Beim Start prüft die App, ob auf GitHub ein neueres Release liegt. Dann erscheint unten links
„Update verfügbar“ – bei installierter Version genügt ein Klick auf *Jetzt aktualisieren*.
Voraussetzung: Das Repository ist öffentlich (die App fragt die GitHub-API ohne Anmeldung ab).

## Entwicklung
Python 3.10+, dann `start.bat` (Windows) bzw. `./start.sh`.

## Daten & Backup
- Datenbank: `ausschreibungen.db`, hochgeladene Dateien: `dateien/` – im beim Installieren gewählten Datenordner
  (portable/Entwicklung: Ordner `data` neben dem Programm). Pfad steht unter *Info*.

Zum Sichern einfach den Ordner `data` kopieren (z. B. auf ein Netzlaufwerk).
Anderer Speicherort: Umgebungsvariable `AUSSCHREIBUNG_DATA` setzen.

## Ablauf in Kurzform
1. **Neuer Vorgang** anlegen (Titel, Bereich, Frist, Bedarf).
2. Unter *Übersicht* Spezifikation und **Anforderungen** (Muss/Soll/Kann) erfassen.
3. Unter *Anbieter* Firmen hinzufügen → **✉ Anschreiben** → Text kopieren oder im
   Mailprogramm öffnen → „Als versendet markieren“ (setzt Nachfass-Termin).
4. Angebote mit Preis + PDF erfassen.
5. Unter *Bewertung* Kriterien gewichten und Punkte vergeben – Preis wird automatisch bewertet.
6. Status im Board per Drag & Drop weiterschieben.

Fristen (Angebotsfrist, Nachfassen, Angebotsgültigkeit, eigene Erinnerungen) erscheinen
auf der Startseite und unter *Fristen*; dort auch als .ics für Outlook exportierbar.

## Vorlagen
Unter *Vorlagen* frei anpassbar. Platzhalter wie `{{firma}}`, `{{anrede}}`,
`{{anforderungen}}`, `{{frist}}`. Die erste Zeile `Betreff: …` wird zum E-Mail-Betreff.
Typ „Dokument“ (z. B. Lastenheft) lässt sich aus dem Vorgang drucken bzw. als PDF speichern.

## Anbieter importieren
*Anbieter → Importieren*: Excel (.xlsx) oder CSV hochladen, Spalten werden automatisch erkannt,
Vorschau mit Dubletten-Prüfung, dann importieren. Export und CSV-Vorlage ebenfalls unter *Anbieter*.

Bestehende, unordentliche Listen lassen sich mit einer KI aufbereiten: die Anleitung
`static/ki-anleitung-anbieter.md` (in der App per Klick kopierbar) zusammen mit den Listen an
Claude/ChatGPT geben – heraus kommt eine importfertige CSV.

## KI-Zugriff (MCP)
Die App bringt einen MCP-Server mit, über den Claude & Co. Vorgänge, Anbieter, Angebote, Bewertungen
und Fristen lesen und bearbeiten können (Löschen ist nicht möglich). Alles bleibt lokal.

- **Claude Desktop (empfohlen):** `Ausschreibungen.mcpb` aus dem neuesten Release herunterladen und doppelklicken
  (oder in Claude Desktop unter *Einstellungen → Erweiterungen* hineinziehen). Setzt die installierte App voraus;
  sie wird bei Bedarf automatisch im Hintergrund gestartet.
- **Claude Desktop (alternativ):** *Info → KI-Zugriff → In Claude Desktop eintragen*, dann Claude Desktop neu starten.
- **Claude Code / VS Code / Cursor:** HTTP-Endpunkt `http://127.0.0.1:5077/mcp`, z. B.
  `claude mcp add --transport http ausschreibungen http://127.0.0.1:5077/mcp`

Beispiele: „Was steht diese Woche an?“, „Leg einen Vorgang für 10 Wallboxen an und nimm alle Anbieter
aus dem Bereich Ladeinfrastruktur auf“, „Trag das Angebot aus dieser PDF ein“, „Schreib mir die Nachfass-Mails“.

## Offene Punkte
Siehe [TODO.md](TODO.md).

## Changelog
Siehe [CHANGELOG.md](CHANGELOG.md). Neue Einträge unter „Unveröffentlicht“ werden beim Build automatisch
zur neuen Version und erscheinen als Release-Notiz.

## Lizenz
MIT – siehe [LICENSE](LICENSE). Frei nutzbar, veränderbar und weitergebbar.
