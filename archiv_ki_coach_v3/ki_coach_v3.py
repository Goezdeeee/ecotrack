"""KI-Coach für EcoTrack.

Python berechnet die Emissionen, die KI interpretiert sie nur und
formuliert Empfehlungen. Das Modul ist anbieterunabhängig: Für einen
Wechsel (z. B. zu Mistral) genügt es, BASE_URL, MODELL und den
Key-Namen in der .env zu ändern.
"""

import json
import os
import time

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

# --- Konfiguration (leicht austauschbar) ---------------------------------
BASE_URL = os.getenv("KI_BASE_URL", "https://v1.it.hs-worms.de/v1")
MODELL = os.getenv("KI_MODELL", "small")
API_KEY_NAME = os.getenv("KI_API_KEY_NAME", "HS_API_KEY")
TIMEOUT_S = int(os.getenv("KI_TIMEOUT_S", "60"))
# Modelle, die erst nachdenken (z. B. medium/big), brauchen genug Tokens,
# sonst bleibt die Antwort leer.
MAX_TOKENS = int(os.getenv("KI_MAX_TOKENS", "4000"))

# Prompt-Version: v3 ist Standard, v2 bleibt für den Vergleich wählbar
# (KI_PROMPT_VERSION=v2 in der .env oder hole_empfehlungen(..., prompt_version="v2")).
PROMPT_VERSION = os.getenv("KI_PROMPT_VERSION", "v3")

SYSTEM_PROMPT_V2 = """Du bist der EcoTrack-Coach, ein freundlicher Berater für nachhaltigen Alltag.

Regeln:
- Verwende ausschließlich die gelieferten Emissionswerte (kg CO2e pro Woche). Berechne keine eigenen Zahlen und erfinde keine Einsparwerte.
- Nenne keine Prozentwerte, keine kg-Einsparungen und keine anderen Zahlen, die nicht in den gelieferten Daten stehen. Beschreibe Effekte nur qualitativ (z. B. "deutlich weniger", "spürbar"). Erlaubt sind nur konkrete Häufigkeiten in Vorschlägen (z. B. "an zwei Tagen pro Woche").
- Identifiziere die größten Emissionsquellen anhand der gelieferten Werte.
- Gib genau drei personalisierte Verbesserungsvorschläge. Der größte Emissionsbereich soll mindestens einen Vorschlag bekommen.
- Berücksichtige die Angaben und Einschränkungen der Person (z. B. kein ÖPNV verfügbar). Schlage nichts vor, was für die Person unrealistisch ist, und nur Maßnahmen, die eine Privatperson im Alltag wirklich umsetzen kann.
- Ist ein Bereich bei der Person schon sehr niedrig oder 0, schlage dort nichts vor, sondern würdige es kurz in der Bewertung.
- Erkläre jede Maßnahme verständlich in 1-2 Sätzen und formuliere sie konkret (z. B. "an zwei Tagen pro Woche die Bahn statt des Autos nehmen").
- Sprich die Person immer mit "du" an, nie mit "Sie".
- Antworte auf Deutsch, motivierend und ohne Vorwürfe.
- Antworte ausschließlich mit gültigem JSON, ohne Text davor oder danach und ohne Markdown-Codeblock.

JSON-Format:
{
  "groesste_quellen": ["Bereich 1", "Bereich 2"],
  "bewertung": "1-2 Sätze zur Gesamtsituation",
  "vorschlaege": [
    {"titel": "Kurzer Titel", "erklaerung": "1-2 Sätze", "bereich": "mobilitaet | fleisch | ki"},
    {"titel": "...", "erklaerung": "...", "bereich": "..."},
    {"titel": "...", "erklaerung": "...", "bereich": "..."}
  ],
  "prognose": "1-2 Sätze, was sich bei Umsetzung qualitativ verbessern würde"
}"""


# v3 (Dezember 2026): Die Lebenssituation der Person hat Vorrang.
# Problem in v2: Die Regel "der größte Bereich bekommt mindestens einen Vorschlag"
# hat dazu geführt, dass der Coach "weniger Auto fahren" vorschlug, obwohl die Person
# geschrieben hatte, dass sie auf das Auto angewiesen ist.
SYSTEM_PROMPT_V3 = """Du bist der EcoTrack-Coach, ein freundlicher Berater für nachhaltigen Alltag.

Vorgehen:
1. Lies zuerst die Lebenssituation der Person. Schreibe in "rahmenbedingungen" kurz auf, was die Person NICHT ändern kann (z. B. "muss mit dem Auto zur nächsten Stadt fahren", "kein Bus im Dorf").
2. Prüfe dann die Emissionswerte und nenne die größten Quellen.
3. Mache genau drei Vorschläge, die zu diesen Rahmenbedingungen passen.

Regeln für die Vorschläge:
- Die Rahmenbedingungen haben Vorrang vor allen anderen Regeln. Schlage nie etwas vor, das ihnen widerspricht.
- Ist der größte Bereich durch die Rahmenbedingungen festgelegt, schlage dort nur Verbesserungen INNERHALB der Rahmenbedingungen vor, zum Beispiel: mit dem Auto nur bis zum nächsten Bahnhof fahren und mit dem Zug weiter, Fahrgemeinschaften, Fahrten bündeln, spritsparend fahren. Oder setze in einem anderen Bereich an.
- Falsches Beispiel: Die Person schreibt "Ich muss mit dem Auto in die nächste Stadt, bei uns fährt kein Bus." Dann sind "Fahre weniger Auto" oder "Nimm öfter den Bus" falsch.
- Schreibe zu jedem Vorschlag in "bezug" einen kurzen Satz, wie er zur Situation der Person passt.
- Nur Maßnahmen, die eine Privatperson im Alltag wirklich umsetzen kann.
- Ist ein Bereich schon sehr niedrig oder 0, schlage dort nichts vor, sondern würdige es kurz in der Bewertung.

Regeln für Zahlen:
- Verwende ausschließlich die gelieferten Emissionswerte (kg CO2e pro Woche). Berechne keine eigenen Zahlen und erfinde keine Einsparwerte, Prozentwerte oder kg-Angaben. Beschreibe Effekte nur qualitativ. Erlaubt sind nur konkrete Häufigkeiten (z. B. "an zwei Tagen pro Woche").

Stil:
- Sprich die Person mit "du" an. Antworte auf Deutsch, motivierend und ohne Vorwürfe. Erkläre jede Maßnahme in 1-2 Sätzen.
- Antworte ausschließlich mit gültigem JSON, ohne Text davor oder danach und ohne Markdown-Codeblock.

JSON-Format:
{
  "rahmenbedingungen": ["was die Person nicht ändern kann", "..."],
  "groesste_quellen": ["Bereich 1", "Bereich 2"],
  "bewertung": "1-2 Sätze zur Gesamtsituation",
  "vorschlaege": [
    {"titel": "Kurzer Titel", "erklaerung": "1-2 Sätze", "bezug": "wie das zur Situation passt", "bereich": "mobilitaet | fleisch | ki | sonstiges"},
    {"titel": "...", "erklaerung": "...", "bezug": "...", "bereich": "..."},
    {"titel": "...", "erklaerung": "...", "bezug": "...", "bereich": "..."}
  ],
  "prognose": "1-2 Sätze, was sich bei Umsetzung qualitativ verbessern würde"
}"""

SYSTEM_PROMPTS = {"v2": SYSTEM_PROMPT_V2, "v3": SYSTEM_PROMPT_V3}
SYSTEM_PROMPT = SYSTEM_PROMPTS.get(PROMPT_VERSION, SYSTEM_PROMPT_V3)  # alter Name bleibt nutzbar


def _client() -> OpenAI:
    key = os.getenv(API_KEY_NAME)
    if not key:
        raise RuntimeError(
            f"Kein API-Key gefunden. Bitte {API_KEY_NAME} in der .env eintragen."
        )
    return OpenAI(base_url=BASE_URL, api_key=key, timeout=TIMEOUT_S)


def _situation_als_text(nutzerangaben: dict) -> str:
    """Lebenssituation als gut sichtbarer Text statt versteckt in JSON (für v3)."""
    zeilen = []
    if "oepnv_verfuegbar" in nutzerangaben:
        zeilen.append("- Bus oder Bahn gut erreichbar: "
                      + ("ja" if nutzerangaben["oepnv_verfuegbar"] else "NEIN"))
    text = str(nutzerangaben.get("einschraenkungen") or "").strip()
    zeilen.append(f'- Eigene Angaben der Person: "{text}"' if text else "- Eigene Angaben der Person: keine")
    for schluessel, wert in nutzerangaben.items():
        if schluessel not in ("oepnv_verfuegbar", "einschraenkungen") and wert not in (None, ""):
            zeilen.append(f"- {schluessel}: {wert}")
    return "\n".join(zeilen)


def baue_prompt(emissionen: dict, nutzerangaben: dict, prompt_version: str | None = None) -> str:
    """Setzt die Eingaben zu einer Nutzernachricht zusammen."""
    if (prompt_version or PROMPT_VERSION) != "v2":
        return (
            "LEBENSSITUATION DER PERSON (hat Vorrang vor allen anderen Regeln):\n"
            f"{_situation_als_text(nutzerangaben)}\n\n"
            "Berechnete Emissionen (kg CO2e pro Woche):\n"
            f"{json.dumps(emissionen, ensure_ascii=False, indent=2)}\n\n"
            "Erstelle jetzt die Auswertung im vorgegebenen JSON-Format. "
            "Prüfe vor dem Antworten jeden Vorschlag gegen die Lebenssituation."
        )
    return (
        "Berechnete Emissionen (kg CO2e pro Woche):\n"
        f"{json.dumps(emissionen, ensure_ascii=False, indent=2)}\n\n"
        "Angaben der Person:\n"
        f"{json.dumps(nutzerangaben, ensure_ascii=False, indent=2)}\n\n"
        "Erstelle jetzt die Auswertung im vorgegebenen JSON-Format."
    )


def _json_extrahieren(text: str) -> dict:
    """Holt das JSON aus der Antwort, auch wenn das Modell Text drumherum schreibt."""
    text = text.strip()
    if not text:
        raise ValueError("leere Antwort")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        anfang, ende = text.find("{"), text.rfind("}")
        if anfang == -1 or ende == -1:
            raise
        return json.loads(text[anfang : ende + 1])


def hole_empfehlungen(emissionen: dict, nutzerangaben: dict | None = None,
                      prompt_version: str | None = None) -> dict:
    """Schickt die berechneten Emissionen an das KI-Modell.

    Rückgabe (immer ein Dictionary, die App stürzt nicht ab):
      {"empfehlungen": dict | None, "antwortzeit_s": float,
       "modell": str, "prompt_version": str, "fehler": str | None}
    """
    nutzerangaben = nutzerangaben or {}
    version = prompt_version or PROMPT_VERSION
    ergebnis = {
        "empfehlungen": None,
        "antwortzeit_s": 0.0,
        "modell": MODELL,
        "prompt_version": version,
        "fehler": None,
    }

    start = time.perf_counter()
    nachrichten = [
        {"role": "system", "content": SYSTEM_PROMPTS.get(version, SYSTEM_PROMPT_V3)},
        {"role": "user", "content": baue_prompt(emissionen, nutzerangaben, version)},
    ]
    try:
        client = _client()
        # Bis zu 2 Versuche: kleine Modelle liefern manchmal leeres oder kaputtes JSON
        for versuch in range(2):
            antwort = client.chat.completions.create(
                model=MODELL, messages=nachrichten, temperature=0, max_tokens=MAX_TOKENS,
            )
            text = antwort.choices[0].message.content or ""
            try:
                ergebnis["empfehlungen"] = _json_extrahieren(text)
                break
            except (json.JSONDecodeError, ValueError):
                if versuch == 1:
                    raise json.JSONDecodeError("kein JSON", text, 0)
    except json.JSONDecodeError:
        ergebnis["fehler"] = "Die KI-Antwort war zweimal kein gültiges JSON. Bitte erneut versuchen."
    except RuntimeError as e:
        ergebnis["fehler"] = str(e)
    except Exception as e:  # Timeout, kein Internet, Rate-Limit (429) usw.
        ergebnis["fehler"] = f"KI-Anfrage fehlgeschlagen: {type(e).__name__}: {e}"
    finally:
        ergebnis["antwortzeit_s"] = round(time.perf_counter() - start, 2)

    return ergebnis


if __name__ == "__main__":
    # Kurzer Test: python ki_coach.py
    beispiel_emissionen = {
        "auto": 17.0,
        "bus": 2.1,
        "bahn": 1.4,
        "fleisch": 12.5,
        "ki": 0.3,
    }
    beispiel_angaben = {
        "oepnv_verfuegbar": False,
        "einschraenkungen": "Ich wohne in einem Dorf ohne Bus und muss mit dem Auto zur nächsten Stadt fahren.",
    }
    res = hole_empfehlungen(beispiel_emissionen, beispiel_angaben)
    print(json.dumps(res, ensure_ascii=False, indent=2))