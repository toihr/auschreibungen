"""Erzeugt den Bundle-Ordner für Ausschreibungen.mcpb (Claude-Desktop-Erweiterung).

Aufruf:  python tools/build_mcpb.py <version> <pfad/zur/Ausschreibungen-MCP.exe> <zielordner>
Danach:  npx @anthropic-ai/mcpb pack <zielordner> Ausschreibungen.mcpb
Die Werkzeugliste im Manifest wird direkt aus mcp_server.py gelesen.
"""
import json, os, shutil, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
version, exe, ziel = sys.argv[1], sys.argv[2], sys.argv[3]
semver = version.lstrip("v")
semver = semver + ".0" * (2 - semver.count("."))

os.environ.update(AUSSCHREIBUNG_DATA=tempfile.mkdtemp(), AUSSCHREIBUNG_NO_UPDATE="1")
sys.path.insert(0, ROOT)
import app  # noqa: E402

werkzeuge = [{"name": n, "description": w["spec"]["description"]} for n, w in app.MCP_WERKZEUGE.items()]

manifest = {
    "manifest_version": "0.3",
    "name": "ausschreibungen",
    "display_name": "Ausschreibungen",
    "version": semver,
    "description": "Zugriff auf deine lokale Ausschreibungen-App: Vorgänge, Anbieter, Angebote, Anforderungsprüfung, Bewertung und Fristen.",
    "long_description": (
        "Verbindet Claude mit der lokalen App **Ausschreibungen** (Anfragen und Ausschreibungen organisieren).\n\n"
        "- Überblick über alle Vorgänge mit Phase, nächstem Schritt und Fristen\n"
        "- Vorgänge, Anforderungen und Anbieter anlegen und pflegen\n"
        "- Angebote erfassen und korrigieren, Angebotsvergleich abrufen\n"
        "- Anforderungserfüllung prüfen, Bewertungskriterien und Punkte setzen\n"
        "- Anschreiben-Entwürfe und Lastenheft-Texte erzeugen\n\n"
        "Löschen ist bewusst nicht möglich. Alle Daten bleiben lokal auf deinem Rechner. "
        "Voraussetzung: Die App Ausschreibungen ist installiert (Setup aus den GitHub-Releases); "
        "sie wird bei Bedarf automatisch im Hintergrund gestartet."),
    "author": {"name": "toihr", "url": "https://github.com/toihr"},
    "repository": {"type": "git", "url": "https://github.com/toihr/auschreibungen"},
    "homepage": "https://github.com/toihr/auschreibungen",
    "support": "https://github.com/toihr/auschreibungen/issues",
    "license": "MIT",
    "icon": "icon.png",
    "keywords": ["ausschreibung", "angebote", "einkauf", "beschaffung", "procurement", "rfq"],
    "server": {
        "type": "binary",
        "entry_point": "server/Ausschreibungen-MCP.exe",
        "mcp_config": {
            "command": "${__dirname}/server/Ausschreibungen-MCP.exe",
            "args": [],
            "env": {"AUSSCHREIBUNG_PORT": "${user_config.port}"},
        },
    },
    "tools": werkzeuge,
    "tools_generated": False,
    "user_config": {
        "port": {
            "type": "number",
            "title": "Port der App",
            "description": "Nur ändern, wenn die App mit einem anderen Port gestartet wird (Standard 5077).",
            "default": 5077, "min": 1024, "max": 65535, "required": False,
        }
    },
    "compatibility": {"platforms": ["win32"]},
}

if os.path.exists(ziel):
    shutil.rmtree(ziel)
os.makedirs(os.path.join(ziel, "server"))
shutil.copy(exe, os.path.join(ziel, "server", "Ausschreibungen-MCP.exe"))
shutil.copy(os.path.join(ROOT, "assets", "icon-512.png"), os.path.join(ziel, "icon.png"))
with open(os.path.join(ziel, "manifest.json"), "w", encoding="utf-8") as fh:
    json.dump(manifest, fh, indent=2, ensure_ascii=False)
print(f"Bundle-Ordner {ziel}: {len(werkzeuge)} Werkzeuge, Version {semver}")
