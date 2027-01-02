"""Offline-Tests für Passwörter und Registrierungsregeln (ohne Datenbank).

Start: .\\.venv\\Scripts\\python.exe test_konto.py
"""
import unittest

from database import passwort_hashen, passwort_pruefen, pruefe_registrierung


class TestPasswoerter(unittest.TestCase):

    def test_passwort_wird_nicht_im_klartext_gespeichert(self):
        h = passwort_hashen("geheim1234")
        self.assertNotIn("geheim1234", h)
        self.assertTrue(h.startswith("pbkdf2_sha256$"))

    def test_richtiges_und_falsches_passwort(self):
        h = passwort_hashen("geheim1234")
        self.assertTrue(passwort_pruefen("geheim1234", h))
        self.assertFalse(passwort_pruefen("Geheim1234", h))
        self.assertFalse(passwort_pruefen("", h))

    def test_gleiches_passwort_ergibt_verschiedene_hashes(self):
        self.assertNotEqual(passwort_hashen("geheim1234"), passwort_hashen("geheim1234"))  # Salt

    def test_kaputter_hash_gibt_false_statt_absturz(self):
        self.assertFalse(passwort_pruefen("x", "kein-hash"))


class TestRegistrierung(unittest.TestCase):

    def test_gueltig(self):
        self.assertIsNone(pruefe_registrierung("Goezde_1", "geheim1234", "geheim1234"))

    def test_regeln(self):
        self.assertIn("8 Zeichen", pruefe_registrierung("goezde", "kurz", "kurz"))
        self.assertIn("nicht überein", pruefe_registrierung("goezde", "geheim1234", "geheim12345"))
        self.assertIsNotNone(pruefe_registrierung("gö", "geheim1234", "geheim1234"))
        self.assertIsNotNone(pruefe_registrierung("mit leerzeichen", "geheim1234", "geheim1234"))


if __name__ == "__main__":
    unittest.main()
