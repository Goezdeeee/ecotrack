"""Testet, bei wie vielen Freitext-Eingaben die KI unter „Sonstiges“ eine Schätzung liefert.

Start (braucht HS_API_KEY in der .env, dauert einige Minuten):
    .\\.venv\\Scripts\\python.exe test_sonstiges_ki.py         -> vergleicht alten (v1) und neuen Prompt (v2)
    .\\.venv\\Scripts\\python.exe test_sonstiges_ki.py v2      -> nur der neue Prompt

Ergebnis: ergebnisse_sonstiges.csv mit Schätzung, Annahmen, Unsicherheit und Antwortzeit
je Eingabe. Ob die Zahlen stimmen, prüft das Skript nicht (dafür fehlen belegte Werte);
es misst, ob die KI überhaupt eine nachvollziehbare Schätzung liefert.
"""
import csv
import sys
import time

from coach import KIFehler, schaetze_sonstiges

PAUSE_S = 2

EINGABEN = [
    # Kosmetik und Pflege (hat mit dem alten Prompt oft nicht geklappt)
    "Ich habe mir ein neues Puder gekauft",
    "neue Gesichtscreme",
    "Shampoo gekauft",
    "eine Zahnbürste",
    # Kleidung und Alltag
    "ein T-Shirt aus Baumwolle gekauft",
    "neue Jeans",
    "ein Taschenbuch gekauft",
    "Blumenstrauß gekauft",
    # Elektronik und Größeres (hat schon vorher funktioniert)
    "neues Handy",
    "2 Autoreifen gekauft",
    # Tätigkeiten und Energie
    "10 Minuten warm geduscht",
    "Waschmaschine laufen lassen",
    "Pizza beim Lieferdienst bestellt",
    # Unsinn: hier SOLL die KI ablehnen
    "hallo",
]
SOLL_ABLEHNEN = {"hallo"}


def main():
    versionen = sys.argv[1:] or ["v1", "v2"]
    zeilen = []
    for version in versionen:
        for text in EINGABEN:
            print(f"[{version}] {text} ...", flush=True)
            zeile = {"prompt_version": version, "eingabe": text}
            start = time.perf_counter()
            try:
                v = schaetze_sonstiges(text, prompt_version=version)
                if v is None:
                    raise SystemExit("HS_API_KEY fehlt in der .env.")
                ergebnis = v["menge"] * v["faktor"] if v["faktor"] is not None else None
                erwartet_ablehnung = text in SOLL_ABLEHNEN
                geschafft = (ergebnis is None) if erwartet_ablehnung else (ergebnis is not None and ergebnis > 0)
                zeile.update({
                    "richtig_behandelt": "ja" if geschafft else "NEIN",
                    "gegenstand": v["gegenstand"], "produktgruppe": v["produktgruppe"],
                    "menge": v["menge"], "einheit": v["einheit"], "annahmen": v["annahmen"],
                    "faktor_kg_pro_einheit": v["faktor"],
                    "ergebnis_kg": round(ergebnis, 4) if ergebnis is not None else "",
                    "unsicherheit": v["unsicherheit"], "begruendung": v["begruendung"],
                    "versuche": v["versuche"], "antwortzeit_s": v["antwortzeit_s"], "fehler": "",
                })
                print(f"   {'ok' if geschafft else 'NICHT geschafft'}: "
                      f"{zeile['ergebnis_kg'] or '-'} kg, Unsicherheit {v['unsicherheit']}")
            except KIFehler as fehler:
                zeile.update({"richtig_behandelt": "NEIN", "fehler": str(fehler),
                              "antwortzeit_s": round(time.perf_counter() - start, 2)})
                print(f"   Fehler: {fehler}")
            zeilen.append(zeile)
            time.sleep(PAUSE_S)

    spalten = ["prompt_version", "eingabe", "richtig_behandelt", "gegenstand", "produktgruppe", "menge",
               "einheit", "annahmen", "faktor_kg_pro_einheit", "ergebnis_kg", "unsicherheit",
               "begruendung", "versuche", "antwortzeit_s", "fehler"]
    with open("ergebnisse_sonstiges.csv", "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=spalten, delimiter=";", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(zeilen)

    print("\nZusammenfassung")
    for version in versionen:
        eigene = [z for z in zeilen if z["prompt_version"] == version]
        ok = sum(z["richtig_behandelt"] == "ja" for z in eigene)
        zeit = sum(z.get("antwortzeit_s") or 0 for z in eigene) / len(eigene)
        print(f"  Prompt {version}: {ok} von {len(eigene)} Eingaben richtig behandelt, Ø {zeit:.1f} s")
    print("Details: ergebnisse_sonstiges.csv")


if __name__ == "__main__":
    main()
