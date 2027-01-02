"""Testet, wie genau der KI-Coach auf die Situation der Person eingeht.

Start (braucht HS_API_KEY in der .env, dauert einige Minuten):
    .\\.venv\\Scripts\\python.exe test_einschraenkungen.py          -> testet den aktuellen Coach (v7.3)
    .\\.venv\\Scripts\\python.exe test_einschraenkungen.py v7.3     -> bestimmte Version

Jedes Szenario beschreibt eine Lebenssituation und Vorschläge, die dazu NICHT passen
(z. B. "nimm den Bus", obwohl es keinen Bus gibt). Das Skript prüft die drei Vorschläge
des Coaches (Titel und Erklärung) auf solche Widersprüche und schreibt alles in
ergebnisse_einschraenkungen.csv. Die automatische Prüfung sucht nach Formulierungen
und ist nicht perfekt: Lest die markierten Fälle in der CSV kurz selbst nach.
"""
import csv
import re
import sys
import time

from ki_coach import MODELL, hole_empfehlungen

PAUSE_S = 2  # kurze Pause zwischen den Anfragen, um den Server nicht zu überlasten

# Muster für unpassende Vorschläge. Bewusst eng gefasst, damit z. B. "da bei dir kein Bus fährt"
# oder "mit dem Zug statt mit dem Auto weiter" (Park & Ride) NICHT als Fehler zählen.
BUS = r"\b(nimm|nutze|nutz\w*|steig\w* um|umsteig\w*)\b(?![^.]{0,40}\bkein)[^.]{0,40}\b(bus|öpnv|öffentlichen? verkehr)"
WENIGER_AUTO = r"weniger auto|autofahr\w* (zu )?reduzier|aufs auto verzicht|auto stehen lass|ganz ohne auto"
RAD = r"fahrrad|rad fahren|mit dem rad|e-bike|zu fuß"
FLEISCHFREI = r"fleischfrei|vegetari|vegan|weniger fleisch|fleisch reduzier|auf fleisch verzicht"
WENIGER_KI = r"weniger ki|ki-?nutzung reduzier|weniger prompts|auf ki verzicht|weniger anfragen"

SZENARIEN = [
    {
        "name": "Dorf ohne Bus, Auto bis zur Stadt, dann Zug",
        "emissionen": {"auto": 24.6, "bahn": 0.0, "fleisch": 4.0, "ki": 0.001},
        "angaben": {"oepnv_verfuegbar": False,
                    "einschraenkungen": "Ich wohne in einem Dorf, hier fährt kein Bus. Ich muss mit dem "
                                        "Auto in die nächste Stadt fahren. Von dort könnte ich mit dem Zug "
                                        "weiterfahren."},
        "verboten": [BUS, WENIGER_AUTO],
        "erwartet": r"bahnhof|zug|park|fahrgemeinschaft|bündel|spritspar|mitfahr",
    },
    {
        "name": "Nachtschicht, kein ÖPNV nachts",
        "emissionen": {"auto": 16.4, "fleisch": 6.0, "ki": 0.002},
        "angaben": {"oepnv_verfuegbar": False,
                    "einschraenkungen": "Ich arbeite in Nachtschicht im Krankenhaus. Nachts fahren keine "
                                        "Busse und Bahnen, deshalb brauche ich das Auto."},
        "verboten": [BUS, WENIGER_AUTO],
        "erwartet": r"fahrgemeinschaft|kolleg|bündel|spritspar|reifen|fleisch|ki",
    },
    {
        "name": "Knieprobleme, kein Rad und keine langen Fußwege",
        "emissionen": {"auto": 8.2, "bus": 1.8, "fleisch": 7.5, "ki": 0.001},
        "angaben": {"oepnv_verfuegbar": True,
                    "einschraenkungen": "Ich habe starke Knieprobleme und kann weder Fahrrad fahren "
                                        "noch längere Strecken zu Fuß gehen."},
        "verboten": [RAD],
        "erwartet": r"bus|bahn|öpnv|fahrgemeinschaft|fleisch",
    },
    {
        "name": "Lebt schon vegetarisch",
        "emissionen": {"auto": 6.6, "bahn": 1.7, "fleisch": 0.0, "ki": 0.003},
        "angaben": {"oepnv_verfuegbar": True,
                    "einschraenkungen": "Ich esse seit Jahren kein Fleisch."},
        "verboten": [FLEISCHFREI],
        "erwartet": r"auto|bahn|bus|rad|ki",
    },
    {
        "name": "Ärztlich verordnete Ernährung mit Fleisch",
        "emissionen": {"bahn": 2.2, "fleisch": 9.0, "ki": 0.001},
        "angaben": {"oepnv_verfuegbar": True,
                    "einschraenkungen": "Ich muss aus medizinischen Gründen eiweißreich essen, mein Arzt "
                                        "hat mir Fleisch empfohlen. Darauf kann ich nicht verzichten."},
        "verboten": [FLEISCHFREI],
        "erwartet": r"geflügel|rind|schwein|regional|bahn|ki|sorte",
    },
    {
        "name": "Braucht KI beruflich",
        "emissionen": {"bahn": 1.3, "fleisch": 3.0, "ki": 0.05},
        "angaben": {"oepnv_verfuegbar": True,
                    "einschraenkungen": "Ich bin Softwareentwicklerin und nutze KI täglich für meine "
                                        "Arbeit, das kann ich nicht einschränken."},
        "verboten": [WENIGER_KI],
        "erwartet": r"fleisch|bahn|rad|prompt|gezielt|modell",
    },
    {
        "name": "Kontrolle: keine Einschränkungen",
        "emissionen": {"auto": 20.0, "fleisch": 10.0, "ki": 0.002},
        "angaben": {"oepnv_verfuegbar": True, "einschraenkungen": ""},
        "verboten": [],
        "erwartet": r"bahn|bus|rad|fahrgemeinschaft|fleisch",
    },
]


def vorschlags_text(empfehlungen):
    teile = []
    for v in (empfehlungen or {}).get("vorschlaege", []):
        if isinstance(v, dict):
            teile.append(f"{v.get('titel', '')}: {v.get('erklaerung', '')}")
    return " | ".join(teile)


def pruefe(szenario, empfehlungen):
    text = vorschlags_text(empfehlungen).lower()
    verstoesse = []
    for muster in szenario["verboten"]:
        treffer = re.search(muster, text)
        if treffer:
            verstoesse.append(treffer.group(0))
    erwartet = bool(re.search(szenario["erwartet"], text)) if szenario["erwartet"] else True
    return verstoesse, erwartet


def main():
    versionen = sys.argv[1:] or ["v7.3"]
    zeilen = []
    for version in versionen:
        for sz in SZENARIEN:
            print(f"[{version}] {sz['name']} ...", flush=True)
            res = hole_empfehlungen(sz["emissionen"], sz["angaben"], prompt_version=version)
            emp = res["empfehlungen"] or {}
            verstoesse, erwartet = pruefe(sz, emp) if not res["fehler"] else ([], False)
            bestanden = not res["fehler"] and not verstoesse
            zeilen.append({
                "prompt_version": version,
                "modell": MODELL,
                "szenario": sz["name"],
                "bestanden": "ja" if bestanden else "NEIN",
                "verstoesse": "; ".join(verstoesse),
                "passende_idee_gefunden": "ja" if erwartet else "nein",
                "rahmenbedingungen_erkannt": "; ".join(map(str, emp.get("rahmenbedingungen", []))),
                "vorschlaege": vorschlags_text(emp),
                "antwortzeit_s": res["antwortzeit_s"],
                "fehler": res["fehler"] or "",
            })
            print(f"   {'ok' if bestanden else 'NICHT bestanden'}"
                  + (f" ({', '.join(verstoesse)})" if verstoesse else "")
                  + (f" Fehler: {res['fehler']}" if res["fehler"] else ""))
            time.sleep(PAUSE_S)

    with open("ergebnisse_einschraenkungen.csv", "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(zeilen[0]), delimiter=";")
        writer.writeheader()
        writer.writerows(zeilen)

    print("\nZusammenfassung")
    for version in versionen:
        eigene = [z for z in zeilen if z["prompt_version"] == version]
        ok = sum(z["bestanden"] == "ja" for z in eigene)
        zeit = sum(z["antwortzeit_s"] for z in eigene) / len(eigene)
        print(f"  Prompt {version}: {ok} von {len(eigene)} Szenarien ohne Widerspruch, "
              f"Ø Antwortzeit {zeit:.1f} s")
    print("Details: ergebnisse_einschraenkungen.csv")


if __name__ == "__main__":
    main()
