# EcoTrack

EcoTrack ist ein KI-gestützter CO₂-Footprint-Tracker für die Bereiche Mobilität, Fleischkonsum, KI-Nutzung und Sonstiges. Gebaut wurde er für das Modul *KI in der Anwendung*. Nutzer erfassen ihre Aktivitäten, Python berechnet die geschätzten CO₂e-Emissionen, und zwei Systeme formulieren daraus Empfehlungen: ein regelbasiertes System und ein KI-Coach. Wir vergleichen die beiden, um zu zeigen, welchen Mehrwert die KI wirklich bringt.

## Starten

Voraussetzungen: Python 3.13 und ein laufender PostgreSQL-Server.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Lege im Projektordner eine Datei `.env` an (sie wird nicht ins Repository übernommen):

```
DB_HOST=localhost
DB_PORT=5432
DB_NAME=ecotrack
DB_USER=postgres
DB_PASSWORD=...
DB_SSLMODE=prefer

HS_API_KEY=...
```

`HS_API_KEY` ist der persönliche Schlüssel für das LLM der Hochschule Worms (LiteLLM, `https://v1.it.hs-worms.de/v1`). Standardmodell ist der Alias `small`; ändern lässt es sich mit `KI_MODELL=...` in der `.env`. `llm_test.py` zeigt alle verfügbaren Modelle. Ohne `HS_API_KEY` läuft die App weiter, nur der KI-Coach und die KI-Schätzung bei „Sonstiges“ sind dann aus.

Das KI-Modul braucht zusätzlich das Paket `openai`: `.\.venv\Scripts\python.exe -m pip install openai`

Datenbank und Tabelle einmalig anlegen, dann die App starten:

```powershell
.\.venv\Scripts\python.exe create_database.py
.\.venv\Scripts\python.exe create_tables.py
.\.venv\Scripts\python.exe llm_test.py
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Die App läuft danach unter http://localhost:8501.

Tests starten: `.\.venv\Scripts\python.exe test_summary.py` und `.\.venv\Scripts\python.exe test_gamification.py`

## Aufbau

| Datei | Inhalt | Zuständig |
|---|---|---|
| `app.py` | Streamlit-Oberfläche: Übersicht, Erfassen, KI-Coach, Erfolge, So rechnen wir (Faktoren und Quellen); Schalter „Entwickleransicht“ für technische Details | Gözde |
| `database.py` | Nutzerkonten (Registrieren, Anmelden, Löschen), Aktivitäten pro Nutzer, KI-Tageslimit; legt alle Tabellen an | Gözde |
| `calculations.py` | Emissionsfaktoren und CO₂e-Berechnung | Aiza |
| `summary.py` | Fasst Aktivitäten eines Zeitraums für beide Empfehlungssysteme zusammen | Gözde |
| `recommendations.py` | System A: regelbasierte Empfehlungen | Aiza |
| `ki_coach.py` | System B: KI-Coach v7.3 über das Hochschul-LLM; Python liefert die Fakten und prüft jede Antwort (Sprache, Zahlen, Widersprüche zur Situation) | Fatma |
| `coach.py` | Verbindung App ↔ `ki_coach.py`, Schätzung für „Sonstiges“ | Gözde |
| `test_profiles.py` | 12 fiktive Nutzerprofile mit Lebenssituation und erwartetem Verhalten; CO₂e wird über `calculations.py` berechnet | Fatma |
| `run_evaluation_regeln.py` | schickt alle 12 Profile durch System A (Regeln), speichert `evaluation_regeln.csv` | Fatma |
| `run_evaluation.py` | schickt alle 12 Profile durch System B (KI-Coach); ohne Option nur Vorschau, mit `--llm` echte Anfragen; speichert `evaluation_ki.csv` | Fatma |
| `evaluation_regeln.csv`, `evaluation_ki.csv` | Ergebnisse beider Systeme für die 12 Profile (KI: Prompt v7.3, Modell `small`) | Fatma |
| `archiv_evaluation_v2/` | erste Evaluation (nur KI, Prompt v2, alte Testprofile), nicht mehr verwendet | Fatma |
| `archiv_ki_coach_v3/` | KI-Coach Prompt v3 und seine Evaluationsergebnisse (vor v7.3), zum Vergleich | Fatma |
| `archiv_groq/` | Erste Tests und Ergebnisse mit Groq (`gpt-oss-120b`), nicht mehr verwendet | Fatma |
| `llm_test.py` | Modellliste des Hochschul-LLM | alle |
| `gamification.py` | Erfolge mit dauerhafter Freischaltung (Tabelle `challenge_unlocks`), Level 1–10 mit Abzeichen und EcoRewards: Demo-Gutscheine ab Level 5 (Tabelle `reward_unlocks`) (Aiza); Wochen-Challenges und Text des Maskottchens Moosi (Gözde). Alles wird automatisch aus den Einträgen erkannt. | Aiza, Gözde |
| `test_summary.py` | Tests für Zusammenfassung und Regeln | alle |
| `test_konto.py` | Tests für Passwort-Verschlüsselung und Registrierungsregeln | Gözde |
| `test_gamification.py` | Tests für die Gamification | alle |
| `demo_daten.py` | Legt Beispieldaten für drei Wochen an (für Präsentationen) | Gözde |
| `alte_daten_uebernehmen.py` | ordnet Einträge ohne Konto einmalig einem Konto zu | Gözde |

## Pipeline

```
Eingabe in Streamlit (app.py)
        │
        ▼
Speichern in PostgreSQL (database.py)
        │
        ▼
CO₂e-Berechnung in Python (calculations.py)
        │
        ▼
Wochenzusammenfassung (summary.py)
        │
   ┌────┴────┐
   ▼         ▼
System A   System B
Regeln     KI-Coach
   └────┬────┘
        ▼
Anzeige nebeneinander mit Antwortzeit (Seite „KI-Coach“)
```

Beide Systeme bekommen dasselbe Dictionary aus `build_summary()`. Die KI erhält die CO₂e-Werte fertig berechnet und soll sie nur interpretieren, nicht selbst rechnen. Die fiktiven Testprofile für die Evaluation können im selben Format angelegt und direkt an `regelbasierte_empfehlungen()` und `ki_empfehlungen()` übergeben werden.

## KI-Einsatz

- **Kein Training, kein Fine-Tuning:** Dafür fehlen Daten und Rechenleistung. Wir nutzen ein bestehendes Modell über die API der Hochschule.
- **Prompt Engineering:** Feste Rolle, Regeln und JSON-Ausgabeformat (`SYSTEM_PROMPT` in `ki_coach.py`, Version über `PROMPT_VERSION`). Jede Prompt-Version wird mit `evaluation.py` an denselben Testprofilen geprüft.
- **Einfaches RAG:** Die Schätzung bei „Sonstiges“ bekommt unsere dokumentierte Faktortabelle mit Quellen als Kontext (`faktor_kontext()` in `coach.py`).
- **Python rechnet:** Auch bei „Sonstiges“ schlägt die KI nur Menge, Einheit und Faktor vor. Die Multiplikation macht Python, und der Nutzer kann alle Werte vor dem Speichern ändern. Diese Einträge sind als „geschätzt“ gekennzeichnet.

## Anmeldung und Konten

Seit Januar 2027 hat jede Person ein eigenes Konto. Ohne Anmeldung zeigt die App nur die Anmeldeseite.

- Passwörter werden nur als PBKDF2-Hash gespeichert (Python-Standardbibliothek, kein Zusatzpaket).
- Jede Aktivität, jeder Erfolg und jeder Gutschein gehört einem Nutzer (`user_id`). Alle Abfragen filtern danach.
- Die App legt beim Start alle Tabellen selbst an: `users`, `activities`, `ki_nutzung`, `nutzer_erfolge`, `nutzer_gutscheine`.
- Konto löschen (Seitenleiste → Konto) entfernt alle Daten der Person.
- KI-Limit: höchstens `KI_LIMIT_PRO_TAG` KI-Anfragen pro Person und Tag (Standard 20).
- Einträge aus der Zeit vor den Konten übernehmen: `.\.venv\Scripts\python.exe alte_daten_uebernehmen.py BENUTZERNAME`
- Beispieldaten für ein Konto: `.\.venv\Scripts\python.exe demo_daten.py BENUTZERNAME`

## Online stellen (Streamlit Community Cloud)

1. Online-Datenbank anlegen, z. B. bei Neon (kostenloses PostgreSQL). Die Tabellen legt die App selbst an.
2. Code in ein GitHub-Repository legen (Streamlit Cloud liest nur von GitHub).
3. Auf share.streamlit.io eine App anlegen: Repository, Branch `main`, Datei `app.py`, Python 3.13.
4. Unter „Secrets“ die Werte aus `.streamlit/secrets.beispiel.toml` mit echten Daten eintragen.
5. Vorher prüfen, ob das Hochschul-LLM von außerhalb der Hochschule erreichbar ist. Sonst funktionieren KI-Coach und KI-Schätzung online nicht; der Rest der App schon.

## Evaluation

```
.\.venv\Scripts\python.exe run_evaluation_regeln.py      # System A, dauert unter 1 Sekunde
.\.venv\Scripts\python.exe run_evaluation.py --llm       # System B, 12 Anfragen an das Hochschul-LLM
```

Stand 01.01.2027: alle 12 Profile in beiden Systemen ohne Fehler. Antwortzeit System A unter 1 ms, System B im Schnitt 8,7 s mit Prompt v7.3 (bis zu 3 Versuche, wenn eine Antwort die Prüfung nicht besteht). Nächster Schritt: Bewertung beider Systeme durch drei Teammitglieder nach Korrektheit, Personalisierung, Umsetzbarkeit und Konkretheit.

## KI-Tests (Dezember 2026)

| Datei | Was | Braucht API-Key |
|---|---|---|
| `test_ki_prompts.py` | Offline-Tests für Coach-Prompt und „Sonstiges“ mit simulierter KI | nein |
| `test_einschraenkungen.py` | 7 Lebenssituationen (z. B. Dorf ohne Bus): prüft, ob der Coach Vorschläge macht, die der Situation widersprechen. Vergleicht Prompt v2 und v3, Ergebnis in `ergebnisse_einschraenkungen.csv` | ja |
| `test_sonstiges_ki.py` | 14 Freitext-Eingaben (Puder, Creme, T-Shirt, Duschen …): prüft, ob die KI eine Schätzung liefert. Vergleicht alten und neuen „Sonstiges“-Prompt, Ergebnis in `ergebnisse_sonstiges.csv` | ja |

Prompt-Versionen lassen sich in der `.env` umstellen: `KI_PROMPT_VERSION=v2` (Coach, Standard v3) und `SONSTIGES_PROMPT_VERSION=v1` (Sonstiges, Standard v2).

## Hinweise

- Alle Werte sind Schätzungen auf Basis von Durchschnittsfaktoren. Die Quellen stehen in `calculations.py` (`QUELLEN`). Auslandsflüge: Umweltbundesamt Österreich, Emissionskennzahlen je Pkm, Datenbasis 2024 (Stand Mai 2026), inkl. Nicht-CO₂-Effekten mit Faktor 2: https://www.umweltbundesamt.at/fileadmin/site/themen/mobilitaet/daten/ekz_pkm_verkehrsmittel.pdf
- Die Faktoren haben unterschiedliche Systemgrenzen: UBA-Werte ohne Fahrzeugherstellung, E-Roller mit Lebenszyklus, KI-Werte außer Gemini nur CO₂ aus Strom.
- Im Projektplan war ursprünglich SQLite vorgesehen. Wir verwenden PostgreSQL.
