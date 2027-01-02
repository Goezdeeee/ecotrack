"""Tests für die Gamification. Start: python test_gamification.py"""
import unittest
from datetime import date, timedelta

from gamification import (
    BELOHNUNGEN,
    CHALLENGES,
    MAX_LEVEL,
    auswerten,
    berechne_punkte,
    berechne_level,
    fortschritt,
    lade_belohnungen,
    maskottchen_text,
    pruefe_challenges,
    pruefe_woche,
    vergebe_badge,
)


class TestGamification(unittest.TestCase):

    def test_punkte(self):
        ergebnisse = {
            "nachhaltige_strecke",
            "fleischfrei",
        }
        self.assertEqual(
            berechne_punkte(ergebnisse), 40
        )

    def test_level_2(self):
        self.assertEqual(berechne_level(100), 2)

    def test_level_5(self):
        self.assertEqual(berechne_level(410), 5)

    def test_fortschritt(self):
        self.assertAlmostEqual(fortschritt(90), 0.9)

    def test_nachhaltige_strecke(self):
        aktivitaeten = [
            (1, date.today(), "Mobilität",
             "Fahrrad", 10, "km")
        ]

        erfuellt = pruefe_challenges(aktivitaeten)

        self.assertIn("nachhaltige_strecke", erfuellt)

    def test_sieben_tage(self):
        start = date(2026, 11, 1)

        aktivitaeten = [
            (i + 1, start + timedelta(days=i),
             "Mobilität", "Auto", 10, "km")
            for i in range(7)
        ]

        erfuellt = pruefe_challenges(aktivitaeten)

        self.assertIn("sieben_tage", erfuellt)


def e(i, tag, kat, art, menge, einheit="km"):
    """Eintrag mit allen 8 Spalten, wie ihn die Datenbank liefert."""
    return (i, tag, kat, art, menge, einheit, None, None)


MO = date(2026, 11, 2)  # Montag, KW 45


class TestWochenChallenges(unittest.TestCase):

    def test_acht_spalten_werden_gelesen(self):
        erfuellt = pruefe_challenges([e(1, MO, "Mobilität", "Bahn", 12.0)])
        self.assertIn("nachhaltige_strecke", erfuellt)

    def test_woche_wird_erkannt(self):
        woche = [e(1, MO, "Mobilität", "Fahrrad", 5.0),
                 e(2, MO, "Fleischkonsum", "Kein Fleisch", 0, "g")]
        r = pruefe_woche(woche, [], woche_ist_vorbei=False, tage_bisher=1)
        self.assertTrue(r["mobilitaet"]["erledigt"])
        self.assertTrue(r["fleischfrei"]["erledigt"])
        self.assertFalse(r["wochenziel"]["erledigt"])

    def test_auto_zaehlt_nicht(self):
        r = pruefe_woche([e(1, MO, "Mobilität", "Auto", 30.0)], [], False)
        self.assertFalse(r["mobilitaet"]["erledigt"])

    def test_weniger_als_vorwoche(self):
        vorwoche = [e(1, MO - timedelta(days=7), "Mobilität", "Auto", 100.0)]
        woche = [e(10 + i, MO + timedelta(days=i), "Mobilität", "Auto", 5.0) for i in range(7)]
        r = pruefe_woche(woche, vorwoche, woche_ist_vorbei=True)
        self.assertTrue(r["wochenziel"]["erledigt"])
        self.assertTrue(r["weniger"]["erledigt"])

    def test_punkte_aus_erfolgen_und_wochen(self):
        daten = []
        for w in range(3):  # drei Wochen mit je einer Radfahrt und einem fleischfreien Tag
            tag = MO + timedelta(weeks=w)
            daten += [e(len(daten) + 1, tag, "Mobilität", "Fahrrad", 40.0),
                      e(len(daten) + 2, tag, "Fleischkonsum", "Kein Fleisch", 0, "g")]
        a = auswerten(daten, MO + timedelta(weeks=2, days=3))
        # Erfolge: nachhaltige_strecke 20 + fleischfrei 20 + drei_tage 30 + fuenf_aktivitaeten 30 = 100
        # Wochen: 3 x (20 + 20) = 120
        self.assertEqual(a["punkte"], 220)
        self.assertEqual(a["level"], 3)

    def test_alle_erfolge_ergeben_level_5(self):
        a = auswerten([], MO, freigeschaltet=set(CHALLENGES))
        self.assertEqual(a["level"], 5)
        self.assertEqual(a["bis_naechstes_level"], 90)  # 410 Punkte, Level 6 ab 500


class TestLevelUndBelohnungen(unittest.TestCase):
    """Level 1 bis 10, Abzeichen und EcoRewards (Ausbau Dezember 2026)."""

    def test_hoechstens_level_10(self):
        self.assertEqual(MAX_LEVEL, 10)
        self.assertEqual(berechne_level(900), 10)
        self.assertEqual(berechne_level(5000), 10)
        self.assertEqual(fortschritt(950), 1.0)

    def test_ein_abzeichen_pro_level(self):
        self.assertEqual(vergebe_badge(0), "🌱 Klima-Starter")
        self.assertEqual(vergebe_badge(400), "🏆 Klima-Champion")
        self.assertEqual(vergebe_badge(900), "👑 Klima-Legende")
        for punkte in range(0, 1000, 100):  # jedes Level hat ein Abzeichen
            self.assertTrue(vergebe_badge(punkte))

    def test_gutscheine_erst_ab_level_5(self):
        self.assertFalse(any(b["freigeschaltet"] for b in lade_belohnungen(399)))
        frei = [b["level"] for b in lade_belohnungen(400) if b["freigeschaltet"]]
        self.assertEqual(frei, [5])

    def test_alle_gutscheine_bei_level_10(self):
        belohnungen = lade_belohnungen(900)
        self.assertEqual(len(belohnungen), len(BELOHNUNGEN))
        self.assertTrue(all(b["freigeschaltet"] and not b["eingeloest"] for b in belohnungen))

    def test_maximales_level_in_auswertung(self):
        a = auswerten([], MO, freigeschaltet=set(CHALLENGES))
        a_max = dict(a, max_level=True)
        self.assertIn("höchste Level", maskottchen_text(a_max, True))

    def test_maskottchen_ohne_eintraege(self):
        self.assertIn("erste Aktivität", maskottchen_text(auswerten([], MO), False))


if __name__ == "__main__":
    unittest.main()
