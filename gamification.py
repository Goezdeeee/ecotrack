

"""Gamification für den lokalen EcoTrack-Prototyp.

Zwei Teile, beide werden automatisch aus den erfassten Aktivitäten erkannt:

1. Erfolge (Aiza): einmalige Challenges wie "Insgesamt 20 Aktivitäten erfassen".
   Einmal freigeschaltet, bleiben sie dauerhaft pro Nutzer in der Tabelle nutzer_erfolge
   gespeichert, auch wenn Einträge später gelöscht werden.
2. Wochen-Challenges (Gözde): jede Woche neu, z. B. "eine Strecke ohne Auto".
   Punkte gibt es für jede geschaffte Woche, so lohnt sich dranbleiben.

Level und Abzeichen (Aiza): alle 100 Punkte ein Level, höchstens Level 10.
Bewusst ohne Ranglisten (laut Projektplan nicht vorgesehen).
"""

from datetime import date, timedelta

from database import get_connection, get_activities


CHALLENGES = {
    "nachhaltige_strecke": {
        "name": "Eine nachhaltige Strecke erfassen",
        "punkte": 20,
    },
    "fleischfrei": {
        "name": "Einen fleischfreien Tag dokumentieren",
        "punkte": 20,
    },
    "drei_tage": {
        "name": "An 3 verschiedenen Tagen etwas erfassen",
        "punkte": 30,
    },
    "fuenf_aktivitaeten": {
        "name": "Insgesamt 5 Aktivitäten erfassen",
        "punkte": 30,
    },
    "fuenf_strecken": {
        "name": "5 nachhaltige Strecken erfassen",
        "punkte": 50,
    },
    "sieben_tage": {
        "name": "7 Tage hintereinander etwas erfassen",
        "punkte": 60,
    },
    "zwanzig_aktivitaeten": {
        "name": "Insgesamt 20 Aktivitäten erfassen",
        "punkte": 80,
    },
    "dreissig_tage": {
        "name": "An 30 verschiedenen Tagen etwas erfassen",
        "punkte": 120,
    },
}


NACHHALTIGE_VERKEHRSMITTEL = {
    "Bus", "Bahn", "Fahrrad", "Zu Fuß",
    "E-Roller (privat)", "E-Roller (Sharing)",
}


def berechne_punkte(abgeschlossene_challenges):
    return sum(
        CHALLENGES[cid]["punkte"]
        for cid in set(abgeschlossene_challenges)
        if cid in CHALLENGES
    )


MAX_LEVEL = 10
PUNKTE_PRO_LEVEL = 100


def berechne_level(punkte):
    return min(MAX_LEVEL, 1 + punkte // PUNKTE_PRO_LEVEL)


def fortschritt(punkte):
    if berechne_level(punkte) >= MAX_LEVEL:
        return 1.0

    return (punkte % PUNKTE_PRO_LEVEL) / PUNKTE_PRO_LEVEL


def vergebe_badge(punkte):
    badges = {
        1: "🌱 Klima-Starter",
        2: "🌿 Umweltentdecker",
        3: "🌍 Klimaschützer",
        4: "🌳 Umweltprofi",
        5: "🏆 Klima-Champion",
        6: "🚲 Nachhaltigkeitsheld",
        7: "🌻 Klimavorbild",
        8: "🌎 Umweltbotschafter",
        9: "💚 Planetenretter",
        10: "👑 Klima-Legende",
    }

    return badges[berechne_level(punkte)]

BELOHNUNGEN = {
    5: {
        "name": "Veganes Essen",
        "wert": 5,
        "emoji": "🥗",
    },
    6: {
        "name": "Saisonales Obst und Gemüse",
        "wert": 10,
        "emoji": "🥕",
    },
    7: {
        "name": "Secondhand oder Reparatur",
        "wert": 15,
        "emoji": "♻️",
    },
    8: {
        "name": "Nachhaltigkeitskurs",
        "wert": 20,
        "emoji": "📚",
    },
    9: {
        "name": "Bahngutschein",
        "wert": 25,
        "emoji": "🚆",
    },
    10: {
        "name": "Nachhaltigkeitsgutschein nach Wahl",
        "wert": 50,
        "emoji": "🎁",
    },
}



def lade_belohnungen(punkte, dauerhaft=False, user_id=None):
    """Gutscheine mit Status. dauerhaft=True speichert Freischaltungen pro Nutzer in der Datenbank."""
    level = berechne_level(punkte)

    freigeschaltet = {
        l for l in BELOHNUNGEN if level >= l
    }
    eingeloest = set()

    if dauerhaft and user_id is not None:
        with get_connection() as conn:
            with conn.cursor() as cursor:

                for l in freigeschaltet:
                    cursor.execute("""
                        INSERT INTO nutzer_gutscheine (user_id, reward_level)
                        VALUES (%s, %s)
                        ON CONFLICT (user_id, reward_level) DO NOTHING
                    """, (user_id, l))

                cursor.execute("""
                    SELECT reward_level, redeemed_at
                    FROM nutzer_gutscheine
                    WHERE user_id = %s
                """, (user_id,))

                for l, redeemed_at in cursor.fetchall():
                    freigeschaltet.add(l)

                    if redeemed_at is not None:
                        eingeloest.add(l)

    return [
        {
            "level": l,
            **belohnung,
            "freigeschaltet": l in freigeschaltet,
            "eingeloest": l in eingeloest,
        }
        for l, belohnung in BELOHNUNGEN.items()
    ]

def gutschein_einloesen(level, user_id):
    """Löst einen freigeschalteten Demo-Gutschein des Nutzers einmalig ein."""

    if level not in BELOHNUNGEN:
        return False

    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("""
                UPDATE nutzer_gutscheine
                SET redeemed_at = CURRENT_TIMESTAMP
                WHERE user_id = %s
                AND reward_level = %s
                AND redeemed_at IS NULL
            """, (user_id, level))

            return cursor.rowcount == 1


def hat_sieben_tage_in_folge(tage):
    """Prüft auf sieben aufeinanderfolgende Erfassungstage."""
    for start in tage:
        if all(
            start + timedelta(days=i) in tage
            for i in range(7)
        ):
            return True
    return False


def pruefe_challenges(aktivitaeten):
    """Ermittelt erfüllte Challenges aus gespeicherten Aktivitäten."""

    tage = set()
    nachhaltige_strecken = 0
    fleischfreie_tage = set()
    fleischtage = set()

    for aktivitaet in aktivitaeten:
        # per Index statt Entpacken: Einträge haben inzwischen 8 Spalten
        # (id, datum, kategorie, typ, menge, einheit, co2e_kg, beschreibung)
        datum, kategorie, typ, menge = aktivitaet[1], aktivitaet[2], aktivitaet[3], aktivitaet[4]

        if isinstance(datum, str):
            datum = date.fromisoformat(datum)

        tage.add(datum)

        if (
            kategorie == "Mobilität"
            and typ in NACHHALTIGE_VERKEHRSMITTEL
            and menge > 0
        ):
            nachhaltige_strecken += 1

        if kategorie == "Fleischkonsum":
            if typ == "Kein Fleisch":
                fleischfreie_tage.add(datum)
            elif menge > 0:
                fleischtage.add(datum)

    # Fleischfrei nur, wenn explizit dokumentiert
    # und am selben Tag kein Fleisch erfasst wurde.
    fleischfrei = bool(fleischfreie_tage - fleischtage)

    erfuellt = set()

    if nachhaltige_strecken >= 1:
        erfuellt.add("nachhaltige_strecke")

    if fleischfrei:
        erfuellt.add("fleischfrei")

    if len(tage) >= 3:
        erfuellt.add("drei_tage")

    if len(aktivitaeten) >= 5:
        erfuellt.add("fuenf_aktivitaeten")

    if nachhaltige_strecken >= 5:
        erfuellt.add("fuenf_strecken")

    if hat_sieben_tage_in_folge(tage):
        erfuellt.add("sieben_tage")

    if len(aktivitaeten) >= 20:
        erfuellt.add("zwanzig_aktivitaeten")

    if len(tage) >= 30:
        erfuellt.add("dreissig_tage")

    return erfuellt



def initialisiere_gamification():
    """Erstellt Tabellen für Erfolge und Gutscheine, jeweils pro Nutzer.

    Die alten Tabellen challenge_unlocks und reward_unlocks (ohne Nutzerkonten)
    werden nicht mehr verwendet. Braucht die Tabelle users (database.ensure_schema).
    """

    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS nutzer_erfolge (
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    challenge_id TEXT NOT NULL,
                    unlocked_at TIMESTAMPTZ
                        NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (user_id, challenge_id)
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS nutzer_gutscheine (
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    reward_level INTEGER NOT NULL,
                    unlocked_at TIMESTAMPTZ
                        NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    redeemed_at TIMESTAMPTZ DEFAULT NULL,
                    PRIMARY KEY (user_id, reward_level)
                )
            """)


def lade_erfolge(user_id):
    """Prüft neue Challenges des Nutzers und lädt alle seine Freischaltungen."""

    aktivitaeten = get_activities(user_id)
    neue_erfolge = pruefe_challenges(aktivitaeten)

    with get_connection() as conn:
        with conn.cursor() as cursor:

            for challenge_id in neue_erfolge:
                cursor.execute(
                    """
                    INSERT INTO nutzer_erfolge (user_id, challenge_id)
                    VALUES (%s, %s)
                    ON CONFLICT (user_id, challenge_id) DO NOTHING
                    """,
                    (user_id, challenge_id),
                )

            cursor.execute(
                "SELECT challenge_id FROM nutzer_erfolge WHERE user_id = %s", (user_id,)
            )
            freigeschaltet = {
                zeile[0] for zeile in cursor.fetchall()
            }

    return freigeschaltet


# ---------------------------------------------------------------------------
# Wochen-Challenges (jede Woche neu)
# ---------------------------------------------------------------------------
WOCHEN_CHALLENGES = {
    "mobilitaet": {
        "name": "Eine Strecke ohne Auto und Flugzeug zurücklegen",
        "hinweis": "Erfasse eine Fahrt mit Rad, Bus, Bahn, E-Roller oder zu Fuß.",
        "punkte": 20,
    },
    "fleischfrei": {
        "name": "Einen fleischfreien Tag einlegen",
        "hinweis": "Erfasse unter Fleischkonsum „Kein Fleisch“ für einen Tag.",
        "punkte": 20,
    },
    "wochenziel": {
        "name": "Eine Woche lang jeden Tag etwas erfassen",
        "hinweis": "Trag an allen sieben Tagen der Woche mindestens eine Aktivität ein.",
        "punkte": 50,
    },
    "weniger": {
        "name": "Weniger CO₂e als in der Vorwoche",
        "hinweis": "Zählt nur, wenn es in der Vorwoche Einträge gab.",
        "punkte": 30,
    },
}


def _wochenstart(tag):
    return tag - timedelta(days=tag.weekday())


def _ist_gruen(e):
    return e[2] == "Mobilität" and e[3] in NACHHALTIGE_VERKEHRSMITTEL and e[4] > 0


def _ist_fleischfrei(e):
    return e[2] == "Fleischkonsum" and e[3] == "Kein Fleisch"


def _summe(eintraege):
    from summary import co2e_fuer_eintrag
    return sum(w for e in eintraege if (w := co2e_fuer_eintrag(e)) is not None)


def pruefe_woche(eintraege_woche, eintraege_vorwoche, woche_ist_vorbei, tage_bisher=7):
    """Prüft die Wochen-Challenges einer Woche: {id: {"erledigt": bool, "stand": str}}"""
    tage = {e[1] for e in eintraege_woche}
    if not woche_ist_vorbei:
        weniger, stand_weniger = False, "wird am Ende der Woche ausgewertet"
    elif not eintraege_vorwoche:
        weniger, stand_weniger = False, "keine Vorwoche zum Vergleich"
    else:
        weniger = bool(eintraege_woche) and _summe(eintraege_woche) < _summe(eintraege_vorwoche)
        stand_weniger = "geschafft" if weniger else "nicht geschafft"
    gruen = any(_ist_gruen(e) for e in eintraege_woche)
    fleischfrei = any(_ist_fleischfrei(e) for e in eintraege_woche)
    return {
        "mobilitaet": {"erledigt": gruen, "stand": "geschafft" if gruen else "noch offen"},
        "fleischfrei": {"erledigt": fleischfrei, "stand": "geschafft" if fleischfrei else "noch offen"},
        "wochenziel": {"erledigt": len(tage) >= 7,
                       "stand": f"{len(tage)} von 7 Tagen"
                                + ("" if woche_ist_vorbei else f", heute ist Tag {tage_bisher}")},
        "weniger": {"erledigt": weniger, "stand": stand_weniger},
    }


# ---------------------------------------------------------------------------
# Gesamtauswertung für App und Maskottchen
# ---------------------------------------------------------------------------
def auswerten(aktivitaeten, heute, freigeschaltet=None):
    """Punkte, Level, Wochen-Challenges und Erfolge zusammen.

    freigeschaltet: Erfolge aus der Datenbank (lade_erfolge()). Ohne Angabe werden
    sie nur aus den Aktivitäten berechnet (für Tests und Probeläufe).
    """
    if freigeschaltet is None:
        freigeschaltet = pruefe_challenges(aktivitaeten)
    diese_woche_start = _wochenstart(heute)
    nach_woche = {}
    for e in aktivitaeten:
        nach_woche.setdefault(_wochenstart(e[1]), []).append(e)

    wochen = []
    if aktivitaeten:
        w = _wochenstart(min(e[1] for e in aktivitaeten))
        while w <= diese_woche_start:
            wochen.append(w)
            w += timedelta(days=7)

    verlauf, wochenpunkte_gesamt = [], 0
    for w in wochen:
        vorbei = w < diese_woche_start
        ergebnis = pruefe_woche(nach_woche.get(w, []), nach_woche.get(w - timedelta(days=7), []),
                                vorbei, tage_bisher=(heute - w).days + 1)
        geschafft = [c for c, r in ergebnis.items() if r["erledigt"]]
        punkte_woche = sum(WOCHEN_CHALLENGES[c]["punkte"] for c in geschafft)
        wochenpunkte_gesamt += punkte_woche
        verlauf.append({"start": w, "kw": w.isocalendar().week, "geschafft": geschafft,
                        "punkte": punkte_woche, "laufend": not vorbei, "ergebnis": ergebnis})

    punkte = berechne_punkte(freigeschaltet) + wochenpunkte_gesamt
    level = berechne_level(punkte)
    aktuell = (verlauf[-1]["ergebnis"] if verlauf
               else pruefe_woche([], [], False, (heute - diese_woche_start).days + 1))
    return {
        "punkte": punkte,
        "level": level,
        "max_level": level >= MAX_LEVEL,
        "fortschritt": fortschritt(punkte),
        "bis_naechstes_level": None if level >= MAX_LEVEL else level * PUNKTE_PRO_LEVEL - punkte,
        "badge": vergebe_badge(punkte),
        "belohnungen": lade_belohnungen(punkte),
        "freigeschaltet": set(freigeschaltet),
        "diese_woche": aktuell,
        "verlauf": verlauf,
    }


def maskottchen_text(auswertung, hat_eintraege):
    """Was das Maskottchen Moosi gerade sagt (regelbasiert)."""
    if not hat_eintraege:
        return "Hallo, ich bin Moosi! Trag deine erste Aktivität ein, dann sammeln wir zusammen Punkte."
    if auswertung["max_level"]:
        return "Du hast das höchste Level erreicht. Mach weiter so, jede Woche zählt fürs Klima!"
    rest = auswertung["bis_naechstes_level"]
    if rest <= 20:
        return f"Nur noch {rest} Punkte bis Level {auswertung['level'] + 1}! Das schaffst du diese Woche."
    offen = [c for c in ("mobilitaet", "fleischfrei", "wochenziel")
             if not auswertung["diese_woche"][c]["erledigt"]]
    if not offen:
        return "Alle Challenges dieser Woche sind geschafft. Ich bin stolz auf dich!"
    tipp = {
        "mobilitaet": "Wie wär's diese Woche mit einer Strecke per Rad, Bus oder Bahn? Das bringt 20 Punkte.",
        "fleischfrei": "Ein fleischfreier Tag diese Woche bringt dir 20 Punkte. Trag ihn unter Fleischkonsum ein.",
        "wochenziel": "Wenn du jeden Tag etwas einträgst, gibt es am Sonntag 50 Punkte extra.",
    }
    return tipp[offen[0]]
