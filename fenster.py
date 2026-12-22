"""Eigenes Programmfenster (pywebview) statt Webbrowser.

Flask läuft in einem Hintergrund-Thread, das Fenster im Hauptthread. Ohne nutzbare Fensterkomponente
(oder mit AUSSCHREIBUNG_BROWSER=1) öffnet sich die App wie bisher im Browser.
"""
import json, os, sys, threading, urllib.request, webbrowser

from flask import jsonify, request, url_for
from werkzeug.serving import make_server

TITEL = "Ausschreibungen"
ANZEIGBAR = (".pdf", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".txt")   # zeigt das Fenster selbst an

webview = None                 # gesetzt, sobald im Fenstermodus
_basis = ""
_haupt = None
_zeigen = threading.Event()    # „bitte Fenster öffnen“ (wenn unsichtbar gestartet)


def webview_laden():
    """Liefert das pywebview-Modul, wenn ein echtes Fenster möglich ist, sonst None."""
    if os.environ.get("AUSSCHREIBUNG_BROWSER"):
        return None
    try:
        import webview as wv
        if os.name == "nt":                      # ohne WebView2 würde nur der alte IE-Motor laufen
            from webview.platforms import winforms
            if winforms.renderer != "edgechromium":
                print("WebView2 fehlt – öffne im Browser.")
                return None
        return wv
    except Exception as e:
        print(f"Kein Programmfenster möglich ({e}) – öffne im Browser.")
        return None


def einrichten(app, datei_name):
    """Routen für den Fenstermodus. datei_name(did) liefert den Originalnamen einer Datei oder None."""

    @app.context_processor
    def _kontext():
        return dict(desktop=webview is not None)

    @app.post("/fenster/zeigen")
    def fenster_zeigen():
        if webview is None or not request.is_json:
            return jsonify(ok=False)
        _zeigen.set()
        if _haupt is not None:
            _nach_vorn(_haupt)
        return jsonify(ok=True)

    @app.post("/fenster/neu")
    def fenster_neu():
        """Druckansichten und Dateien in einem zweiten App-Fenster öffnen."""
        pfad = (request.get_json(silent=True) or {}).get("pfad", "")
        if webview is None or _haupt is None or not pfad.startswith("/") or pfad.startswith("//"):
            return jsonify(ok=False)
        teile = pfad.split("?")[0].strip("/").split("/")
        if len(teile) == 2 and teile[0] == "datei" and teile[1].isdigit():
            name = datei_name(int(teile[1]))
            if name and not name.lower().endswith(ANZEIGBAR):     # z. B. Word/Excel -> speichern
                return jsonify(ok=True, download=url_for("datei", did=int(teile[1]), download=1))
        _fenster(_basis + pfad, width=1000, height=800)
        return jsonify(ok=True)


def _fenster(url, **kw):
    return webview.create_window(TITEL, url, text_select=True, zoomable=True, **kw)


def _nach_vorn(w):
    try:
        w.restore()
        w.show()
        w.on_top = True
        w.on_top = False
    except Exception as e:
        print(f"Fenster konnte nicht nach vorn geholt werden: {e}")


def _laufende_instanz_zeigen(url):
    req = urllib.request.Request(url + "/fenster/zeigen", data=b"{}", headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return bool(json.load(r).get("ok"))
    except Exception:
        return False


def _haupt_geschlossen():
    """Mit dem Hauptfenster schließen auch alle Zusatzfenster – damit endet die App."""
    for w in list(webview.windows):
        if w is not _haupt:
            w.destroy()


def _oeffnen():
    global _haupt
    webview.settings["ALLOW_DOWNLOADS"] = True
    _haupt = _fenster(_basis, width=1280, height=840, min_size=(900, 600))
    _haupt.events.loaded += lambda: print("Fenster geladen", flush=True)
    _haupt.events.closed += _haupt_geschlossen
    webview.start()                              # blockiert, bis alle Fenster zu sind


def starten(app, port):
    """Startet Server und Oberfläche; kehrt zurück, wenn die App beendet werden soll."""
    global webview, _basis
    _basis = url = f"http://127.0.0.1:{port}"
    unsichtbar = bool(os.environ.get("AUSSCHREIBUNG_NO_BROWSER"))   # von der KI-Brücke gestartet
    import socket
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", port)) == 0:                  # läuft schon
            if not unsichtbar and not _laufende_instanz_zeigen(url):
                webbrowser.open(url)
            return
    webview = webview_laden()
    server = make_server("127.0.0.1", port, app, threaded=True)
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    if webview is not None:
        if unsichtbar:
            _zeigen.wait()
        try:
            _oeffnen()
            return
        except Exception as e:
            print(f"Fenster konnte nicht geöffnet werden ({e}) – öffne im Browser.")
            webview = None
            unsichtbar = False
    if not unsichtbar:
        webbrowser.open(url)
    try:
        while server_thread.is_alive():          # kurze Schritte, damit Strg+C greift
            server_thread.join(1)
    except KeyboardInterrupt:
        sys.exit(0)
