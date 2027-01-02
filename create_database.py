import os
import psycopg
from dotenv import load_dotenv

load_dotenv()

try:
    with psycopg.connect(
        host=os.getenv("DB_HOST"),
        port=os.getenv("DB_PORT"),
        dbname="postgres",
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        sslmode=os.getenv("DB_SSLMODE", "prefer"),
        autocommit=True
    ) as conn:

        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT 1 FROM pg_database WHERE datname = 'ecotrack';"
            )

            if cursor.fetchone():
                print("Die Datenbank 'ecotrack' existiert bereits.")
            else:
                cursor.execute("CREATE DATABASE ecotrack;")
                print("Datenbank 'ecotrack' erfolgreich erstellt!")

except psycopg.Error as error:
    print("Fehler:", error)