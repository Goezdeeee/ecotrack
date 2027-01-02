"""Evaluiert EcoTrack-System A mit denselben 12 Profilen wie System B.

Im Projektverzeichnis ausführen: python run_evaluation_regeln.py
Benötigt: test_profiles.py, recommendations.py, summary.py, calculations.py
"""

import csv
import json
import time
from pathlib import Path

from recommendations import regelbasierte_empfehlungen
from summary import build_summary
from test_profiles import TEST_PROFILES


OUTPUT = Path(__file__).with_name("evaluation_regeln.csv")


def als_datenbankeintraege(activities):
    """Wandelt (Kategorie, Aktivität, Menge) in build_summary-Tupel um."""
    eintraege = []
    for index, (kategorie, aktivitaet, menge) in enumerate(activities, start=1):
        einheit = {"Mobilität": "km", "Fleischkonsum": "g", "KI-Nutzung": "Vorgänge"}[kategorie]
        eintraege.append((index, "2026-12-01", kategorie, aktivitaet, menge, einheit))
    return eintraege


def main():
    spalten = [
        "profil_id", "system", "profil_name", "kontext", "erwartung",
        "summary_json", "antwort_json", "anzahl_empfehlungen",
        "antwortzeit_s", "fehler",
    ]
    zeilen = []

    for profil in TEST_PROFILES:
        start = time.perf_counter()
        fehler = ""
        summary = None
        tipps = []
        try:
            summary = build_summary(
                als_datenbankeintraege(profil["activities"]),
                einschraenkungen=profil.get("context", ""),
            )
            tipps = regelbasierte_empfehlungen(summary)
        except Exception as exc:
            fehler = f"{type(exc).__name__}: {exc}"

        dauer = round(time.perf_counter() - start, 6)
        zeilen.append({
            "profil_id": profil["id"],
            "system": "A_Regeln",
            "profil_name": profil["name"],
            "kontext": profil.get("context", ""),
            "erwartung": profil.get("expected", ""),
            "summary_json": json.dumps(summary, ensure_ascii=False) if summary is not None else "",
            "antwort_json": json.dumps(tipps, ensure_ascii=False),
            "anzahl_empfehlungen": len(tipps),
            "antwortzeit_s": dauer,
            "fehler": fehler,
        })
        status = f"FEHLER: {fehler}" if fehler else f"OK – {len(tipps)} Empfehlung(en)"
        print(f"{profil['id']}: {status}")

    with OUTPUT.open("w", encoding="utf-8-sig", newline="") as datei:
        writer = csv.DictWriter(datei, fieldnames=spalten)
        writer.writeheader()
        writer.writerows(zeilen)

    print(f"\nErgebnisse gespeichert: {OUTPUT}")
    print(f"Erfolgreich: {sum(not z['fehler'] for z in zeilen)}/{len(zeilen)}")


if __name__ == "__main__":
    main()
