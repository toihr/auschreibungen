# Anbieterliste für die App „Ausschreibungen“ als CSV aufbereiten

Du bekommst eine oder mehrere bestehende Listen mit Firmen/Lieferanten (Excel, CSV, Text aus E-Mails, Visitenkarten, PDF-Tabellen, Notizen …). Erzeuge daraus **eine einzige CSV-Datei** zum Import in die App „Ausschreibungen“.

## Zielformat (exakt einhalten)

- Kodierung: **UTF-8** (mit BOM, damit Excel Umlaute korrekt anzeigt)
- Trennzeichen: **Semikolon `;`**
- Erste Zeile = Kopfzeile, genau diese 8 Spalten in dieser Reihenfolge:

```
Firma;Ansprechpartner;E-Mail;Telefon;Website;Adresse;Bereiche;Notizen
```

| Spalte | Inhalt | Regeln |
|---|---|---|
| Firma | Offizieller Firmenname inkl. Rechtsform | **Pflichtfeld.** Zeilen ohne Firma weglassen. |
| Ansprechpartner | Eine Person, z. B. „Frau Anna Lang“ | Mehrere Personen → die wichtigste hier, weitere in Notizen. |
| E-Mail | Eine E-Mail-Adresse | Kleinschreibung, ohne „mailto:“. Bevorzugt die persönliche Adresse des Ansprechpartners, sonst info@/vertrieb@. Weitere Adressen in Notizen. |
| Telefon | Eine Nummer im Format `+49 89 123456` | Weitere Nummern (Mobil, Zentrale) in Notizen. |
| Website | Domain, z. B. `www.firma.de` | Ohne Pfad/Tracking-Parameter. |
| Adresse | Einzeilig: `Straße Nr., PLZ Ort` | Getrennte Spalten (Straße, PLZ, Ort, Land) zusammenführen; Land nur wenn nicht Deutschland. |
| Bereiche | Kommagetrennte Kategorien, z. B. `Ladeinfrastruktur, Elektro` | Siehe Vokabular unten. Feld in Anführungszeichen setzen, wenn es Kommas enthält (CSV-Standard). |
| Notizen | Alles Sonstige, kurz | z. B. Rahmenvertrag, Kundennummer, Bewertung, zweite Kontakte. Keine Zeilenumbrüche – stattdessen „ · “ als Trenner. |

## Bereiche – einheitliches Vokabular

Verwende möglichst diese Begriffe (bei Bedarf ergänzen, aber konsistent schreiben):
`Ladeinfrastruktur`, `Mobile Ladeinfrastruktur`, `Brandschutz`, `Elektro`, `Software`, `IT-Hardware`, `Gebäudetechnik`, `Sicherheitstechnik`, `Bau`, `Fuhrpark`, `Dienstleistung`, `Beratung`.

Leite den Bereich aus Firmenname, Website, Produktangaben oder der Herkunftsliste ab. Wenn unklar: leer lassen statt raten.

## Bereinigung

1. **Dubletten zusammenführen:** gleiche Firma (auch bei Schreibvarianten wie „Müller GmbH“ / „Mueller GmbH“ / „MÜLLER GMBH“) oder gleiche E-Mail-Domain + ähnlicher Name → eine Zeile; Informationen aus allen Quellen kombinieren, Bereiche vereinigen.
2. **Schreibweise normalisieren:** Firmennamen in normaler Groß-/Kleinschreibung, überflüssige Leerzeichen entfernen, Rechtsform einheitlich (GmbH, AG, GmbH & Co. KG, e.K.).
3. **Nichts erfinden:** Keine E-Mail-Adressen, Telefonnummern oder Ansprechpartner raten. Fehlende Werte bleiben leer.
4. **Keine Zeilenumbrüche** innerhalb von Feldern; Semikolons in Inhalten durch Komma ersetzen.
5. Sortierung alphabetisch nach Firma.

## Ausgabe

- Gib die fertige CSV als Datei aus (Dateiname `anbieter-import.csv`). Falls keine Datei möglich ist: als einzelnen Codeblock, ohne weiteren Text darin.
- Danach eine kurze Zusammenfassung: Anzahl Zeilen, zusammengeführte Dubletten, Zeilen mit fehlender E-Mail, unsichere Bereichszuordnungen.

## Beispiel

```
Firma;Ansprechpartner;E-Mail;Telefon;Website;Adresse;Bereiche;Notizen
Brandschutz Müller GmbH;Herr Peter Müller;p.mueller@mueller-brandschutz.de;+49 89 445566;www.mueller-brandschutz.de;Industriestr. 4, 85748 Garching;Brandschutz;VdS-anerkannter Errichter · Zentrale +49 89 445500
Ladepark Süd GmbH;;vertrieb@ladepark-sued.de;;www.ladepark-sued.de;;"Ladeinfrastruktur, Mobile Ladeinfrastruktur";Rahmenvertrag bis 12/2027
```

Import in der App: *Anbieter → Importieren → Datei wählen*. Die App erkennt die Spalten automatisch, zeigt eine Vorschau mit Dubletten-Prüfung und fragt, ob vorhandene Anbieter ergänzt, überschrieben oder übersprungen werden sollen.
