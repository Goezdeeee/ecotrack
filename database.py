"""PostgreSQL-Zugriff für EcoTrack: Nutzerkonten, Aktivitäten und KI-Limit.

Jede Aktivität gehört einem Nutzer (Spalte user_id). Alle Lese- und Schreibzugriffe
verlangen deshalb die ID des angemeldeten Nutzers, damit niemand fremde Daten sieht.
Passwörter werden nie im Klartext gespeichert, sondern als PBKDF2-Hash mit Salt.
"""
import hashlib
import hmac
import os
import re
import secrets

import psycopg
from dotenv import load_dotenv

load_dotenv()

PBKDF2_RUNDEN = 240_000
BENUTZERNAME_MUSTER = re.compile(r"^[a-z0-9._-]{3,30}$")
MIN_PASSWORT_LAENGE = 8


class KontoFehler(Exception):
    """Registrierung nicht möglich (Name vergeben, Passwort zu kurz usw.)."""


def get_connection():
    return psycopg.connect(
        host=os.getenv("DB_HOST"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        sslmode=os.getenv("DB_SSLMODE", "prefer"),
        connect_timeout=10,
    )


def ensure_schema():
    """Legt alle Tabellen an bzw. ergänzt fehlende Spalten. Kann gefahrlos mehrfach laufen,
    auch auf einer leeren Online-Datenbank.

    users:        Nutzerkonten (Benutzername klein geschrieben, Passwort nur als Hash)
    activities:   Einträge; co2e_kg/beschreibung für "Sonstiges", user_id für die Zuordnung
    ki_nutzung:   Zeitpunkte der KI-Anfragen, für das Tageslimit pro Nutzer
    """
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id SERIAL PRIMARY KEY,
                    benutzername VARCHAR(30) NOT NULL UNIQUE,
                    passwort_hash TEXT NOT NULL,
                    erstellt_am TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS activities (
                    id SERIAL PRIMARY KEY,
                    activity_date DATE NOT NULL,
                    category VARCHAR(50) NOT NULL,
                    activity_type VARCHAR(100) NOT NULL,
                    amount DOUBLE PRECISION NOT NULL,
                    unit VARCHAR(20) NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            cursor.execute("ALTER TABLE activities ADD COLUMN IF NOT EXISTS co2e_kg DOUBLE PRECISION")
            cursor.execute("ALTER TABLE activities ADD COLUMN IF NOT EXISTS beschreibung TEXT")
            cursor.execute("ALTER TABLE activities ADD COLUMN IF NOT EXISTS user_id INTEGER "
                           "REFERENCES users(id) ON DELETE CASCADE")
            cursor.execute("CREATE INDEX IF NOT EXISTS activities_user_idx ON activities (user_id)")
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS ki_nutzung (
                    id SERIAL PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    zweck VARCHAR(30) NOT NULL,
                    zeitpunkt TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)


# ---------------------------------------------------------------------------
# Passwörter und Konten
# ---------------------------------------------------------------------------
def passwort_hashen(passwort):
    salt = secrets.token_bytes(16)
    wert = hashlib.pbkdf2_hmac("sha256", passwort.encode("utf-8"), salt, PBKDF2_RUNDEN)
    return f"pbkdf2_sha256${PBKDF2_RUNDEN}${salt.hex()}${wert.hex()}"


def passwort_pruefen(passwort, gespeichert):
    try:
        verfahren, runden, salt_hex, wert_hex = gespeichert.split("$")
        if verfahren != "pbkdf2_sha256":
            return False
        wert = hashlib.pbkdf2_hmac("sha256", passwort.encode("utf-8"), bytes.fromhex(salt_hex), int(runden))
        return hmac.compare_digest(wert.hex(), wert_hex)
    except (ValueError, AttributeError):
        return False


def benutzername_normalisieren(name):
    return (name or "").strip().lower()


def pruefe_registrierung(name, passwort, wiederholung):
    """Gibt eine Fehlermeldung zurück oder None, wenn alles passt (ohne Datenbank)."""
    name = benutzername_normalisieren(name)
    if not BENUTZERNAME_MUSTER.match(name):
        return ("Der Benutzername muss 3 bis 30 Zeichen lang sein und darf nur Buchstaben ohne Umlaute, "
                "Zahlen, Punkt, Bindestrich und Unterstrich enthalten.")
    if len(passwort or "") < MIN_PASSWORT_LAENGE:
        return f"Das Passwort muss mindestens {MIN_PASSWORT_LAENGE} Zeichen lang sein."
    if passwort != wiederholung:
        return "Die beiden Passwörter stimmen nicht überein."
    return None


def registriere_nutzer(name, passwort):
    """Legt ein Konto an und gibt die Nutzer-ID zurück."""
    name = benutzername_normalisieren(name)
    try:
        with get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    "INSERT INTO users (benutzername, passwort_hash) VALUES (%s, %s) RETURNING id",
                    (name, passwort_hashen(passwort)),
                )
                return cursor.fetchone()[0]
    except psycopg.errors.UniqueViolation as fehler:
        raise KontoFehler("Dieser Benutzername ist schon vergeben.") from fehler


def anmelden(name, passwort):
    """Gibt die Nutzer-ID zurück oder None, wenn Name oder Passwort falsch sind."""
    name = benutzername_normalisieren(name)
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("SELECT id, passwort_hash FROM users WHERE benutzername = %s", (name,))
            zeile = cursor.fetchone()
    if zeile and passwort_pruefen(passwort or "", zeile[1]):
        return zeile[0]
    passwort_hashen("ausgleich")  # gleiche Rechenzeit, auch wenn es den Namen nicht gibt
    return None


def loesche_nutzer(user_id):
    """Löscht das Konto und über ON DELETE CASCADE alle seine Einträge, Erfolge und Gutscheine."""
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("DELETE FROM users WHERE id = %s", (user_id,))
            return cursor.rowcount > 0


def nutzer_id(name):
    """ID zu einem Benutzernamen oder None (für Hilfsskripte wie demo_daten.py)."""
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("SELECT id FROM users WHERE benutzername = %s", (benutzername_normalisieren(name),))
            zeile = cursor.fetchone()
            return zeile[0] if zeile else None


# ---------------------------------------------------------------------------
# Aktivitäten (immer nur die des angemeldeten Nutzers)
# ---------------------------------------------------------------------------
def save_activity(activity_date, category, activity_type, amount, unit, co2e_kg=None, beschreibung=None,
                  user_id=None):
    if user_id is None:
        raise ValueError("save_activity braucht die user_id des angemeldeten Nutzers.")
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO activities
                    (activity_date, category, activity_type, amount, unit, co2e_kg, beschreibung, user_id)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (activity_date, category, activity_type, amount, unit, co2e_kg, beschreibung, user_id),
            )


def get_activities(user_id):
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, activity_date, category, activity_type, amount, unit,
                       co2e_kg, beschreibung
                FROM activities
                WHERE user_id = %s
                ORDER BY activity_date DESC, id DESC
                """,
                (user_id,),
            )
            return cursor.fetchall()


def delete_activity(activity_id, user_id):
    """Löscht einen Eintrag, aber nur wenn er dem angemeldeten Nutzer gehört."""
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("DELETE FROM activities WHERE id = %s AND user_id = %s", (activity_id, user_id))
            return cursor.rowcount > 0


# ---------------------------------------------------------------------------
# KI-Tageslimit (schützt den API-Key, wenn die App öffentlich ist)
# ---------------------------------------------------------------------------
def ki_anfragen_heute(user_id):
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) FROM ki_nutzung WHERE user_id = %s AND zeitpunkt >= CURRENT_DATE",
                (user_id,),
            )
            return cursor.fetchone()[0]


def ki_anfrage_merken(user_id, zweck):
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("INSERT INTO ki_nutzung (user_id, zweck) VALUES (%s, %s)", (user_id, zweck))


if __name__ == "__main__":
    try:
        with get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT current_database(), current_user")
                database, username = cursor.fetchone()
                print("PostgreSQL-Verbindung erfolgreich!")
                print("Datenbank:", database)
                print("Benutzer:", username)
    except psycopg.Error as error:
        print("Verbindung fehlgeschlagen:", type(error).__name__)
