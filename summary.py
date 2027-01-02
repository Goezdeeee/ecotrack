"""Gemeinsame Schnittstelle zwischen Oberfläche, regelbasiertem System und KI-Coach.

Beide Empfehlungssysteme bekommen genau dieses Dictionary. So arbeiten System A
(Regeln) und System B (KI) mit denselben Daten, und auch die fiktiven
Testprofile für die Evaluation können im selben Format angelegt werden.

Die CO₂e-Werte werden hier in Python berechnet. Das KI-Modell soll sie nur
interpretieren, nicht selbst rechnen.
"""
from calculations import estimate_co2e

KATEGORIEN = ["Mobilität", "Fleischkonsum", "KI-Nutzung", "Sonstiges"]


def co2e_fuer_eintrag(eintrag):
    """kg CO2e für einen Datenbankeintrag oder None, wenn nicht berechenbar.

    Bei "Sonstiges" kennt Python keinen Faktor; dort steht der Wert fest in der
    Datenbank (Spalte co2e_kg, Index 6). Alle anderen Kategorien rechnet Python neu.
    """
    if eintrag[2] == "Sonstiges":
        return eintrag[6] if len(eintrag) > 6 else None
    return estimate_co2e(eintrag[2], eintrag[3], eintrag[4])


def build_summary(aktivitaeten, einschraenkungen=""):
    """Fasst Aktivitäten eines Zeitraums zusammen.

    aktivitaeten: Liste von Tupeln (id, datum, kategorie, aktivitaet, menge, einheit[, co2e_kg, beschreibung]),
                  wie sie database.get_activities() liefert.
    einschraenkungen: Freitext des Nutzers, z. B. "Kein Bus in meinem Dorf".
    """
    summary = {
        "co2e_kg_gesamt": 0.0,
        "co2e_kg_nach_kategorie": {k: 0.0 for k in KATEGORIEN},
        "km_nach_verkehrsmittel": {},
        "co2e_kg_nach_verkehrsmittel": {},
        "fleisch_g_nach_art": {},
        "ki_anfragen": 0,
        "ki_nach_art": {},
        "sonstiges": [],
        "anzahl_eintraege": len(aktivitaeten),
        "kategorien_erfasst": sorted({e[2] for e in aktivitaeten}),
        "einschraenkungen": einschraenkungen.strip(),
    }

    for eintrag in aktivitaeten:
        kategorie, aktivitaet, menge, einheit = eintrag[2], eintrag[3], eintrag[4], eintrag[5]
        co2e = co2e_fuer_eintrag(eintrag) or 0.0
        summary["co2e_kg_gesamt"] += co2e
        if kategorie in summary["co2e_kg_nach_kategorie"]:
            summary["co2e_kg_nach_kategorie"][kategorie] += co2e

        if kategorie == "Mobilität":
            km = summary["km_nach_verkehrsmittel"]
            km[aktivitaet] = km.get(aktivitaet, 0.0) + float(menge)
            kg = summary["co2e_kg_nach_verkehrsmittel"]
            kg[aktivitaet] = kg.get(aktivitaet, 0.0) + co2e
        elif kategorie == "Fleischkonsum" and aktivitaet != "Kein Fleisch":
            g = summary["fleisch_g_nach_art"]
            g[aktivitaet] = g.get(aktivitaet, 0.0) + float(menge)
        elif kategorie == "KI-Nutzung":
            summary["ki_anfragen"] += int(menge)
            art = summary["ki_nach_art"]
            art[aktivitaet] = art.get(aktivitaet, 0) + int(menge)
        elif kategorie == "Sonstiges":
            summary["sonstiges"].append({
                "beschreibung": aktivitaet, "menge": float(menge), "einheit": einheit,
                "co2e_kg": co2e, "hinweis": "KI-Schätzung, unsicher",
            })

    return _runden(summary)


def _runden(wert):
    """Rundet alle Kommazahlen auf 6 Stellen, damit die Daten lesbar bleiben."""
    if isinstance(wert, dict):
        return {k: _runden(v) for k, v in wert.items()}
    if isinstance(wert, list):
        return [_runden(v) for v in wert]
    if isinstance(wert, float):
        return round(wert, 6)
    return wert


def groesste_quelle(summary):
    """Kategorie mit den meisten Emissionen oder None, wenn alles 0 ist."""
    kategorie, wert = max(summary["co2e_kg_nach_kategorie"].items(), key=lambda kv: kv[1])
    return kategorie if wert > 0 else None
