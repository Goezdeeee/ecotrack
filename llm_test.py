"""Prüft die Verbindung zum Hochschul-LLM und zeigt bei Fehlern den Grund.

Start: .\\.venv\\Scripts\\python.exe llm_test.py
Nutzt dieselben Einstellungen wie ki_coach.py (.env). Der API-Key wird nie angezeigt.
"""
import os

from dotenv import load_dotenv
from openai import APIStatusError, OpenAI

load_dotenv()
base_url = os.getenv("KI_BASE_URL", "https://v1.it.hs-worms.de/v1")
modell = os.getenv("KI_MODELL", "small")
key_name = os.getenv("KI_API_KEY_NAME", "HS_API_KEY")
key = os.getenv(key_name) or ""

print("Adresse (KI_BASE_URL):", base_url)
print("Modell  (KI_MODELL):  ", modell)
print(f"Key     ({key_name}):   ", "gesetzt" if key else "FEHLT",
      "| beginnt mit sk-" if key.startswith("sk-") else "")
for name in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
    if os.getenv(name):
        print("Proxy gesetzt:", name, "=", os.getenv(name))

client = OpenAI(base_url=base_url, api_key=key or "leer", timeout=30)


def zeige_fehler(e: Exception) -> None:
    if isinstance(e, APIStatusError):
        print("   Statuscode:", e.status_code)
        print("   Aufgerufen:", e.request.method, e.request.url)
        print("   Antwort:   ", e.response.text[:300].replace("\n", " "))
    else:
        print("  ", type(e).__name__, e)


print("\n1) Modelle abfragen ...")
try:
    ids = [m.id for m in client.models.list()]
    print("   OK:", ", ".join(ids))
    if modell not in ids:
        print(f"   ACHTUNG: '{modell}' steht nicht in der Liste.")
except Exception as e:
    zeige_fehler(e)

print("\n2) Kurze Testanfrage ...")
try:
    antwort = client.chat.completions.create(
        model=modell, max_tokens=20,
        messages=[{"role": "user", "content": "Antworte nur mit: Hallo"}])
    print("   OK:", antwort.choices[0].message.content)
except Exception as e:
    zeige_fehler(e)
