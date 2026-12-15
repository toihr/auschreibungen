"""Ausschreibungen – schlanke lokale App zur Organisation von Anfragen/Ausschreibungen.
Start: python app.py  -> öffnet http://127.0.0.1:5077
Daten: ./data/ausschreibungen.db und ./data/dateien/
"""
import os, re, io, csv, json, sqlite3, uuid, threading, webbrowser, subprocess, tempfile, configparser
import urllib.request, datetime as dt
from flask import (Flask, g, render_template, request, redirect, url_for, abort,
                   send_from_directory, jsonify, Response, flash)

import sys
if getattr(sys, "frozen", False):          # als .exe (PyInstaller) gestartet
    RES = sys._MEIPASS                     # Templates/CSS liegen im Bundle
    BASE = os.path.dirname(sys.executable) # Programmordner
else:
    RES = BASE = os.path.dirname(os.path.abspath(__file__))

# Datenordner: 1) Umgebungsvariable  2) ausschreibungen.ini (vom Installer)  3) ./data neben dem Programm
INI = os.path.join(BASE, "ausschreibungen.ini")
INSTALLIERT = os.path.exists(INI)
_cfg = configparser.ConfigParser()
_cfg.read(INI, encoding="utf-8")
DATA = os.environ.get("AUSSCHREIBUNG_DATA") or _cfg.get("pfade", "daten", fallback="") or os.path.join(BASE, "data")
UPLOADS = os.path.join(DATA, "dateien")
TMP = os.path.join(DATA, "tmp")
DB = os.path.join(DATA, "ausschreibungen.db")
LOG = os.path.join(DATA, "app.log")

def _version():
    try:
        with open(os.path.join(RES, "version.txt"), encoding="utf-8") as fh:
            return fh.read().strip() or "dev"
    except OSError:
        return "dev"
VERSION = _version()
REPO = os.environ.get("AUSSCHREIBUNG_REPO", "toihr/auschreibungen")
PORT = int(os.environ.get("AUSSCHREIBUNG_PORT", "5077"))

VORGANG_STATUS = ["Bedarf", "Spezifikation", "Angefragt", "Angebote", "Bewertung",
                  "Vergeben", "Abgeschlossen", "Abgebrochen"]
AKTIV = VORGANG_STATUS[:6]
TEILNAHME_STATUS = ["Vorgemerkt", "Angefragt", "Rückfrage", "Angebot erhalten",
                    "Abgesagt", "Nicht berücksichtigt", "Beauftragt"]
PRIOS = ["Muss", "Soll", "Kann"]
PRIORITAETEN = ["Hoch", "Normal", "Niedrig"]
DATEI_KAT = ["Spezifikation", "Angebot", "Korrespondenz", "Vertrag", "Sonstiges"]
VORLAGE_TYPEN = ["Anschreiben", "Dokument"]

app = Flask(__name__, template_folder=os.path.join(RES, "templates"), static_folder=os.path.join(RES, "static"))
app.secret_key = "lokal-nur-fuer-flash-meldungen"
app.config["MAX_CONTENT_LENGTH"] = 200 * 1024 * 1024

SCHEMA = """
CREATE TABLE IF NOT EXISTS vorgaenge(
  id INTEGER PRIMARY KEY, titel TEXT NOT NULL, bereich TEXT, status TEXT NOT NULL DEFAULT 'Bedarf',
  prioritaet TEXT DEFAULT 'Normal', budget REAL, bedarf TEXT, spezifikation TEXT, notizen TEXT,
  angebotsfrist TEXT, entscheidung_bis TEXT, created_at TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS anbieter(
  id INTEGER PRIMARY KEY, firma TEXT NOT NULL, ansprechpartner TEXT, email TEXT, telefon TEXT,
  adresse TEXT, website TEXT, bereiche TEXT, notizen TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS teilnahmen(
  id INTEGER PRIMARY KEY,
  vorgang_id INTEGER NOT NULL REFERENCES vorgaenge(id) ON DELETE CASCADE,
  anbieter_id INTEGER NOT NULL REFERENCES anbieter(id) ON DELETE CASCADE,
  status TEXT NOT NULL DEFAULT 'Vorgemerkt', angefragt_am TEXT, nachfassen_am TEXT, notizen TEXT,
  UNIQUE(vorgang_id, anbieter_id));
CREATE TABLE IF NOT EXISTS dateien(
  id INTEGER PRIMARY KEY,
  vorgang_id INTEGER REFERENCES vorgaenge(id) ON DELETE CASCADE,
  teilnahme_id INTEGER REFERENCES teilnahmen(id) ON DELETE SET NULL,
  kategorie TEXT, originalname TEXT, speichername TEXT, groesse INTEGER, hochgeladen_am TEXT);
CREATE TABLE IF NOT EXISTS angebote(
  id INTEGER PRIMARY KEY,
  teilnahme_id INTEGER NOT NULL REFERENCES teilnahmen(id) ON DELETE CASCADE,
  bezeichnung TEXT, eingang_am TEXT, gueltig_bis TEXT, netto REAL, lieferzeit TEXT, notizen TEXT,
  datei_id INTEGER REFERENCES dateien(id) ON DELETE SET NULL, created_at TEXT);
CREATE TABLE IF NOT EXISTS anforderungen(
  id INTEGER PRIMARY KEY, vorgang_id INTEGER NOT NULL REFERENCES vorgaenge(id) ON DELETE CASCADE,
  text TEXT NOT NULL, prio TEXT DEFAULT 'Muss', pos INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS kriterien(
  id INTEGER PRIMARY KEY, vorgang_id INTEGER NOT NULL REFERENCES vorgaenge(id) ON DELETE CASCADE,
  name TEXT NOT NULL, gewicht REAL DEFAULT 1, typ TEXT DEFAULT 'manuell', pos INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS bewertungen(
  kriterium_id INTEGER NOT NULL REFERENCES kriterien(id) ON DELETE CASCADE,
  teilnahme_id INTEGER NOT NULL REFERENCES teilnahmen(id) ON DELETE CASCADE,
  punkte REAL, PRIMARY KEY(kriterium_id, teilnahme_id));
CREATE TABLE IF NOT EXISTS vorlagen(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, typ TEXT DEFAULT 'Anschreiben', inhalt TEXT);
CREATE TABLE IF NOT EXISTS erinnerungen(
  id INTEGER PRIMARY KEY, vorgang_id INTEGER REFERENCES vorgaenge(id) ON DELETE CASCADE,
  datum TEXT NOT NULL, text TEXT NOT NULL, erledigt INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS erfuellung(
  anforderung_id INTEGER NOT NULL REFERENCES anforderungen(id) ON DELETE CASCADE,
  teilnahme_id INTEGER NOT NULL REFERENCES teilnahmen(id) ON DELETE CASCADE,
  wert TEXT NOT NULL, notiz TEXT, PRIMARY KEY(anforderung_id, teilnahme_id));
CREATE TABLE IF NOT EXISTS verlauf(
  id INTEGER PRIMARY KEY, vorgang_id INTEGER NOT NULL REFERENCES vorgaenge(id) ON DELETE CASCADE,
  zeit TEXT, text TEXT);
"""

STANDARD_VORLAGEN = [
    ("Angebotsanfrage", "Anschreiben", """Betreff: Angebotsanfrage – {{vorgang}}

{{anrede}}

wir planen derzeit folgendes Vorhaben und bitten Sie um ein unverbindliches Angebot.

Vorhaben: {{vorgang}}

Ausgangslage / Bedarf:
{{bedarf}}

Anforderungen:
{{anforderungen}}

Leistungsbeschreibung:
{{spezifikation}}

Bitte senden Sie uns Ihr Angebot bis zum {{frist}}. Für Rückfragen stehe ich Ihnen gerne zur Verfügung.

Mit freundlichen Grüßen
"""),
    ("Nachfassen", "Anschreiben", """Betreff: Erinnerung: Angebotsanfrage – {{vorgang}}

{{anrede}}

wir hatten Sie am {{angefragt_am}} um ein Angebot für „{{vorgang}}“ gebeten. Gerne möchten wir nachfragen, ob Sie uns bis zum {{frist}} ein Angebot zukommen lassen können.

Mit freundlichen Grüßen
"""),
    ("Absage", "Anschreiben", """Betreff: Ihr Angebot – {{vorgang}}

{{anrede}}

vielen Dank für Ihr Angebot zu „{{vorgang}}“ und die investierte Zeit. Nach sorgfältiger Prüfung haben wir uns für einen anderen Anbieter entschieden.

Wir würden uns freuen, Sie bei künftigen Anfragen wieder zu berücksichtigen.

Mit freundlichen Grüßen
"""),
    ("Auftragserteilung", "Anschreiben", """Betreff: Auftragserteilung – {{vorgang}}

{{anrede}}

vielen Dank für Ihr Angebot. Wir freuen uns, Ihnen mitteilen zu können, dass wir Sie mit „{{vorgang}}“ beauftragen möchten. Grundlage ist Ihr Angebot über {{angebot_netto}} netto.

Bitte bestätigen Sie den Auftrag und nennen Sie uns einen Ansprechpartner für die weitere Abstimmung.

Mit freundlichen Grüßen
"""),
    ("Lastenheft", "Dokument", """Lastenheft: {{vorgang}}
Bereich: {{bereich}}
Stand: {{datum}}

1. Ausgangslage und Bedarf
{{bedarf}}

2. Anforderungen
{{anforderungen}}

3. Leistungsbeschreibung / Spezifikation
{{spezifikation}}

4. Termine
Angebotsabgabe bis: {{frist}}
"""),
]


# ---------------------------------------------------------------- DB helpers
def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db


@app.teardown_appcontext
def _close(_e):
    d = g.pop("db", None)
    if d:
        d.close()


def q(sql, args=(), one=False):
    rows = db().execute(sql, args).fetchall()
    return (rows[0] if rows else None) if one else rows


def x(sql, args=()):
    cur = db().execute(sql, args)
    db().commit()
    return cur.lastrowid


def init_db():
    os.makedirs(UPLOADS, exist_ok=True)
    os.makedirs(TMP, exist_ok=True)
    con = sqlite3.connect(DB)
    con.executescript(SCHEMA)
    if not con.execute("SELECT 1 FROM vorlagen LIMIT 1").fetchone():
        con.executemany("INSERT INTO vorlagen(name,typ,inhalt) VALUES(?,?,?)", STANDARD_VORLAGEN)
    con.commit()
    con.close()


def heute():
    return dt.date.today().isoformat()


def jetzt():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M")


def log(vid, text):
    x("INSERT INTO verlauf(vorgang_id,zeit,text) VALUES(?,?,?)", (vid, jetzt(), text))


def f(name, default=None):
    v = request.form.get(name, default)
    return v.strip() if isinstance(v, str) and v.strip() != "" else (default if default is not None else None)


def zahl(name):
    v = request.form.get(name, "").strip().replace("€", "").replace(" ", "")
    if not v:
        return None
    if "," in v:
        v = v.replace(".", "").replace(",", ".")
    try:
        return float(v)
    except ValueError:
        return None


def vorgang_or_404(vid):
    v = q("SELECT * FROM vorgaenge WHERE id=?", (vid,), one=True)
    if not v:
        abort(404)
    return v


def fertig(url):
    """Antwort für normale Formulare (Redirect) oder Autosave (JSON)."""
    if request.headers.get("X-Autosave"):
        return jsonify(ok=True)
    return redirect(url)


def touch(vid):
    x("UPDATE vorgaenge SET updated_at=? WHERE id=?", (jetzt(), vid))


# ---------------------------------------------------------------- Filter
@app.template_filter("datum")
def fmt_datum(s):
    if not s:
        return ""
    try:
        return dt.date.fromisoformat(s[:10]).strftime("%d.%m.%Y") + (s[10:] if len(s) > 10 else "")
    except ValueError:
        return s


@app.template_filter("eur")
def fmt_eur(v):
    if v is None or v == "":
        return ""
    s = f"{float(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return s + " €"


@app.template_filter("zahl_de")
def zahl_de(v):
    return "" if v is None else f"{float(v):.2f}".replace(".", ",")


@app.template_filter("frist")
def frist_klasse(s):
    if not s:
        return ""
    d = dt.date.fromisoformat(s[:10])
    t = dt.date.today()
    if d < t:
        return "ueberfaellig"
    if d == t:
        return "heute"
    if (d - t).days <= 7:
        return "bald"
    return ""


@app.template_filter("tage")
def tage_text(s):
    if not s:
        return ""
    n = (dt.date.fromisoformat(s[:10]) - dt.date.today()).days
    if n == 0:
        return "heute"
    if n == 1:
        return "morgen"
    if n == -1:
        return "gestern"
    return f"in {n} Tagen" if n > 0 else f"vor {-n} Tagen"


@app.template_filter("slug")
def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower().replace("ü", "ue").replace("ä", "ae").replace("ö", "oe")).strip("-")


@app.template_filter("groesse")
def fmt_groesse(n):
    n = n or 0
    for u in ["B", "KB", "MB", "GB"]:
        if n < 1024:
            return f"{n:.0f} {u}"
        n /= 1024
    return f"{n:.1f} TB"


# ---------------------------------------------------------------- Fristen
def fristen():
    items = []
    ph = ",".join("?" * len(AKTIV))
    for v in q(f"SELECT * FROM vorgaenge WHERE status IN ({ph})", AKTIV):
        if v["angebotsfrist"] and v["status"] in ("Bedarf", "Spezifikation", "Angefragt"):
            items.append(dict(datum=v["angebotsfrist"], art="Angebotsfrist", text=v["titel"], vid=v["id"]))
        if v["entscheidung_bis"]:
            items.append(dict(datum=v["entscheidung_bis"], art="Entscheidung", text=v["titel"], vid=v["id"]))
    for t in q(f"""SELECT t.*, a.firma, v.titel FROM teilnahmen t JOIN anbieter a ON a.id=t.anbieter_id
                  JOIN vorgaenge v ON v.id=t.vorgang_id
                  WHERE t.nachfassen_am IS NOT NULL AND t.nachfassen_am!='' AND t.status IN ('Angefragt','Rückfrage')
                  AND v.status IN ({ph})""", AKTIV):
        items.append(dict(datum=t["nachfassen_am"], art="Nachfassen", text=f"{t['firma']} – {t['titel']}", vid=t["vorgang_id"]))
    for o in q(f"""SELECT o.*, a.firma, v.titel, t.vorgang_id FROM angebote o JOIN teilnahmen t ON t.id=o.teilnahme_id
                  JOIN anbieter a ON a.id=t.anbieter_id JOIN vorgaenge v ON v.id=t.vorgang_id
                  WHERE o.gueltig_bis IS NOT NULL AND o.gueltig_bis!='' AND v.status IN ({ph})
                  AND t.status NOT IN ('Abgesagt','Nicht berücksichtigt')""", AKTIV):
        items.append(dict(datum=o["gueltig_bis"], art="Angebot gültig bis", text=f"{o['firma']} – {o['titel']}", vid=o["vorgang_id"]))
    for e in q("""SELECT e.*, v.titel FROM erinnerungen e LEFT JOIN vorgaenge v ON v.id=e.vorgang_id
                  WHERE e.erledigt=0"""):
        txt = e["text"] + (f" ({e['titel']})" if e["titel"] else "")
        items.append(dict(datum=e["datum"], art="Erinnerung", text=txt, vid=e["vorgang_id"], eid=e["id"]))
    items.sort(key=lambda i: i["datum"])
    return items


@app.context_processor
def _ctx():
    try:
        n = sum(1 for i in fristen() if i["datum"] < heute())
    except sqlite3.Error:
        n = 0
    try:
        seite = q(f"SELECT id, titel, bereich, status FROM vorgaenge WHERE status IN ({','.join('?' * len(AKTIV))}) "
                  "ORDER BY COALESCE(NULLIF(bereich,''),'~'), titel", AKTIV)
    except sqlite3.Error:
        seite = []
    gruppen = {}
    for r in seite:
        gruppen.setdefault(r["bereich"] or "Ohne Bereich", []).append(r)
    return dict(ueberfaellig=n, sidebar=gruppen, AKTIV=AKTIV, VERSION=VERSION, UPDATE=UPDATE, VORGANG_STATUS=VORGANG_STATUS, TEILNAHME_STATUS=TEILNAHME_STATUS,
                PRIOS=PRIOS, PRIORITAETEN=PRIORITAETEN, DATEI_KAT=DATEI_KAT, VORLAGE_TYPEN=VORLAGE_TYPEN,
                heute=heute())


def bereiche():
    rows = q("SELECT DISTINCT bereich FROM vorgaenge WHERE bereich IS NOT NULL AND bereich!='' ORDER BY bereich")
    return [r["bereich"] for r in rows]


# ---------------------------------------------------------------- Dashboard
def naechster_schritt(v):
    """Ermittelt aus den Daten, was als Nächstes zu tun ist."""
    vid = v["id"]
    url = lambda tab=None, anker="": url_for("vorgang", vid=vid, tab=tab) + anker
    if v["status"] in ("Abgeschlossen",):
        return dict(art="fertig", text="Abgeschlossen")
    if v["status"] == "Abgebrochen":
        return dict(art="fertig", text="Abgebrochen")
    teil = q("SELECT t.*, a.firma FROM teilnahmen t JOIN anbieter a ON a.id=t.anbieter_id WHERE t.vorgang_id=?", (vid,))
    if v["status"] == "Vergeben":
        return dict(art="fertig", text="Vergeben – bei Abschluss auf „Abgeschlossen“ setzen")
    beauftragt = [t for t in teil if t["status"] == "Beauftragt"]
    if beauftragt:
        return dict(art="todo", text=f"{beauftragt[0]['firma']} beauftragt – Phase auf „Vergeben“ setzen", url=url())
    n_anf = q("SELECT COUNT(*) n FROM anforderungen WHERE vorgang_id=?", (vid,), one=True)["n"]
    if not n_anf and not v["spezifikation"]:
        return dict(art="todo", text="Anforderungen erfassen", url=url(None, "#anforderungen"))
    if not teil:
        return dict(art="todo", text="Anbieter auswählen", url=url("anbieter"))
    vorgemerkt = [t for t in teil if t["status"] == "Vorgemerkt"]
    if vorgemerkt:
        n = len(vorgemerkt)
        return dict(art="todo", text=f"{n} Anbieter anfragen" if n > 1 else f"{vorgemerkt[0]['firma']} anfragen", url=url("anbieter"))
    nachfassen = [t for t in teil if t["status"] in ("Angefragt", "Rückfrage") and t["nachfassen_am"] and t["nachfassen_am"] <= heute()]
    if nachfassen:
        return dict(art="dringend", text=f"Bei {nachfassen[0]['firma']} nachfassen" + (f" (+{len(nachfassen) - 1})" if len(nachfassen) > 1 else ""), url=url("anbieter"))
    mit_angebot = [t for t in teil if t["status"] in ("Angebot erhalten", "Nicht berücksichtigt")]
    offen = [t for t in teil if t["status"] in ("Angefragt", "Rückfrage")]
    if not mit_angebot:
        frist = f" · Frist {fmt_datum(v['angebotsfrist'])}" if v["angebotsfrist"] else ""
        return dict(art="warten", text=f"Warten auf {len(offen)} Angebot{'e' if len(offen) != 1 else ''}{frist}", url=url("anbieter"))
    erf = erfuellung(vid)
    if erf["anf"] and any(erf["summe"][t["id"]]["offen"] for t in erf["teil"] if t["status"] in ("Angebot erhalten", "Beauftragt")):
        n = sum(1 for t in erf["teil"] if t["status"] in ("Angebot erhalten", "Beauftragt") and erf["summe"][t["id"]]["offen"])
        return dict(art="todo", text=f"Anforderungen prüfen ({n} Angebot{'e' if n != 1 else ''})", url=url("bewertung", "#anforderungspruefung"))
    if not q("SELECT 1 FROM kriterien WHERE vorgang_id=? LIMIT 1", (vid,), one=True):
        return dict(art="todo", text="Bewertungskriterien festlegen", url=url("bewertung"))
    ausw = auswertung(vid)
    if any(not ausw["gesamt"][t["id"]]["vollst"] for t in ausw["teil"] if t["status"] != "Angefragt"):
        return dict(art="todo", text="Angebote bewerten", url=url("bewertung"))
    if offen:
        return dict(art="warten", text=f"{len(mit_angebot)} Angebot{'e' if len(mit_angebot) != 1 else ''} da, {len(offen)} ausstehend", url=url("anbieter"))
    fav = next((t for t in ausw["teil"] if ausw["rang"].get(t["id"]) == 1), None)
    return dict(art="todo", text=f"Zuschlag erteilen" + (f" – Favorit: {fav['firma']}" if fav else ""), url=url("bewertung"))


def phase_index(status):
    if status in ("Abgeschlossen",):
        return len(AKTIV)
    return AKTIV.index(status) if status in AKTIV else -1


@app.route("/")
def dashboard():
    such = request.args.get("q", "").strip()
    bereich = request.args.get("bereich", "")
    archiv = request.args.get("archiv") == "1"
    sql = """SELECT v.*,
        (SELECT COUNT(*) FROM teilnahmen t WHERE t.vorgang_id=v.id) AS n_anbieter,
        (SELECT COUNT(*) FROM teilnahmen t WHERE t.vorgang_id=v.id AND t.status IN ('Angefragt','Rückfrage')) AS n_offen,
        (SELECT COUNT(*) FROM teilnahmen t WHERE t.vorgang_id=v.id AND t.status IN ('Angebot erhalten','Beauftragt','Nicht berücksichtigt')) AS n_angebote,
        (SELECT MIN(o.netto) FROM angebote o JOIN teilnahmen t ON t.id=o.teilnahme_id WHERE t.vorgang_id=v.id
            AND t.status NOT IN ('Abgesagt')) AS min_preis,
        (SELECT a.firma FROM teilnahmen t JOIN anbieter a ON a.id=t.anbieter_id WHERE t.vorgang_id=v.id AND t.status='Beauftragt' LIMIT 1) AS auftragnehmer
        FROM vorgaenge v WHERE 1=1"""
    args = []
    if such:
        sql += " AND (v.titel LIKE ? OR v.bedarf LIKE ? OR v.bereich LIKE ?)"
        args += [f"%{such}%"] * 3
    if bereich:
        sql += " AND v.bereich=?"
        args.append(bereich)
    if not archiv:
        sql += f" AND v.status IN ({','.join('?' * len(AKTIV))})"
        args += AKTIV
    sql += " ORDER BY CASE v.prioritaet WHEN 'Hoch' THEN 0 WHEN 'Normal' THEN 1 ELSE 2 END, v.updated_at DESC"
    alle_fristen = fristen()
    naechste = {}
    for i in alle_fristen:
        if i.get("vid") and i["vid"] not in naechste:
            naechste[i["vid"]] = i
    zeilen = []
    for r in q(sql, args):
        d = dict(r)
        d["schritt"] = naechster_schritt(r)
        d["phase"] = phase_index(r["status"])
        d["frist"] = naechste.get(r["id"])
        zeilen.append(d)
    gruppen = {}
    for z in zeilen:
        gruppen.setdefault(z["bereich"] or "Ohne Bereich", []).append(z)
    gruppen = dict(sorted(gruppen.items(), key=lambda kv: (kv[0] == "Ohne Bereich", kv[0].lower())))
    grenze = (dt.date.today() + dt.timedelta(days=7)).isoformat()
    anstehend = [i for i in alle_fristen if i["datum"] <= grenze][:6]
    stats = dict(
        aktiv=sum(1 for z in zeilen if z["status"] in AKTIV),
        warten=sum(1 for z in zeilen if z["schritt"]["art"] == "warten"),
        todo=sum(1 for z in zeilen if z["schritt"]["art"] in ("todo", "dringend")),
        ueberfaellig=sum(1 for i in alle_fristen if i["datum"] < heute()),
    )
    return render_template("dashboard.html", gruppen=gruppen, anstehend=anstehend, stats=stats,
                           bereiche=bereiche(), such=such, bereich=bereich, archiv=archiv)


# ---------------------------------------------------------------- Vorgang
@app.route("/vorgang/neu", methods=["GET", "POST"])
def vorgang_neu():
    if request.method == "POST":
        titel = f("titel")
        if not titel:
            flash("Bitte einen Titel angeben.")
            return redirect(url_for("vorgang_neu"))
        vid = x("""INSERT INTO vorgaenge(titel,bereich,status,prioritaet,budget,bedarf,angebotsfrist,created_at,updated_at)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (titel, f("bereich"), "Bedarf", f("prioritaet", "Normal"), zahl("budget"), f("bedarf"),
                 f("angebotsfrist"), jetzt(), jetzt()))
        log(vid, "Vorgang angelegt")
        return redirect(url_for("vorgang", vid=vid))
    return render_template("vorgang_neu.html", bereiche=bereiche())


@app.route("/vorgang/<int:vid>")
def vorgang(vid):
    v = vorgang_or_404(vid)
    tab = request.args.get("tab", "uebersicht")
    anf = q("SELECT * FROM anforderungen WHERE vorgang_id=? ORDER BY CASE prio WHEN 'Muss' THEN 0 WHEN 'Soll' THEN 1 ELSE 2 END, pos, id", (vid,))
    teil = q("""SELECT t.*, a.firma, a.email, a.ansprechpartner FROM teilnahmen t JOIN anbieter a ON a.id=t.anbieter_id
                WHERE t.vorgang_id=? ORDER BY CASE t.status WHEN 'Beauftragt' THEN 0 WHEN 'Angebot erhalten' THEN 1
                WHEN 'Rückfrage' THEN 2 WHEN 'Angefragt' THEN 3 WHEN 'Vorgemerkt' THEN 4 ELSE 5 END, a.firma""", (vid,))
    angebote = {}
    for o in q("""SELECT o.*, d.originalname FROM angebote o JOIN teilnahmen t ON t.id=o.teilnahme_id
                  LEFT JOIN dateien d ON d.id=o.datei_id WHERE t.vorgang_id=? ORDER BY o.eingang_am DESC, o.id DESC""", (vid,)):
        angebote.setdefault(o["teilnahme_id"], []).append(o)
    vorhandene = [t["anbieter_id"] for t in teil]
    alle_anbieter = q("SELECT id, firma, bereiche FROM anbieter ORDER BY firma")
    verfuegbar = [a for a in alle_anbieter if a["id"] not in vorhandene]
    # passende Anbieter (gleicher Bereich) nach oben
    if v["bereich"]:
        b = v["bereich"].lower()
        verfuegbar.sort(key=lambda a: (b not in (a["bereiche"] or "").lower(), a["firma"].lower()))
    dateien = q("""SELECT d.*, a.firma FROM dateien d LEFT JOIN teilnahmen t ON t.id=d.teilnahme_id
                   LEFT JOIN anbieter a ON a.id=t.anbieter_id WHERE d.vorgang_id=? ORDER BY d.hochgeladen_am DESC""", (vid,))
    erinnerungen = q("SELECT * FROM erinnerungen WHERE vorgang_id=? ORDER BY erledigt, datum", (vid,))
    verlauf = q("SELECT * FROM verlauf WHERE vorgang_id=? ORDER BY id DESC", (vid,))
    anschreiben = q("SELECT id,name FROM vorlagen WHERE typ='Anschreiben' ORDER BY name")
    dokumente = q("SELECT id,name FROM vorlagen WHERE typ='Dokument' ORDER BY name")
    ausw = auswertung(vid)
    vergleich = angebotsvergleich(vid, request.args.get("alle") == "1") if tab == "angebote" else None
    erf = erfuellung(vid) if tab == "bewertung" else None
    n_angebote = len(angebote)   # Anbieter mit mindestens einem Angebot
    return render_template("vorgang.html", v=v, tab=tab, vergleich=vergleich, erf=erf, n_angebote=n_angebote, schritt=naechster_schritt(v), phase=phase_index(v["status"]), anf=anf, teil=teil, angebote=angebote,
                           verfuegbar=verfuegbar, dateien=dateien, erinnerungen=erinnerungen, verlauf=verlauf,
                           anschreiben=anschreiben, dokumente=dokumente, ausw=ausw, bereiche=bereiche())


@app.post("/vorgang/<int:vid>/speichern")
def vorgang_speichern(vid):
    vorgang_or_404(vid)
    titel = f("titel")
    if not titel:
        flash("Titel darf nicht leer sein.")
        return redirect(url_for("vorgang", vid=vid))
    x("""UPDATE vorgaenge SET titel=?, bereich=?, prioritaet=?, budget=?, bedarf=?, spezifikation=?, notizen=?,
         angebotsfrist=?, entscheidung_bis=?, updated_at=? WHERE id=?""",
      (titel, f("bereich"), f("prioritaet", "Normal"), zahl("budget"), f("bedarf"), f("spezifikation"),
       f("notizen"), f("angebotsfrist"), f("entscheidung_bis"), jetzt(), vid))
    if not request.headers.get("X-Autosave"):
        flash("Gespeichert.")
    return fertig(url_for("vorgang", vid=vid))


@app.post("/vorgang/<int:vid>/status")
def vorgang_status(vid):
    v = vorgang_or_404(vid)
    status = (request.get_json(silent=True) or {}).get("status") or request.form.get("status")
    if status not in VORGANG_STATUS:
        abort(400)
    if status != v["status"]:
        x("UPDATE vorgaenge SET status=?, updated_at=? WHERE id=?", (status, jetzt(), vid))
        log(vid, f"Status: {v['status']} → {status}")
    if request.is_json:
        return jsonify(ok=True)
    return redirect(request.referrer or url_for("vorgang", vid=vid))


@app.post("/vorgang/<int:vid>/loeschen")
def vorgang_loeschen(vid):
    v = vorgang_or_404(vid)
    for d in q("SELECT speichername FROM dateien WHERE vorgang_id=?", (vid,)):
        try:
            os.remove(os.path.join(UPLOADS, d["speichername"]))
        except OSError:
            pass
    x("DELETE FROM vorgaenge WHERE id=?", (vid,))
    flash(f"Vorgang „{v['titel']}“ gelöscht.")
    return redirect(url_for("dashboard"))


@app.post("/vorgang/<int:vid>/duplizieren")
def vorgang_duplizieren(vid):
    v = vorgang_or_404(vid)
    nid = x("""INSERT INTO vorgaenge(titel,bereich,status,prioritaet,budget,bedarf,spezifikation,notizen,created_at,updated_at)
               VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (v["titel"] + " (Kopie)", v["bereich"], "Bedarf", v["prioritaet"], v["budget"], v["bedarf"],
             v["spezifikation"], v["notizen"], jetzt(), jetzt()))
    for a in q("SELECT * FROM anforderungen WHERE vorgang_id=?", (vid,)):
        x("INSERT INTO anforderungen(vorgang_id,text,prio,pos) VALUES(?,?,?,?)", (nid, a["text"], a["prio"], a["pos"]))
    for k in q("SELECT * FROM kriterien WHERE vorgang_id=?", (vid,)):
        x("INSERT INTO kriterien(vorgang_id,name,gewicht,typ,pos) VALUES(?,?,?,?,?)", (nid, k["name"], k["gewicht"], k["typ"], k["pos"]))
    log(nid, f"Kopiert aus „{v['titel']}“ (Anforderungen und Kriterien übernommen)")
    flash("Vorgang dupliziert – Anforderungen und Bewertungskriterien wurden übernommen.")
    return redirect(url_for("vorgang", vid=nid))


# ---------------------------------------------------------------- Anforderungen
@app.post("/vorgang/<int:vid>/anforderung")
def anforderung_neu(vid):
    vorgang_or_404(vid)
    texte = [t.strip(" -•\t") for t in (request.form.get("text") or "").splitlines() if t.strip(" -•\t")]
    for t in texte:
        x("INSERT INTO anforderungen(vorgang_id,text,prio) VALUES(?,?,?)", (vid, t, f("prio", "Muss")))
    touch(vid)
    return redirect(url_for("vorgang", vid=vid, focus="anf") + "#anforderungen")


@app.post("/anforderung/<int:aid>")
def anforderung_speichern(aid):
    a = q("SELECT * FROM anforderungen WHERE id=?", (aid,), one=True) or abort(404)
    if request.form.get("aktion") == "loeschen":
        x("DELETE FROM anforderungen WHERE id=?", (aid,))
    else:
        x("UPDATE anforderungen SET text=?, prio=? WHERE id=?", (f("text", a["text"]), f("prio", a["prio"]), aid))
    return fertig(url_for("vorgang", vid=a["vorgang_id"]) + "#anforderungen")


# ---------------------------------------------------------------- Teilnahmen (Anbieter je Vorgang)
@app.post("/vorgang/<int:vid>/anbieter")
def teilnahme_neu(vid):
    vorgang_or_404(vid)
    ids = request.form.getlist("anbieter_id")
    neu = f("neue_firma")
    if neu:
        ids.append(str(x("INSERT INTO anbieter(firma,email,ansprechpartner,bereiche,created_at) VALUES(?,?,?,?,?)",
                         (neu, f("neue_email"), f("neuer_ansprechpartner"),
                          q("SELECT bereich FROM vorgaenge WHERE id=?", (vid,), one=True)["bereich"], jetzt()))))
    for aid in ids:
        if not aid:
            continue
        try:
            x("INSERT INTO teilnahmen(vorgang_id,anbieter_id) VALUES(?,?)", (vid, int(aid)))
            firma = q("SELECT firma FROM anbieter WHERE id=?", (int(aid),), one=True)["firma"]
            log(vid, f"Anbieter hinzugefügt: {firma}")
        except sqlite3.IntegrityError:
            pass
    touch(vid)
    return redirect(url_for("vorgang", vid=vid, tab="anbieter"))


def teilnahme_or_404(tid):
    t = q("""SELECT t.*, a.firma, a.ansprechpartner, a.email FROM teilnahmen t JOIN anbieter a ON a.id=t.anbieter_id
             WHERE t.id=?""", (tid,), one=True)
    if not t:
        abort(404)
    return t


@app.post("/teilnahme/<int:tid>")
def teilnahme_speichern(tid):
    t = teilnahme_or_404(tid)
    status = f("status", t["status"])
    angefragt = f("angefragt_am")
    if status == "Angefragt" and not angefragt:
        angefragt = heute()
    x("UPDATE teilnahmen SET status=?, angefragt_am=?, nachfassen_am=?, notizen=? WHERE id=?",
      (status, angefragt, f("nachfassen_am"), f("notizen"), tid))
    if status != t["status"]:
        log(t["vorgang_id"], f"{t['firma']}: {t['status']} → {status}")
    touch(t["vorgang_id"])
    return fertig(url_for("vorgang", vid=t["vorgang_id"], tab="anbieter") + f"#t{tid}")


@app.post("/teilnahme/<int:tid>/entfernen")
def teilnahme_entfernen(tid):
    t = teilnahme_or_404(tid)
    x("DELETE FROM teilnahmen WHERE id=?", (tid,))
    log(t["vorgang_id"], f"Anbieter entfernt: {t['firma']}")
    return redirect(url_for("vorgang", vid=t["vorgang_id"], tab="anbieter"))


def datei_speichern(file, vid, tid=None, kategorie="Sonstiges"):
    if not file or not file.filename:
        return None
    ext = os.path.splitext(file.filename)[1][:10]
    name = uuid.uuid4().hex + ext
    pfad = os.path.join(UPLOADS, name)
    file.save(pfad)
    return x("""INSERT INTO dateien(vorgang_id,teilnahme_id,kategorie,originalname,speichername,groesse,hochgeladen_am)
                VALUES(?,?,?,?,?,?,?)""", (vid, tid, kategorie, file.filename, name, os.path.getsize(pfad), jetzt()))


@app.post("/teilnahme/<int:tid>/angebot")
def angebot_neu(tid):
    t = teilnahme_or_404(tid)
    did = datei_speichern(request.files.get("datei"), t["vorgang_id"], tid, "Angebot")
    x("""INSERT INTO angebote(teilnahme_id,bezeichnung,eingang_am,gueltig_bis,netto,lieferzeit,notizen,datei_id,created_at)
         VALUES(?,?,?,?,?,?,?,?,?)""",
      (tid, f("bezeichnung"), f("eingang_am", heute()), f("gueltig_bis"), zahl("netto"), f("lieferzeit"),
       f("notizen"), did, jetzt()))
    if t["status"] in ("Vorgemerkt", "Angefragt", "Rückfrage"):
        x("UPDATE teilnahmen SET status='Angebot erhalten' WHERE id=?", (tid,))
    netto = zahl("netto")
    log(t["vorgang_id"], f"Angebot von {t['firma']} erfasst" + (f" ({fmt_eur(netto)} netto)" if netto is not None else ""))
    touch(t["vorgang_id"])
    return redirect(url_for("vorgang", vid=t["vorgang_id"], tab="anbieter") + f"#t{tid}")


@app.post("/angebot/<int:oid>")
def angebot_speichern(oid):
    o = q("""SELECT o.*, t.vorgang_id, t.status AS t_status, a.firma FROM angebote o JOIN teilnahmen t ON t.id=o.teilnahme_id
             JOIN anbieter a ON a.id=t.anbieter_id WHERE o.id=?""", (oid,), one=True) or abort(404)
    did = datei_speichern(request.files.get("datei"), o["vorgang_id"], o["teilnahme_id"], "Angebot") or o["datei_id"]
    netto = zahl("netto")
    x("""UPDATE angebote SET bezeichnung=?, eingang_am=?, gueltig_bis=?, netto=?, lieferzeit=?, notizen=?, datei_id=? WHERE id=?""",
      (f("bezeichnung"), f("eingang_am", o["eingang_am"]), f("gueltig_bis"), netto, f("lieferzeit"), f("notizen"), did, oid))
    if o["t_status"] in ("Vorgemerkt", "Angefragt", "Rückfrage"):
        x("UPDATE teilnahmen SET status='Angebot erhalten' WHERE id=?", (o["teilnahme_id"],))
    aenderung = ""
    if netto != o["netto"]:
        aenderung = f" – Preis {fmt_eur(o['netto']) or 'leer'} → {fmt_eur(netto) or 'leer'}"
    log(o["vorgang_id"], f"Angebot von {o['firma']} geändert{aenderung}")
    touch(o["vorgang_id"])
    flash("Angebot gespeichert.")
    zurueck = request.form.get("zurueck") if request.form.get("zurueck") in ("anbieter", "angebote") else "anbieter"
    return redirect(url_for("vorgang", vid=o["vorgang_id"], tab=zurueck) + f"#t{o['teilnahme_id']}")


def angebotsvergleich(vid, alle_versionen=False):
    """Je Anbieter das aktuelle Angebot mit Kennzahlen – sortiert nach Preis."""
    v = q("SELECT * FROM vorgaenge WHERE id=?", (vid,), one=True)
    ausw = auswertung(vid)
    teil = q("""SELECT t.*, a.firma, a.email FROM teilnahmen t JOIN anbieter a ON a.id=t.anbieter_id
                WHERE t.vorgang_id=?""", (vid,))
    zeilen, ausstehend = [], []
    for t in teil:
        offs = q("""SELECT o.*, d.originalname FROM angebote o LEFT JOIN dateien d ON d.id=o.datei_id
                    WHERE o.teilnahme_id=? ORDER BY o.eingang_am DESC, o.id DESC""", (t["id"],))
        if not offs:
            if t["status"] in ("Vorgemerkt", "Angefragt", "Rückfrage"):
                ausstehend.append(t)
            continue
        o = offs[0]
        zeilen.append(dict(t=t, o=o, versionen=offs, aktiv=t["status"] not in ("Abgesagt", "Nicht berücksichtigt"),
                           score=ausw["gesamt"].get(t["id"], {}).get("score"), rang=ausw["rang"].get(t["id"])))
    preise = [z["o"]["netto"] for z in zeilen if z["o"]["netto"] and z["aktiv"]]
    minp, maxp = (min(preise), max(preise)) if preise else (None, None)
    for z in zeilen:
        n = z["o"]["netto"]
        z["brutto"] = round(n * 1.19, 2) if n else None
        z["diff"] = (n - minp) if (n and minp) else None
        z["diff_pct"] = ((n - minp) / minp * 100) if (n and minp) else None
        z["budget_diff"] = (n - v["budget"]) if (n and v["budget"]) else None
        z["balken"] = (n / maxp * 100) if (n and maxp) else 0
        z["guenstigste"] = bool(n and n == minp and z["aktiv"])
    zeilen.sort(key=lambda z: (not z["aktiv"], z["o"]["netto"] is None, z["o"]["netto"] or 0))
    erf = erfuellung(vid)
    for z in zeilen:
        z["erf"] = erf["summe"].get(z["t"]["id"])
    return dict(zeilen=zeilen, ausstehend=ausstehend, minp=minp, maxp=maxp, n=len(zeilen), hat_anforderungen=bool(erf["anf"]),
                schnitt=(sum(preise) / len(preise)) if preise else None, budget=v["budget"], alle=alle_versionen,
                hat_bewertung=bool(ausw["krit"]))


@app.post("/angebot/<int:oid>/loeschen")
def angebot_loeschen(oid):
    o = q("SELECT o.*, t.vorgang_id FROM angebote o JOIN teilnahmen t ON t.id=o.teilnahme_id WHERE o.id=?", (oid,), one=True) or abort(404)
    x("DELETE FROM angebote WHERE id=?", (oid,))
    return redirect(url_for("vorgang", vid=o["vorgang_id"], tab="anbieter"))


# ---------------------------------------------------------------- Bewertung
def letzter_preis(tid):
    r = q("SELECT netto FROM angebote WHERE teilnahme_id=? AND netto IS NOT NULL ORDER BY eingang_am DESC, id DESC LIMIT 1",
          (tid,), one=True)
    return r["netto"] if r else None


ERFUELLUNG_WERTE = {"ja": 1.0, "teilweise": 0.5, "nein": 0.0}
PRIO_GEWICHT = {"Muss": 3, "Soll": 2, "Kann": 1}


def erfuellung(vid):
    """Anforderungserfüllung je Anbieter: Matrix + Zusammenfassung (Muss-Verstöße, Erfüllungsgrad)."""
    anf = q("SELECT * FROM anforderungen WHERE vorgang_id=? ORDER BY CASE prio WHEN 'Muss' THEN 0 WHEN 'Soll' THEN 1 ELSE 2 END, pos, id", (vid,))
    teil = q("""SELECT t.*, a.firma FROM teilnahmen t JOIN anbieter a ON a.id=t.anbieter_id
                WHERE t.vorgang_id=? AND t.status NOT IN ('Abgesagt','Vorgemerkt') ORDER BY a.firma""", (vid,))
    werte = {(r["anforderung_id"], r["teilnahme_id"]): r for r in
             q("SELECT e.* FROM erfuellung e JOIN anforderungen a ON a.id=e.anforderung_id WHERE a.vorgang_id=?", (vid,))}
    summe = {}
    for t in teil:
        s = dict(offen=0, muss_n=0, muss_ok=0, muss_nein=[], muss_teil=[], soll_n=0, soll_ok=0, kann_n=0, kann_ok=0)
        punkte = gew = 0.0
        for a in anf:
            w = werte.get((a["id"], t["id"]))
            key = a["prio"].lower()
            s[key + "_n"] += 1
            if not w:
                s["offen"] += 1
                continue
            if w["wert"] == "ja":
                s[key + "_ok"] += 1
            if a["prio"] == "Muss" and w["wert"] == "nein":
                s["muss_nein"].append(a["text"])
            if a["prio"] == "Muss" and w["wert"] == "teilweise":
                s["muss_teil"].append(a["text"])
            g = PRIO_GEWICHT.get(a["prio"], 1)
            punkte += g * ERFUELLUNG_WERTE.get(w["wert"], 0)
            gew += g
        s["grad"] = round(100 * punkte / gew) if gew else None
        s["vollst"] = s["offen"] == 0 and bool(anf)
        s["ausschluss"] = bool(s["muss_nein"])
        summe[t["id"]] = s
    return dict(anf=anf, teil=teil, werte=werte, summe=summe)


def auswertung(vid):
    teil = q("""SELECT t.*, a.firma FROM teilnahmen t JOIN anbieter a ON a.id=t.anbieter_id
                WHERE t.vorgang_id=? AND t.status NOT IN ('Abgesagt','Vorgemerkt') ORDER BY a.firma""", (vid,))
    erf = erfuellung(vid)["summe"]
    krit = q("SELECT * FROM kriterien WHERE vorgang_id=? ORDER BY pos, id", (vid,))
    preise = {t["id"]: letzter_preis(t["id"]) for t in teil}
    gueltig = [p for p in preise.values() if p]
    minp = min(gueltig) if gueltig else None
    pts = {(r["kriterium_id"], r["teilnahme_id"]): r["punkte"] for r in
           q("SELECT b.* FROM bewertungen b JOIN kriterien k ON k.id=b.kriterium_id WHERE k.vorgang_id=?", (vid,))}
    summe_gew = sum(k["gewicht"] or 0 for k in krit) or 1
    zellen, gesamt = {}, {}
    for t in teil:
        s = w = 0
        fehlt = False
        for k in krit:
            if k["typ"] == "preis":
                p = preise.get(t["id"])
                wert = round(10 * minp / p, 1) if (p and minp) else None
            elif k["typ"] == "anforderungen":
                g = erf.get(t["id"], {}).get("grad")
                wert = round(g / 10, 1) if g is not None else None
            else:
                wert = pts.get((k["id"], t["id"]))
            zellen[(k["id"], t["id"])] = wert
            if wert is None:
                fehlt = True
                continue
            s += (k["gewicht"] or 0) * wert
            w += k["gewicht"] or 0
        gesamt[t["id"]] = dict(score=round(s / w, 2) if w else None, vollst=not fehlt)
    rang = sorted([t["id"] for t in teil if gesamt[t["id"]]["score"] is not None],
                  key=lambda i: -gesamt[i]["score"])
    return dict(teil=teil, krit=krit, preise=preise, minp=minp, zellen=zellen, gesamt=gesamt,
                rang={tid: i + 1 for i, tid in enumerate(rang)}, summe_gew=summe_gew, erf=erf)


@app.post("/vorgang/<int:vid>/kriterium")
def kriterium_neu(vid):
    vorgang_or_404(vid)
    if request.form.get("vorschlag"):
        for name, gew, typ in [("Preis", 40, "preis"), ("Erfüllung der Anforderungen", 30, "anforderungen"),
                               ("Service / Wartung", 15, "manuell"), ("Referenzen / Erfahrung", 15, "manuell")]:
            x("INSERT INTO kriterien(vorgang_id,name,gewicht,typ) VALUES(?,?,?,?)", (vid, name, gew, typ))
    elif f("name"):
        x("INSERT INTO kriterien(vorgang_id,name,gewicht,typ) VALUES(?,?,?,?)",
          (vid, f("name"), zahl("gewicht") or 1, f("typ", "manuell")))
    return redirect(url_for("vorgang", vid=vid, tab="bewertung"))


@app.post("/kriterium/<int:kid>")
def kriterium_speichern(kid):
    k = q("SELECT * FROM kriterien WHERE id=?", (kid,), one=True) or abort(404)
    if request.form.get("aktion") == "loeschen":
        x("DELETE FROM kriterien WHERE id=?", (kid,))
    else:
        x("UPDATE kriterien SET name=?, gewicht=?, typ=? WHERE id=?",
          (f("name", k["name"]), zahl("gewicht") if zahl("gewicht") is not None else k["gewicht"], f("typ", k["typ"]), kid))
    return fertig(url_for("vorgang", vid=k["vorgang_id"], tab="bewertung"))


@app.post("/erfuellung")
def erfuellung_setzen():
    d = request.get_json(silent=True) or request.form
    aid, tid, wert = int(d.get("anforderung_id")), int(d.get("teilnahme_id")), d.get("wert") or ""
    a = q("SELECT * FROM anforderungen WHERE id=?", (aid,), one=True) or abort(404)
    t = q("SELECT * FROM teilnahmen WHERE id=? AND vorgang_id=?", (tid, a["vorgang_id"]), one=True) or abort(404)
    if wert in ERFUELLUNG_WERTE:
        x("""INSERT INTO erfuellung(anforderung_id,teilnahme_id,wert,notiz) VALUES(?,?,?,?)
             ON CONFLICT(anforderung_id,teilnahme_id) DO UPDATE SET wert=excluded.wert,
             notiz=COALESCE(excluded.notiz, erfuellung.notiz)""", (aid, tid, wert, d.get("notiz")))
    elif wert == "":
        x("DELETE FROM erfuellung WHERE anforderung_id=? AND teilnahme_id=?", (aid, tid))
    else:
        abort(400)
    touch(a["vorgang_id"])
    s_ = erfuellung(a["vorgang_id"])["summe"].get(tid, {})
    if request.is_json:
        return jsonify(ok=True, summe=dict(grad=s_.get("grad"), ausschluss=s_.get("ausschluss"), offen=s_.get("offen"),
                                           muss_ok=s_.get("muss_ok"), muss_n=s_.get("muss_n")))
    return redirect(url_for("vorgang", vid=a["vorgang_id"], tab="bewertung"))


@app.post("/vorgang/<int:vid>/bewertung")
def bewertung_speichern(vid):
    vorgang_or_404(vid)
    for key, val in request.form.items():
        m = re.fullmatch(r"p_(\d+)_(\d+)", key)
        if not m:
            continue
        kid, tid = int(m.group(1)), int(m.group(2))
        val = val.strip().replace(",", ".")
        if val == "":
            x("DELETE FROM bewertungen WHERE kriterium_id=? AND teilnahme_id=?", (kid, tid))
        else:
            try:
                p = max(0.0, min(10.0, float(val)))
            except ValueError:
                continue
            x("INSERT OR REPLACE INTO bewertungen(kriterium_id,teilnahme_id,punkte) VALUES(?,?,?)", (kid, tid, p))
    touch(vid)
    flash("Bewertung gespeichert.")
    return redirect(url_for("vorgang", vid=vid, tab="bewertung"))


# ---------------------------------------------------------------- Dateien
@app.post("/vorgang/<int:vid>/datei")
def datei_neu(vid):
    vorgang_or_404(vid)
    tid = request.form.get("teilnahme_id") or None
    n = 0
    for file in request.files.getlist("datei"):
        if datei_speichern(file, vid, int(tid) if tid else None, f("kategorie", "Sonstiges")):
            n += 1
            log(vid, f"Datei hochgeladen: {file.filename}")
    touch(vid)
    return redirect(url_for("vorgang", vid=vid, tab="dateien"))


@app.route("/datei/<int:did>")
def datei(did):
    d = q("SELECT * FROM dateien WHERE id=?", (did,), one=True) or abort(404)
    return send_from_directory(UPLOADS, d["speichername"], download_name=d["originalname"],
                               as_attachment=request.args.get("download") == "1")


@app.post("/datei/<int:did>/loeschen")
def datei_loeschen(did):
    d = q("SELECT * FROM dateien WHERE id=?", (did,), one=True) or abort(404)
    try:
        os.remove(os.path.join(UPLOADS, d["speichername"]))
    except OSError:
        pass
    x("DELETE FROM dateien WHERE id=?", (did,))
    return redirect(url_for("vorgang", vid=d["vorgang_id"], tab="dateien"))


# ---------------------------------------------------------------- Vorlagen / Anschreiben
def anforderungen_text(vid):
    anf = q("SELECT * FROM anforderungen WHERE vorgang_id=? ORDER BY pos, id", (vid,))
    out = []
    for prio in PRIOS:
        items = [a for a in anf if a["prio"] == prio]
        if items:
            if out:
                out.append("")
            out.append(f"{prio}-Anforderungen:")
            out += [f"  • {a['text']}" for a in items]
    return "\n".join(out)


def vorlage_rendern(inhalt, v, t=None):
    werte = {
        "vorgang": v["titel"], "bereich": v["bereich"] or "", "bedarf": v["bedarf"] or "",
        "spezifikation": v["spezifikation"] or "", "anforderungen": anforderungen_text(v["id"]),
        "frist": fmt_datum(v["angebotsfrist"]) or "[Frist eintragen]", "datum": fmt_datum(heute()),
        "budget": fmt_eur(v["budget"]),
        "firma": "", "ansprechpartner": "", "email": "", "angefragt_am": "",
        "anrede": "Sehr geehrte Damen und Herren,", "angebot_netto": "",
    }
    if t:
        werte.update(firma=t["firma"], ansprechpartner=t["ansprechpartner"] or "", email=t["email"] or "",
                     angefragt_am=fmt_datum(t["angefragt_am"]) or "kürzlich",
                     angebot_netto=fmt_eur(letzter_preis(t["id"])) or "–")
        if t["ansprechpartner"]:
            werte["anrede"] = f"Guten Tag {t['ansprechpartner']},"
    txt = re.sub(r"\{\{\s*(\w+)\s*\}\}", lambda m: str(werte.get(m.group(1), m.group(0))), inhalt or "")
    # Überschriften ohne Inhalt (z. B. „Leistungsbeschreibung:“ bei leerer Spezifikation) entfernen
    txt = re.sub(r"(?m)^[^\n:]{1,60}:[ \t]*\n(?=[ \t]*(\n|$))", "", txt.rstrip() + "\n")
    txt = re.sub(r"\n{3,}", "\n\n", txt).strip() + "\n"
    betreff = ""
    if txt.lower().startswith("betreff:"):
        erste, _, rest = txt.partition("\n")
        betreff = erste[8:].strip()
        txt = rest.lstrip("\n")
    return betreff, txt


@app.route("/teilnahme/<int:tid>/anschreiben")
def anschreiben(tid):
    t = teilnahme_or_404(tid)
    v = vorgang_or_404(t["vorgang_id"])
    vorlagen_ = q("SELECT * FROM vorlagen WHERE typ='Anschreiben' ORDER BY name")
    passend = {"Vorgemerkt": "Angebotsanfrage", "Angefragt": "Nachfassen", "Rückfrage": "Nachfassen",
               "Nicht berücksichtigt": "Absage", "Beauftragt": "Auftragserteilung"}.get(t["status"], "Angebotsanfrage")
    default = next((v_["id"] for v_ in vorlagen_ if v_["name"] == passend), vorlagen_[0]["id"] if vorlagen_ else None)
    vid_sel = request.args.get("vorlage", type=int) or default
    vl = next((x_ for x_ in vorlagen_ if x_["id"] == vid_sel), None)
    betreff, text = vorlage_rendern(vl["inhalt"], v, t) if vl else ("", "")
    nachfassen = (dt.date.today() + dt.timedelta(days=7)).isoformat()
    if v["angebotsfrist"]:
        nachfassen = min(nachfassen, v["angebotsfrist"]) if v["angebotsfrist"] > heute() else nachfassen
    return render_template("anschreiben.html", t=t, v=v, vorlagen=vorlagen_, vl=vl, betreff=betreff,
                           text=text, nachfassen=nachfassen)


@app.post("/teilnahme/<int:tid>/versendet")
def als_versendet(tid):
    t = teilnahme_or_404(tid)
    vorlage = f("vorlage_name", "Anschreiben")
    neuer_status = {"Absage": "Nicht berücksichtigt", "Auftragserteilung": "Beauftragt"}.get(vorlage)
    if neuer_status:
        x("UPDATE teilnahmen SET status=? WHERE id=?", (neuer_status, tid))
    elif t["status"] in ("Vorgemerkt", "Angefragt", "Rückfrage"):
        x("UPDATE teilnahmen SET status='Angefragt', angefragt_am=COALESCE(angefragt_am, ?), nachfassen_am=? WHERE id=?",
          (heute(), f("nachfassen_am"), tid))
    log(t["vorgang_id"], f"„{vorlage}“ an {t['firma']} versendet")
    v = vorgang_or_404(t["vorgang_id"])
    if vorlage == "Angebotsanfrage" and v["status"] in ("Bedarf", "Spezifikation"):
        x("UPDATE vorgaenge SET status='Angefragt' WHERE id=?", (v["id"],))
        log(v["id"], f"Status: {v['status']} → Angefragt")
    touch(t["vorgang_id"])
    flash(f"Als versendet markiert: {t['firma']}")
    return redirect(url_for("vorgang", vid=t["vorgang_id"], tab="anbieter") + f"#t{tid}")


@app.route("/vorgang/<int:vid>/dokument/<int:vlid>")
def dokument(vid, vlid):
    v = vorgang_or_404(vid)
    vl = q("SELECT * FROM vorlagen WHERE id=?", (vlid,), one=True) or abort(404)
    _, text = vorlage_rendern(vl["inhalt"], v)
    return render_template("druck.html", titel=f"{vl['name']} – {v['titel']}", text=text)


@app.route("/vorgang/<int:vid>/vergleich")
def vergleich_druck(vid):
    v = vorgang_or_404(vid)
    return render_template("vergleich_druck.html", v=v, ausw=auswertung(vid), vergleich=angebotsvergleich(vid), erf=erfuellung(vid))


@app.route("/vorlagen")
def vorlagen():
    return render_template("vorlagen.html", vorlagen=q("SELECT * FROM vorlagen ORDER BY typ, name"))


@app.route("/vorlage/neu", methods=["GET", "POST"])
@app.route("/vorlage/<int:vlid>", methods=["GET", "POST"])
def vorlage(vlid=None):
    vl = q("SELECT * FROM vorlagen WHERE id=?", (vlid,), one=True) if vlid else None
    if vlid and not vl:
        abort(404)
    if request.method == "POST":
        if request.form.get("aktion") == "loeschen" and vlid:
            x("DELETE FROM vorlagen WHERE id=?", (vlid,))
            flash("Vorlage gelöscht.")
            return redirect(url_for("vorlagen"))
        daten = (f("name", "Neue Vorlage"), f("typ", "Anschreiben"), request.form.get("inhalt", ""))
        if vlid:
            x("UPDATE vorlagen SET name=?, typ=?, inhalt=? WHERE id=?", daten + (vlid,))
        else:
            vlid = x("INSERT INTO vorlagen(name,typ,inhalt) VALUES(?,?,?)", daten)
        flash("Vorlage gespeichert.")
        return redirect(url_for("vorlage", vlid=vlid))
    return render_template("vorlage.html", vl=vl)


# ---------------------------------------------------------------- Anbieter
@app.route("/anbieter")
def anbieter_liste():
    such = request.args.get("q", "").strip()
    sql = """SELECT a.*, (SELECT COUNT(*) FROM teilnahmen t WHERE t.anbieter_id=a.id) AS n_vorgaenge,
             (SELECT COUNT(*) FROM teilnahmen t WHERE t.anbieter_id=a.id AND t.status='Beauftragt') AS n_auftraege
             FROM anbieter a"""
    args = []
    if such:
        sql += " WHERE a.firma LIKE ? OR a.bereiche LIKE ? OR a.ansprechpartner LIKE ? OR a.notizen LIKE ?"
        args = [f"%{such}%"] * 4
    return render_template("anbieter_liste.html", anbieter=q(sql + " ORDER BY a.firma", args), such=such)


@app.route("/anbieter/neu", methods=["GET", "POST"])
@app.route("/anbieter/<int:aid>", methods=["GET", "POST"])
def anbieter(aid=None):
    a = q("SELECT * FROM anbieter WHERE id=?", (aid,), one=True) if aid else None
    if aid and not a:
        abort(404)
    if request.method == "POST":
        if request.form.get("aktion") == "loeschen" and aid:
            x("DELETE FROM anbieter WHERE id=?", (aid,))
            flash("Anbieter gelöscht.")
            return redirect(url_for("anbieter_liste"))
        if not f("firma"):
            flash("Bitte Firmennamen angeben.")
            return redirect(request.url)
        felder = [f(k) for k in ("firma", "ansprechpartner", "email", "telefon", "adresse", "website", "bereiche", "notizen")]
        if aid:
            x("""UPDATE anbieter SET firma=?, ansprechpartner=?, email=?, telefon=?, adresse=?, website=?, bereiche=?, notizen=?
                 WHERE id=?""", felder + [aid])
        else:
            aid = x("""INSERT INTO anbieter(firma,ansprechpartner,email,telefon,adresse,website,bereiche,notizen,created_at)
                       VALUES(?,?,?,?,?,?,?,?,?)""", felder + [jetzt()])
        flash("Anbieter gespeichert.")
        return redirect(url_for("anbieter", aid=aid))
    teil = []
    if aid:
        teil = q("""SELECT t.*, v.titel, v.status AS v_status, v.bereich,
                    (SELECT netto FROM angebote o WHERE o.teilnahme_id=t.id AND netto IS NOT NULL ORDER BY eingang_am DESC, id DESC LIMIT 1) AS preis
                    FROM teilnahmen t JOIN vorgaenge v ON v.id=t.vorgang_id WHERE t.anbieter_id=? ORDER BY v.updated_at DESC""", (aid,))
    return render_template("anbieter.html", a=a, teil=teil, bereiche=bereiche())


# ---------------------------------------------------------------- Anbieter-Import / -Export
IMPORT_FELDER = [
    ("firma", "Firma", ["firma", "firmenname", "unternehmen", "company", "lieferant", "anbieter", "hersteller", "organisation", "name"]),
    ("ansprechpartner", "Ansprechpartner", ["ansprechpartner", "ansprechperson", "kontaktperson", "kontakt", "contact", "person"]),
    ("email", "E-Mail", ["email", "mail", "emailadresse", "mailadresse"]),
    ("telefon", "Telefon", ["telefon", "telefonnummer", "tel", "phone", "mobil", "handy", "rufnummer"]),
    ("website", "Website", ["website", "webseite", "homepage", "url", "web", "internet"]),
    ("adresse", "Adresse", ["adresse", "anschrift", "address", "strasse", "straße"]),
    ("bereiche", "Bereiche", ["bereiche", "bereich", "kategorie", "kategorien", "gewerk", "gewerke", "branche", "leistungen", "tags"]),
    ("notizen", "Notizen", ["notizen", "notiz", "bemerkung", "bemerkungen", "kommentar", "hinweis", "info"]),
]
CSV_KOPF = [lbl for _, lbl, _ in IMPORT_FELDER]


def _norm_kopf(s):
    return re.sub(r"[^a-z0-9äöüß]", "", (s or "").lower())


def _norm_firma(s):
    return re.sub(r"\s+", " ", (s or "").lower()).strip()


def tabelle_lesen(file):
    """Liest CSV/TXT/XLSX und gibt (kopf, zeilen) zurück."""
    name = (file.filename or "").lower()
    raw = file.read()
    if name.endswith((".xlsx", ".xlsm")):
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        ws = wb.worksheets[0]
        def zelle(c):
            if c is None:
                return ""
            if isinstance(c, float) and c.is_integer():
                c = int(c)
            return str(c).strip()
        rows = [[zelle(c) for c in r] for r in ws.iter_rows(values_only=True)]
    elif name.endswith(".xls"):
        raise ValueError("Das alte Excel-Format .xls wird nicht unterstützt – bitte in Excel als .xlsx oder .csv speichern.")
    else:
        text = None
        for enc in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        probe = text[:8000]
        try:
            dialekt = csv.Sniffer().sniff(probe, delimiters=";,\t|")
        except csv.Error:
            dialekt = csv.excel
            dialekt.delimiter = ";" if probe.count(";") >= probe.count(",") else ","
        rows = [[c.strip() for c in r] for r in csv.reader(io.StringIO(text), dialekt)]
    rows = [r for r in rows if any(c for c in r)]
    if len(rows) < 2:
        raise ValueError("Die Datei enthält keine Datenzeilen (erste Zeile = Spaltenüberschriften).")
    kopf = [k or f"Spalte {i + 1}" for i, k in enumerate(rows[0])]
    breite = max(len(r) for r in rows)
    kopf += [f"Spalte {i + 1}" for i in range(len(kopf), breite)]
    zeilen = [r + [""] * (breite - len(r)) for r in rows[1:]]
    return kopf, zeilen


def auto_zuordnung(kopf):
    norm = [_norm_kopf(k) for k in kopf]
    zuo, belegt = {}, set()
    for durchgang in ("exakt", "enthaelt"):
        for feld, _, syn in IMPORT_FELDER:
            if feld in zuo:
                continue
            for i, k in enumerate(norm):
                if i in belegt or not k:
                    continue
                treffer = k in syn if durchgang == "exakt" else any(sy in k for sy in syn if len(sy) > 3)
                if treffer:
                    zuo[feld] = i
                    belegt.add(i)
                    break
    return zuo


def import_laden(token):
    if not re.fullmatch(r"[a-f0-9]{32}", token):
        abort(404)
    pfad = os.path.join(TMP, f"import-{token}.json")
    if not os.path.exists(pfad):
        flash("Import abgelaufen – bitte Datei erneut hochladen.")
        return None
    with open(pfad, encoding="utf-8") as fh:
        return json.load(fh)


def import_vorschau(daten, zuo):
    vorhanden = q("SELECT id, firma, email FROM anbieter")
    nach_firma = {_norm_firma(a["firma"]): a for a in vorhanden}
    nach_mail = {(a["email"] or "").lower(): a for a in vorhanden if a["email"]}
    gesehen = set()
    out = []
    for z in daten["zeilen"]:
        rec = {feld: (z[i].strip() if i is not None and i < len(z) else "") for feld, i in zuo.items()}
        for feld, _, _ in IMPORT_FELDER:
            rec.setdefault(feld, "")
        if rec["email"]:
            rec["email"] = rec["email"].replace("mailto:", "").strip()
        key = _norm_firma(rec["firma"])
        if not key:
            status, ziel = "fehler", None
        elif key in gesehen:
            status, ziel = "doppelt", None
        else:
            ziel = nach_firma.get(key) or (nach_mail.get(rec["email"].lower()) if rec["email"] else None)
            status = "vorhanden" if ziel else "neu"
            gesehen.add(key)
        out.append(dict(rec=rec, status=status, ziel=ziel))
    return out


@app.route("/anbieter/import", methods=["GET", "POST"])
def anbieter_import():
    if request.method == "POST":
        file = request.files.get("datei")
        if not file or not file.filename:
            flash("Bitte eine Datei auswählen.")
            return redirect(url_for("anbieter_import"))
        try:
            kopf, zeilen = tabelle_lesen(file)
        except Exception as e:  # noqa
            flash(f"Datei konnte nicht gelesen werden: {e}")
            return redirect(url_for("anbieter_import"))
        # alte Import-Reste aufräumen
        for alt in os.listdir(TMP):
            pf = os.path.join(TMP, alt)
            if alt.startswith("import-") and dt.datetime.now().timestamp() - os.path.getmtime(pf) > 86400:
                os.remove(pf)
        token = uuid.uuid4().hex
        with open(os.path.join(TMP, f"import-{token}.json"), "w", encoding="utf-8") as fh:
            json.dump(dict(datei=file.filename, kopf=kopf, zeilen=zeilen), fh, ensure_ascii=False)
        return redirect(url_for("anbieter_import_zuordnung", token=token))
    try:
        with open(os.path.join(RES, "static", "ki-anleitung-anbieter.md"), encoding="utf-8") as fh:
            anleitung = fh.read()
    except OSError:
        anleitung = ""
    return render_template("anbieter_import.html", felder=IMPORT_FELDER, anleitung=anleitung)


@app.route("/anbieter/import/<token>", methods=["GET", "POST"])
def anbieter_import_zuordnung(token):
    daten = import_laden(token)
    if daten is None:
        return redirect(url_for("anbieter_import"))
    quelle = request.form if request.method == "POST" else request.args
    if any(f"z_{feld}" in quelle for feld, _, _ in IMPORT_FELDER):
        zuo = {}
        for feld, _, _ in IMPORT_FELDER:
            v = quelle.get(f"z_{feld}", "")
            if v.isdigit():
                zuo[feld] = int(v)
    else:
        zuo = auto_zuordnung(daten["kopf"])
    modus = quelle.get("modus", "ergaenzen")
    vorschau = import_vorschau(daten, zuo)

    if request.method == "POST":
        if "firma" not in zuo:
            flash("Bitte eine Spalte für „Firma“ zuordnen.")
            return redirect(url_for("anbieter_import_zuordnung", token=token, **{f"z_{k}": v for k, v in zuo.items()}, modus=modus))
        neu = akt = ueb = 0
        for z in vorschau:
            r = z["rec"]
            if z["status"] in ("fehler", "doppelt"):
                ueb += 1
                continue
            if z["status"] == "neu":
                x("""INSERT INTO anbieter(firma,ansprechpartner,email,telefon,adresse,website,bereiche,notizen,created_at)
                     VALUES(?,?,?,?,?,?,?,?,?)""",
                  [r["firma"], r["ansprechpartner"] or None, r["email"] or None, r["telefon"] or None, r["adresse"] or None,
                   r["website"] or None, r["bereiche"] or None, r["notizen"] or None, jetzt()])
                neu += 1
                continue
            if modus == "ueberspringen":
                ueb += 1
                continue
            alt = q("SELECT * FROM anbieter WHERE id=?", (z["ziel"]["id"],), one=True)
            werte = {}
            for feld in ("ansprechpartner", "email", "telefon", "adresse", "website", "notizen"):
                if r[feld] and (modus == "ersetzen" or not alt[feld]):
                    werte[feld] = r[feld]
            if r["bereiche"]:
                b_alt = [b.strip() for b in re.split(r"[,;]", alt["bereiche"] or "") if b.strip()]
                b_neu = [b.strip() for b in re.split(r"[,;]", r["bereiche"]) if b.strip()]
                merged = b_alt + [b for b in b_neu if b.lower() not in {a.lower() for a in b_alt}]
                if merged != b_alt:
                    werte["bereiche"] = ", ".join(merged)
            if werte:
                x(f"UPDATE anbieter SET {', '.join(k + '=?' for k in werte)} WHERE id=?", list(werte.values()) + [alt["id"]])
                akt += 1
            else:
                ueb += 1
        try:
            os.remove(os.path.join(TMP, f"import-{token}.json"))
        except OSError:
            pass
        flash(f"Import fertig: {neu} neu, {akt} aktualisiert, {ueb} übersprungen.")
        return redirect(url_for("anbieter_liste"))

    zaehler = {k: sum(1 for z in vorschau if z["status"] == k) for k in ("neu", "vorhanden", "doppelt", "fehler")}
    return render_template("anbieter_import_zuordnung.html", token=token, daten=daten, zuo=zuo, felder=IMPORT_FELDER,
                           vorschau=vorschau, zaehler=zaehler, modus=modus)


def _csv_antwort(zeilen, name):
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
    w.writerow(CSV_KOPF)
    w.writerows(zeilen)
    return Response("\ufeff" + buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={name}"})


@app.route("/anbieter/export.csv")
def anbieter_export():
    rows = q("SELECT * FROM anbieter ORDER BY firma")
    return _csv_antwort([[r[f] or "" for f, _, _ in IMPORT_FELDER] for r in rows],
                        f"anbieter-{dt.date.today().isoformat()}.csv")


@app.route("/anbieter/vorlage.csv")
def anbieter_vorlage():
    return _csv_antwort([["Beispiel Elektro GmbH", "Max Muster", "info@beispiel.de", "+49 89 123456",
                          "www.beispiel.de", "Musterstr. 1, 80331 München", "Ladeinfrastruktur, Elektro", "Rahmenvertrag bis 2027"]],
                        "anbieter-vorlage.csv")


# ---------------------------------------------------------------- Fristen & Erinnerungen
@app.route("/fristen")
def fristen_seite():
    alle = fristen()
    t = heute()
    woche = (dt.date.today() + dt.timedelta(days=7)).isoformat()
    gruppen = [
        ("Überfällig", [i for i in alle if i["datum"] < t]),
        ("Heute", [i for i in alle if i["datum"] == t]),
        ("Nächste 7 Tage", [i for i in alle if t < i["datum"] <= woche]),
        ("Später", [i for i in alle if i["datum"] > woche]),
    ]
    erledigt = q("""SELECT e.*, v.titel FROM erinnerungen e LEFT JOIN vorgaenge v ON v.id=e.vorgang_id
                    WHERE e.erledigt=1 ORDER BY e.datum DESC LIMIT 20""")
    vorgaenge = q(f"SELECT id,titel FROM vorgaenge WHERE status IN ({','.join('?' * len(AKTIV))}) ORDER BY titel", AKTIV)
    return render_template("fristen.html", gruppen=gruppen, erledigt=erledigt, vorgaenge=vorgaenge)


@app.post("/erinnerung")
def erinnerung_neu():
    vid = request.form.get("vorgang_id", type=int)
    if f("datum") and f("text"):
        x("INSERT INTO erinnerungen(vorgang_id,datum,text) VALUES(?,?,?)", (vid, f("datum"), f("text")))
        if vid:
            log(vid, f"Erinnerung angelegt: {f('text')} ({fmt_datum(f('datum'))})")
    return redirect(request.referrer or url_for("fristen_seite"))


@app.post("/erinnerung/<int:eid>")
def erinnerung_aendern(eid):
    e = q("SELECT * FROM erinnerungen WHERE id=?", (eid,), one=True) or abort(404)
    aktion = request.form.get("aktion")
    if aktion == "loeschen":
        x("DELETE FROM erinnerungen WHERE id=?", (eid,))
    elif aktion == "verschieben":
        neu = (dt.date.fromisoformat(max(e["datum"], heute())) + dt.timedelta(days=int(request.form.get("tage", 7)))).isoformat()
        x("UPDATE erinnerungen SET datum=? WHERE id=?", (neu, eid))
    else:
        x("UPDATE erinnerungen SET erledigt=1-erledigt WHERE id=?", (eid,))
    return redirect(request.referrer or url_for("fristen_seite"))


@app.route("/fristen.ics")
def fristen_ics():
    def esc(s):
        return (s or "").replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\n", "\\n")
    stamp = dt.datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    zeilen = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Ausschreibungen//DE", "CALSCALE:GREGORIAN",
              "X-WR-CALNAME:Ausschreibungen – Fristen"]
    for i, it in enumerate(fristen()):
        d = it["datum"][:10].replace("-", "")
        ende = (dt.date.fromisoformat(it["datum"][:10]) + dt.timedelta(days=1)).strftime("%Y%m%d")
        zeilen += ["BEGIN:VEVENT", f"UID:frist-{i}-{d}-{abs(hash(it['text'])) % 10**8}@ausschreibungen",
                   f"DTSTAMP:{stamp}", f"DTSTART;VALUE=DATE:{d}", f"DTEND;VALUE=DATE:{ende}",
                   f"SUMMARY:{esc(it['art'] + ': ' + it['text'])}", "END:VEVENT"]
    zeilen.append("END:VCALENDAR")
    return Response("\r\n".join(zeilen) + "\r\n", mimetype="text/calendar",
                    headers={"Content-Disposition": "attachment; filename=ausschreibungen-fristen.ics"})


# ---------------------------------------------------------------- Updates & Info
UPDATE = dict(geprueft=None, neu=None, url=None, setup_url=None, notizen="", fehler=None, laeuft=False)


def version_tuple(v):
    nums = re.findall(r"\d+", v or "")
    return tuple(int(n) for n in nums) if nums else (0,)


def update_pruefen():
    """Fragt das neueste GitHub-Release ab und merkt sich, ob es neuer ist."""
    if UPDATE["laeuft"]:
        return
    UPDATE["laeuft"] = True
    try:
        req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/releases/latest",
                                     headers={"Accept": "application/vnd.github+json", "User-Agent": "Ausschreibungen-App"})
        with urllib.request.urlopen(req, timeout=8) as r:
            daten = json.load(r)
        tag = daten.get("tag_name", "")
        UPDATE.update(fehler=None, neu=None, setup_url=None, url=daten.get("html_url"), notizen=daten.get("body") or "")
        if VERSION == "dev" or version_tuple(tag) > version_tuple(VERSION):
            UPDATE["neu"] = tag if VERSION != "dev" else None
        for a in daten.get("assets", []):
            if a.get("name", "").lower().endswith("setup.exe"):
                UPDATE["setup_url"] = a.get("browser_download_url")
    except urllib.error.HTTPError as e:
        UPDATE["fehler"] = ("Keine Release-Informationen gefunden (Repository privat oder noch kein Release)."
                            if e.code == 404 else f"GitHub antwortet mit Fehler {e.code}.")
    except Exception:
        UPDATE["fehler"] = "Keine Verbindung zu GitHub."
    finally:
        UPDATE["geprueft"] = dt.datetime.now().strftime("%d.%m.%Y %H:%M")
        UPDATE["laeuft"] = False


def changelog_abschnitte(n=4):
    """Liest die letzten Versionen aus der mitgelieferten CHANGELOG.md."""
    from markupsafe import Markup, escape
    try:
        with open(os.path.join(RES, "CHANGELOG.md"), encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        return []
    out = []
    for teil in re.split(r"^## ", text, flags=re.M)[1:]:
        kopf, _, rumpf = teil.partition("\n")
        if kopf.strip().startswith("Unveröffentlicht") and not rumpf.strip():
            continue
        zeilen = []
        for z in rumpf.strip().splitlines():
            z = z.strip()
            if not z:
                continue
            html = escape(z.lstrip("-# ").strip())
            html = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", str(html))
            html = re.sub(r"`(.+?)`", r"<code>\1</code>", html)
            html = re.sub(r"(?<![\w*])\*(.+?)\*(?!\w)", r"<i>\1</i>", html)
            zeilen.append(("h" if z.startswith("###") else "li", Markup(html)))
        out.append(dict(titel=kopf.strip(), zeilen=zeilen))
        if len(out) >= n:
            break
    return out


@app.route("/info")
def info():
    desktop_cfg = {"mcpServers": {"ausschreibungen": mcp_bruecke()}}
    return render_template("info.html", data=DATA, installiert=INSTALLIERT, frozen=getattr(sys, "frozen", False),
                           repo=REPO, windows=os.name == "nt", port=PORT, werkzeuge=MCP_WERKZEUGE,
                           desktop_json=json.dumps(desktop_cfg, indent=2, ensure_ascii=False),
                           desktop_eingetragen=claude_desktop_status(), changelog=changelog_abschnitte())


@app.post("/update/pruefen")
def update_pruefen_route():
    update_pruefen()
    if UPDATE["neu"]:
        flash(f"Neue Version {UPDATE['neu']} verfügbar.")
    elif UPDATE["fehler"]:
        flash(UPDATE["fehler"])
    else:
        flash("Du hast die neueste Version.")
    return redirect(url_for("info"))


@app.post("/update/installieren")
def update_installieren():
    if not (UPDATE["setup_url"] and os.name == "nt" and getattr(sys, "frozen", False)):
        return redirect(UPDATE["url"] or url_for("info"))
    ziel = os.path.join(tempfile.gettempdir(), f"Ausschreibungen-Setup-{UPDATE['neu']}.exe")
    try:
        req = urllib.request.Request(UPDATE["setup_url"], headers={"User-Agent": "Ausschreibungen-App"})
        with urllib.request.urlopen(req, timeout=120) as r, open(ziel, "wb") as fh:
            fh.write(r.read())
    except Exception:
        flash("Download fehlgeschlagen – bitte manuell über die Release-Seite installieren.")
        return redirect(url_for("info"))
    # Installer im Hintergrund starten (zeigt Fortschritt, startet die App danach neu) und uns beenden
    subprocess.Popen([ziel, "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], close_fds=True)
    threading.Timer(1.0, lambda: os._exit(0)).start()
    return render_template("meldung.html", titel="Update wird installiert",
                           text=f"Version {UPDATE['neu']} wird installiert. Die App startet danach automatisch neu – dieses Fenster kannst du schließen.")


@app.post("/ordner-oeffnen")
def ordner_oeffnen():
    if os.name == "nt":
        os.startfile(DATA)  # noqa
    return redirect(url_for("info"))


@app.post("/beenden")
def beenden():
    threading.Timer(0.5, lambda: os._exit(0)).start()
    return render_template("meldung.html", titel="App beendet",
                           text="Ausschreibungen wurde beendet. Du kannst dieses Fenster schließen. Zum Weiterarbeiten die App einfach wieder starten.")


# ---------------------------------------------------------------- MCP (KI-Zugriff)
import mcp_server
MCP_WERKZEUGE = mcp_server.einrichten(app, globals())


def mcp_bruecke():
    """Befehl, mit dem MCP-Clients (Claude Desktop) die stdio-Brücke starten."""
    if getattr(sys, "frozen", False):
        return dict(command=os.path.join(BASE, "Ausschreibungen-MCP.exe"), args=[])
    return dict(command=sys.executable, args=[os.path.join(BASE, "mcp_bridge.py")])


def claude_desktop_configs():
    """Mögliche Speicherorte der Claude-Desktop-Konfiguration (normale und Store-Installation)."""
    pfade = []
    if os.name == "nt":
        if os.environ.get("APPDATA"):
            pfade.append(os.path.join(os.environ["APPDATA"], "Claude", "claude_desktop_config.json"))
        pk = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Packages")
        if os.path.isdir(pk):
            for d in os.listdir(pk):
                if d.lower().startswith("claude_"):
                    pfade.append(os.path.join(pk, d, "LocalCache", "Roaming", "Claude", "claude_desktop_config.json"))
    elif sys.platform == "darwin":
        pfade.append(os.path.expanduser("~/Library/Application Support/Claude/claude_desktop_config.json"))
    else:
        pfade.append(os.path.expanduser("~/.config/Claude/claude_desktop_config.json"))
    return pfade


def claude_desktop_status():
    for pf in claude_desktop_configs():
        try:
            with open(pf, encoding="utf-8") as fh:
                if "ausschreibungen" in (json.load(fh).get("mcpServers") or {}):
                    return pf
        except (OSError, ValueError):
            continue
    return None


@app.post("/mcp/claude-desktop")
def mcp_claude_desktop():
    pfade = claude_desktop_configs()
    vorhandene = [p_ for p_ in pfade if os.path.exists(p_)] or pfade[:1]
    if not vorhandene:
        flash("Claude-Desktop-Konfiguration nicht gefunden.")
        return redirect(url_for("info") + "#mcp")
    for pf in vorhandene:
        try:
            cfg = {}
            if os.path.exists(pf):
                with open(pf, encoding="utf-8") as fh:
                    inhalt = fh.read().strip()
                cfg = json.loads(inhalt) if inhalt else {}
                with open(pf + ".bak", "w", encoding="utf-8") as fh:
                    fh.write(inhalt)
            cfg.setdefault("mcpServers", {})["ausschreibungen"] = mcp_bruecke()
            os.makedirs(os.path.dirname(pf), exist_ok=True)
            with open(pf, "w", encoding="utf-8") as fh:
                json.dump(cfg, fh, indent=2, ensure_ascii=False)
        except (OSError, ValueError) as e:
            flash(f"Konnte {pf} nicht schreiben: {e}")
            return redirect(url_for("info") + "#mcp")
    flash("In Claude Desktop eingetragen – Claude Desktop jetzt komplett beenden und neu starten.")
    return redirect(url_for("info") + "#mcp")


# ---------------------------------------------------------------- Start
init_db()

if __name__ == "__main__":
    if sys.stdout is None or sys.stderr is None:      # Fenster-Version ohne Konsole -> in Logdatei schreiben
        sys.stdout = sys.stderr = open(LOG, "a", encoding="utf-8", buffering=1)
    url = f"http://127.0.0.1:{PORT}"
    import socket
    with socket.socket() as s_:
        if s_.connect_ex(("127.0.0.1", PORT)) == 0:   # läuft schon -> nur Browser öffnen
            webbrowser.open(url)
            sys.exit(0)
    if not os.environ.get("AUSSCHREIBUNG_NO_BROWSER"):
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    if not os.environ.get("AUSSCHREIBUNG_NO_UPDATE"):
        threading.Thread(target=update_pruefen, daemon=True).start()
    print(f"Ausschreibungen {VERSION} läuft unter {url}  – Daten: {DATA}")
    app.run(host="127.0.0.1", port=PORT, debug=False, threaded=True)
