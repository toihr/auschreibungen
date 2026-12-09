# Ausschreibungen – lokale App

Organisiert Anfragen/Ausschreibungen: Vorgänge, Anbieter, Angebote, Anforderungen,
Bewertungsmatrix, Dateien, Vorlagen für Anschreiben und Fristen.
Alles läuft lokal; Daten liegen in einer SQLite-Datei.

## Start
Voraussetzung: Python 3.10+ (https://www.python.org, unter Windows „Add to PATH“ anhaken).

- **Windows:** Doppelklick auf `start.bat`
- **macOS/Linux:** `./start.sh`

Beim ersten Start wird einmalig Flask installiert. Danach öffnet sich der Browser
unter http://127.0.0.1:5077. Beenden: Konsolenfenster schließen.

## Daten & Backup
- Datenbank: `data/ausschreibungen.db`
- Hochgeladene Dateien: `data/dateien/`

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
