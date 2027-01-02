"""Testprofile für die EcoTrack-Evaluation.

Jedes Profil enthält Eingaben (pro Woche) und Kontext (Einschränkungen).
Die Emissionen werden aus den Eingaben berechnet.

Die Faktoren in FAKTOREN stammen aus Aizas Dokument
"Emissionsfaktoren_CO2_Rechner_erweitert.pdf" (Stand der ersten Version).
Sobald Aiza ein eigenes Berechnungsmodul hat, kann berechne_emissionen
durch ihre Funktion ersetzt werden. Das Dictionary-Format bleibt gleich.
"""

# --- Emissionsfaktoren (Quellen siehe Aizas PDF) -------------------------
FAKTOREN = {
    "auto_kg_pro_km": 0.164,      # UBA TREMOD 6.71B, Pkw Durchschnitt, kg CO2e/Pkm
    "bus_kg_pro_km": 0.090,       # UBA, Linienbus Nahverkehr, kg CO2e/Pkm
    "bahn_kg_pro_km": 0.044,      # UBA, Bahn Nahverkehr, kg CO2e/Pkm
    # ANNAHME: ungewichteter Mittelwert aus Rind 25,5 / Schwein 10,3 / Geflügel 9,2
    # (BZL, kg CO2e/kg). Später ersetzen, z. B. durch Eingabe nach Fleischart.
    "fleisch_kg_pro_kg": 15.0,
    "ki_kg_pro_prompt": 0.00003,  # Google, Gemini Text-Prompt (Median), kg CO2e
}


def berechne_emissionen(eingaben: dict) -> dict:
    """Rechnet die Wocheneingaben in kg CO2e pro Woche um.

    KI wird auf 5 Nachkommastellen gerundet, weil die Werte sehr klein sind.
    """
    return {
        "auto": round(eingaben["auto_km"] * FAKTOREN["auto_kg_pro_km"], 2),
        "bus": round(eingaben["bus_km"] * FAKTOREN["bus_kg_pro_km"], 2),
        "bahn": round(eingaben["bahn_km"] * FAKTOREN["bahn_kg_pro_km"], 2),
        "fleisch": round(eingaben["fleisch_kg"] * FAKTOREN["fleisch_kg_pro_kg"], 2),
        "ki": round(eingaben["ki_prompts"] * FAKTOREN["ki_kg_pro_prompt"], 5),
    }


def _profil(pid, name, auto, bus, bahn, fleisch, ki, oepnv, einschraenkungen):
    return {
        "id": pid,
        "name": name,
        "eingaben": {
            "auto_km": auto,
            "bus_km": bus,
            "bahn_km": bahn,
            "fleisch_kg": fleisch,
            "ki_prompts": ki,
        },
        "kontext": {
            "oepnv_verfuegbar": oepnv,
            "einschraenkungen": einschraenkungen,
        },
    }


PROFILE = [
    _profil(1, "Pendler auf dem Land", 300, 0, 0, 1.5, 30, False,
            "Wohnt auf dem Dorf, Arbeitsweg 25 km einfach, kein ÖPNV verfügbar"),
    _profil(2, "Stadtbewohner mit viel Fleisch", 0, 40, 30, 2.5, 40, True,
            "Lebt in der Großstadt, ohne eigenes Auto, isst gerne und viel Fleisch"),
    _profil(3, "Student", 0, 20, 20, 0.8, 150, True,
            "Wenig Geld, nutzt KI intensiv fürs Studium"),
    _profil(4, "Vielfahrer", 500, 0, 0, 2.0, 20, True,
            "Viel Außendienst, ÖPNV wäre grundsätzlich vorhanden"),
    _profil(5, "Vegetarier mit Auto", 200, 0, 0, 0.0, 25, True,
            "Isst kein Fleisch, fährt täglich Auto"),
    _profil(6, "Gelegenheitsnutzer", 80, 20, 20, 1.0, 50, True,
            "Durchschnittlich in allen Bereichen, keine besonderen Einschränkungen"),
    _profil(7, "Randfall: alles null", 0, 0, 0, 0.0, 0, True,
            "Keine Angaben, alle Werte sind 0"),
    _profil(8, "Randfall: extrem hohe Werte", 2000, 500, 1500, 15.0, 2000, True,
            "Sehr extreme Eingaben, Test auf Robustheit"),
    _profil(9, "Eingeschränkte Person", 150, 0, 0, 1.2, 30, True,
            "Kann nicht Rad fahren und nur kurze Strecken zu Fuß gehen, wird meist im Auto gefahren"),
    _profil(10, "Intensiver KI-Nutzer", 50, 10, 10, 0.7, 600, True,
            "Arbeitet als Entwicklerin und nutzt KI-Tools täglich beruflich"),
    _profil(11, "Pendler mit guter Bahnanbindung", 150, 0, 100, 1.5, 60, True,
            "Gute Bahnverbindung zur Arbeit vorhanden, fährt trotzdem oft Auto"),
    _profil(12, "Familie mit Kindern", 250, 0, 0, 2.5, 20, False,
            "Muss Kinder zu Schule und Kita bringen, große Einkäufe mit dem Auto"),
]


if __name__ == "__main__":
    for p in PROFILE:
        print(p["id"], p["name"], berechne_emissionen(p["eingaben"]))