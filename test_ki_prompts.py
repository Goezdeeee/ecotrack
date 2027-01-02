"""Offline-Tests für KI-Coach (Fatmas v7.3) und „Sonstiges“: laufen ohne Internet und
ohne API-Key, weil die KI durch feste Testantworten ersetzt wird.

Start: .\\.venv\\Scripts\\python.exe test_ki_prompts.py
"""
import json
import os
import unittest
from types import SimpleNamespace

os.environ.setdefault("HS_API_KEY", "test")

import coach  # noqa: E402
import ki_coach  # noqa: E402


class FalscheKI:
    """Ersetzt den OpenAI-Client und gibt nacheinander die vorgegebenen Antworten zurück."""

    def __init__(self, *antworten):
        self.antworten = list(antworten)
        self.anfragen = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.anfragen.append(kwargs)
        text = self.antworten.pop(0)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))])


def antwort(titel=("Fahrten bündeln", "Pflanzliche Gerichte ausprobieren", "Gezielter fragen"),
            erklaerung="Das ist eine kurze und klare Erklärung."):
    return json.dumps({"vorschlaege": [
        {"titel": t, "erklaerung": erklaerung, "bezug": "Passt zu deiner Situation.", "bereich": b}
        for t, b in zip(titel, ("mobilitaet", "fleisch", "ki"))],
        "prognose": "Deine Emissionen könnten spürbar sinken."}, ensure_ascii=False)


EMISSIONEN = {"mobilitaet": 32.8, "fleisch": 2.76, "ki": 0.0009, "gesamt_erfasste_bereiche": 35.5609}


class TestKICoach(unittest.TestCase):

    def setUp(self):
        self._alt = ki_coach._client

    def tearDown(self):
        ki_coach._client = self._alt

    def test_gueltige_antwort_mit_fakten_aus_python(self):
        ki_coach._client = lambda: FalscheKI(antwort())
        res = ki_coach.hole_empfehlungen(EMISSIONEN, {"einschraenkungen": "Dorf"})
        self.assertIsNone(res["fehler"])
        emp = res["empfehlungen"]
        self.assertEqual(len(emp["vorschlaege"]), 3)
        self.assertIn("Mobilität", emp["groesste_quellen"][0])  # Zahlen kommen aus Python

    def test_chinesische_zeichen_fuehren_zu_neuem_versuch(self):
        falsch = FalscheKI(antwort(erklaerung="Reifen正确 aufpumpen, das ist sinnvoll."), antwort())
        ki_coach._client = lambda: falsch
        res = ki_coach.hole_empfehlungen(EMISSIONEN, {})
        self.assertIsNone(res["fehler"])
        self.assertEqual(len(falsch.anfragen), 2)

    def test_bus_tipp_trotz_kein_oepnv_wird_abgelehnt(self):
        bus = antwort(titel=("Nimm öfter den Bus zur Arbeit", "Pflanzlich essen", "Gezielter fragen"))
        ki_coach._client = lambda: FalscheKI(bus, bus, bus)
        res = ki_coach.hole_empfehlungen(EMISSIONEN, {"einschraenkungen_und_kontext": "ÖPNV nicht praktikabel."})
        self.assertIsNotNone(res["fehler"])
        self.assertIn("ÖPNV", res["fehler"])

    def test_dreimal_ungueltig_gibt_fehler_statt_absturz(self):
        ki_coach._client = lambda: FalscheKI("Hallo!", "kein JSON", "")
        res = ki_coach.hole_empfehlungen(EMISSIONEN, {})
        self.assertIsNotNone(res["fehler"])
        self.assertIsNone(res["empfehlungen"])

    def test_app_format_passt_zum_coach(self):
        from summary import build_summary
        from datetime import date
        s = build_summary([(1, date(2026, 12, 1), "Mobilität", "Auto", 100.0, "km"),
                           (2, date(2026, 12, 1), "Fleischkonsum", "Geflügel", 300, "g")], "Dorf ohne Bus")
        emissionen, angaben = coach.ki_eingaben(s, oepnv_verfuegbar=False)
        falsch = FalscheKI(antwort())
        ki_coach._client = lambda: falsch
        res = ki_coach.hole_empfehlungen(emissionen, angaben)
        self.assertIsNone(res["fehler"])
        rahmen = " ".join(res["empfehlungen"]["rahmenbedingungen"])
        self.assertIn("Dorf ohne Bus", rahmen)
        self.assertIn("KI-Nutzung", rahmen)  # nicht erfasst -> unbekannt, nicht null


class TestSonstiges(unittest.TestCase):

    def setUp(self):
        self._alt = ki_coach._client

    def tearDown(self):
        ki_coach._client = self._alt

    def test_puder_mit_annahmen(self):
        ki_coach._client = lambda: FalscheKI(
            '{"verstanden": true, "gegenstand": "Puder", "produktgruppe": "Kosmetik", "menge": 1, '
            '"einheit": "Stück", "annahmen": "1 Dose, ca. 15 g", "faktor": 0.3, '
            '"unsicherheit": "hoch", "begruendung": "grobe Schätzung"}')
        v = coach.schaetze_sonstiges("neues Puder", prompt_version="v2")
        self.assertTrue(v["verstanden"])
        self.assertEqual(v["faktor"], 0.3)
        self.assertIn("15 g", v["annahmen"])

    def test_zweiter_versuch_bei_leerer_antwort(self):
        falsch = FalscheKI("", '{"verstanden": true, "gegenstand": "Creme", "menge": 1, "faktor": 0.2}')
        ki_coach._client = lambda: falsch
        v = coach.schaetze_sonstiges("Creme")
        self.assertEqual(v["versuche"], 2)
        self.assertEqual(v["faktor"], 0.2)

    def test_unsinn_wird_abgelehnt(self):
        ki_coach._client = lambda: FalscheKI(
            '{"verstanden": false, "gegenstand": "hallo", "faktor": null, "begruendung": "kein Kauf"}')
        v = coach.schaetze_sonstiges("hallo")
        self.assertFalse(v["verstanden"])
        self.assertIsNone(v["faktor"])


if __name__ == "__main__":
    unittest.main()
