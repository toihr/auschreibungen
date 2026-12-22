import json, os, sys, tempfile, unittest
from unittest import mock

os.environ.update(AUSSCHREIBUNG_DATA=tempfile.mkdtemp(), AUSSCHREIBUNG_NO_UPDATE="1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app      # noqa: E402
import fenster  # noqa: E402


class FensterTest(unittest.TestCase):
    def setUp(self):
        self.c = app.app.test_client()
        fenster._zeigen.clear()
        self.wv = mock.MagicMock()

    def modus(self, haupt=True):
        return mock.patch.multiple(fenster, webview=self.wv, _basis="http://x",
                                   _haupt=mock.MagicMock() if haupt else None)

    def neu(self, pfad):
        return self.c.post("/fenster/neu", json={"pfad": pfad}).get_json()

    def test_browsermodus(self):
        self.assertNotIn(b"data-desktop", self.c.get("/").data)
        self.assertFalse(self.c.post("/fenster/zeigen", json={}).get_json()["ok"])
        self.assertFalse(self.neu("/fristen")["ok"])

    def test_fenstermodus(self):
        with self.modus():
            self.assertIn(b"data-desktop", self.c.get("/").data)
            self.assertTrue(self.neu("/fristen")["ok"])
            self.assertEqual(self.wv.create_window.call_args.args[1], "http://x/fristen")

    def test_fremde_adressen_abgelehnt(self):
        with self.modus():
            for pfad in ("https://example.com", "//example.com", ""):
                self.assertFalse(self.neu(pfad)["ok"], pfad)
        self.wv.create_window.assert_not_called()

    def test_zeigen_nur_json(self):
        with self.modus(haupt=False):
            self.assertFalse(self.c.post("/fenster/zeigen", data="x").get_json()["ok"])
            self.assertTrue(self.c.post("/fenster/zeigen", json={}).get_json()["ok"])
        self.assertTrue(fenster._zeigen.is_set())

    def test_word_datei_wird_gespeichert(self):
        with app.app.app_context():
            did = app.x("INSERT INTO dateien(originalname,speichername) VALUES('a.docx','a')")
            app.db().commit()
        with self.modus():
            self.assertIn("download=1", self.neu(f"/datei/{did}")["download"])
        self.wv.create_window.assert_not_called()

    def test_browser_erzwingen(self):
        with mock.patch.dict(os.environ, AUSSCHREIBUNG_BROWSER="1"):
            self.assertIsNone(fenster.webview_laden())


if __name__ == "__main__":
    unittest.main()
