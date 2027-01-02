"""EcoTrack System B v7.3: KI entwickelt Empfehlungen eigenständig.

Python berechnet/ordnet Fakten und prüft das Ausgabeformat; es gibt KEINEN
Maßnahmenkatalog. Kompatibel zu run_evaluation.py.
"""
import json
import os
import re
import time
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
BASE_URL = os.getenv('KI_BASE_URL', 'https://v1.it.hs-worms.de/v1')
MODELL = os.getenv('KI_MODELL', 'small')
API_KEY_NAME = os.getenv('KI_API_KEY_NAME', 'HS_API_KEY')
TIMEOUT_S = int(os.getenv('KI_TIMEOUT_S', '60'))
MAX_TOKENS = int(os.getenv('KI_MAX_TOKENS', '4000'))
PROMPT_VERSION = os.getenv('KI_PROMPT_VERSION', 'v7.3')
LABELS = {'mobilitaet': 'Mobilität', 'fleisch': 'Fleischkonsum', 'ki': 'KI-Nutzung'}


def zahl(n: float, stellen: int = 2) -> str:
    return f'{n:.{stellen}f}'.replace('.', ',')


def fakten_aufbereiten(emissionen: dict, angaben: dict) -> dict:
    """Fakten statt Maßnahmen: keine Empfehlungen oder Prioritäten vorgeben."""
    aktiv = [a for a in angaben.get('aktivitaeten_pro_woche', []) if isinstance(a, dict)]
    kontext = str(angaben.get('einschraenkungen_und_kontext') or angaben.get('einschraenkungen') or '')
    werte = [(key, float(emissionen[key])) for key in LABELS
             if isinstance(emissionen.get(key), (int, float))]
    werte.sort(key=lambda t: -t[1])
    gesamt = float(emissionen.get('gesamt_erfasste_bereiche', sum(v for _, v in werte)))
    fehlend = [LABELS[k] for k in LABELS if k not in emissionen]
    vergleich = None
    if 'vorwoche_gesamt_erfasste_bereiche_kg' in angaben:
        alt = float(angaben['vorwoche_gesamt_erfasste_bereiche_kg'])
        vergleich = {'vorher': alt, 'aktuell': gesamt, 'differenz': round(gesamt-alt, 6),
                     'prozent': round((gesamt-alt)/alt*100, 1) if alt else None}
    return {'aktiv': aktiv, 'kontext': kontext, 'werte': werte, 'gesamt': gesamt,
            'fehlende_bereiche': fehlend, 'vergleich': vergleich,
            'nachgewiesene_verkehrsmittel': [str(a.get('aktivitaet', '')) for a in aktiv
                                           if a.get('kategorie') == 'Mobilität']}


def feste_faktenausgabe(f: dict) -> dict:
    """Nur überprüfbare Fakten, keine Empfehlungstexte."""
    quellen = []
    for key, wert in f['werte']:
        # Sehr kleine Werte nicht als scheinbare Null ausgeben.
        stellen = 5 if 0 < abs(wert) < .01 else 2
        quellen.append(f'{LABELS[key]}: {zahl(wert, stellen)} kg CO₂e pro Woche')
    rahmen = ([f'Angabe zur Lebenssituation: {f["kontext"]}'] if f['kontext'] else [])
    rahmen.append('Die Werte umfassen nur erfasste Aktivitäten; fehlende Bereiche sind unbekannt.')
    if f['fehlende_bereiche']:
        rahmen.append('Nicht erfasst: ' + ', '.join(f['fehlende_bereiche']) + ' (unbekannt, nicht null).')
    gesamt = f['gesamt']
    stellen = 5 if 0 < abs(gesamt) < .01 else 2
    bewertung = f'In den erfassten Bereichen ergeben sich {zahl(gesamt, stellen)} kg CO₂e pro Woche.'
    if f['werte']:
        key, wert = f['werte'][0]
        if wert > 0:
            stellen = 5 if wert < .01 else 2
            bewertung += f' Der größte erfasste Bereich ist {LABELS[key]} mit {zahl(wert, stellen)} kg CO₂e.'
    v = f['vergleich']
    if v:
        d = v['differenz']
        if d < 0:
            bewertung += f' Gegenüber der Vorwoche sind das {zahl(-d)} kg CO₂e weniger'
            if v['prozent'] is not None:
                bewertung += f' ({zahl(-v["prozent"], 1)} % Rückgang)'
            bewertung += '.'
        elif d > 0:
            bewertung += f' Gegenüber der Vorwoche sind das {zahl(d)} kg CO₂e mehr.'
        else:
            bewertung += ' Gegenüber der Vorwoche ist der erfasste Wert unverändert.'
    return {'rahmenbedingungen': rahmen, 'groesste_quellen': quellen, 'bewertung': bewertung}


SYSTEM_PROMPT = """Du bist der deutschsprachige EcoTrack-KI-Coach (System B).
Deine Aufgabe ist es, anhand der übergebenen Lebenssituation und berechneten
CO2e-Daten EIGENSTÄNDIG drei individuelle, voneinander verschiedene Empfehlungen
zu entwickeln und zu priorisieren. Es gibt KEINEN vorgegebenen Maßnahmenkatalog.

Regeln:
- Die persönlichen Einschränkungen haben Vorrang. Schlage keine nicht praktikablen
  Verkehrsmittel vor. Notwendige Autofahrten nicht pauschal infrage stellen.
- Ein Profilname oder verfügbare Infrastruktur beweist keine tatsächliche Nutzung.
- Fehlende Werte sind unbekannt, nicht null. Beurteile nur erfasste Bereiche.
- Mengen: Mobilität km/Woche, Fleisch g/Woche, KI Vorgänge/Woche;
  Emissionswerte ausschließlich kg CO2e/Woche.
- Priorisiere die wichtigsten realistisch veränderbaren Emissionsquellen. Kleine
  KI-Emissionen nicht zu einem großen Hebel erklären. Bei geringem Potenzial
  sind sinnvolle Erhaltungs- und Datenqualitätshinweise erlaubt.
- Keine erfundenen Wege, Geräte, Gewohnheiten, CO2e-Einsparungen oder Superlative.
  Unbekannte Umsetzbarkeit vorsichtig mit 'falls' oder 'sofern' ausdrücken.
- Du formulierst Titel, Erklärung, individuellen Bezug und qualitative Prognose.
  Schreibe kurze, klare Sätze und vermeide ungewöhnliche Wortschöpfungen.
  Titel maximal 75 Zeichen, Erklärung etwa 2 bis 4 kurze Sätze (maximal 450 Zeichen),
  Bezug maximal 230 Zeichen, Prognose maximal 350 Zeichen.
  Wiederhole keine allgemeinen Hinweise zur Datenerfassung, wenn konkrete
  sinnvolle Einsparmaßnahmen möglich sind. Keine unpassenden Lobeshymnen.
  Schreibe ausschließlich idiomatisches Standarddeutsch. Verwende keine englischen
  Wörter, erfundenen Wortzusammensetzungen, ungewöhnlichen Fachbegriffe oder
  abgebrochenen Wörter. Prüfe vor dem Antworten jeden Satz auf korrekte
  Rechtschreibung, Grammatik, sinnvolle Wortwahl und verständlichen Satzbau.
  Vermeide Redewendungen wie "Löwenanteil", "Hebel" oder "auf dem Teller",
  wenn eine einfache sachliche Formulierung präziser ist.
  Schreibe keine Aussagen über Ernährungsweisen, Verkehrsmittel oder
  persönliche Eigenschaften, die aus den Daten nicht hervorgehen.
  Prüfe auch die fachliche Logik: Zusätzliches Gewicht im Auto spart keinen
  Kraftstoff; Ernährung ohne Fleisch ist nicht automatisch kohlenhydratarm.
  Falls eine Empfehlung unklar oder sprachlich holprig klingt, formuliere
  sie vor Ausgabe vollständig neu, statt nur einzelne Wörter zu ersetzen.
  Verwende ausschließlich bekannte Informationen; nenne unbekannte Umstände
  nur als bedingte Möglichkeiten. Korrekte Rechtschreibung und Grammatik.
  Verwende im Freitext KEINE neuen Zahlen oder Einheiten; Python fügt geprüfte
  Messwerte und Vorwochenvergleiche separat ein. Keine Garantieversprechen.
- Nur natürliches Deutsch, mit 'du'.

Antworte ausschließlich als JSON-Objekt mit genau diesen Schlüsseln:
{"vorschlaege":[
 {"titel":"...","erklaerung":"...","bezug":"...","bereich":"mobilitaet"},
 {"titel":"...","erklaerung":"...","bezug":"...","bereich":"fleisch"},
 {"titel":"...","erklaerung":"...","bezug":"...","bereich":"sonstiges"}
],"prognose":"Qualitative, vorsichtige Prognose."}
Die Bereiche sind mobilitaet, fleisch, ki, sonstiges. Die Beispielbereiche
sind keine Vorgabe für die Auswahl. Genau drei Empfehlungen, nicht je eine
pro Bereich. Keine weiteren Felder.
"""


def baue_nachrichten(f: dict) -> list[dict]:
    daten = {
        'lebenssituation_woertlich': f['kontext'],
        'aktivitaeten_mit_einheiten': [dict(a, einheit={'Mobilität': 'km/Woche',
              'Fleischkonsum': 'g/Woche', 'KI-Nutzung': 'Vorgänge/Woche'}.get(a.get('kategorie'), 'unbekannt'))
              for a in f['aktiv']],
        'emissionsbereiche_kg_co2e_pro_woche': dict(f['werte']),
        'gesamt_nur_erfasste_bereiche_kg_co2e_pro_woche': f['gesamt'],
        'fehlende_bereiche_unbekannt': f['fehlende_bereiche'],
        'tatsaechlich_erfasste_verkehrsmittel': f['nachgewiesene_verkehrsmittel'],
        'vorwochenvergleich_nur_zur_einordnung': f['vergleich'],
    }
    return [{'role': 'system', 'content': SYSTEM_PROMPT},
            {'role': 'user', 'content': json.dumps(daten, ensure_ascii=False)}]


def _json_extrahieren(text: str) -> dict:
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        a, b = text.find('{'), text.rfind('}')
        if a < 0 or b < a:
            raise
        return json.loads(text[a:b+1])


def antwort_pruefen(daten: dict, f: dict) -> dict:
    """Struktur und erkennbare Widersprüche prüfen; keine semantische Garantie."""
    if not isinstance(daten, dict) or set(daten) != {'vorschlaege', 'prognose'}:
        raise ValueError('Erwartet: vorschlaege und prognose')
    vs = daten['vorschlaege']
    if not isinstance(vs, list) or len(vs) != 3:
        raise ValueError('Genau drei Empfehlungen erforderlich')
    if not isinstance(daten['prognose'], str) or not daten['prognose'].strip() or len(daten['prognose']) > 1500:
        raise ValueError('Prognose fehlt')
    texte = [daten['prognose']]
    for v in vs:
        if not isinstance(v, dict) or set(v) != {'titel', 'erklaerung', 'bezug', 'bereich'}:
            raise ValueError('Ungültige Empfehlungsstruktur')
        if v['bereich'] not in {'mobilitaet', 'fleisch', 'ki', 'sonstiges'}:
            raise ValueError('Ungültiger Bereich')
        if not all(isinstance(v[k], str) and 4 <= len(v[k].strip()) <= limit
                   for k, limit in (('titel', 150), ('erklaerung', 1200), ('bezug', 900))):
            raise ValueError('Unvollständiger oder zu langer Empfehlungstext')
        texte.extend([v['titel'], v['erklaerung'], v['bezug']])
    text = ' '.join(texte)
    if any(0x3400 <= ord(c) <= 0x9fff for c in text):
        raise ValueError('Chinesische Schriftzeichen')
    if re.search(r'\b(continuing|negligible|adjustments?|mobility|carpooling|cleanest|unlikely|useful|necessary)\b', text, re.I):
        raise ValueError('Fremdsprachiger Ausdruck')
    # Nur nachgewiesene Fehlformulierungen der bisherigen Evaluation sperren.
    # Keine allgemeine Wörterbuchprüfung: die könnte korrektes Deutsch ablehnen.
    if re.search(r'fleischmahlismus|bahncircuit|alltagsgenau-ten|zweikräftigste|\bkohlenhydratarm\b|\bvoller kofferraum\b', text, re.I):
        raise ValueError('Sprachlich fehlerhafte oder unbelegte Formulierung')
    # Kein pauschales Wortverbot: 'nicht garantiert' ist keine Garantie.
    # Faktische Unsicherheiten bleiben Gegenstand der menschlichen Bewertung.
    if re.search(r'\b(?:ist|sind|bleibt|werden)\s+(?:vollständig\s+)?(?:emissionsfrei|klimaneutral)\b', text, re.I):
        raise ValueError('Unbelegte absolute Emissionsbehauptung')
    if re.search(r'\b(?:ist|wird|sind)\s+garantiert\b|\bgarantiere\b', text, re.I):
        raise ValueError('Unbelegtes Garantieversprechen')
    # Neue Zahlen in freien Texten sind nicht zulässig. Berechnete Werte
    # werden in den getrennten Faktenfeldern von Python ausgegeben.
    if re.search(r'\d', text):
        raise ValueError('Freitext enthält Zahl; Zahlen kommen aus Python')
    kontext = f['kontext'].casefold()
    tipps = ' '.join((v['titel'] + ' ' + v['erklaerung']) for v in vs).casefold()
    kein_oepnv = ('öpnv nicht praktikabel' in kontext or
                  'keine praktikable bus- oder bahnverbindung' in kontext or
                  'kein bus' in kontext)
    if kein_oepnv:
        # Nur eine tatsächliche Aufforderung zum Umstieg ablehnen. Hinweise wie
        # "ÖPNV ist nicht praktikabel" oder "nutze keinen Bus" sind keine Tipps.
        aufforderung = re.compile(
            r'\b(?:nimm|nutze|fahr(?:e)?|steig(?:e)?|wechsel|ersetze|verlagere|'
            r'wechsle|probiere)\b.{0,70}\b(?:bus|bahn|öpnv|zug)\b|'
            r'\b(?:bus|bahn|öpnv|zug)\b.{0,50}\b(?:statt|anstelle)\b.{0,30}\bauto\b',
            re.I)
        negation = re.compile(r'\b(?:nicht|kein(?:e|en|er)?|unpraktikabel|unmöglich|ungeeignet|'
                              r'ohne|verzichte auf)\b', re.I)
        for v in vs:
            # Bezug und Kontext dürfen ÖPNV erwähnen, ohne ihn zu empfehlen.
            for satz in re.split(r'[.!?;\n]+', v['titel'] + '. ' + v['erklaerung']):
                if aufforderung.search(satz) and not negation.search(satz):
                    raise ValueError('ÖPNV-Empfehlung widerspricht ausdrücklicher Einschränkung')
    if ('kein fleisch' in kontext or 'vegetarisch' in kontext) and re.search(
            r'(?:reduzier|verringer|iss weniger|verzicht).{0,40}fleisch', tipps):
        raise ValueError('Fleischreduktion trotz Fleischverzicht')
    if 'fleisch' in f['fehlende_bereiche'] or 'Fleischkonsum' in f['fehlende_bereiche']:
        if re.search(r'(?:reduzier|verringer|iss weniger).{0,40}fleisch', tipps):
            raise ValueError('Fleischreduktion ohne erfassten Konsum')
    if ('auto ist an zwei tagen notwendig' in kontext or 'auf barrierefreies auto angewiesen' in kontext):
        if re.search(r'(?:verzichte|lass|ersetze).{0,45}(?:auto|autofahrt)|(?:auto|autofahrt).{0,30}(?:vermeiden|abschaffen)', tipps):
            raise ValueError('Notwendige Autofahrt wird pauschal infrage gestellt')
    # Gleiche Titel sind ein überprüfbarer Hinweis auf Redundanz.
    titel = [v['titel'].strip().casefold() for v in vs]
    if len(set(titel)) != 3:
        raise ValueError('Doppelte Empfehlungen')
    return daten


def _client() -> OpenAI:
    key = os.getenv(API_KEY_NAME)
    if not key:
        raise RuntimeError(f'Kein API-Key gefunden. Bitte {API_KEY_NAME} in der .env eintragen.')
    return OpenAI(base_url=BASE_URL, api_key=key, timeout=TIMEOUT_S)


def hole_empfehlungen(emissionen: dict, nutzerangaben: dict | None = None,
                      prompt_version: str | None = None) -> dict:
    version = prompt_version or PROMPT_VERSION
    result = {'empfehlungen': None, 'antwortzeit_s': 0.0, 'modell': MODELL,
              'prompt_version': version, 'fehler': None}
    if version not in {'v7.3', 'v7.2', 'v7.1', 'v7'}:
        result['fehler'] = f'Unbekannte Prompt-Version für diese Datei: {version}'
        return result
    start = time.perf_counter()
    try:
        f = fakten_aufbereiten(emissionen, nutzerangaben or {})
        nachrichten = baue_nachrichten(f)
        client = _client()
        for versuch in range(3):
            antwort = client.chat.completions.create(
                model=MODELL, messages=nachrichten, temperature=0,
                max_tokens=min(MAX_TOKENS, 2500))
            roh = antwort.choices[0].message.content or ''
            try:
                daten = antwort_pruefen(_json_extrahieren(roh), f)
                result['empfehlungen'] = {
                    **feste_faktenausgabe(f),
                    'vorschlaege': daten['vorschlaege'],
                    'prognose': daten['prognose'].strip(),
                }
                break
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                if versuch == 2:
                    raise ValueError(f'KI-Antwort nach 3 Versuchen ungültig: {exc}') from exc
                # Nur eine kurze Fehlerbeschreibung statt der gesamten fehlerhaften
                # Antwort zurücksenden: verhindert Aufblähung und Wiederholungen.
                nachrichten = baue_nachrichten(f)
                nachrichten.append({'role': 'user', 'content':
                    (f'Der letzte Versuch war ungültig ({exc}). Prüfe besonders Wortwahl, Rechtschreibung und Grammatik. Formuliere drei eigenständige, '
                     'unterschiedliche und kurze Empfehlungen. Berücksichtige alle Einschränkungen. '
                     'Gib ausschließlich gültiges JSON zurück.')})
    except Exception as exc:
        result['fehler'] = f'{type(exc).__name__}: {exc}'
    finally:
        result['antwortzeit_s'] = round(time.perf_counter()-start, 2)
    return result


if __name__ == '__main__':
    print('EcoTrack KI-Coach System B v7.3: python run_evaluation.py --llm')
