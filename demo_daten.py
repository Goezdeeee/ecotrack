"""Legt Beispieldaten für die Präsentation an (drei Wochen bis heute).

Start: .\\.venv\\Scripts\\python.exe demo_daten.py BENUTZERNAME

Das Konto muss es schon geben (in der App unter „Konto anlegen“).

Damit sind in der Demo Vorwochenvergleich, Verlauf, Mobilitätsvergleich,
Regeln, KI-Coach und Erfolge sichtbar. Die Einträge landen in derselben
Datenbank wie alle anderen. Einzelne Einträge kannst du in der App unter
„Erfassen“ wieder löschen.
"""
from datetime import date, timedelta

import sys

from database import ensure_schema, nutzer_id, save_activity

heute = date.today()
montag = heute - timedelta(days=heute.weekday())


def tag(woche, wochentag):
    """woche: 0 = diese Woche, 1 = letzte, 2 = vorletzte; wochentag: 0 = Montag"""
    return montag - timedelta(weeks=woche) + timedelta(days=wochentag)


EINTRAEGE = [
    # Vorletzte Woche: viel Auto, ein Flug
    (2, 0, "Mobilität", "Auto", 42.0, "km"),
    (2, 1, "Mobilität", "Auto", 42.0, "km"),
    (2, 2, "Fleischkonsum", "Rindfleisch", 250, "g"),
    (2, 3, "Mobilität", "Flugzeug (Inland)", 480.0, "km"),
    (2, 4, "KI-Nutzung", "ChatGPT, Textanfrage", 30, "Anfragen"),
    (2, 5, "Fleischkonsum", "Schweinefleisch", 200, "g"),
    # Letzte Woche: weniger Auto, mehr Bahn, ein fleischfreier Tag
    (1, 0, "Mobilität", "Auto", 42.0, "km"),
    (1, 1, "Mobilität", "Bahn", 38.0, "km"),
    (1, 2, "Fleischkonsum", "Kein Fleisch", 0, "g"),
    (1, 2, "Mobilität", "Fahrrad", 8.0, "km"),
    (1, 3, "Mobilität", "Bahn", 38.0, "km"),
    (1, 4, "Fleischkonsum", "Geflügel", 180, "g"),
    (1, 5, "KI-Nutzung", "Gemini, Textanfrage", 25, "Anfragen"),
    (1, 6, "Mobilität", "E-Roller (Sharing)", 4.0, "km"),
]
# Diese Woche: bis heute jeden Tag etwas, damit "jeden Tag erfassen" sichtbar läuft
DIESE_WOCHE = [
    ("Mobilität", "Bahn", 38.0, "km"),
    ("Fleischkonsum", "Kein Fleisch", 0, "g"),
    ("Mobilität", "Auto", 42.0, "km"),
    ("KI-Nutzung", "Claude, Textanfrage", 15, "Anfragen"),
    ("Mobilität", "Fahrrad", 10.0, "km"),
    ("Fleischkonsum", "Rindfleisch", 150, "g"),
    ("Mobilität", "Bus", 12.0, "km"),
]

if __name__ == "__main__":
    name = sys.argv[1] if len(sys.argv) > 1 else input("Für welchen Benutzernamen? ")
    ensure_schema()
    uid = nutzer_id(name)
    if uid is None:
        raise SystemExit(f"Kein Konto „{name}“ gefunden. Leg es zuerst in der App an.")
    antwort = input(f"{len(EINTRAEGE) + heute.weekday() + 2} Beispieleinträge für „{name}“ anlegen? (j/n) ")
    if antwort.strip().lower() != "j":
        raise SystemExit("Abgebrochen, nichts gespeichert.")
    for woche, wtag, kategorie, art, menge, einheit in EINTRAEGE:
        save_activity(tag(woche, wtag), kategorie, art, menge, einheit, user_id=uid)
    for i in range(heute.weekday() + 1):
        kategorie, art, menge, einheit = DIESE_WOCHE[i]
        save_activity(tag(0, i), kategorie, art, menge, einheit, user_id=uid)
    save_activity(tag(1, 4), "Sonstiges", "Autoreifen", 2, "Stück", co2e_kg=70.0,
                  beschreibung="Beispiel: 2 neue Autoreifen gekauft", user_id=uid)
    print("Fertig. Starte die App neu oder lade die Seite neu.")
