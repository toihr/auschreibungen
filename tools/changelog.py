"""Changelog für ein Release vorbereiten.

    python tools/changelog.py <version> <notes-datei>

- Benennt den Abschnitt „## Unveröffentlicht“ in „## v<version> – <Datum>“ um und legt darüber
  einen neuen, leeren „Unveröffentlicht“-Abschnitt an.
- Ist „Unveröffentlicht“ leer, werden die Commit-Titel seit dem letzten Release-Tag eingetragen.
- Schreibt den Inhalt des neuen Versionsabschnitts in <notes-datei> (für die Release-Notizen).
"""
import datetime as dt, re, subprocess, sys

version, notes_datei = sys.argv[1].lstrip("v"), sys.argv[2]
pfad = "CHANGELOG.md"
text = open(pfad, encoding="utf-8").read()

m = re.search(r"^## Unveröffentlicht[ \t]*\n(.*?)(?=^## |\Z)", text, flags=re.S | re.M)
if not m:
    raise SystemExit("Abschnitt „## Unveröffentlicht“ fehlt in CHANGELOG.md")
inhalt = m.group(1).strip()

if not inhalt:
    try:
        letzter = subprocess.run(["git", "describe", "--tags", "--abbrev=0"], capture_output=True, text=True).stdout.strip()
        bereich = f"{letzter}..HEAD" if letzter else "HEAD"
        titel = subprocess.run(["git", "log", bereich, "--no-merges", "--format=%s"], capture_output=True, text=True).stdout
        zeilen = [t for t in titel.splitlines() if t and "[skip ci]" not in t and not t.startswith("CHANGELOG")]
    except OSError:
        zeilen = []
    inhalt = "\n".join(f"- {t}" for t in zeilen) or "- Kleinere Verbesserungen."

kopf = f"## v{version} – {dt.date.today().strftime('%d.%m.%Y')}"
neu = f"## Unveröffentlicht\n\n{kopf}\n\n{inhalt}\n\n"
text = text[:m.start()] + neu + text[m.end():]
open(pfad, "w", encoding="utf-8").write(re.sub(r"\n{3,}", "\n\n", text))
open(notes_datei, "w", encoding="utf-8").write(inhalt + "\n")
print(f"{kopf}\n{inhalt}")
