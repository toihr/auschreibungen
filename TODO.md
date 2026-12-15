# TODO

Offene Punkte aus der Prüfung gegen Apples Human Interface Guidelines (HIG) vom 15.12.2026.
Die schnellen Korrekturen (Kontrast, Fokus, Tastatur, Beschriftungen, Seitenstruktur, Meldungen) sind in v1.9 erledigt.

## Barrierefreiheit & HIG

### Dunkelmodus und erhöhter Kontrast
- [ ] Dunkles Farbschema über `prefers-color-scheme: dark` – alle Farben stecken bereits als CSS-Variablen in `static/style.css`,
      es braucht einen zweiten Satz Werte (dunkle Hintergründe, hellere Vordergründe, Systemfarben-Varianten für Dark Mode).
- [ ] Kontraste auch im Dunkelmodus auf mindestens 4,5:1 prüfen.
- [ ] Modus „Kontrast erhöhen“ über `prefers-contrast: more` (kräftigere Trennlinien, dunklere Nebentexte).
- [ ] Optional: Umschalter Hell / Dunkel / System auf der Info-Seite.

### Zoom bis 200 % ohne seitliches Scrollen
- [ ] Seitenleiste unterhalb von ca. 1000 px Breite einklappbar machen (Menü-Button oben links).
- [ ] Tabellen (Angebotsvergleich, Bewertung, Anforderungsprüfung) auf schmalen Breiten umbrechen
      oder nur die Tabelle selbst scrollen lassen, nicht die ganze Seite.
- [ ] Vorgangsseiten bei 720 px Breite testen (aktuell 840–900 px Inhalt).

### Information nicht nur über Farbe
- [ ] Phase in der Seitenleiste zusätzlich sichtbar machen (z. B. Kürzel oder Form statt nur farbigem Punkt).
      Für Screenreader ist die Phase seit v1.9 bereits als Text hinterlegt.
- [ ] Mini-Fortschritt der Anbieter (drei Striche) mit Text/Tooltip ergänzen oder durch Symbol ersetzen.

### Klickflächen
- [ ] Kleine Buttons (26 px) auf den macOS-Standard von 28 px anheben, Aufklapp-Pfeil (22 px) vergrößern.
- [ ] Kleine Textlinks (z. B. „prüfen“, „Alle Fristen“) mit größerer Klickfläche (Innenabstand) versehen.
- [ ] Abstände zwischen dicht stehenden Icon-Buttons (✎ ✕ ⋯) prüfen.

### Kleinere Punkte
- [ ] „Bewegung reduzieren“ (`prefers-reduced-motion`) berücksichtigen: Übergänge und Einblend-Animationen abschalten.
- [ ] Einmal mit echtem Screenreader testen (Windows: NVDA oder Sprachausgabe; macOS: VoiceOver).
- [ ] Akzentblau ggf. auf Apples `systemBlue` umstellen (Stilfrage).

## Funktionen (Ideen)
- [ ] Leistungsverzeichnis mit Positionen, Mengen und Preisen je Position.
- [ ] Icon/Farben an Firmenfarben anpassbar machen.
