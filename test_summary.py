"""Einfache Tests für die Schnittstelle zwischen Oberfläche und Empfehlungssystemen.

Start: python -m pytest   (oder ohne pytest: python test_summary.py)
"""
from datetime import date

from recommendations import regelbasierte_empfehlungen
from summary import build_summary, groesste_quelle

TAG = date(2026, 10, 26)
BEISPIEL = [
    (1, TAG, "Mobilität", "Auto", 100.0, "km"),
    (2, TAG, "Mobilität", "Bahn", 20.0, "km"),
    (3, TAG, "Fleischkonsum", "Rindfleisch", 200, "g"),
    (4, TAG, "Fleischkonsum", "Kein Fleisch", 0, "g"),
    (5, TAG, "KI-Nutzung", "Gemini-Textanfragen", 10, "Anfragen"),
]


def test_summen():
    s = build_summary(BEISPIEL)
    assert s["km_nach_verkehrsmittel"] == {"Auto": 100.0, "Bahn": 20.0}
    assert s["fleisch_g_nach_art"] == {"Rindfleisch": 200.0}
    assert s["ki_anfragen"] == 10
    assert abs(s["co2e_kg_nach_kategorie"]["Mobilität"] - (100 * 0.164 + 20 * 0.044)) < 1e-6
    assert abs(s["co2e_kg_nach_kategorie"]["Fleischkonsum"] - 0.2 * 25.5) < 1e-6
    assert abs(s["co2e_kg_gesamt"] - sum(s["co2e_kg_nach_kategorie"].values())) < 1e-6


def test_groesste_quelle():
    assert groesste_quelle(build_summary(BEISPIEL)) == "Mobilität"
    assert groesste_quelle(build_summary([])) is None


def test_einschraenkungen_werden_uebernommen():
    assert build_summary(BEISPIEL, "  Kein Bus im Dorf ")["einschraenkungen"] == "Kein Bus im Dorf"


def test_regeln_erkennen_vielfahrer():
    tipps = regelbasierte_empfehlungen(build_summary(BEISPIEL))
    assert any("Auto" in t for t in tipps)
    assert any("Rindfleisch" in t for t in tipps)


def test_neue_faktoren():
    from calculations import estimate_co2e
    assert abs(estimate_co2e("Mobilität", "Flugzeug (Inland)", 100) - 29.7) < 1e-9
    assert abs(estimate_co2e("Mobilität", "E-Roller (Sharing)", 10) - 0.61) < 1e-9
    assert abs(estimate_co2e("KI-Nutzung", "ChatGPT, Textanfrage", 100) - 0.0151) < 1e-9
    # Alte Einträge aus früheren Versionen bleiben berechenbar
    assert abs(estimate_co2e("KI-Nutzung", "Gemini-Textanfragen", 100) - 0.003) < 1e-9


def test_regel_flug():
    tipps = regelbasierte_empfehlungen(build_summary([(1, TAG, "Mobilität", "Flugzeug (Inland)", 500.0, "km")]))
    assert any("Flüge" in t for t in tipps)


def test_sonstiges_nutzt_gespeicherten_wert():
    s = build_summary([(1, TAG, "Sonstiges", "Autoreifen", 2.0, "Stück", 70.0, "2 Reifen gekauft")])
    assert s["co2e_kg_nach_kategorie"]["Sonstiges"] == 70.0
    assert s["sonstiges"][0]["beschreibung"] == "Autoreifen"


def test_ki_antwort_wird_gelesen():
    import coach
    alt_frage, alt_verbunden = coach._frage, coach.ist_verbunden
    coach.ist_verbunden = lambda: True
    coach._frage = lambda *a, **k: 'Gern! {"gegenstand": "Reifen", "menge": 2, "einheit": "Stück", "faktor": 35, "unsicherheit": "hoch", "begruendung": "x"}'
    try:
        v = coach.schaetze_sonstiges("2 Reifen")
        assert v["menge"] == 2.0 and v["faktor"] == 35.0
    finally:
        coach._frage, coach.ist_verbunden = alt_frage, alt_verbunden


def test_format_fuer_fatmas_coach():
    from coach import ki_eingaben
    e, angaben = ki_eingaben(build_summary(BEISPIEL), oepnv_verfuegbar=False)
    assert abs(e["mobilitaet"] - (100 * 0.164 + 20 * 0.044)) < 1e-6
    assert abs(e["fleisch"] - 5.1) < 1e-6
    assert "ÖPNV nicht praktikabel" in angaben["einschraenkungen_und_kontext"]
    assert {a["aktivitaet"] for a in angaben["aktivitaeten_pro_woche"]} >= {"Auto", "Bahn", "Rindfleisch"}


def test_fehlender_bereich_ist_unbekannt_nicht_null():
    from coach import ki_eingaben
    e, _ = ki_eingaben(build_summary([(1, TAG, "Mobilität", "Auto", 10.0, "km")]))
    assert "mobilitaet" in e and "fleisch" not in e and "ki" not in e
    e2, _ = ki_eingaben(build_summary([(1, TAG, "Fleischkonsum", "Kein Fleisch", 0, "g")]))
    assert e2["fleisch"] == 0.0


def test_regeln_ohne_daten():
    assert regelbasierte_empfehlungen(build_summary([])) != []


if __name__ == "__main__":
    for name, funktion in list(globals().items()):
        if name.startswith("test_"):
            funktion()
            print("ok ", name)
