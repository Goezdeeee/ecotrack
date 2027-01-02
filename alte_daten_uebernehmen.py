"""Ordnet Einträge aus der Zeit vor den Nutzerkonten einem Konto zu.

Vor der Anmeldefunktion hatten Einträge keinen Besitzer (user_id ist leer). In der App
sieht sie deshalb niemand. Dieses Skript schiebt sie einmalig in ein Konto.

Start: .\\.venv\\Scripts\\python.exe alte_daten_uebernehmen.py BENUTZERNAME
"""
import sys

from database import ensure_schema, get_connection, nutzer_id

if __name__ == "__main__":
    name = sys.argv[1] if len(sys.argv) > 1 else input("In welches Konto übernehmen? ")
    ensure_schema()
    uid = nutzer_id(name)
    if uid is None:
        raise SystemExit(f"Kein Konto „{name}“ gefunden. Leg es zuerst in der App an.")
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM activities WHERE user_id IS NULL")
            anzahl = cursor.fetchone()[0]
            if anzahl == 0:
                raise SystemExit("Es gibt keine Einträge ohne Konto. Nichts zu tun.")
            if input(f"{anzahl} Einträge ohne Konto in „{name}“ übernehmen? (j/n) ").strip().lower() != "j":
                raise SystemExit("Abgebrochen, nichts geändert.")
            cursor.execute("UPDATE activities SET user_id = %s WHERE user_id IS NULL", (uid,))
    print(f"Fertig: {anzahl} Einträge gehören jetzt zu „{name}“.")
