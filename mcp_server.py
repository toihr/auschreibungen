"""MCP-Server (Model Context Protocol) für die App „Ausschreibungen“.

Stellt unter http://127.0.0.1:<PORT>/mcp einen Streamable-HTTP-Endpunkt bereit (JSON-Antworten,
kein SSE). Claude Desktop & Co. verbinden sich über die stdio-Brücke mcp_bridge.py
(Ausschreibungen-MCP.exe), Claude Code / VS Code / Cursor direkt per HTTP.

Die Werkzeuge nutzen dieselben Hilfsfunktionen wie die Weboberfläche. Löschen ist bewusst nicht möglich.
"""
import json, re, datetime as dt
from flask import request, jsonify, Response

PROTOKOLLE = ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"]

ANLEITUNG = """Zugriff auf die lokale App „Ausschreibungen“ (Anfragen/Ausschreibungen eines Unternehmens).
Begriffe: Ein *Vorgang* ist eine Beschaffung/Ausschreibung (z. B. „Brandmeldeanlage Halle 3“) mit Bereich,
Bedarf, Spezifikation, Anforderungen (Muss/Soll/Kann), Angebotsfrist und Budget (netto, EUR).
Phasen eines Vorgangs: Bedarf → Spezifikation → Angefragt → Angebote → Bewertung → Vergeben → Abgeschlossen (oder Abgebrochen).
Je Vorgang gibt es beteiligte *Anbieter* mit eigenem Status (Vorgemerkt, Angefragt, Rückfrage, Angebot erhalten,
Abgesagt, Nicht berücksichtigt, Beauftragt) und deren *Angebote* (Netto-Betrag, Gültigkeit, Lieferzeit).
Bewertung: gewichtete Kriterien, Punkte 0–10; Kriterien vom Typ „preis“ werden automatisch berechnet.
Tipps: Für einen Überblick zuerst `uebersicht` aufrufen. Datumsangaben immer als JJJJ-MM-TT.
Anbieter können per ID oder Firmenname angegeben werden. Keine Kontaktdaten erfinden.
Zu jedem Vorgang wird ein Link zur Weboberfläche zurückgegeben – den gerne an den Nutzer weitergeben."""


class ToolFehler(Exception):
    pass


def einrichten(app, ns):
    """Registriert /mcp an der Flask-App. ns = globals() von app.py."""
    A = type("A", (), {"__getattr__": lambda self, k: ns[k]})()
    WERKZEUGE = {}

    def werkzeug(name, titel, beschreibung, props=None, pflicht=(), lesend=True, idempotent=False):
        def deko(fn):
            WERKZEUGE[name] = dict(fn=fn, spec=dict(
                name=name, title=titel, description=beschreibung,
                inputSchema={"type": "object", "properties": props or {}, "required": list(pflicht),
                             "additionalProperties": False},
                annotations={"title": titel, "readOnlyHint": lesend, "destructiveHint": False,
                             "idempotentHint": lesend or idempotent, "openWorldHint": False}))
            return fn
        return deko

    # ------------------------------------------------------------ Hilfen
    S = lambda d="": {"type": "string", "description": d}
    N = lambda d="": {"type": "number", "description": d}
    I = lambda d="": {"type": "integer", "description": d}
    B = lambda d="": {"type": "boolean", "description": d}
    DATUM = lambda d="": {"type": "string", "description": (d + " (JJJJ-MM-TT)").strip(),
                          "pattern": r"^\d{4}-\d{2}-\d{2}$"}
    ANB = {"type": ["integer", "string"], "description": "Anbieter-ID oder Firmenname"}

    def link(vid):
        return f"http://127.0.0.1:{A.PORT}/vorgang/{vid}"

    def datum_ok(s, feld):
        if s in (None, ""):
            return None
        try:
            return dt.date.fromisoformat(str(s)[:10]).isoformat()
        except ValueError:
            raise ToolFehler(f"{feld}: ungültiges Datum „{s}“ – bitte JJJJ-MM-TT verwenden.")

    def vorgang(vid):
        v = A.q("SELECT * FROM vorgaenge WHERE id=?", (vid,), one=True)
        if not v:
            raise ToolFehler(f"Vorgang {vid} nicht gefunden. Tipp: vorgaenge_suchen verwenden.")
        return v

    def anbieter_finden(wert, anlegen=False):
        if isinstance(wert, int) or (isinstance(wert, str) and wert.strip().isdigit()):
            a = A.q("SELECT * FROM anbieter WHERE id=?", (int(wert),), one=True)
            if a:
                return a
            raise ToolFehler(f"Anbieter-ID {wert} nicht gefunden.")
        name = (wert or "").strip()
        if not name:
            raise ToolFehler("Anbieter fehlt.")
        alle = A.q("SELECT * FROM anbieter")
        exakt = [a for a in alle if A._norm_firma(a["firma"]) == A._norm_firma(name)]
        if exakt:
            return exakt[0]
        teil = [a for a in alle if A._norm_firma(name) in A._norm_firma(a["firma"])]
        if len(teil) == 1:
            return teil[0]
        if len(teil) > 1:
            raise ToolFehler(f"„{name}“ ist mehrdeutig: " + ", ".join(f"{a['firma']} (ID {a['id']})" for a in teil[:8]))
        if anlegen:
            aid = A.x("INSERT INTO anbieter(firma,created_at) VALUES(?,?)", (name, A.jetzt()))
            return A.q("SELECT * FROM anbieter WHERE id=?", (aid,), one=True)
        raise ToolFehler(f"Anbieter „{name}“ nicht gefunden. Mit anbieter_anlegen neu anlegen.")

    def teilnahme(vid, anb, anlegen=True):
        a = anbieter_finden(anb)
        t = A.q("SELECT * FROM teilnahmen WHERE vorgang_id=? AND anbieter_id=?", (vid, a["id"]), one=True)
        if not t:
            if not anlegen:
                raise ToolFehler(f"{a['firma']} ist nicht am Vorgang {vid} beteiligt.")
            A.x("INSERT INTO teilnahmen(vorgang_id,anbieter_id) VALUES(?,?)", (vid, a["id"]))
            A.log(vid, f"Anbieter hinzugefügt: {a['firma']} (KI-Assistent)")
            t = A.q("SELECT * FROM teilnahmen WHERE vorgang_id=? AND anbieter_id=?", (vid, a["id"]), one=True)
        return t, a

    def zeile(r, *felder):
        return {k: r[k] for k in (felder or r.keys())}

    def anbieter_dict(a):
        return zeile(a, "id", "firma", "ansprechpartner", "email", "telefon", "website", "adresse", "bereiche", "notizen")

    # ------------------------------------------------------------ Lesende Werkzeuge
    @werkzeug("uebersicht", "Übersicht", "Alle aktiven Vorgänge mit Phase, nächstem Schritt, nächster Frist, Angebotsstand "
              "und günstigstem Angebot, dazu überfällige und anstehende Fristen (14 Tage). Guter Einstieg.")
    def uebersicht():
        alle_fristen = A.fristen()
        naechste = {}
        for i in alle_fristen:
            if i.get("vid") and i["vid"] not in naechste:
                naechste[i["vid"]] = i
        ph = ",".join("?" * len(A.AKTIV))
        out = []
        for v in A.q(f"SELECT * FROM vorgaenge WHERE status IN ({ph}) ORDER BY bereich, titel", A.AKTIV):
            teil = A.q("SELECT status FROM teilnahmen WHERE vorgang_id=?", (v["id"],))
            preise = [A.letzter_preis(t["id"]) for t in A.q("SELECT id FROM teilnahmen WHERE vorgang_id=? AND status!='Abgesagt'", (v["id"],))]
            preise = [p for p in preise if p]
            fr = naechste.get(v["id"])
            out.append(dict(id=v["id"], titel=v["titel"], bereich=v["bereich"], phase=v["status"], prioritaet=v["prioritaet"],
                            naechster_schritt=A.naechster_schritt(v)["text"],
                            naechste_frist=(f"{fr['art']} {fr['datum']}" if fr else None),
                            anbieter=len(teil), angebote=sum(1 for t in teil if t["status"] in ("Angebot erhalten", "Beauftragt", "Nicht berücksichtigt")),
                            guenstigstes_angebot_netto=min(preise) if preise else None, budget_netto=v["budget"], link=link(v["id"])))
        grenze = (dt.date.today() + dt.timedelta(days=14)).isoformat()
        return dict(heute=A.heute(), vorgaenge=out,
                    fristen=[dict(datum=i["datum"], art=i["art"], text=i["text"], vorgang_id=i.get("vid"),
                                  ueberfaellig=i["datum"] < A.heute()) for i in alle_fristen if i["datum"] <= grenze])

    @werkzeug("vorgaenge_suchen", "Vorgänge suchen", "Vorgänge nach Text, Bereich oder Phase filtern (auch abgeschlossene).",
              dict(suche=S("Suchtext in Titel, Bedarf, Spezifikation"), bereich=S("Bereich, z. B. Ladeinfrastruktur"),
                   phase={"type": "string", "enum": ns["VORGANG_STATUS"]}, inkl_archiv=B("auch abgeschlossene/abgebrochene (Standard: nein)")))
    def vorgaenge_suchen(suche=None, bereich=None, phase=None, inkl_archiv=False):
        sql, args = "SELECT * FROM vorgaenge WHERE 1=1", []
        if suche:
            sql += " AND (titel LIKE ? OR bedarf LIKE ? OR spezifikation LIKE ?)"
            args += [f"%{suche}%"] * 3
        if bereich:
            sql += " AND bereich LIKE ?"
            args.append(f"%{bereich}%")
        if phase:
            sql += " AND status=?"
            args.append(phase)
        elif not inkl_archiv:
            sql += f" AND status IN ({','.join('?' * len(A.AKTIV))})"
            args += A.AKTIV
        rows = A.q(sql + " ORDER BY updated_at DESC LIMIT 100", args)
        return dict(anzahl=len(rows), vorgaenge=[dict(id=v["id"], titel=v["titel"], bereich=v["bereich"], phase=v["status"],
                                                       angebotsfrist=v["angebotsfrist"], link=link(v["id"])) for v in rows])

    @werkzeug("vorgang_details", "Vorgang-Details", "Alles zu einem Vorgang: Beschreibung, Anforderungen, beteiligte Anbieter "
              "mit Status und Angeboten, Bewertung, Erinnerungen, Dateien und letzter Verlauf.",
              dict(vorgang_id=I()), ["vorgang_id"])
    def vorgang_details(vorgang_id):
        v = vorgang(vorgang_id)
        anf = [dict(id=a["id"], text=a["text"], prio=a["prio"]) for a in
               A.q("SELECT * FROM anforderungen WHERE vorgang_id=? ORDER BY pos, id", (v["id"],))]
        anb = []
        for t in A.q("""SELECT t.*, a.firma, a.email, a.ansprechpartner FROM teilnahmen t JOIN anbieter a ON a.id=t.anbieter_id
                        WHERE t.vorgang_id=? ORDER BY a.firma""", (v["id"],)):
            offs = A.q("SELECT * FROM angebote WHERE teilnahme_id=? ORDER BY eingang_am DESC, id DESC", (t["id"],))
            anb.append(dict(anbieter_id=t["anbieter_id"], firma=t["firma"], ansprechpartner=t["ansprechpartner"], email=t["email"],
                            status=t["status"], angefragt_am=t["angefragt_am"], nachfassen_am=t["nachfassen_am"], notiz=t["notizen"],
                            angebote=[zeile(o, "id", "bezeichnung", "netto", "eingang_am", "gueltig_bis", "lieferzeit", "notizen") for o in offs]))
        ausw = A.auswertung(v["id"])
        bew = dict(kriterien=[dict(name=k["name"], gewicht=k["gewicht"], typ=k["typ"]) for k in ausw["krit"]],
                   ergebnis=[dict(firma=t["firma"], gesamt=ausw["gesamt"][t["id"]]["score"], vollstaendig=ausw["gesamt"][t["id"]]["vollst"],
                                  rang=ausw["rang"].get(t["id"]),
                                  punkte={k["name"]: ausw["zellen"][(k["id"], t["id"])] for k in ausw["krit"]}) for t in ausw["teil"]])
        return dict(
            vorgang=dict(zeile(v, "id", "titel", "bereich", "prioritaet", "budget", "bedarf", "spezifikation", "notizen",
                               "angebotsfrist", "entscheidung_bis", "created_at", "updated_at"), phase=v["status"]),
            naechster_schritt=A.naechster_schritt(v)["text"], anforderungen=anf, anbieter=anb, bewertung=bew,
            anforderungspruefung=erfuellung_zusammenfassung(v["id"])["anbieter"],
            erinnerungen=[zeile(e, "id", "datum", "text", "erledigt") for e in A.q("SELECT * FROM erinnerungen WHERE vorgang_id=? ORDER BY datum", (v["id"],))],
            dateien=[zeile(d, "originalname", "kategorie", "hochgeladen_am") for d in A.q("SELECT * FROM dateien WHERE vorgang_id=?", (v["id"],))],
            verlauf=[zeile(l, "zeit", "text") for l in A.q("SELECT * FROM verlauf WHERE vorgang_id=? ORDER BY id DESC LIMIT 15", (v["id"],))],
            link=link(v["id"]))

    @werkzeug("fristen", "Fristen", "Offene Fristen: Angebotsfristen, Entscheidungstermine, Nachfass-Termine, Angebotsgültigkeit, Erinnerungen.",
              dict(tage=I("Zeitraum in Tagen ab heute (Standard 30); überfällige sind immer enthalten")))
    def fristen_(tage=30):
        grenze = (dt.date.today() + dt.timedelta(days=int(tage))).isoformat()
        return dict(heute=A.heute(), fristen=[dict(datum=i["datum"], art=i["art"], text=i["text"], vorgang_id=i.get("vid"),
                                                    erinnerung_id=i.get("eid"), ueberfaellig=i["datum"] < A.heute())
                                               for i in A.fristen() if i["datum"] <= grenze])

    @werkzeug("anbieter_suchen", "Anbieter suchen", "Anbieter-Stammdaten durchsuchen (Firma, Bereich, Kontakt, Notizen).",
              dict(suche=S("Suchtext; leer = alle"), bereich=S("Bereich, z. B. Brandschutz")))
    def anbieter_suchen(suche=None, bereich=None):
        sql, args = "SELECT * FROM anbieter WHERE 1=1", []
        if suche:
            sql += " AND (firma LIKE ? OR ansprechpartner LIKE ? OR email LIKE ? OR notizen LIKE ? OR bereiche LIKE ?)"
            args += [f"%{suche}%"] * 5
        if bereich:
            sql += " AND bereiche LIKE ?"
            args.append(f"%{bereich}%")
        rows = A.q(sql + " ORDER BY firma LIMIT 200", args)
        return dict(anzahl=len(rows), anbieter=[anbieter_dict(a) for a in rows])

    @werkzeug("anbieter_details", "Anbieter-Details", "Stammdaten eines Anbieters und alle Vorgänge, an denen er beteiligt ist, mit Status und Preisen.",
              dict(anbieter=ANB), ["anbieter"])
    def anbieter_details(anbieter):
        a = anbieter_finden(anbieter)
        hist = [dict(vorgang_id=t["vorgang_id"], vorgang=t["titel"], phase=t["v_status"], status=t["status"],
                     letzter_preis_netto=A.letzter_preis(t["id"]))
                for t in A.q("""SELECT t.*, v.titel, v.status AS v_status FROM teilnahmen t JOIN vorgaenge v ON v.id=t.vorgang_id
                                WHERE t.anbieter_id=? ORDER BY v.updated_at DESC""", (a["id"],))]
        return dict(anbieter=anbieter_dict(a), vorgaenge=hist)

    @werkzeug("anschreiben_entwurf", "Anschreiben-Entwurf", "Erzeugt aus einer Vorlage (z. B. Angebotsanfrage, Nachfassen, Absage, "
              "Auftragserteilung) Empfänger, Betreff und Text für einen Anbieter eines Vorgangs. Versendet nichts.",
              dict(vorgang_id=I(), anbieter=ANB, vorlage=S("Name der Vorlage, Standard: Angebotsanfrage")), ["vorgang_id", "anbieter"])
    def anschreiben_entwurf(vorgang_id, anbieter, vorlage="Angebotsanfrage"):
        v = vorgang(vorgang_id)
        t, a = teilnahme(v["id"], anbieter, anlegen=False)
        vl = A.q("SELECT * FROM vorlagen WHERE name=? COLLATE NOCASE", (vorlage,), one=True)
        if not vl:
            namen = [r["name"] for r in A.q("SELECT name FROM vorlagen ORDER BY name")]
            raise ToolFehler(f"Vorlage „{vorlage}“ nicht gefunden. Vorhanden: {', '.join(namen)}")
        tt = A.q("""SELECT t.*, a.firma, a.ansprechpartner, a.email FROM teilnahmen t JOIN anbieter a ON a.id=t.anbieter_id
                    WHERE t.id=?""", (t["id"],), one=True)
        betreff, text = A.vorlage_rendern(vl["inhalt"], v, tt if vl["typ"] == "Anschreiben" else None)
        return dict(an=a["email"], betreff=betreff, text=text, hinweis="Nach dem Versand mit teilnahme_aktualisieren den Status setzen.")

    @werkzeug("dokument_erzeugen", "Dokument erzeugen", "Erzeugt ein Dokument aus einer Dokument-Vorlage (z. B. Lastenheft / Leistungsbeschreibung) für einen Vorgang als Text.",
              dict(vorgang_id=I(), vorlage=S("Standard: Lastenheft")), ["vorgang_id"])
    def dokument_erzeugen(vorgang_id, vorlage="Lastenheft"):
        v = vorgang(vorgang_id)
        vl = A.q("SELECT * FROM vorlagen WHERE name=? COLLATE NOCASE", (vorlage,), one=True)
        if not vl:
            raise ToolFehler(f"Vorlage „{vorlage}“ nicht gefunden.")
        return dict(titel=f"{vl['name']} – {v['titel']}", text=A.vorlage_rendern(vl["inhalt"], v)[1],
                    druckansicht=f"http://127.0.0.1:{A.PORT}/vorgang/{v['id']}/dokument/{vl['id']}")

    @werkzeug("vorlagen_auflisten", "Vorlagen auflisten", "Namen und Typen aller Anschreiben- und Dokument-Vorlagen.")
    def vorlagen_auflisten():
        return dict(vorlagen=[dict(name=r["name"], typ=r["typ"]) for r in A.q("SELECT name, typ FROM vorlagen ORDER BY typ, name")])

    # ------------------------------------------------------------ Schreibende Werkzeuge
    ANF_LISTE = {"type": "array", "description": "Anforderungen als Text oder Objekt {text, prio}",
                 "items": {"anyOf": [{"type": "string"}, {"type": "object", "properties": {
                     "text": {"type": "string"}, "prio": {"type": "string", "enum": ns["PRIOS"]}}, "required": ["text"]}]}}

    def anforderungen_speichern(vid, liste):
        n = 0
        for a in liste or []:
            text, prio = (a, "Muss") if isinstance(a, str) else (a.get("text"), a.get("prio") or "Muss")
            if text and text.strip():
                if prio not in A.PRIOS:
                    raise ToolFehler(f"Priorität „{prio}“ ungültig (Muss/Soll/Kann).")
                A.x("INSERT INTO anforderungen(vorgang_id,text,prio) VALUES(?,?,?)", (vid, text.strip(), prio))
                n += 1
        return n

    @werkzeug("vorgang_anlegen", "Vorgang anlegen", "Legt einen neuen Vorgang (Anfrage/Ausschreibung) an, optional direkt mit Anforderungen.",
              dict(titel=S(), bereich=S(), bedarf=S("Ausgangslage / Bedarf"), spezifikation=S("Leistungsbeschreibung"),
                   angebotsfrist=DATUM(), entscheidung_bis=DATUM(), budget_netto=N("EUR netto"),
                   prioritaet={"type": "string", "enum": ns["PRIORITAETEN"]}, anforderungen=ANF_LISTE),
              ["titel"], lesend=False)
    def vorgang_anlegen(titel, bereich=None, bedarf=None, spezifikation=None, angebotsfrist=None, entscheidung_bis=None,
                        budget_netto=None, prioritaet="Normal", anforderungen=None):
        vid = A.x("""INSERT INTO vorgaenge(titel,bereich,status,prioritaet,budget,bedarf,spezifikation,angebotsfrist,entscheidung_bis,created_at,updated_at)
                     VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                  (titel.strip(), bereich, "Bedarf", prioritaet or "Normal", budget_netto, bedarf, spezifikation,
                   datum_ok(angebotsfrist, "angebotsfrist"), datum_ok(entscheidung_bis, "entscheidung_bis"), A.jetzt(), A.jetzt()))
        n = anforderungen_speichern(vid, anforderungen)
        A.log(vid, "Vorgang angelegt (KI-Assistent)")
        return dict(vorgang_id=vid, anforderungen_angelegt=n, link=link(vid))

    @werkzeug("vorgang_aktualisieren", "Vorgang aktualisieren", "Ändert Felder oder die Phase eines Vorgangs. Nur übergebene Felder werden geändert.",
              dict(vorgang_id=I(), titel=S(), bereich=S(), bedarf=S(), spezifikation=S(), notizen=S("interne Notizen"),
                   angebotsfrist=DATUM(), entscheidung_bis=DATUM(), budget_netto=N(),
                   prioritaet={"type": "string", "enum": ns["PRIORITAETEN"]}, phase={"type": "string", "enum": ns["VORGANG_STATUS"]}),
              ["vorgang_id"], lesend=False, idempotent=True)
    def vorgang_aktualisieren(vorgang_id, phase=None, budget_netto=None, **felder):
        v = vorgang(vorgang_id)
        werte = {k: val for k, val in felder.items() if val is not None}
        for k in ("angebotsfrist", "entscheidung_bis"):
            if k in werte:
                werte[k] = datum_ok(werte[k], k)
        if budget_netto is not None:
            werte["budget"] = budget_netto
        if phase and phase != v["status"]:
            werte["status"] = phase
            A.log(v["id"], f"Status: {v['status']} → {phase} (KI-Assistent)")
        if not werte:
            return dict(geaendert=[], hinweis="Keine Änderungen übergeben.")
        werte["updated_at"] = A.jetzt()
        A.x(f"UPDATE vorgaenge SET {', '.join(k + '=?' for k in werte)} WHERE id=?", list(werte.values()) + [v["id"]])
        return dict(geaendert=[k for k in werte if k != "updated_at"], link=link(v["id"]))

    @werkzeug("anforderungen_hinzufuegen", "Anforderungen hinzufügen", "Fügt einem Vorgang Anforderungen hinzu (Muss/Soll/Kann).",
              dict(vorgang_id=I(), anforderungen=ANF_LISTE), ["vorgang_id", "anforderungen"], lesend=False)
    def anforderungen_hinzufuegen(vorgang_id, anforderungen):
        v = vorgang(vorgang_id)
        n = anforderungen_speichern(v["id"], anforderungen)
        A.touch(v["id"])
        return dict(angelegt=n)

    ANB_FELDER = dict(ansprechpartner=S(), email=S(), telefon=S(), website=S(), adresse=S(),
                      bereiche=S("kommagetrennt, z. B. Ladeinfrastruktur, Elektro"), notizen=S())

    @werkzeug("anbieter_anlegen", "Anbieter anlegen", "Legt einen Anbieter in den Stammdaten an. Existiert die Firma schon, wird der vorhandene Eintrag zurückgegeben.",
              dict(firma=S(), **ANB_FELDER), ["firma"], lesend=False)
    def anbieter_anlegen(firma, **felder):
        try:
            a = anbieter_finden(firma)
            if A._norm_firma(a["firma"]) == A._norm_firma(firma):
                return dict(anbieter=anbieter_dict(a), hinweis="Bereits vorhanden – nicht neu angelegt. Ggf. anbieter_aktualisieren nutzen.")
        except ToolFehler:
            pass
        werte = [felder.get(k) for k in ("ansprechpartner", "email", "telefon", "adresse", "website", "bereiche", "notizen")]
        aid = A.x("""INSERT INTO anbieter(firma,ansprechpartner,email,telefon,adresse,website,bereiche,notizen,created_at)
                     VALUES(?,?,?,?,?,?,?,?,?)""", [firma.strip()] + werte + [A.jetzt()])
        return dict(anbieter=anbieter_dict(A.q("SELECT * FROM anbieter WHERE id=?", (aid,), one=True)))

    @werkzeug("anbieter_aktualisieren", "Anbieter aktualisieren", "Ändert Stammdaten eines Anbieters. Nur übergebene Felder werden geändert.",
              dict(anbieter=ANB, firma=S("neuer Firmenname"), **ANB_FELDER), ["anbieter"], lesend=False, idempotent=True)
    def anbieter_aktualisieren(anbieter, **felder):
        a = anbieter_finden(anbieter)
        werte = {k: v for k, v in felder.items() if v is not None}
        if werte:
            A.x(f"UPDATE anbieter SET {', '.join(k + '=?' for k in werte)} WHERE id=?", list(werte.values()) + [a["id"]])
        return dict(anbieter=anbieter_dict(A.q("SELECT * FROM anbieter WHERE id=?", (a["id"],), one=True)))

    @werkzeug("anbieter_zu_vorgang", "Anbieter zu Vorgang hinzufügen", "Nimmt einen oder mehrere Anbieter in einen Vorgang auf (Status „Vorgemerkt“).",
              dict(vorgang_id=I(), anbieter={"type": "array", "items": ANB},
                   unbekannte_anlegen=B("Firmen, die es noch nicht gibt, neu anlegen (Standard: nein)")),
              ["vorgang_id", "anbieter"], lesend=False, idempotent=True)
    def anbieter_zu_vorgang(vorgang_id, anbieter, unbekannte_anlegen=False):
        v = vorgang(vorgang_id)
        ok, fehler = [], []
        for w in anbieter:
            try:
                a = anbieter_finden(w, anlegen=unbekannte_anlegen)
                teilnahme(v["id"], a["id"])
                ok.append(a["firma"])
            except ToolFehler as e:
                fehler.append(str(e))
        A.touch(v["id"])
        return dict(hinzugefuegt=ok, fehler=fehler, link=link(v["id"]) + "?tab=anbieter")

    @werkzeug("teilnahme_aktualisieren", "Anbieter-Status setzen", "Setzt Status, Anfrage-/Nachfassdatum oder Notiz eines Anbieters in einem Vorgang "
              "(z. B. nach Versand der Anfrage: status=Angefragt, nachfassen_am).",
              dict(vorgang_id=I(), anbieter=ANB, status={"type": "string", "enum": ns["TEILNAHME_STATUS"]},
                   angefragt_am=DATUM(), nachfassen_am=DATUM(), notiz=S()),
              ["vorgang_id", "anbieter"], lesend=False, idempotent=True)
    def teilnahme_aktualisieren(vorgang_id, anbieter, status=None, angefragt_am=None, nachfassen_am=None, notiz=None):
        v = vorgang(vorgang_id)
        t, a = teilnahme(v["id"], anbieter)
        werte = {}
        if status:
            werte["status"] = status
            if status == "Angefragt" and not t["angefragt_am"] and not angefragt_am:
                werte["angefragt_am"] = A.heute()
        if angefragt_am:
            werte["angefragt_am"] = datum_ok(angefragt_am, "angefragt_am")
        if nachfassen_am:
            werte["nachfassen_am"] = datum_ok(nachfassen_am, "nachfassen_am")
        if notiz is not None:
            werte["notizen"] = notiz
        if werte:
            A.x(f"UPDATE teilnahmen SET {', '.join(k + '=?' for k in werte)} WHERE id=?", list(werte.values()) + [t["id"]])
        if status and status != t["status"]:
            A.log(v["id"], f"{a['firma']}: {t['status']} → {status} (KI-Assistent)")
        A.touch(v["id"])
        return dict(firma=a["firma"], geaendert=list(werte))

    @werkzeug("angebot_erfassen", "Angebot erfassen", "Erfasst ein Angebot eines Anbieters zu einem Vorgang (Netto-Betrag in EUR). Setzt den Anbieter auf „Angebot erhalten“.",
              dict(vorgang_id=I(), anbieter=ANB, netto=N("Gesamtbetrag netto in EUR"), bezeichnung=S("Angebotsnummer o. Ä."),
                   eingang_am=DATUM("Standard: heute"), gueltig_bis=DATUM(), lieferzeit=S(), notizen=S()),
              ["vorgang_id", "anbieter"], lesend=False)
    def angebot_erfassen(vorgang_id, anbieter, netto=None, bezeichnung=None, eingang_am=None, gueltig_bis=None, lieferzeit=None, notizen=None):
        v = vorgang(vorgang_id)
        t, a = teilnahme(v["id"], anbieter)
        oid = A.x("""INSERT INTO angebote(teilnahme_id,bezeichnung,eingang_am,gueltig_bis,netto,lieferzeit,notizen,created_at)
                     VALUES(?,?,?,?,?,?,?,?)""",
                  (t["id"], bezeichnung, datum_ok(eingang_am, "eingang_am") or A.heute(), datum_ok(gueltig_bis, "gueltig_bis"),
                   netto, lieferzeit, notizen, A.jetzt()))
        if t["status"] in ("Vorgemerkt", "Angefragt", "Rückfrage"):
            A.x("UPDATE teilnahmen SET status='Angebot erhalten' WHERE id=?", (t["id"],))
        A.log(v["id"], f"Angebot von {a['firma']} erfasst" + (f" ({A.fmt_eur(netto)} netto)" if netto is not None else "") + " (KI-Assistent)")
        A.touch(v["id"])
        return dict(angebot_id=oid, firma=a["firma"], hinweis="PDF kann in der Weboberfläche angehängt werden.", link=link(v["id"]) + "?tab=anbieter")

    @werkzeug("angebot_aktualisieren", "Angebot korrigieren", "Ändert ein vorhandenes Angebot (z. B. vergessenen Preis nachtragen). "
              "angebot_id aus vorgang_details oder angebotsvergleich. Nur übergebene Felder werden geändert.",
              dict(angebot_id=I(), netto=N("EUR netto"), bezeichnung=S(), eingang_am=DATUM(), gueltig_bis=DATUM(),
                   lieferzeit=S(), notizen=S()), ["angebot_id"], lesend=False, idempotent=True)
    def angebot_aktualisieren(angebot_id, **felder):
        o = A.q("""SELECT o.*, t.vorgang_id, a.firma FROM angebote o JOIN teilnahmen t ON t.id=o.teilnahme_id
                   JOIN anbieter a ON a.id=t.anbieter_id WHERE o.id=?""", (angebot_id,), one=True)
        if not o:
            raise ToolFehler(f"Angebot {angebot_id} nicht gefunden.")
        werte = {k: v for k, v in felder.items() if v is not None}
        for k in ("eingang_am", "gueltig_bis"):
            if k in werte:
                werte[k] = datum_ok(werte[k], k)
        if werte:
            A.x(f"UPDATE angebote SET {', '.join(k + '=?' for k in werte)} WHERE id=?", list(werte.values()) + [o["id"]])
            A.log(o["vorgang_id"], f"Angebot von {o['firma']} geändert (KI-Assistent)")
            A.touch(o["vorgang_id"])
        return dict(angebot_id=o["id"], firma=o["firma"], geaendert=list(werte))

    @werkzeug("angebotsvergleich", "Angebotsvergleich", "Alle aktuellen Angebote eines Vorgangs nebeneinander, sortiert nach Preis: "
              "netto/brutto, Abstand zum günstigsten, Abweichung vom Budget, Gültigkeit, Lieferzeit, Bewertung; dazu noch ausstehende Anbieter.",
              dict(vorgang_id=I()), ["vorgang_id"])
    def angebotsvergleich_(vorgang_id):
        vorgang(vorgang_id)
        vg = A.angebotsvergleich(vorgang_id)
        return dict(guenstigstes_netto=vg["minp"], teuerstes_netto=vg["maxp"], durchschnitt_netto=vg["schnitt"], budget_netto=vg["budget"],
                    angebote=[dict(angebot_id=z["o"]["id"], firma=z["t"]["firma"], status=z["t"]["status"], netto=z["o"]["netto"],
                                   brutto_19=z["brutto"], abstand_zum_guenstigsten=z["diff"],
                                   abstand_prozent=round(z["diff_pct"], 1) if z["diff_pct"] is not None else None,
                                   abweichung_budget=z["budget_diff"], gueltig_bis=z["o"]["gueltig_bis"], lieferzeit=z["o"]["lieferzeit"],
                                   eingang_am=z["o"]["eingang_am"], bezeichnung=z["o"]["bezeichnung"], notizen=z["o"]["notizen"],
                                   bewertung=z["score"], rang=z["rang"], versionen=len(z["versionen"]),
                                   anforderungen_prozent=(z["erf"] or {}).get("grad"),
                                   muss_nicht_erfuellt=(z["erf"] or {}).get("muss_nein"),
                                   pdf=z["o"]["originalname"]) for z in vg["zeilen"]],
                    ausstehend=[dict(firma=t["firma"], status=t["status"], angefragt_am=t["angefragt_am"],
                                     nachfassen_am=t["nachfassen_am"]) for t in vg["ausstehend"]],
                    link=link(vorgang_id) + "?tab=angebote")

    @werkzeug("anforderungen_pruefen", "Anforderungen prüfen", "Hält fest, ob ein Anbieter einzelne Anforderungen erfüllt "
              "(ja / teilweise / nein; leer = zurücksetzen), z. B. nach Auswertung eines Angebots-PDFs. "
              "Anforderung per ID (aus vorgang_details) oder exaktem Text. Liefert danach die Zusammenfassung je Anbieter.",
              dict(vorgang_id=I(), pruefungen={"type": "array", "items": {"type": "object", "properties": {
                  "anbieter": ANB, "anforderung": {"type": ["integer", "string"]},
                  "wert": {"type": "string", "enum": ["ja", "teilweise", "nein", ""]}, "notiz": {"type": "string"}},
                  "required": ["anbieter", "anforderung", "wert"]}}),
              ["vorgang_id", "pruefungen"], lesend=False, idempotent=True)
    def anforderungen_pruefen(vorgang_id, pruefungen):
        v = vorgang(vorgang_id)
        anf = A.q("SELECT * FROM anforderungen WHERE vorgang_id=?", (v["id"],))
        for p in pruefungen:
            ref = p["anforderung"]
            a = next((x for x in anf if (isinstance(ref, int) or str(ref).isdigit()) and x["id"] == int(ref)), None) or \
                next((x for x in anf if x["text"].strip().lower() == str(ref).strip().lower()), None)
            if not a:
                raise ToolFehler(f"Anforderung „{ref}“ nicht gefunden. Vorhanden: " + "; ".join(f"{x['id']}: {x['text']}" for x in anf))
            t, _ = teilnahme(v["id"], p["anbieter"], anlegen=False)
            if p["wert"]:
                A.x("""INSERT INTO erfuellung(anforderung_id,teilnahme_id,wert,notiz) VALUES(?,?,?,?)
                       ON CONFLICT(anforderung_id,teilnahme_id) DO UPDATE SET wert=excluded.wert, notiz=excluded.notiz""",
                    (a["id"], t["id"], p["wert"], p.get("notiz")))
            else:
                A.x("DELETE FROM erfuellung WHERE anforderung_id=? AND teilnahme_id=?", (a["id"], t["id"]))
        A.touch(v["id"])
        A.log(v["id"], f"Anforderungsprüfung aktualisiert ({len(pruefungen)} Einträge, KI-Assistent)")
        return erfuellung_zusammenfassung(v["id"])

    def erfuellung_zusammenfassung(vid):
        e = A.erfuellung(vid)
        return dict(anbieter=[dict(firma=t["firma"], erfuellungsgrad_prozent=e["summe"][t["id"]]["grad"],
                                   muss_erfuellt=f"{e['summe'][t['id']]['muss_ok']}/{e['summe'][t['id']]['muss_n']}",
                                   muss_nicht_erfuellt=e["summe"][t["id"]]["muss_nein"], muss_teilweise=e["summe"][t["id"]]["muss_teil"],
                                   offen=e["summe"][t["id"]]["offen"],
                                   details={a["text"]: (e["werte"][(a["id"], t["id"])]["wert"] if (a["id"], t["id"]) in e["werte"] else None)
                                            for a in e["anf"]}) for t in e["teil"]])

    @werkzeug("kriterien_festlegen", "Bewertungskriterien festlegen", "Legt die gewichteten Bewertungskriterien eines Vorgangs fest. "
              "typ=preis wird aus den Angeboten, typ=anforderungen aus der Anforderungsprüfung automatisch berechnet.",
              dict(vorgang_id=I(), kriterien={"type": "array", "items": {"type": "object", "properties": {
                  "name": {"type": "string"}, "gewicht": {"type": "number"}, "typ": {"type": "string", "enum": ["manuell", "preis", "anforderungen"]}},
                  "required": ["name", "gewicht"]}},
                   ersetzen=B("vorhandene Kriterien vorher entfernen (Standard: nein)")),
              ["vorgang_id", "kriterien"], lesend=False)
    def kriterien_festlegen(vorgang_id, kriterien, ersetzen=False):
        v = vorgang(vorgang_id)
        if ersetzen:
            A.x("DELETE FROM kriterien WHERE vorgang_id=?", (v["id"],))
        for k in kriterien:
            A.x("INSERT INTO kriterien(vorgang_id,name,gewicht,typ) VALUES(?,?,?,?)",
                (v["id"], k["name"], k.get("gewicht") or 1, k.get("typ") or "manuell"))
        return dict(kriterien=[k["name"] for k in A.q("SELECT name FROM kriterien WHERE vorgang_id=?", (v["id"],))])

    @werkzeug("bewertung_eintragen", "Bewertung eintragen", "Trägt Punkte (0–10) je Anbieter und Kriterium ein und liefert das neue Ranking.",
              dict(vorgang_id=I(), bewertungen={"type": "array", "items": {"type": "object", "properties": {
                  "anbieter": ANB, "kriterium": {"type": "string"}, "punkte": {"type": "number", "minimum": 0, "maximum": 10}},
                  "required": ["anbieter", "kriterium", "punkte"]}}),
              ["vorgang_id", "bewertungen"], lesend=False, idempotent=True)
    def bewertung_eintragen(vorgang_id, bewertungen):
        v = vorgang(vorgang_id)
        krit = {k["name"].lower(): k for k in A.q("SELECT * FROM kriterien WHERE vorgang_id=?", (v["id"],))}
        for b in bewertungen:
            k = krit.get(str(b["kriterium"]).lower())
            if not k:
                raise ToolFehler(f"Kriterium „{b['kriterium']}“ nicht gefunden. Vorhanden: {', '.join(x['name'] for x in krit.values())}")
            if k["typ"] in ("preis", "anforderungen"):
                continue
            t, _ = teilnahme(v["id"], b["anbieter"], anlegen=False)
            A.x("INSERT OR REPLACE INTO bewertungen(kriterium_id,teilnahme_id,punkte) VALUES(?,?,?)",
                (k["id"], t["id"], max(0.0, min(10.0, float(b["punkte"])))))
        A.touch(v["id"])
        ausw = A.auswertung(v["id"])
        return dict(ranking=sorted([dict(firma=t["firma"], gesamt=ausw["gesamt"][t["id"]]["score"], rang=ausw["rang"].get(t["id"]),
                                         vollstaendig=ausw["gesamt"][t["id"]]["vollst"]) for t in ausw["teil"]],
                                   key=lambda r: r["rang"] or 99))

    @werkzeug("erinnerung_anlegen", "Erinnerung anlegen", "Legt eine Erinnerung an (optional zu einem Vorgang).",
              dict(datum=DATUM(), text=S(), vorgang_id=I("optional")), ["datum", "text"], lesend=False)
    def erinnerung_anlegen(datum, text, vorgang_id=None):
        if vorgang_id:
            vorgang(vorgang_id)
        eid = A.x("INSERT INTO erinnerungen(vorgang_id,datum,text) VALUES(?,?,?)", (vorgang_id, datum_ok(datum, "datum"), text))
        if vorgang_id:
            A.log(vorgang_id, f"Erinnerung angelegt: {text} (KI-Assistent)")
        return dict(erinnerung_id=eid)

    # ------------------------------------------------------------ JSON-RPC
    def ergebnis(id_, result):
        return {"jsonrpc": "2.0", "id": id_, "result": result}

    def fehler(id_, code, msg):
        return {"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": msg}}

    def verarbeiten(msg):
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
            return fehler(None, -32600, "Ungültige Anfrage")
        methode, id_, params = msg.get("method"), msg.get("id"), msg.get("params") or {}
        if methode is None:          # Antwort des Clients – ignorieren
            return None
        if id_ is None:              # Benachrichtigung
            return None
        if methode == "initialize":
            gewuenscht = params.get("protocolVersion")
            return ergebnis(id_, {
                "protocolVersion": gewuenscht if gewuenscht in PROTOKOLLE else PROTOKOLLE[0],
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "ausschreibungen", "title": "Ausschreibungen", "version": A.VERSION},
                "instructions": ANLEITUNG})
        if methode == "ping":
            return ergebnis(id_, {})
        if methode == "tools/list":
            return ergebnis(id_, {"tools": [w["spec"] for w in WERKZEUGE.values()]})
        if methode == "tools/call":
            name, args = params.get("name"), params.get("arguments") or {}
            w = WERKZEUGE.get(name)
            if not w:
                return fehler(id_, -32602, f"Unbekanntes Werkzeug: {name}")
            erlaubt = set(w["spec"]["inputSchema"]["properties"])
            unbekannt = set(args) - erlaubt
            fehlend = [p for p in w["spec"]["inputSchema"]["required"] if args.get(p) in (None, "")]
            try:
                if unbekannt:
                    raise ToolFehler(f"Unbekannte Parameter: {', '.join(sorted(unbekannt))}")
                if fehlend:
                    raise ToolFehler(f"Fehlende Parameter: {', '.join(fehlend)}")
                res = w["fn"](**args)
                return ergebnis(id_, {"content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=1, default=str)}],
                                      "structuredContent": res, "isError": False})
            except ToolFehler as e:
                return ergebnis(id_, {"content": [{"type": "text", "text": str(e)}], "isError": True})
            except Exception as e:  # noqa
                app.logger.exception("MCP-Werkzeug %s", name)
                return ergebnis(id_, {"content": [{"type": "text", "text": f"Interner Fehler: {e}"}], "isError": True})
        if methode in ("resources/list", "prompts/list"):
            return ergebnis(id_, {methode.split("/")[0]: []})
        return fehler(id_, -32601, f"Methode nicht unterstützt: {methode}")

    @app.route("/mcp", methods=["POST", "GET", "DELETE"])
    def mcp_endpunkt():
        # Schutz vor DNS-Rebinding: nur lokale Herkunft zulassen
        origin = request.headers.get("Origin")
        if origin and not re.match(r"^https?://(127\.0\.0\.1|localhost)(:\d+)?$", origin):
            return Response("Forbidden", status=403)
        if request.method != "POST":
            return Response(status=405, headers={"Allow": "POST"})
        try:
            msg = json.loads(request.get_data(as_text=True))
        except ValueError:
            return jsonify(fehler(None, -32700, "Parse-Fehler")), 400
        if isinstance(msg, list):
            antworten = [a for a in (verarbeiten(m) for m in msg) if a]
            return (jsonify(antworten), 200) if antworten else Response(status=202)
        antwort = verarbeiten(msg)
        return (jsonify(antwort), 200) if antwort else Response(status=202)

    return WERKZEUGE
