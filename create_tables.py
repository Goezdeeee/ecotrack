import os
import psycopg
from dotenv import load_dotenv

load_dotenv()

try:
    with psycopg.connect(
        host=os.getenv("DB_HOST"),
        port=os.getenv("DB_PORT"),
        dbname=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        sslmode=os.getenv("DB_SSLMODE", "prefer")
    ) as conn:

        with conn.cursor() as cursor:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS activities (
                    id SERIAL PRIMARY KEY,
                    activity_date DATE NOT NULL,
                    category VARCHAR(50) NOT NULL,
                    activity_type VARCHAR(100) NOT NULL,
                    amount DOUBLE PRECISION NOT NULL,
                    unit VARCHAR(20) NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)
            # Ergänzung für die Kategorie "Sonstiges" (auch für bestehende Tabellen)
            cursor.execute("ALTER TABLE activities ADD COLUMN IF NOT EXISTS co2e_kg DOUBLE PRECISION")
            cursor.execute("ALTER TABLE activities ADD COLUMN IF NOT EXISTS beschreibung TEXT")

        print("Tabelle 'activities' erfolgreich erstellt!")

except psycopg.Error as error:
    print("Fehler beim Erstellen der Tabelle:")
    print(error)