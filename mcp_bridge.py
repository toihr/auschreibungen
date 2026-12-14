"""stdio-Brücke für den MCP-Server der App „Ausschreibungen“ (wird zu Ausschreibungen-MCP.exe).

Claude Desktop & andere MCP-Clients starten dieses Programm und sprechen per stdin/stdout (JSON-RPC,
eine Nachricht pro Zeile). Die Brücke leitet jede Nachricht an http://127.0.0.1:<PORT>/mcp der laufenden
App weiter. Läuft die App nicht, wird sie unsichtbar im Hintergrund gestartet.

Nur Standardbibliothek – keine Abhängigkeiten.
"""
import json, os, subprocess, sys, time, urllib.error, urllib.request

PORT = int(os.environ.get("AUSSCHREIBUNG_PORT", "5077"))
URL = f"http://127.0.0.1:{PORT}/mcp"
FROZEN = getattr(sys, "frozen", False)
BASE = os.path.dirname(sys.executable if FROZEN else os.path.abspath(__file__))
PING = b'{"jsonrpc":"2.0","id":"bridge-ping","method":"ping"}'


def log(*a):
    print("[ausschreibungen-mcp]", *a, file=sys.stderr, flush=True)


def senden(body):
    req = urllib.request.Request(URL, data=body, method="POST", headers={
        "Content-Type": "application/json", "Accept": "application/json, text/event-stream"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.read()
    except urllib.error.HTTPError as e:        # Server antwortet, aber mit Fehlerstatus
        return e.read()


def app_starten():
    env = dict(os.environ, AUSSCHREIBUNG_NO_BROWSER="1")
    exe = next((os.path.join(BASE, n) for n in ("Ausschreibungen.exe", "Ausschreibungen-portable.exe")
                if os.path.exists(os.path.join(BASE, n))), None)
    if os.name == "nt" and exe:
        cmd, extra = [exe], dict(creationflags=0x00000008 | 0x00000200)   # DETACHED_PROCESS | NEW_PROCESS_GROUP
    elif os.path.exists(os.path.join(BASE, "app.py")):
        py = sys.executable if not FROZEN else "python"
        cmd, extra = [py, os.path.join(BASE, "app.py")], (dict(start_new_session=True) if os.name != "nt" else {})
    else:
        log("App nicht gefunden in", BASE)
        return False
    log("App läuft nicht – starte", cmd[0])
    subprocess.Popen(cmd, env=env, cwd=BASE, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, close_fds=True, **extra)
    for _ in range(60):
        time.sleep(0.5)
        try:
            senden(PING)
            log("App bereit")
            return True
        except (urllib.error.URLError, OSError):
            pass
    return False


def fehlerantwort(nachricht, text):
    try:
        msg = json.loads(nachricht)
    except ValueError:
        return None
    if not isinstance(msg, dict) or msg.get("id") is None:
        return None
    return json.dumps({"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32000, "message": text}},
                      ensure_ascii=False).encode()


def main():
    out = sys.stdout.buffer
    for zeile in sys.stdin.buffer:
        zeile = zeile.strip()
        if not zeile:
            continue
        try:
            antwort = senden(zeile)
        except (urllib.error.URLError, OSError):
            if app_starten():
                try:
                    antwort = senden(zeile)
                except (urllib.error.URLError, OSError) as e:
                    antwort = fehlerantwort(zeile, f"Ausschreibungen-App nicht erreichbar: {e}")
            else:
                antwort = fehlerantwort(zeile, "Die Ausschreibungen-App läuft nicht und konnte nicht gestartet werden. "
                                               "Bitte die App starten und erneut versuchen.")
        if antwort and antwort.strip():
            out.write(antwort.strip().replace(b"\n", b"") + b"\n")
            out.flush()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
