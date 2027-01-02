"""CO2e-Schätzungen auf Basis der von Aiza zusammengestellten Faktoren.

Alle Faktoren stammen aus "Emissionsfaktoren für den CO₂-Rechner" (inkl. Ergänzung
Flugzeug, E-Roller und KI-Nutzung). Ausnahme: Auslandsflüge, dafür gibt es beim deutschen
UBA keine Werte je Pkm; sie stammen vom Umweltbundesamt Österreich. Die Quelle steht
jeweils in QUELLEN.
"""

# kg CO2e pro Personenkilometer
MOBILITY_FACTORS = {
    "Auto": 0.164,
    "Bus": 0.090,
    "Bahn": 0.044,
    "E-Roller (privat)": 0.042,
    "E-Roller (Sharing)": 0.061,
    "Flugzeug (Inland)": 0.297,
    # Umweltbundesamt Österreich, Datenbasis 2024, inkl. Nicht-CO2-Effekten (Faktor 2)
    "Flugzeug (Ausland, bis 1.000 km)": 0.236,
    "Flugzeug (Ausland, 1.000 bis 4.000 km)": 0.248,
    "Flugzeug (Ausland, über 4.000 km)": 0.154,
    "Fahrrad": 0.0,
    "Zu Fuß": 0.0,
}

# Verkehrsmittel, mit denen die Übersicht die Strecken einer Woche vergleicht.
# Flüge sind bewusst nicht dabei: Alltagsstrecken fliegt man nicht.
VERGLEICH_VERKEHRSMITTEL = ["Auto", "Bus", "Bahn", "E-Roller (Sharing)", "Fahrrad"]

# Alte Namen aus früheren Versionen, damit gespeicherte Flüge berechenbar bleiben.
MOBILITY_ALIASE = {
    "Flugzeug (Ausland, Kurzstrecke)": "Flugzeug (Ausland, bis 1.000 km)",
    "Flugzeug (Ausland, Langstrecke)": "Flugzeug (Ausland, über 4.000 km)",
}

# kg CO2e pro kg Fleisch
MEAT_FACTORS = {
    "Rindfleisch": 25.5,
    "Schweinefleisch": 10.3,
    "Geflügel": 9.2,
    "Kein Fleisch": 0.0,
}

# kg pro Vorgang. Gemini = CO2e (Messung von Google); die übrigen Werte sind
# energiebedingtes CO2 (Wh × 0,445 kg CO2/kWh, globaler Strommix 2024 laut IEA).
KI_FACTORS = {
    "Gemini, Textanfrage": 0.00003,
    "ChatGPT, Textanfrage": 0.000151,
    "Claude, Textanfrage": 0.000423,
    "KI-Bildgenerierung": 0.001294,
}

# Alte Namen aus früheren Versionen, damit gespeicherte Einträge berechenbar bleiben.
KI_ALIASE = {
    "Gemini-Textanfragen": "Gemini, Textanfrage",
    "KI-Textanfragen": "Gemini, Textanfrage",
}

QUELLEN = {
    "Auto": "UBA, TREMOD 6.71B, Bezugsjahr 2024",
    "Bus": "UBA, TREMOD 6.71B, Bezugsjahr 2024 (Linienbus, Nahverkehr)",
    "Bahn": "UBA, TREMOD 6.71B, Bezugsjahr 2024 (Nahverkehr)",
    "E-Roller (privat)": "OECD/ITF 2024, Lebenszyklus",
    "E-Roller (Sharing)": "OECD/ITF 2024, Lebenszyklus",
    "Flugzeug (Inland)": "UBA, Bezugsjahr 2023, inkl. Nicht-CO₂-Effekten",
    "Flugzeug (Ausland, bis 1.000 km)": "Umweltbundesamt Österreich, Datenbasis 2024 (Stand Mai 2026), inkl. Nicht-CO₂-Effekten (Faktor 2)",
    "Flugzeug (Ausland, 1.000 bis 4.000 km)": "Umweltbundesamt Österreich, Datenbasis 2024 (Stand Mai 2026), inkl. Nicht-CO₂-Effekten (Faktor 2)",
    "Flugzeug (Ausland, über 4.000 km)": "Umweltbundesamt Österreich, Datenbasis 2024 (Stand Mai 2026), inkl. Nicht-CO₂-Effekten (Faktor 2)",
    "Rindfleisch": "BZL / WWF",
    "Schweinefleisch": "BZL / WWF",
    "Geflügel": "BZL / WWF",
    "Gemini, Textanfrage": "Google, Messung Mai 2025 (CO₂e)",
    "ChatGPT, Textanfrage": "OpenAI-Angabe 2025, 0,34 Wh (nur CO₂ aus Strom)",
    "Claude, Textanfrage": "unabhängiger Benchmark, ca. 0,95 Wh (nur CO₂ aus Strom)",
    "KI-Bildgenerierung": "Luccioni et al. 2024, 2,907 Wh (nur CO₂ aus Strom)",
}


def ki_faktor(activity_type):
    """Faktor für eine KI-Aktivität, auch für alte Namen; None, wenn unbekannt."""
    return KI_FACTORS.get(KI_ALIASE.get(activity_type, activity_type))


def estimate_co2e(category, activity_type, amount):
    """Liefert geschätzte kg CO2e oder None, falls keine Berechnung möglich ist."""
    amount = float(amount)
    if category == "Mobilität":
        factor = MOBILITY_FACTORS.get(MOBILITY_ALIASE.get(activity_type, activity_type))
        return amount * factor if factor is not None else None
    if category == "Fleischkonsum":
        factor = MEAT_FACTORS.get(activity_type)
        return (amount / 1000) * factor if factor is not None else None
    if category == "KI-Nutzung":
        factor = ki_faktor(activity_type)
        return amount * factor if factor is not None else None
    return None
