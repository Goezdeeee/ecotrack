"""Schickt alle Testprofile durch den KI-Coach und speichert die Ergebnisse.

Aufruf:
    python evaluation.py        -> alle Profile
    python evaluation.py 3      -> nur die ersten 3 Profile (zum Testen)

Ausgabe (Dateiname enthält Prompt-Version und Modell):
    ergebnisse_v2_small.csv   (für Excel, Trennzeichen Semikolon)
    ergebnisse_v2_small.json  (vollständige Rohdaten)
"""

import csv
import json
import re
import sys
import time
from datetime import datetime

from ki_coach import PROMPT_VERSION, MODELL, hole_empfehlungen
from testprofile import PROFILE, berechne_emissionen

PAUSE_S = 10          # Pause zwischen den Aufrufen (Groq: Token-Limit pro Minute)
RETRY_PAUSE_S = 40    # Wartezeit bei Rate-Limit (429)


def frage_ki(emissionen: dict, kontext: dict) -> dict:
    """Ruft die KI auf und versucht es bei einem Rate-Limit einmal erneut."""
    res = hole_empfehlungen(emissionen, kontext)
    if res["fehler"] and "429" in res["fehler"]:
        print(f"   Rate-Limit erreicht, warte {RETRY_PAUSE_S} s und versuche es erneut ...")
        time.sleep(RETRY_PAUSE_S)
        res = hole_empfehlungen(emissionen, kontext)
    return res


def flache_zeile(profil: dict, emissionen: dict, res: dict) -> dict:
    """Macht aus einem Ergebnis eine Zeile für die CSV."""
    emp = res["empfehlungen"] or {}
    vorschlaege = emp.get("vorschlaege", []) if isinstance(emp, dict) else []

    def vorschlag(i):
        if i < len(vorschlaege) and isinstance(vorschlaege[i], dict):
            v = vorschlaege[i]
            return f'{v.get("titel", "")}: {v.get("erklaerung", "")} [{v.get("bereich", "")}]'
        return ""

    return {
        "profil_id": profil["id"],
        "profil_name": profil["name"],
        "eingaben": json.dumps(profil["eingaben"], ensure_ascii=False),
        "kontext": json.dumps(profil["kontext"], ensure_ascii=False),
        "emissionen_kg_pro_woche": json.dumps(emissionen, ensure_ascii=False),
        "modell": res["modell"],
        "prompt_version": res["prompt_version"],
        "antwortzeit_s": res["antwortzeit_s"],
        "groesste_quellen": ", ".join(emp.get("groesste_quellen", [])) if emp else "",
        "bewertung_ki": emp.get("bewertung", "") if emp else "",
        "vorschlag_1": vorschlag(0),
        "vorschlag_2": vorschlag(1),
        "vorschlag_3": vorschlag(2),
        "anzahl_vorschlaege": len(vorschlaege),
        "prognose": emp.get("prognose", "") if emp else "",
        "fehler": res["fehler"] or "",
        "zeitstempel": datetime.now().isoformat(timespec="seconds"),
    }


def main():
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else len(PROFILE)
    profile = PROFILE[:limit]

    zeilen, rohdaten = [], []
    print(f"Starte Evaluation: {len(profile)} Profile, Modell {MODELL}, Prompt {PROMPT_VERSION}\n")

    for i, p in enumerate(profile, start=1):
        print(f"[{i}/{len(profile)}] {p['name']} ...")
        emissionen = berechne_emissionen(p["eingaben"])
        res = frage_ki(emissionen, p["kontext"])

        if res["fehler"]:
            print(f"   FEHLER: {res['fehler']}")
        else:
            print(f"   OK ({res['antwortzeit_s']} s)")

        zeilen.append(flache_zeile(p, emissionen, res))
        rohdaten.append({"profil": p, "emissionen": emissionen, "ergebnis": res})

        if i < len(profile):
            time.sleep(PAUSE_S)

    modell_kurz = re.sub(r"[^A-Za-z0-9_-]", "_", MODELL)
    csv_name = f"ergebnisse_{PROMPT_VERSION}_{modell_kurz}.csv"
    json_name = f"ergebnisse_{PROMPT_VERSION}_{modell_kurz}.json"

    # utf-8-sig und Semikolon: öffnet sich in deutschem Excel mit korrekten Umlauten
    with open(csv_name, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(zeilen[0].keys()), delimiter=";")
        writer.writeheader()
        writer.writerows(zeilen)

    with open(json_name, "w", encoding="utf-8") as f:
        json.dump(rohdaten, f, ensure_ascii=False, indent=2)

    zeiten = [z["antwortzeit_s"] for z in zeilen if not z["fehler"]]
    fehler = sum(1 for z in zeilen if z["fehler"])
    print(f"\nFertig. Gespeichert in {csv_name} und {json_name}")
    if zeiten:
        print(f"Antwortzeit: Ø {sum(zeiten) / len(zeiten):.2f} s, "
              f"min {min(zeiten):.2f} s, max {max(zeiten):.2f} s")
    print(f"Fehler: {fehler} von {len(zeilen)}")


if __name__ == "__main__":
    main()