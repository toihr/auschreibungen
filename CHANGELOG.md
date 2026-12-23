# Changelog

Alle Änderungen an der App „Ausschreibungen“. Neue Einträge kommen unter **Unveröffentlicht** –
beim nächsten Build wird daraus automatisch die neue Versionsnummer, und der Abschnitt erscheint als Release-Notiz.

## Unveröffentlicht

## v1.10 – 23.12.2026

### Neu
- **Eigenes Programmfenster:** Die App öffnet sich nicht mehr im Webbrowser, sondern in einem eigenen Fenster. Schließen beendet sie.
- Druckansichten und PDFs erscheinen in einem zweiten App-Fenster; Downloads fragen nach dem Speicherort.
- Ein erneuter Start holt das vorhandene Fenster nach vorn.

## v1.9 – 15.12.2026

### Verbessert – Barrierefreiheit (nach Prüfung gegen Apples Human Interface Guidelines)
- **Bessere Lesbarkeit:** Alle Texte erreichen jetzt das Kontrastverhältnis von mindestens 4,5:1 – Nebentexte, Orange, Grün, Blau sowie rote und grüne Abzeichen wurden leicht abgedunkelt.
- **Sichtbarer Fokus:** Bei Bedienung per Tastatur zeigt jedes Element einen blauen Fokusrahmen (auch Phasenleiste, Anforderungsprüfung, Aufklapp-Pfeile, Datumsfelder).
- Löschen-Knöpfe bei Anforderungen und Kriterien sind jetzt auch per Tastatur erreichbar (vorher nur beim Darüberfahren mit der Maus).
- Alle Eingabefelder, Auswahllisten und Symbol-Buttons haben Beschriftungen für Screenreader und Sprachsteuerung.
- Seitenstruktur: Hauptbereich, Hauptüberschrift auf jeder Seite, saubere Überschriften-Reihenfolge, Link „Zum Inhalt springen“.
- Meldungen bleiben länger sichtbar, pausieren beim Darüberfahren, lassen sich schließen und werden von Screenreadern vorgelesen.
- Aufklapp-Buttons melden ihren Zustand (offen/geschlossen); die Anforderungsprüfung sagt den aktuellen Wert an.
- Offene Punkte (Dunkelmodus, Zoom, Klickflächen) stehen in `TODO.md`.

## v1.8 – 15.12.2026

### Neu
- **Anforderungsprüfung:** Im Reiter *Bewertung* je Anforderung und Anbieter festhalten, ob sie erfüllt, teilweise oder nicht erfüllt ist – per Klick. Erfüllungsgrad (gewichtet Muss 3 · Soll 2 · Kann 1) und Warnung „Muss verfehlt“ je Anbieter.
- Neues Bewertungskriterium **„Anford. auto“**: Punkte werden aus dem Erfüllungsgrad berechnet (Standard beim Kriterien-Vorschlag).
- Angebotsvergleich zeigt den Erfüllungsgrad und markiert Angebote, die eine Muss-Anforderung verfehlen; Druckansicht enthält die Prüfmatrix.
- „Nächster Schritt“ erinnert an offene Anforderungsprüfungen.
- **Claude-Desktop-Erweiterung (`Ausschreibungen.mcpb`):** Doppelklick installiert den KI-Zugriff in Claude Desktop – ohne Konfigurationsdatei.
- KI-Werkzeug `anforderungen_pruefen`; Vorgangs-Details und Angebotsvergleich enthalten die Prüfung.
- App-Icon für Programm, Installer und Erweiterung.
- Info-Seite zeigt „Was ist neu“.
- Changelog wird ab jetzt in jedem Release mitgeführt.

### Verbessert
- Angebotsvergleich kompakter: Brutto steht unter dem Nettopreis.
- MCP-Brücke findet die installierte App über die Registry.

## v1.7 – 15.12.2026

### Neu
- Angebote nachträglich **bearbeiten** (Preis nachtragen, Daten ändern, PDF anhängen oder ersetzen); Preisänderungen erscheinen im Verlauf.
- Neuer Reiter **„Angebote“**: Vergleich aller aktuellen Angebote nach Preis mit Brutto, Abstand zum günstigsten, Budgetabweichung, Lieferzeit, Gültigkeit, Bewertung und PDF; frühere Versionen einblendbar; noch ausstehende Anbieter.
- KI-Werkzeuge `angebot_aktualisieren` und `angebotsvergleich`.

### Verbessert
- Klick auf die ganze Anbieterzeile klappt Angebote und Details auf; Stammdaten über eigenen Link.
- Anzahl der Angebote direkt am Anbieter sichtbar.
- Druckansicht des Angebotsvergleichs erweitert.

## v1.6 – 14.12.2026

### Neu
- **MCP-Server:** Claude und andere KI-Assistenten können Vorgänge, Anbieter, Angebote, Bewertungen und Fristen lesen und bearbeiten (kein Löschen).
- `Ausschreibungen-MCP.exe` als Brücke für Claude Desktop, startet die App bei Bedarf automatisch.
- Info-Seite: Ein-Klick-Eintrag in Claude Desktop, Befehl für Claude Code, Werkzeugliste.

## v1.5 – 14.12.2026

- MIT-Lizenz hinzugefügt.

## v1.4 – 14.12.2026

### Neu
- **Installer** (`Ausschreibungen-Setup.exe`) mit wählbarem Datenordner, Startmenü- und Desktop-Verknüpfung; zusätzlich portable EXE.
- **Update-Prüfung** beim Start, Ein-Klick-Update für die installierte Version.
- **Anbieter-Import** aus Excel/CSV mit Spaltenerkennung, Vorschau und Dubletten-Behandlung; CSV-Export und -Vorlage.
- KI-Anleitung zum Aufbereiten bestehender Anbieterlisten.
- Info-Seite mit Version, Datenordner und „Beenden“.

### Verbessert
- App läuft ohne Konsolenfenster.

## v1.3 – 09.12.2026

### Neu
- Neues, ruhiges Design mit Seitenleiste.
- Übersicht mit Phasenleiste und **„Nächster Schritt“** je Vorgang statt Kanban-Board.
- Vorgangsseite mit klickbaren Phasen, Bearbeitung direkt im Text und automatischem Speichern.
- Kompakte, aufklappbare Anbieterliste.

## v1.2 – 09.12.2026

- Erste Version als Windows-EXE: Vorgänge, Anbieter, Angebote, Anforderungen, Bewertungsmatrix, Dateien, Vorlagen für Anschreiben und Lastenheft, Fristen mit Kalender-Export.
