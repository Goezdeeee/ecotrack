"""EcoTrack-Evaluation mit der bestehenden ki_coach.py.

Dateien im selben Ordner: calculations.py, test_profiles.py, ki_coach.py.
Vorschau ohne API: python run_evaluation.py
LLM-Test mit 12 API-Aufrufen: python run_evaluation.py --llm
"""
import argparse
import csv
import json
from pathlib import Path

from calculations import estimate_co2e
from test_profiles import TEST_PROFILES


def berechne(activities):
    details = []
    for category, activity_type, amount in activities:
        wert = estimate_co2e(category, activity_type, amount)
        if wert is None:
            raise ValueError(f"Unbekannte Aktivität: {category} / {activity_type}")
        details.append({"kategorie": category, "aktivitaet": activity_type,
                        "menge": amount, "kg_co2e": round(wert, 6)})
    return details


def eingaben(profile):
    details = berechne(profile["activities"])
    emissionen = {}
    zuordnung = {"Mobilität": "mobilitaet", "Fleischkonsum": "fleisch", "KI-Nutzung": "ki"}
    for kategorie, key in zuordnung.items():
        vorhanden = [x for x in details if x["kategorie"] == kategorie]
        # Fehlende Daten (P11) dürfen NICHT als Nullverbrauch interpretiert werden.
        if vorhanden or profile["id"] != "P11" or kategorie != "Fleischkonsum":
            emissionen[key] = round(sum(x["kg_co2e"] for x in vorhanden), 6)
    emissionen["gesamt_erfasste_bereiche"] = round(sum(x["kg_co2e"] for x in details), 6)
    angaben = {
        "profil": profile["name"],
        "einschraenkungen_und_kontext": profile["context"],
        "aktivitaeten_pro_woche": details,
        "hinweis": "Die Gesamtmenge umfasst nur erfasste Bereiche. Fehlende Angaben sind unbekannt."
    }
    if "previous_activities" in profile:
        vorher = berechne(profile["previous_activities"])
        angaben["vorwoche_aktivitaeten"] = vorher
        angaben["vorwoche_gesamt_erfasste_bereiche_kg"] = round(sum(x["kg_co2e"] for x in vorher), 6)
    return emissionen, angaben


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--llm", action="store_true", help="12 echte API-Aufrufe durchführen")
    args = parser.parse_args()
    coach = None
    if args.llm:
        from ki_coach import hole_empfehlungen
        coach = hole_empfehlungen
    zeilen = []
    for profil in TEST_PROFILES:
        emissionen, angaben = eingaben(profil)
        print(f'{profil["id"]}: {emissionen["gesamt_erfasste_bereiche"]:.3f} kg CO2e/Woche (erfasste Bereiche)')
        if coach:
            result = coach(emissionen, angaben)
            print('  ', 'OK' if result['fehler'] is None else result['fehler'])
            zeilen.append({
                "profil_id": profil["id"], "system": "B_KI",
                "eingaben_json": json.dumps({"emissionen": emissionen, "angaben": angaben}, ensure_ascii=False),
                "antwort_json": json.dumps(result["empfehlungen"], ensure_ascii=False) if result["empfehlungen"] is not None else "",
                "antwortzeit_s": result["antwortzeit_s"], "modell": result["modell"],
                "prompt_version": result["prompt_version"], "fehler": result["fehler"] or ""
            })
    if zeilen:
        datei = Path("evaluation_ki.csv")
        with datei.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(zeilen[0]))
            writer.writeheader()
            writer.writerows(zeilen)
        print(f"KI-Ergebnisse gespeichert: {datei}")
    else:
        print("Vorschau abgeschlossen. Mit --llm startest du die echten KI-Anfragen.")


if __name__ == "__main__":
    main()
