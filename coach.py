"""Verbindung zwischen der App und Fatmas KI-Modul (ki_coach.py).

ki_coach.py bleibt unverändert: Prompt v2, Modell, Hochschul-LLM und Evaluation
gehören Fatma. Diese Datei übersetzt nur zwischen den Formaten:

1. ki_empfehlungen(summary)  -> wandelt die App-Zusammenfassung in Fatmas Format
                                 (kg CO2e pro Woche je Bereich) und ruft hole_empfehlungen().
2. schaetze_sonstiges(text)  -> Schätzung für frei eingegebene Aktivitäten ("Sonstiges"),
                                 über denselben Client und dasselbe Modell wie der Coach.

Grundprinzip bleibt: Python rechnet, die KI interpretiert. Bei "Sonstiges" liefert die KI
nur Menge, Einheit und Faktor; die Multiplikation macht Python (in app.py).

Einstellungen in der .env (wie bei Fatma):
    HS_API_KEY=...          Pflicht
    KI_MODELL=small         optional, Standard "small"
"""
import json
import os
import time

import ki_coach
from calculations import KI_FACTORS, MEAT_FACTORS, MOBILITY_FACTORS, QUELLEN, estimate_co2e


class KIFehler(Exception):
    """Die KI hat nicht oder nicht im erwarteten Format geantwortet."""


def ist_verbunden():
    return bool(os.getenv(ki_coach.API_KEY_NAME))


# ---------------------------------------------------------------------------
# 1. KI-Coach
# ---------------------------------------------------------------------------
# Bereiche, die Fatmas Coach kennt (ki_coach.LABELS) und wie sie in der App heißen
KI_BEREICHE = {"mobilitaet": "Mobilität", "fleisch": "Fleischkonsum", "ki": "KI-Nutzung"}


def _gesamt(summary):
    """Summe nur der Bereiche, die der Coach kennt (Sonstiges ist eine unsichere KI-Schätzung)."""
    return sum(summary["co2e_kg_nach_kategorie"].get(k, 0.0) for k in KI_BEREICHE.values())


def ki_eingaben(summary, oepnv_verfuegbar=True, vorwoche_summary=None):
    """App-Zusammenfassung -> genau das Format, mit dem Fatma den Coach evaluiert hat
    (run_evaluation.py): kg CO2e je Bereich plus Liste der Aktivitäten mit Mengen.

    Ein Bereich ohne Einträge fehlt absichtlich: Für den Coach heißt das "unbekannt",
    nicht "0 kg". "Kein Fleisch" ist dagegen ein Eintrag und zählt als 0 kg.
    """
    erfasst = set(summary.get("kategorien_erfasst", []))
    kategorien = summary["co2e_kg_nach_kategorie"]
    emissionen = {schluessel: round(kategorien.get(name, 0.0), 6)
                  for schluessel, name in KI_BEREICHE.items() if name in erfasst}
    emissionen["gesamt_erfasste_bereiche"] = round(_gesamt(summary), 6)

    aktivitaeten = []
    for art, km in summary["km_nach_verkehrsmittel"].items():
        aktivitaeten.append({"kategorie": "Mobilität", "aktivitaet": art, "menge": km,
                             "kg_co2e": round(summary["co2e_kg_nach_verkehrsmittel"].get(art, 0.0), 6)})
    for art, gramm in summary["fleisch_g_nach_art"].items():
        aktivitaeten.append({"kategorie": "Fleischkonsum", "aktivitaet": art, "menge": gramm,
                             "kg_co2e": round(estimate_co2e("Fleischkonsum", art, gramm) or 0.0, 6)})
    for art, anzahl in summary.get("ki_nach_art", {}).items():
        aktivitaeten.append({"kategorie": "KI-Nutzung", "aktivitaet": art, "menge": anzahl,
                             "kg_co2e": round(estimate_co2e("KI-Nutzung", art, anzahl) or 0.0, 6)})

    kontext = str(summary.get("einschraenkungen") or "").strip()
    if not oepnv_verfuegbar:
        # Diese Formulierung erkennt Fatmas Prüfung (antwort_pruefen) als "kein ÖPNV"
        kontext = (kontext + " ÖPNV nicht praktikabel.").strip()
    angaben = {"einschraenkungen_und_kontext": kontext, "aktivitaeten_pro_woche": aktivitaeten,
               "hinweis": "Die Gesamtmenge umfasst nur erfasste Bereiche. Fehlende Angaben sind unbekannt."}
    if vorwoche_summary and vorwoche_summary.get("anzahl_eintraege"):
        angaben["vorwoche_gesamt_erfasste_bereiche_kg"] = round(_gesamt(vorwoche_summary), 6)
    return emissionen, angaben


def ki_empfehlungen(summary, oepnv_verfuegbar=True, vorwoche_summary=None):
    """Ruft Fatmas Coach (ki_coach.py, v7.3) auf.

    Rückgabe: None, wenn kein API-Key eingerichtet ist, sonst Fatmas Ergebnis-Dictionary
    {"empfehlungen", "antwortzeit_s", "modell", "prompt_version", "fehler"}.
    """
    if not ist_verbunden():
        return None
    emissionen, angaben = ki_eingaben(summary, oepnv_verfuegbar, vorwoche_summary)
    return ki_coach.hole_empfehlungen(emissionen, angaben)


# ---------------------------------------------------------------------------
# 2. Schätzung für "Sonstiges"
# ---------------------------------------------------------------------------
def faktor_kontext():
    """Einfaches RAG: unsere dokumentierten Faktoren mit Quellen als Text."""
    zeilen = ["Dokumentierte Emissionsfaktoren von EcoTrack:"]
    for name, wert in MOBILITY_FACTORS.items():
        zeilen.append(f"- Mobilität, {name}: {wert} kg CO2e pro Personenkilometer ({QUELLEN.get(name, 'ohne Quelle')})")
    for name, wert in MEAT_FACTORS.items():
        if name != "Kein Fleisch":
            zeilen.append(f"- Fleisch, {name}: {wert} kg CO2e pro kg ({QUELLEN.get(name, 'ohne Quelle')})")
    for name, wert in KI_FACTORS.items():
        zeilen.append(f"- KI, {name}: {wert} kg pro Vorgang ({QUELLEN.get(name, 'ohne Quelle')})")
    return "\n".join(zeilen)


# v1 (November 2026), bleibt für den Vergleich in test_sonstiges_ki.py erhalten.
# Problem: Bei Dingen wie Puder oder Creme hat das kleine Modell oft "faktor": null
# geliefert, weil der Prompt das bei Unsicherheit erlaubt hat.
SONSTIGES_SYSTEM_V1 = """Du hilfst der App EcoTrack, CO2e-Emissionen für frei beschriebene Aktivitäten
oder Käufe zu schätzen (z. B. "Ich habe 2 Autoreifen gekauft").

Aufgabe:
- Bestimme, worum es geht, die Menge und eine passende Einheit (z. B. Stück, kg, kWh, Liter).
- Gib einen Emissionsfaktor in kg CO2e pro Einheit an, möglichst auf Basis bekannter
  Durchschnittswerte (Lebenszyklus, Herstellung). Passt eine Zeile der Faktortabelle, nutze sie.
- Rechne NICHT selbst Menge mal Faktor. Das macht die App.
- Bewerte deine Unsicherheit als "niedrig", "mittel" oder "hoch".
- Ist keine sinnvolle Schätzung möglich, setze "faktor" auf null und erkläre warum.
- Antworte ausschließlich mit gültigem JSON, ohne Text davor oder danach und ohne Markdown-Codeblock.

JSON-Format:
{"gegenstand": "...", "menge": 2, "einheit": "Stück", "faktor": 0.0,
 "unsicherheit": "hoch", "begruendung": "ein bis zwei Sätze, woher der Faktor ungefähr stammt"}"""

# v2 (Dezember 2026): Die KI soll für JEDES Produkt und jede Tätigkeit eine grobe Schätzung
# liefern und ihre Annahmen offenlegen. Nur bei Eingaben, die gar kein Kauf und keine
# Tätigkeit sind (z. B. "hallo"), darf sie ablehnen.
SONSTIGES_SYSTEM_V2 = """Du hilfst der App EcoTrack, CO2e-Emissionen für frei beschriebene Käufe oder
Tätigkeiten grob zu schätzen. Beispiele: "2 Autoreifen gekauft", "neues Puder gekauft",
"Gesichtscreme", "T-Shirt", "10 Minuten geduscht", "Pizza bestellt".

So gehst du vor:
1. Bestimme den Gegenstand oder die Tätigkeit, die Menge (ohne Angabe: 1) und eine passende Einheit
   (z. B. Stück, Packung, kg, Liter, kWh, Minuten).
2. Ordne ihn einer Produktgruppe zu (z. B. Kosmetik, Kleidung, Elektronik, Lebensmittel, Haushalt,
   Energie, Freizeit).
3. Triff eine plausible Annahme zu Größe oder Gewicht (z. B. "1 Dose, ca. 15 g Inhalt plus Verpackung").
4. Schätze daraus einen Emissionsfaktor in kg CO2e pro Einheit (Herstellung, Verpackung, Transport;
   bei Tätigkeiten der Energieverbrauch). Passt eine Zeile der Faktortabelle, nutze sie.

Wichtig:
- Gib IMMER eine Schätzung ab, auch wenn sie sehr unsicher ist. Dann setze "unsicherheit" auf "hoch".
  Eine grobe, ehrlich gekennzeichnete Schätzung ist hier besser als keine.
- Nur wenn die Eingabe gar kein Kauf und keine Tätigkeit ist (z. B. "hallo" oder Unsinn),
  setze "verstanden" auf false und "faktor" auf null.
- Rechne NICHT Menge mal Faktor. Das macht die App.
- Antworte ausschließlich mit gültigem JSON, ohne Text davor oder danach und ohne Markdown-Codeblock.

JSON-Format:
{"verstanden": true, "gegenstand": "...", "produktgruppe": "...", "menge": 1, "einheit": "Stück",
 "annahmen": "kurz: Größe, Gewicht oder Dauer, von der du ausgehst",
 "faktor": 0.0, "unsicherheit": "niedrig | mittel | hoch",
 "begruendung": "ein bis zwei Sätze, woher der Faktor ungefähr stammt"}"""

SONSTIGES_PROMPTS = {"v1": SONSTIGES_SYSTEM_V1, "v2": SONSTIGES_SYSTEM_V2}
SONSTIGES_VERSION = os.getenv("SONSTIGES_PROMPT_VERSION", "v2")

# Ab diesem Ergebnis (Menge x Faktor) weist die App auf einen ungewöhnlich hohen Wert hin
WARNGRENZE_KG = 1000


NUR_HOCHSCHULNETZ = ("Die KI läuft über das Hochschul-LLM der Hochschule Worms. Das ist nur aus dem "
                     "Hochschulnetz erreichbar (lokal auch per VPN), nicht von der öffentlichen "
                     "Webseite aus. Alles andere funktioniert wie gewohnt.")


def verstaendlicher_fehler(fehler) -> str:
    """Macht aus technischen Fehlermeldungen einen Satz für Nutzer (z. B. 403 ohne VPN)."""
    text = str(fehler)
    if any(m in text for m in ("403", "405", "PermissionDenied")):
        return NUR_HOCHSCHULNETZ
    return f"Die KI hat nicht geantwortet: {text}"


def _frage(system, user):
    """Eine Anfrage über Fatmas Client (gleiches Modell, gleiche Einstellungen)."""
    try:
        antwort = ki_coach._client().chat.completions.create(
            model=ki_coach.MODELL,
            messages=[{"role": "system", "content": system},
                      {"role": "user", "content": user}],
            temperature=0,
            max_tokens=ki_coach.MAX_TOKENS,
        )
        return antwort.choices[0].message.content or ""
    except RuntimeError as fehler:  # kein API-Key
        raise KIFehler(str(fehler)) from fehler
    except Exception as fehler:  # Timeout, kein Internet, Rate-Limit usw.
        name = type(fehler).__name__
        if "Timeout" in name:
            raise KIFehler(f"Das Hochschul-LLM hat nicht innerhalb von {ki_coach.TIMEOUT_S} Sekunden "
                           "geantwortet. Bitte gleich noch einmal versuchen.") from fehler
        if "Connection" in name:
            raise KIFehler("Keine Verbindung zum Hochschul-LLM. Prüfe die Internetverbindung "
                           "(ggf. VPN der Hochschule).") from fehler
        if getattr(fehler, "status_code", None) in (403, 405):
            raise KIFehler(NUR_HOCHSCHULNETZ) from fehler
        raise KIFehler(f"{name}: {fehler}") from fehler


def schaetze_sonstiges(text, prompt_version=None):
    """Dict mit verstanden, gegenstand, produktgruppe, menge, einheit, annahmen, faktor,
    unsicherheit, begruendung, antwortzeit_s, versuche oder None, wenn kein API-Key eingerichtet ist."""
    if not ist_verbunden():
        return None
    system = SONSTIGES_PROMPTS.get(prompt_version or SONSTIGES_VERSION, SONSTIGES_SYSTEM_V2)
    user = f"{faktor_kontext()}\n\nEingabe des Nutzers: {text}"

    start = time.perf_counter()
    daten = None
    for versuch in (1, 2):  # kleine Modelle liefern manchmal leeres oder kaputtes JSON
        antwort = _frage(system, user)
        try:
            daten = ki_coach._json_extrahieren(antwort)
            break
        except (json.JSONDecodeError, ValueError):
            continue
    if daten is None:
        raise KIFehler("Die KI hat zweimal keine lesbare Antwort geliefert. Bitte erneut versuchen "
                       "oder die Werte selbst eintragen.")
    try:
        menge = float(daten.get("menge") or 1)
        faktor = daten.get("faktor")
        faktor = float(faktor) if faktor is not None else None
    except (TypeError, ValueError) as fehler:
        raise KIFehler("Die KI hat keine gültigen Zahlen geliefert.") from fehler
    if faktor is not None and faktor < 0:
        faktor = None
    return {
        "verstanden": bool(daten.get("verstanden", faktor is not None)),
        "gegenstand": str(daten.get("gegenstand") or text)[:100],
        "produktgruppe": str(daten.get("produktgruppe") or ""),
        "menge": menge if menge > 0 else 1.0,
        "einheit": str(daten.get("einheit") or "Stück")[:20],
        "annahmen": str(daten.get("annahmen") or ""),
        "faktor": faktor,
        "unsicherheit": str(daten.get("unsicherheit") or "hoch"),
        "begruendung": str(daten.get("begruendung") or ""),
        "antwortzeit_s": round(time.perf_counter() - start, 2),
        "versuche": versuch,
    }
