import json
import time
from datetime import date, timedelta
from html import escape

import os

import altair as alt
import pandas as pd
import psycopg
import streamlit as st

# Online (Streamlit Community Cloud) stehen Zugangsdaten nicht in einer .env, sondern in den
# "Secrets" der App. Sie werden hier als Umgebungsvariablen gesetzt, damit database.py und
# ki_coach.py sie wie lokal mit os.getenv lesen. Lokal ohne secrets.toml passiert nichts.
try:
    for _schluessel, _wert in st.secrets.items():
        if isinstance(_wert, (str, int, float)):
            os.environ.setdefault(_schluessel, str(_wert))
except Exception:  # keine secrets.toml vorhanden: lokal mit .env weiterarbeiten
    pass

from calculations import (KI_FACTORS, MEAT_FACTORS, MOBILITY_FACTORS, QUELLEN,
                          VERGLEICH_VERKEHRSMITTEL, estimate_co2e)
import gamification as gami
from coach import (WARNGRENZE_KG, KIFehler, ist_verbunden, ki_eingaben, ki_empfehlungen,
                   NUR_HOCHSCHULNETZ, schaetze_sonstiges, verstaendlicher_fehler)
from database import (KontoFehler, anmelden, delete_activity, ensure_schema, get_activities,
                      ki_anfrage_merken, ki_anfragen_heute, loesche_nutzer, pruefe_registrierung,
                      registriere_nutzer, save_activity)
from recommendations import regelbasierte_empfehlungen
from summary import build_summary, co2e_fuer_eintrag, groesste_quelle

st.set_page_config(page_title="EcoTrack", page_icon="🌱", layout="wide")

# ---------------------------------------------------------------------------
# Gestaltung: Farben, Schriften, Kategorien
# ---------------------------------------------------------------------------
KATEGORIEN = ["Mobilität", "Fleischkonsum", "KI-Nutzung", "Sonstiges"]
KAT_FARBEN = {
    "Mobilität": "#3E6B48",      # Moosgrün
    "Fleischkonsum": "#8A8A3E",  # Oliv
    "KI-Nutzung": "#A9BC8F",     # Salbei
    "Sonstiges": "#B39A68",      # Sand
}
SEITEN = ["Übersicht", "Erfassen", "KI-Coach", "Erfolge", "So rechnen wir", "Datenschutz"]
# Symbole für die Navigation (Material Icons von Google, in Streamlit eingebaut)
SEITEN_SYMBOLE = {
    "Übersicht": ":material/home:",
    "Erfassen": ":material/add_circle:",
    "KI-Coach": ":material/forum:",
    "Erfolge": ":material/emoji_events:",
    "So rechnen wir": ":material/calculate:",
    "Datenschutz": ":material/shield:",
}
# Höchstens so viele KI-Anfragen (Coach + Sonstiges) pro Nutzer und Tag; schützt den API-Key
KI_LIMIT_PRO_TAG = int(os.getenv("KI_LIMIT_PRO_TAG", "20"))

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,500;12..96,700&family=Public+Sans:wght@400;500;600&display=swap');

:root {
  --ink: #1F2A24; --muted: #5E6B62; --line: #D9DED4;
  --paper: #F6F7F4; --moss: #3E6B48; --lichen: #DCE6D0; --amber: #A8661A;
}
html, body, .stApp, .stMarkdown, p, li, label, input, textarea, button {
  font-family: 'Public Sans', sans-serif;
}
h1, h2, h3, .et-display {
  font-family: 'Bricolage Grotesque', sans-serif !important;
  color: var(--ink); letter-spacing: -0.01em;
}
h2 {font-size: 1.55rem !important; font-weight: 700 !important;}
h3 {font-size: 1.2rem !important; font-weight: 700 !important;}
.block-container {max-width: 1100px; padding-top: 2.5rem; padding-bottom: 4rem;}
header[data-testid="stHeader"] {background: transparent;}

/* Seitenleiste */
.et-brand {font-family: 'Bricolage Grotesque', sans-serif; font-weight: 700;
  font-size: 1.9rem; color: var(--moss); letter-spacing: -0.02em; line-height: 1; margin: 0;}
.et-brand-sub {color: var(--muted); font-size: .9rem; margin: 6px 0 18px;}

/* Navigation: Knöpfe statt Auswahlpunkte, aktive Seite moosgrün */
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] {gap: .3rem;}
[data-testid="stSidebar"] .stButton > button {
  justify-content: flex-start; width: 100%; min-height: 2.6rem;
  padding: .5rem .85rem; border: none; border-radius: 10px; box-shadow: none;
  background: transparent; color: var(--ink); font-weight: 500;
}
[data-testid="stSidebar"] .stButton > button > div {justify-content: flex-start; width: 100%;}
[data-testid="stSidebar"] .stButton > button p {text-align: left; font-size: .98rem;}
[data-testid="stSidebar"] .stButton > button:hover {background: #DCE4D3; color: var(--ink);}
[data-testid="stSidebar"] .stButton > button[kind="primary"],
[data-testid="stSidebar"] button[data-testid="stBaseButton-primary"] {
  background: var(--moss); color: #FFFFFF; font-weight: 600;
}
[data-testid="stSidebar"] .stButton > button[kind="primary"]:hover,
[data-testid="stSidebar"] button[data-testid="stBaseButton-primary"]:hover {background: #355E3F; color: #FFFFFF;}
[data-testid="stSidebar"] .stButton > button:focus-visible {outline: 2px solid var(--moss); outline-offset: 2px;}

/* Kopfbereich einer Seite */
.et-head {margin-bottom: 26px;}
.et-head h1 {font-size: clamp(2rem, 4.5vw, 2.8rem); font-weight: 700; margin: 0 0 6px; padding: 0;}
.et-head p {color: var(--muted); margin: 0; font-size: 1.05rem; max-width: 60ch;}

/* Wochenwert auf der Übersicht */
.et-hero {padding: 0 0 30px; border-bottom: 1px solid var(--line); margin-bottom: 30px;}
.et-hero .lead {color: var(--muted); font-size: 1rem; margin: 0 0 4px;}
.et-hero .big {font-family: 'Bricolage Grotesque', sans-serif; font-weight: 700;
  font-size: clamp(3rem, 9vw, 5.6rem); line-height: .95; color: var(--ink);
  margin: 0; letter-spacing: -0.035em; font-variant-numeric: tabular-nums;}
.et-hero .big small {font-size: .36em; font-weight: 500; color: var(--muted); letter-spacing: 0;}
.et-delta {margin: 14px 0 22px; font-size: 1.05rem; color: var(--muted);}
.et-delta b {font-weight: 600;}
.et-delta .down {color: var(--moss);}
.et-delta .up {color: var(--amber);}
.et-split {display: flex; height: 16px; border-radius: 8px; overflow: hidden;
  background: var(--lichen); max-width: 680px;}
.et-split span {display: block; height: 100%;}
.et-split span + span {border-left: 2px solid var(--paper);}
.et-legend {display: flex; flex-wrap: wrap; gap: 6px 22px; margin-top: 12px;
  font-size: .93rem; color: var(--muted);}
.et-legend b {color: var(--ink); font-weight: 600; font-variant-numeric: tabular-nums;}
.et-dot {display: inline-block; width: 10px; height: 10px; border-radius: 50%;
  margin-right: 7px; vertical-align: 0;}

/* Listen: Kategorien und letzte Aktivitäten */
.et-row {display: grid; grid-template-columns: 1fr auto; gap: 2px 16px;
  padding: 13px 0; border-bottom: 1px solid var(--line); align-items: baseline;}
.et-row:first-child {border-top: 1px solid var(--line);}
.et-row .name {font-weight: 600; color: var(--ink);}
.et-row .val {font-weight: 600; color: var(--ink); font-variant-numeric: tabular-nums; text-align: right;}
.et-row .sub {grid-column: 1 / -1; color: var(--muted); font-size: .9rem; padding-left: 17px;}

/* Live-Schätzung beim Erfassen */
.et-estimate {border-left: 4px solid var(--moss); padding: 6px 0 6px 20px; margin-top: 28px;}
.et-estimate .lead {color: var(--muted); margin: 0;}
.et-estimate .val {font-family: 'Bricolage Grotesque', sans-serif; font-weight: 700;
  font-size: 2.6rem; line-height: 1.05; margin: 4px 0 8px; color: var(--ink);
  font-variant-numeric: tabular-nums;}
.et-estimate .note {color: var(--muted); font-size: .92rem; margin: 0; max-width: 40ch;}

/* Maskottchen und Erfolge */
.et-mascot {display: flex; gap: 18px; align-items: center; margin: 0 0 26px;}
.et-mascot svg {flex: 0 0 auto;}
.et-bubble {position: relative; background: #FFFFFF; border: 1px solid var(--line);
  border-radius: 14px; padding: 12px 16px; max-width: 56ch; color: var(--ink);}
.et-bubble::before {content: ""; position: absolute; left: -8px; top: 50%; margin-top: -8px;
  width: 14px; height: 14px; background: #FFFFFF; border-left: 1px solid var(--line);
  border-bottom: 1px solid var(--line); transform: rotate(45deg);}
.et-bubble b {font-weight: 600;}
.et-bubble .who {display: block; color: var(--muted); font-size: .85rem; margin-bottom: 2px;}
.et-level {font-family: 'Bricolage Grotesque', sans-serif; font-weight: 700; font-size: 3rem;
  line-height: 1; margin: 0; color: var(--ink);}
.et-level small {font-size: .4em; font-weight: 500; color: var(--muted);}
.et-check {display: inline-flex; align-items: center; justify-content: center; width: 20px; height: 20px;
  border-radius: 50%; margin-right: 10px; font-size: 12px; vertical-align: -3px;
  border: 1.5px solid var(--line); color: transparent;}
.et-check.done {background: var(--moss); border-color: var(--moss); color: #FFFFFF;}
.et-row .pts {font-weight: 600; font-variant-numeric: tabular-nums; color: var(--muted);}
.et-row .pts.done {color: var(--moss);}

/* Tabellen auf "So rechnen wir" */
.et-table {width: 100%; border-collapse: collapse; margin: 4px 0 18px; font-size: .95rem;}
.et-table th {text-align: left; font-weight: 600; color: var(--muted); font-size: .85rem;
  border-bottom: 1px solid var(--line); padding: 8px 12px 8px 0;}
.et-table td {border-bottom: 1px solid var(--line); padding: 10px 12px 10px 0; vertical-align: top;}
.et-table td.num {font-variant-numeric: tabular-nums; white-space: nowrap; font-weight: 600;}
.et-table td.src {color: var(--muted); font-size: .88rem;}
.et-formula {font-family: 'Bricolage Grotesque', sans-serif; font-size: 1.5rem; font-weight: 700;
  color: var(--ink); margin: 4px 0 6px;}

/* Streamlit setzt eigene Schriftgrößen für Absätze; diese Klassen sollen trotzdem groß sein */
[data-testid="stSidebar"] .et-brand {font-size: 1.9rem !important; line-height: 1 !important;}
[data-testid="stSidebar"] .et-brand-sub {font-size: .9rem !important; line-height: 1.35 !important;}
[data-testid="stMarkdownContainer"] .et-level {font-size: 3rem !important; line-height: 1 !important;}
[data-testid="stMarkdownContainer"] .et-level small {font-size: .4em !important;}
[data-testid="stMarkdownContainer"] .et-formula {font-size: 1.6rem !important; line-height: 1.2 !important;}
.et-table, .et-table th, .et-table td {border-left: 0 !important; border-right: 0 !important; border-top: 0 !important;}
.et-table th:first-child, .et-table td:first-child {padding-left: 0 !important;}

.et-foot {color: var(--muted); font-size: .86rem; max-width: 75ch; margin-top: 36px;
  padding-top: 16px; border-top: 1px solid var(--line);}
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Hilfsfunktionen
# ---------------------------------------------------------------------------
def de_zahl(wert, stellen=2):
    """Zahl im deutschen Format (Komma als Dezimaltrennzeichen)."""
    text = f"{wert:,.{stellen}f}"
    return text.replace(",", "§").replace(".", ",").replace("§", ".")


def format_co2e(wert, mit_einheit=True):
    """CO₂e in kg bzw. bei sehr kleinen Werten in g darstellen."""
    suffix = " CO₂e" if mit_einheit else ""
    if wert is None:
        return "nicht berechenbar"
    if wert == 0:
        return f"0 kg{suffix}"
    if abs(wert) < 0.01:
        return f"{de_zahl(wert * 1000)} g{suffix}"
    if abs(wert) < 100:
        return f"{de_zahl(wert)} kg{suffix}"
    return f"{de_zahl(wert, 0)} kg{suffix}"


def format_menge(menge, einheit):
    stellen = 0 if float(menge).is_integer() else 1
    return f"{de_zahl(float(menge), stellen)} {einheit}"


def co2e_wert(eintrag):
    return co2e_fuer_eintrag(eintrag)


def co2e_summe(eintraege):
    return sum(wert for a in eintraege if (wert := co2e_wert(a)) is not None)


def wochenstart(tag):
    return tag - timedelta(days=tag.weekday())


def breit(funktion, *args, **kwargs):
    """Element über die volle Breite – funktioniert mit alten und neuen Streamlit-Versionen."""
    try:
        return funktion(*args, width="stretch", **kwargs)
    except (TypeError, st.errors.StreamlitAPIException):
        return funktion(*args, use_container_width=True, **kwargs)


def seitenkopf(titel, text):
    st.markdown(f'<div class="et-head"><h1>{titel}</h1><p>{text}</p></div>', unsafe_allow_html=True)


def punkt(kategorie):
    return f'<span class="et-dot" style="background:{KAT_FARBEN[kategorie]}"></span>'


def gehe_zu(seite):
    st.session_state["seite"] = seite


def chart_stil(chart, hoehe=280):
    """Einheitliches Aussehen für alle Altair-Diagramme."""
    return (
        chart.properties(height=hoehe)
        .configure(font="Public Sans", background="transparent")
        .configure_axis(labelColor="#5E6B62", titleColor="#5E6B62", labelFontSize=12,
                        titleFontSize=12, titleFontWeight="normal")
        .configure_view(strokeWidth=0)
    )


def gestapelte_balken(df, x_feld, x_reihenfolge):
    """Balken je Zeitabschnitt, gestapelt nach Kategorie."""
    return (
        alt.Chart(df)
        .mark_bar(size=30)
        .encode(
            x=alt.X(f"{x_feld}:N", sort=x_reihenfolge, title=None,
                    axis=alt.Axis(labelAngle=0, ticks=False, domainColor="#D9DED4")),
            y=alt.Y("sum(kg):Q", title="kg CO₂e", stack=True,
                    axis=alt.Axis(grid=True, gridColor="#E6E9E2", domain=False, ticks=False,
                                  tickCount=4, format="~g")),
            color=alt.Color("Kategorie:N", legend=None,
                            scale=alt.Scale(domain=KATEGORIEN, range=list(KAT_FARBEN.values()))),
            order=alt.Order("Kategorie:N"),
            tooltip=[alt.Tooltip(f"{x_feld}:N"), alt.Tooltip("Kategorie:N"),
                     alt.Tooltip("Wert:N", title="CO₂e")],
        )
    )


MASKOTTCHEN_SVG = """<svg viewBox="0 0 120 120" width="92" height="92" role="img" aria-label="Maskottchen Moosi">
<path d="M60 34 C58 20 50 12 38 10 C40 23 48 31 60 34Z" fill="#7C9A5E"/>
<path d="M60 34 C63 19 72 12 85 12 C83 25 74 32 60 34Z" fill="#A9BC8F"/>
<line x1="60" y1="33" x2="60" y2="48" stroke="#3E6B48" stroke-width="3.5" stroke-linecap="round"/>
<ellipse cx="60" cy="80" rx="40" ry="33" fill="#3E6B48"/>
<circle cx="47" cy="76" r="6.5" fill="#F6F7F4"/><circle cx="73" cy="76" r="6.5" fill="#F6F7F4"/>
<circle cx="48.5" cy="77" r="3.2" fill="#1F2A24"/><circle cx="74.5" cy="77" r="3.2" fill="#1F2A24"/>
<circle cx="37" cy="88" r="4.5" fill="#A9BC8F" opacity=".55"/><circle cx="83" cy="88" r="4.5" fill="#A9BC8F" opacity=".55"/>
<path d="M51 91 Q60 99 69 91" stroke="#F6F7F4" stroke-width="3" fill="none" stroke-linecap="round"/>
</svg>"""



def spielstand(aktivitaeten):
    """Gamification-Auswertung für den angemeldeten Nutzer. Freigeschaltete Erfolge und
    Gutscheine kommen aus der Datenbank (nutzer_erfolge, nutzer_gutscheine), damit sie bleiben."""
    try:
        freigeschaltet = gami.lade_erfolge(nutzer())
    except psycopg.Error:
        freigeschaltet = None  # Notfall: nur aus den Einträgen berechnen

    spiel = gami.auswerten(
        aktivitaeten, date.today(), freigeschaltet
    )

    try:
        spiel["belohnungen"] = gami.lade_belohnungen(
            spiel["punkte"], dauerhaft=True, user_id=nutzer()
        )
        spiel["belohnungen_db_ok"] = True

    except psycopg.Error:
        spiel["belohnungen_db_ok"] = False

    return spiel



def neue_erfolge(vorher, nachher):
    """Namen der Challenges und Erfolge, die durch einen neuen Eintrag dazugekommen sind."""
    neu = [gami.WOCHEN_CHALLENGES[c]["name"] for c in gami.WOCHEN_CHALLENGES
           if nachher["diese_woche"][c]["erledigt"] and not vorher["diese_woche"][c]["erledigt"]]
    neu += [gami.CHALLENGES[c]["name"] for c in gami.CHALLENGES
            if c in nachher["freigeschaltet"] and c not in vorher["freigeschaltet"]]
    return neu


def maskottchen(text, zusatz=""):
    st.markdown(f'<div class="et-mascot">{MASKOTTCHEN_SVG}<div class="et-bubble">'
                f'<span class="who">Moosi{zusatz}</span>{escape(text)}</div></div>',
                unsafe_allow_html=True)


DB_FEHLER = ("Keine Verbindung zur Datenbank. Prüfe, ob PostgreSQL läuft und die "
             "Zugangsdaten in der .env stimmen.")


def nutzer():
    """ID des angemeldeten Nutzers (die Anmeldung gilt für diesen Browser-Tab)."""
    return st.session_state["user_id"]


def abmelden():
    for schluessel in list(st.session_state.keys()):
        del st.session_state[schluessel]


def ki_erlaubt(zweck):
    """Prüft das Tageslimit und merkt sich die Anfrage. Gibt False zurück, wenn es erreicht ist."""
    try:
        if ki_anfragen_heute(nutzer()) >= KI_LIMIT_PRO_TAG:
            return False
        ki_anfrage_merken(nutzer(), zweck)
    except psycopg.Error:
        pass  # Limit nicht prüfbar: Anfrage trotzdem erlauben, die App soll nicht blockieren
    return True


KI_LIMIT_TEXT = (f"Du hast heute schon {KI_LIMIT_PRO_TAG} KI-Anfragen gestellt. Morgen geht es weiter. "
                 "Die Regeln und alle anderen Funktionen kannst du weiter nutzen.")

DATENSCHUTZ_TEXT = """
**Was EcoTrack speichert:** deinen Benutzernamen, dein Passwort nur verschlüsselt (als Hash, niemand kann
es lesen), deine erfassten Aktivitäten sowie deine Erfolge und Gutscheine. Eine E-Mail-Adresse oder deinen
echten Namen brauchen wir nicht.

**KI:** Wenn du den KI-Coach oder die Schätzung bei „Sonstiges“ nutzt, werden deine Werte, deine Angaben zur
Situation bzw. dein Freitext an das Sprachmodell der Hochschule Worms geschickt. Schreib dort keine
persönlichen Daten wie Namen oder Adressen hinein.

**Löschen:** Über „Konto“ in der Seitenleiste kannst du dein Konto jederzeit löschen. Dabei werden alle
deine Daten endgültig entfernt.

**Zweck:** EcoTrack ist ein Studienprojekt im Modul „KI in der Anwendung“ und kein kommerzielles Angebot.
Die App kann nach dem Projekt abgeschaltet werden, dann werden alle Daten gelöscht.
"""


def anmeldeseite():
    """Anmelden oder Konto anlegen. Ohne Anmeldung zeigt die App nichts anderes an."""
    _, mitte, _ = st.columns([1, 1.6, 1])
    with mitte:
        st.markdown('<p class="et-brand" style="font-size:2.6rem;margin-top:24px">EcoTrack</p>'
                    '<p class="et-brand-sub">Deinen CO₂-Fußabdruck im Alltag verstehen</p>',
                    unsafe_allow_html=True)
        maskottchen("Hallo, ich bin Moosi! Melde dich an oder leg dir ein Konto an. "
                    "Deine Einträge sieht nur du.")
        reiter_anmelden, reiter_konto = st.tabs(["Anmelden", "Konto anlegen"])
        with reiter_anmelden:
            with st.form("anmelden"):
                name = st.text_input("Benutzername")
                passwort = st.text_input("Passwort", type="password")
                if st.form_submit_button("Anmelden", type="primary"):
                    try:
                        user_id = anmelden(name, passwort)
                    except psycopg.Error:
                        st.error(DB_FEHLER)
                    else:
                        if user_id is None:
                            st.error("Benutzername oder Passwort ist falsch.")
                        else:
                            st.session_state["user_id"] = user_id
                            st.session_state["benutzername"] = name.strip().lower()
                            st.rerun()
        with reiter_konto:
            with st.form("konto_anlegen"):
                neu_name = st.text_input("Benutzername", help="3 bis 30 Zeichen: Buchstaben, Zahlen, . - _")
                neu_passwort = st.text_input("Passwort", type="password", help="Mindestens 8 Zeichen")
                neu_wiederholung = st.text_input("Passwort wiederholen", type="password")
                zustimmung = st.checkbox("Ich habe den Datenschutzhinweis gelesen.")
                if st.form_submit_button("Konto anlegen", type="primary"):
                    fehler = pruefe_registrierung(neu_name, neu_passwort, neu_wiederholung)
                    if fehler:
                        st.error(fehler)
                    elif not zustimmung:
                        st.error("Bitte bestätige, dass du den Datenschutzhinweis gelesen hast.")
                    else:
                        try:
                            user_id = registriere_nutzer(neu_name, neu_passwort)
                        except KontoFehler as fehler_konto:
                            st.error(str(fehler_konto))
                        except psycopg.Error:
                            st.error(DB_FEHLER)
                        else:
                            st.session_state["user_id"] = user_id
                            st.session_state["benutzername"] = neu_name.strip().lower()
                            st.session_state["seite"] = "Erfassen"
                            st.rerun()
        with st.expander("Datenschutzhinweis"):
            st.markdown(DATENSCHUTZ_TEXT)


@st.cache_resource
def schema_pruefen():
    """Legt einmal pro App-Start alle Tabellen an bzw. ergänzt fehlende Spalten:
    Nutzerkonten, Aktivitäten, KI-Limit (database.py) sowie Erfolge und Gutscheine pro Nutzer."""
    ensure_schema()
    gami.initialisiere_gamification()
    return True


def sonstiges_uebernehmen(vorschlag):
    """Schreibt eine KI-Schätzung in die Felder. Muss VOR dem Zeichnen der Felder laufen,
    darum wird das Ergebnis erst zwischengespeichert und nach dem Neuladen übernommen."""
    st.session_state["so_vorschlag"] = vorschlag
    st.session_state["so_gegenstand"] = vorschlag["gegenstand"]
    st.session_state["so_menge"] = max(0.0, vorschlag["menge"])
    st.session_state["so_einheit"] = vorschlag["einheit"]
    st.session_state["so_faktor"] = max(0.0, vorschlag["faktor"] or 0.0)
    if not vorschlag["verstanden"]:
        st.session_state["so_fehler"] = ("Das konnte die KI keinem Kauf und keiner Tätigkeit zuordnen. "
                                         f"{vorschlag['begruendung']} Formuliere es etwas genauer, "
                                         "z. B. „1 Gesichtscreme gekauft“.")
    elif vorschlag["faktor"] is None:
        st.session_state["so_fehler"] = (f"Die KI konnte keinen Faktor schätzen. {vorschlag['begruendung']} "
                                         "Du kannst den Wert selbst eintragen.")


# ---------------------------------------------------------------------------
# Datenbank vorbereiten und Anmeldung
# ---------------------------------------------------------------------------
try:
    schema_pruefen()
except psycopg.Error:
    pass  # Verbindungsfehler meldet die Anmeldeseite bzw. die jeweilige Seite selbst

if "user_id" not in st.session_state:
    anmeldeseite()
    st.stop()


# ---------------------------------------------------------------------------
# Seitenleiste
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown('<p class="et-brand">EcoTrack</p>'
                '<p class="et-brand-sub">Deinen CO₂-Fußabdruck im Alltag verstehen</p>',
                unsafe_allow_html=True)
    # Navigation als Knöpfe: die aktive Seite ist hervorgehoben (type="primary")
    st.session_state.setdefault("seite", SEITEN[0])
    for name in SEITEN:
        aktiv = st.session_state["seite"] == name
        optionen = dict(key=f"nav_{name}", type="primary" if aktiv else "secondary",
                        on_click=gehe_zu, args=(name,))
        try:
            breit(st.button, name, icon=SEITEN_SYMBOLE[name], **optionen)
        except TypeError:  # sehr alte Streamlit-Version ohne Symbole
            breit(st.button, name, **optionen)
    seite = st.session_state["seite"]
    st.divider()
    st.caption("Prototyp. Alle Werte sind Schätzungen.")
    # Technische Details (Modell, Prompt, Daten an die KI) nur für Präsentation und Entwicklung
    entwickler = st.toggle("Entwickleransicht", key="entwickler",
                           help="Zeigt technische Details wie Modell, Prompt-Version, Antwortzeiten "
                                "und die Daten, die an Regeln und KI gehen.")
    st.divider()
    st.caption(f"Angemeldet als **{st.session_state.get('benutzername', '')}**")
    st.button("Abmelden", key="abmelden", on_click=abmelden, icon=":material/logout:")
    with st.expander("Konto"):
        st.write("Du kannst dein Konto mit allen Einträgen, Erfolgen und Gutscheinen endgültig löschen.")
        sicher = st.checkbox("Ja, alles endgültig löschen", key="konto_loeschen_ok")
        if st.button("Konto löschen", key="konto_loeschen", disabled=not sicher):
            try:
                loesche_nutzer(nutzer())
            except psycopg.Error:
                st.error(DB_FEHLER)
            else:
                abmelden()
                st.rerun()


# ---------------------------------------------------------------------------
# Übersicht
# ---------------------------------------------------------------------------
if seite == "Übersicht":
    try:
        aktivitaeten = get_activities(nutzer())
    except psycopg.Error:
        st.error(DB_FEHLER)
        st.stop()

    heute = date.today()
    diese_woche_start = wochenstart(heute)
    vorwoche_start = diese_woche_start - timedelta(days=7)
    diese_woche = [a for a in aktivitaeten if diese_woche_start <= a[1] <= heute]
    vorwoche = [a for a in aktivitaeten if vorwoche_start <= a[1] < diese_woche_start]
    aktuell_kg = co2e_summe(diese_woche)
    vorher_kg = co2e_summe(vorwoche)
    kw = heute.isocalendar().week

    # Vergleich zur Vorwoche als Satz statt als Prozent-Kachel
    if vorher_kg > 0:
        diff = aktuell_kg - vorher_kg
        prozent = abs(diff) / vorher_kg * 100
        if abs(diff) < 0.005:
            vergleich = "Genauso viel wie letzte Woche."
        elif diff < 0:
            vergleich = (f'<span class="down"><b>{format_co2e(abs(diff), False)} weniger</b></span> '
                         f'als letzte Woche ({de_zahl(prozent, 0)} %).')
        else:
            vergleich = (f'<span class="up"><b>{format_co2e(diff, False)} mehr</b></span> '
                         f'als letzte Woche ({de_zahl(prozent, 0)} %).')
    else:
        vergleich = "Für letzte Woche gibt es noch keine Werte zum Vergleich."

    # Aufteilung der Woche nach Kategorie
    anteile = {k: co2e_summe([a for a in diese_woche if a[2] == k]) for k in KATEGORIEN}
    if aktuell_kg > 0:
        balken = "".join(
            f'<span style="width:{wert / aktuell_kg * 100:.3f}%;background:{KAT_FARBEN[k]}" '
            f'title="{k}: {format_co2e(wert)}"></span>'
            for k, wert in anteile.items() if wert > 0
        )
    else:
        balken = ""
    legende = "".join(
        f'<span>{punkt(k)}{k} <b>{format_co2e(wert, False)}</b></span>' for k, wert in anteile.items()
    )

    st.markdown(f"""
    <div class="et-hero">
      <p class="lead">Deine Woche bis heute, KW {kw}</p>
      <p class="big">{format_co2e(aktuell_kg, False)} <small>CO₂e</small></p>
      <p class="et-delta">{vergleich} {len(diese_woche)} {"Aktivität" if len(diese_woche) == 1 else "Aktivitäten"} erfasst.</p>
      <div class="et-split">{balken}</div>
      <div class="et-legend">{legende}</div>
    </div>
    """, unsafe_allow_html=True)

    spiel = spielstand(aktivitaeten)
    maskottchen(gami.maskottchen_text(spiel, bool(aktivitaeten)),
                f", Level {spiel['level']}, {spiel['punkte']} Punkte" if aktivitaeten else "")
    if aktivitaeten:
        st.button("Zu deinen Erfolgen", on_click=gehe_zu, args=("Erfolge",))

    if not aktivitaeten:
        st.markdown("### Noch keine Aktivitäten")
        st.write("Trag deine erste Fahrt, Mahlzeit oder KI-Nutzung ein, dann erscheint hier dein Wochenwert.")
        st.button("Erste Aktivität erfassen", type="primary", on_click=gehe_zu, args=("Erfassen",))
        st.stop()

    links, rechts = st.columns([1.6, 1], gap="large")

    with links:
        st.markdown("### Verlauf")
        ansicht = st.segmented_control("Zeitraum", ["Diese Woche", "8 Wochen"], default="Diese Woche",
                                       key="verlauf_ansicht", label_visibility="collapsed") or "Diese Woche"

        if ansicht == "Diese Woche":
            # Wie bei der Bildschirmzeit: Balken pro Tag, Linie = Tagesschnitt der Vorwoche
            tage = [diese_woche_start + timedelta(days=i) for i in range(7)]
            namen = dict(zip(tage, ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]))
            zeilen = {(t, k): 0.0 for t in tage for k in KATEGORIEN}
            for a in diese_woche:
                wert = co2e_wert(a)
                if wert is not None:
                    zeilen[(a[1], a[2])] += wert
            df = pd.DataFrame([{"Tag": namen[t], "Kategorie": k, "kg": v, "Wert": format_co2e(v)}
                               for (t, k), v in zeilen.items()])
            chart = gestapelte_balken(df, "Tag", list(namen.values()))
            if vorher_kg > 0:
                schnitt = pd.DataFrame({"kg": [vorher_kg / 7],
                                        "text": [f"Ø Vorwoche {format_co2e(vorher_kg / 7, False)}"]})
                linie = alt.Chart(schnitt).mark_rule(color="#1F2A24", strokeDash=[4, 4]).encode(y="kg:Q")
                text = alt.Chart(schnitt).mark_text(align="right", dy=-7, x="width", color="#1F2A24",
                                                    fontSize=12).encode(y="kg:Q", text="text:N")
                chart = alt.layer(chart, linie, text)
            breit(st.altair_chart, chart_stil(chart))
            if vorher_kg > 0:
                st.caption("Die gestrichelte Linie zeigt deinen Tagesdurchschnitt aus der Vorwoche.")
        else:
            wochen = [diese_woche_start - timedelta(weeks=i) for i in range(7, -1, -1)]
            labels = {w: f"KW {w.isocalendar().week}" for w in wochen}
            zeilen = {(w, k): 0.0 for w in wochen for k in KATEGORIEN}
            for a in aktivitaeten:
                wert = co2e_wert(a)
                w = wochenstart(a[1])
                if wert is not None and (w, a[2]) in zeilen:
                    zeilen[(w, a[2])] += wert
            df = pd.DataFrame([{"Woche": labels[w], "Kategorie": k, "kg": v, "Wert": format_co2e(v)}
                               for (w, k), v in zeilen.items()])
            breit(st.altair_chart, chart_stil(gestapelte_balken(df, "Woche", [labels[w] for w in wochen])))

    with rechts:
        st.markdown("### Seit Beginn")
        zeilen_html = ""
        for k in KATEGORIEN:
            eintraege = [a for a in aktivitaeten if a[2] == k]
            werte = [w for a in eintraege if (w := co2e_wert(a)) is not None]
            summe = format_co2e(sum(werte)) if werte else "–"
            zeilen_html += (f'<div class="et-row"><span class="name">{punkt(k)}{k}</span>'
                            f'<span class="val">{summe}</span>'
                            f'<span class="sub">{len(eintraege)} {"Eintrag" if len(eintraege) == 1 else "Einträge"}</span></div>')
        st.markdown(zeilen_html, unsafe_allow_html=True)

    # Vergleich der Mobilitätsalternativen für die Strecken dieser Woche
    st.markdown("### Deine Strecken mit anderen Verkehrsmitteln")
    mobil = [a for a in diese_woche if a[2] == "Mobilität"]
    km_gesamt = sum(a[4] for a in mobil)
    if km_gesamt > 0:
        ist_kg = co2e_summe(mobil)
        alternativen = [{"Verkehrsmittel": "So bist du gefahren", "kg": ist_kg, "eigen": True}] + [
            {"Verkehrsmittel": f"Alles mit {m}", "kg": km_gesamt * MOBILITY_FACTORS[m], "eigen": False}
            for m in VERGLEICH_VERKEHRSMITTEL
        ]
        df = pd.DataFrame(alternativen)
        df["Wert"] = df["kg"].map(format_co2e)
        basis = alt.Chart(df).encode(
            y=alt.Y("Verkehrsmittel:N", sort=None, title=None,
                    axis=alt.Axis(ticks=False, domain=False, labelLimit=200)),
            x=alt.X("kg:Q", title=None, axis=None),
        )
        balken = basis.mark_bar(size=20, cornerRadiusEnd=3).encode(
            color=alt.condition("datum.eigen", alt.value("#3E6B48"), alt.value("#C3CFB6")),
            tooltip=[alt.Tooltip("Verkehrsmittel:N"), alt.Tooltip("Wert:N", title="CO₂e")],
        )
        werte = basis.mark_text(align="left", dx=6, color="#1F2A24", fontSize=12).encode(text="Wert:N")
        breit(st.altair_chart, chart_stil(alt.layer(balken, werte), hoehe=36 * len(df)))

        auto_km = sum(a[4] for a in mobil if a[3] == "Auto")
        if auto_km > 0:
            ersparnis = auto_km * (MOBILITY_FACTORS["Auto"] - MOBILITY_FACTORS["Bahn"])
            st.markdown(f"Wärst du deine **{format_menge(auto_km, 'km')} Autofahrt** mit der Bahn gefahren, "
                        f"hättest du **{format_co2e(ersparnis)}** gespart.")
        st.caption(f"Grundlage: deine {format_menge(km_gesamt, 'km')} aus dieser Woche, gerechnet mit "
                   "denselben Faktoren pro Personenkilometer.")
    else:
        st.write("Erfasse diese Woche eine Strecke, dann siehst du hier, wie viel CO₂e sie mit "
                 "Auto, Bus, Bahn, E-Roller oder Fahrrad verursacht hätte.")

    st.markdown("### Zuletzt erfasst")
    letzte = sorted(aktivitaeten, key=lambda a: (a[1], a[0]), reverse=True)[:5]
    zeilen_html = ""
    for a in letzte:
        zeilen_html += (
            f'<div class="et-row"><span class="name">{punkt(a[2])}{escape(a[3])}, '
            f'{format_menge(a[4], escape(a[5]))}</span>'
            f'<span class="val">{format_co2e(co2e_wert(a))}</span>'
            f'<span class="sub">{a[1].strftime("%d.%m.%Y")}'
            f'{", geschätzt ohne Quelle" if a[2] == "Sonstiges" else ""}</span></div>'
        )
    st.markdown(zeilen_html, unsafe_allow_html=True)

    st.markdown('<p class="et-foot">Alle Werte sind Schätzungen auf Basis von Durchschnittswerten.</p>',
                unsafe_allow_html=True)
    st.button("So rechnen wir", on_click=gehe_zu, args=("So rechnen wir",))


# ---------------------------------------------------------------------------
# Erfassen
# ---------------------------------------------------------------------------
elif seite == "Erfassen":
    seitenkopf("Aktivität erfassen",
               "Trag ein, was du heute gemacht hast. Die Schätzung siehst du schon beim Tippen.")

    eingabe, vorschau = st.columns([1.3, 1], gap="large")

    with eingabe:
        kategorie = st.segmented_control("Kategorie", KATEGORIEN, default="Mobilität",
                                         key="erfassen_kategorie") or "Mobilität"
        datum = st.date_input("Datum", value=date.today(), max_value=date.today(), format="DD.MM.YYYY")

        if kategorie == "Mobilität":
            aktivitaet = st.selectbox("Verkehrsmittel", list(MOBILITY_FACTORS))
            menge = st.number_input("Strecke in Kilometern", min_value=0.0, step=1.0)
            einheit = "km"
            faktor_text = f"{de_zahl(MOBILITY_FACTORS[aktivitaet], 3)} kg CO₂e pro km und Person."
            if aktivitaet.startswith("Flugzeug"):
                faktor_text += " Bei echten Routen und Buchungsklassen kann der Wert deutlich abweichen."
        elif kategorie == "Fleischkonsum":
            aktivitaet = st.selectbox("Fleischart", list(MEAT_FACTORS))
            menge = st.number_input("Menge in Gramm", min_value=0, step=50,
                                    disabled=aktivitaet == "Kein Fleisch")
            if aktivitaet == "Kein Fleisch":
                menge = 0
            einheit = "g"
            faktor_text = f"{de_zahl(MEAT_FACTORS[aktivitaet], 1)} kg CO₂e pro kg Fleisch."
        elif kategorie == "KI-Nutzung":
            aktivitaet = st.selectbox("Art der Nutzung", list(KI_FACTORS))
            bild = aktivitaet == "KI-Bildgenerierung"
            menge = st.number_input("Anzahl erzeugter Bilder" if bild else "Anzahl Anfragen",
                                    min_value=0, step=1)
            einheit = "Bilder" if bild else "Anfragen"
            pro = "Bild" if bild else "Anfrage"
            gas = "CO₂e" if aktivitaet.startswith("Gemini") else "CO₂"
            faktor_text = (f"{de_zahl(KI_FACTORS[aktivitaet] * 1000, 2)} g {gas} pro {pro}. "
                           "Lange Prompts und Reasoning-Modelle können deutlich mehr verbrauchen.")
        else:
            # Sonstiges: Freitext -> KI schlägt Menge, Einheit und Faktor vor -> Python rechnet
            felder = [("so_gegenstand", ""), ("so_menge", 0.0), ("so_einheit", "Stück"),
                      ("so_faktor", 0.0), ("so_text", "")]
            if st.session_state.pop("so_zuruecksetzen", False):
                for schluessel, start in felder:
                    st.session_state[schluessel] = start
                st.session_state.pop("so_vorschlag", None)
                st.session_state.pop("so_fehler", None)
            neu = st.session_state.pop("so_neue_schaetzung", None)
            if neu:
                sonstiges_uebernehmen(neu)
            for schluessel, start in felder:
                st.session_state.setdefault(schluessel, start)
            beschreibung = st.text_area("Was hast du gemacht oder gekauft?", key="so_text", height=80,
                                        placeholder="Zum Beispiel: Ich habe 2 neue Autoreifen gekauft.")
            if st.button("Mit KI schätzen", disabled=not (beschreibung or "").strip()):
                st.session_state["so_fehler"] = None
                try:
                    if ist_verbunden() and not ki_erlaubt("sonstiges"):
                        raise KIFehler(KI_LIMIT_TEXT)
                    with st.spinner("Die KI schätzt den CO₂e-Wert, das kann bis zu 30 Sekunden dauern …"):
                        vorschlag_neu = schaetze_sonstiges(beschreibung)
                except KIFehler as fehler:
                    st.session_state["so_fehler"] = (
                        str(fehler) if str(fehler) in (KI_LIMIT_TEXT, NUR_HOCHSCHULNETZ)
                        else verstaendlicher_fehler(fehler))
                    if str(fehler) == NUR_HOCHSCHULNETZ:
                        st.session_state["so_fehler"] += " Trag Menge und Faktor unten einfach selbst ein."
                else:
                    if vorschlag_neu is None:
                        st.session_state["so_fehler"] = (NUR_HOCHSCHULNETZ + " Trag Menge und Faktor unten "
                                                         "einfach selbst ein.")
                    else:
                        st.session_state["so_neue_schaetzung"] = vorschlag_neu
                st.rerun()
            if st.session_state.get("so_fehler"):
                st.warning(st.session_state["so_fehler"])
            elif not ist_verbunden():
                st.caption("Die KI-Schätzung gibt es nur im Hochschulnetz oder mit VPN. Du kannst die Felder selbst ausfüllen.")
            aktivitaet = st.text_input("Gegenstand oder Tätigkeit", key="so_gegenstand", max_chars=100)
            spalte_menge, spalte_einheit = st.columns(2)
            menge = spalte_menge.number_input("Menge", min_value=0.0, step=1.0, key="so_menge")
            einheit = spalte_einheit.text_input("Einheit", key="so_einheit", max_chars=20)
            so_faktor = st.number_input(f"kg CO₂e pro {einheit or 'Einheit'}", min_value=0.0, step=0.1,
                                        format="%.3f", key="so_faktor")
            vorschlag = st.session_state.get("so_vorschlag")
            if vorschlag and vorschlag["gegenstand"] == aktivitaet:
                faktor_text = (f"KI-Schätzung, Unsicherheit {vorschlag['unsicherheit']}. "
                               + (f"Annahme: {vorschlag['annahmen']}. " if vorschlag.get("annahmen") else "")
                               + vorschlag["begruendung"])
            else:
                faktor_text = "Eigene Angabe ohne dokumentierte Quelle."
        faktor_text += f" Quelle: {QUELLEN[aktivitaet]}." if aktivitaet in QUELLEN else ""

        speichern = st.button("Aktivität speichern", type="primary")

    if kategorie != "Sonstiges":
        vorschlag, beschreibung = None, ""
    if kategorie == "Sonstiges":
        # Die Multiplikation macht Python, nicht die KI
        schaetzung = menge * so_faktor if so_faktor > 0 else None
        if schaetzung and schaetzung > WARNGRENZE_KG:
            faktor_text += f" Achtung: über {WARNGRENZE_KG} kg, bitte Menge und Faktor prüfen."
    else:
        schaetzung = estimate_co2e(kategorie, aktivitaet, menge)
    with vorschau:
        st.markdown(f"""
        <div class="et-estimate" style="border-color:{KAT_FARBEN[kategorie]}">
          <p class="lead">Geschätzte Emissionen</p>
          <p class="val">{format_co2e(schaetzung)}</p>
          <p class="note">{escape(aktivitaet or "Noch nichts eingetragen")}, {format_menge(menge, escape(einheit or ""))}. {escape(faktor_text)}</p>
        </div>
        """, unsafe_allow_html=True)

        if speichern:
            if menge <= 0 and aktivitaet != "Kein Fleisch":
                st.warning("Gib eine Menge größer als 0 ein, um die Aktivität zu speichern.")
            elif kategorie == "Sonstiges" and not (aktivitaet.strip() and einheit.strip()):
                st.warning("Trag einen Gegenstand und eine Einheit ein, um die Aktivität zu speichern.")
            else:
                try:
                    vorher = spielstand(get_activities(nutzer()))
                    if kategorie == "Sonstiges":
                        # Originaltext + KI-Begründung speichern, damit später nachvollziehbar ist,
                        # woher der Wert kommt
                        notiz = beschreibung.strip()
                        if vorschlag and vorschlag["gegenstand"] == aktivitaet:
                            notiz += (f"\nKI-Schätzung, Unsicherheit {vorschlag['unsicherheit']}: "
                                      + (f"Annahme {vorschlag['annahmen']}. " if vorschlag.get("annahmen") else "")
                                      + vorschlag["begruendung"])
                        else:
                            notiz += "\nEigene Angabe"
                        save_activity(datum, kategorie, aktivitaet.strip(), menge, einheit.strip(),
                                      co2e_kg=schaetzung, beschreibung=notiz.strip(), user_id=nutzer())
                        st.session_state["so_zuruecksetzen"] = True
                    else:
                        save_activity(datum, kategorie, aktivitaet, menge, einheit, user_id=nutzer())
                    nachher = spielstand(get_activities(nutzer()))
                    st.session_state["erfassen_meldung"] = {
                        "text": f"Aktivität gespeichert: {aktivitaet.strip()}, {format_menge(menge, einheit)}.",
                        "punkte": nachher["punkte"] - vorher["punkte"],
                        "neu": neue_erfolge(vorher, nachher),
                        "levelup": nachher["level"] > vorher["level"],
                        "gutscheine": [b["name"] for b in nachher["belohnungen"] if b["freigeschaltet"]
                                       and not any(v["level"] == b["level"] and v["freigeschaltet"]
                                                   for v in vorher["belohnungen"])],
                        "level": nachher["level"],
                    }
                    st.rerun()
                except psycopg.Error:
                    st.error(DB_FEHLER)

        # Rückmeldung nach dem Speichern (überlebt das Neuladen der Seite)
        meldung = st.session_state.pop("erfassen_meldung", None)
        if meldung:
            st.success(meldung["text"])
            if meldung["punkte"] > 0:
                geschafft = ", ".join(meldung["neu"])
                st.markdown(f"**+{meldung['punkte']} Punkte**" + (f" für: {geschafft}" if geschafft else ""))
            if meldung["levelup"]:
                st.balloons()
                st.markdown(f"**Level {meldung['level']} erreicht!** Schau auf der Seite „Erfolge“ vorbei.")
            if meldung.get("gutscheine"):
                st.markdown("🎁 **Neuer Demo-Gutschein freigeschaltet:** " + ", ".join(meldung["gutscheine"]))

    st.markdown("## Deine Einträge")
    filter_kat = st.segmented_control("Anzeigen", ["Alle"] + KATEGORIEN, default="Alle",
                                      key="erfassen_filter") or "Alle"
    try:
        aktivitaeten = get_activities(nutzer())
    except psycopg.Error:
        st.error(DB_FEHLER)
        st.stop()

    if filter_kat != "Alle":
        aktivitaeten = [a for a in aktivitaeten if a[2] == filter_kat]

    if not aktivitaeten:
        st.info("Hier ist noch nichts. Speichere oben deine erste Aktivität.")
    else:
        tabelle = pd.DataFrame([
            {"Datum": a[1], "Kategorie": a[2], "Aktivität": a[3],
             "Menge": format_menge(a[4], a[5]),
             "CO₂e": format_co2e(co2e_wert(a)) + (" (geschätzt)" if a[2] == "Sonstiges" else ""),
             "Notiz": (a[7] or "").replace("\n", " · ") if len(a) > 7 else ""}
            for a in aktivitaeten
        ])
        st.caption("Klick links auf eine Zeile, um den Eintrag zu löschen.")
        auswahl = breit(
            st.dataframe, tabelle, hide_index=True, key="eintraege",
            on_select="rerun", selection_mode="single-row",
            column_config={"Datum": st.column_config.DateColumn("Datum", format="DD.MM.YYYY")},
        )
        zeilen = auswahl.selection.rows if auswahl else []
        if zeilen:
            gewaehlt = aktivitaeten[zeilen[0]]
            with st.popover("Eintrag löschen"):
                st.write(f"**{gewaehlt[3]}, {format_menge(gewaehlt[4], gewaehlt[5])}** "
                         f"vom {gewaehlt[1].strftime('%d.%m.%Y')} wird endgültig gelöscht.")
                if st.button("Endgültig löschen", type="primary"):
                    try:
                        if delete_activity(gewaehlt[0], nutzer()):
                            st.rerun()
                        else:
                            st.warning("Dieser Eintrag existiert nicht mehr.")
                    except psycopg.Error:
                        st.error(DB_FEHLER)


# ---------------------------------------------------------------------------
# KI-Coach: regelbasiertes System (A) und KI (B) nebeneinander
# ---------------------------------------------------------------------------
elif seite == "KI-Coach":
    seitenkopf("KI-Coach",
               "Hol dir Tipps zu deiner Woche. Links stehen feste Regeln, rechts die Vorschläge "
               "der KI. So siehst du direkt, was die KI zusätzlich erkennt.")

    try:
        alle = get_activities(nutzer())
    except psycopg.Error:
        st.error(DB_FEHLER)
        st.stop()

    heute = date.today()
    zeitraeume = {
        "Diese Woche": (wochenstart(heute), heute),
        "Letzte Woche": (wochenstart(heute) - timedelta(days=7), wochenstart(heute) - timedelta(days=1)),
    }
    zeitraum = st.segmented_control("Zeitraum", list(zeitraeume), default="Diese Woche",
                                    key="coach_zeitraum") or "Diese Woche"
    von, bis = zeitraeume[zeitraum]
    auswahl = [a for a in alle if von <= a[1] <= bis]
    vorwoche = [a for a in alle if von - timedelta(days=7) <= a[1] < von]

    einschraenkungen = st.text_area(
        "Deine Situation: Was kannst du nicht ändern? (optional)",
        placeholder="Zum Beispiel: Ich wohne in einem Dorf ohne Bus und muss mit dem Auto zur nächsten "
                    "Stadt fahren. Von dort könnte ich mit dem Zug weiterfahren.",
        height=90,
    )
    oepnv = st.checkbox("Bus oder Bahn sind für mich gut erreichbar", value=True)

    if not auswahl:
        st.info(f"Für den Zeitraum „{zeitraum}“ gibt es noch keine Einträge. "
                "Erfasse zuerst ein paar Aktivitäten.")
        st.button("Aktivität erfassen", on_click=gehe_zu, args=("Erfassen",))
        st.stop()

    summary = build_summary(auswahl, einschraenkungen)
    quelle = groesste_quelle(summary)
    st.markdown(
        f"Grundlage: **{len(auswahl)} {'Eintrag' if len(auswahl) == 1 else 'Einträge'}** vom {von.strftime('%d.%m.')} bis {bis.strftime('%d.%m.%Y')}, "
        f"zusammen **{format_co2e(summary['co2e_kg_gesamt'])}**"
        + (f". Größte Quelle: **{quelle}**." if quelle else ".")
    )

    if st.button("Empfehlungen erzeugen", type="primary"):
        start = time.perf_counter()
        tipps_a = regelbasierte_empfehlungen(summary)
        zeit_a = time.perf_counter() - start

        start = time.perf_counter()
        try:
            if ist_verbunden() and not ki_erlaubt("coach"):
                ergebnis_b, fehler_b = None, KI_LIMIT_TEXT
            else:
                with st.spinner("Der KI-Coach denkt nach, das kann bis zu 30 Sekunden dauern …"):
                    ergebnis_b = ki_empfehlungen(summary, oepnv,  # Fatmas Coach (ki_coach.py)
                                                 build_summary(vorwoche) if vorwoche else None)
                fehler_b = ergebnis_b["fehler"] if ergebnis_b else None
        except Exception as fehler:  # API-Fehler sollen die App nicht abstürzen lassen
            ergebnis_b, fehler_b = None, str(fehler)
        zeit_b = time.perf_counter() - start

        st.session_state["coach_ergebnis"] = {
            "summary": summary, "oepnv": oepnv, "a": tipps_a, "zeit_a": zeit_a,
            "b": ergebnis_b, "zeit_b": zeit_b, "fehler_b": fehler_b,
        }

    ergebnis = st.session_state.get("coach_ergebnis")
    if ergebnis and ergebnis["summary"] == summary and ergebnis["oepnv"] == oepnv:
        spalte_a, spalte_b = st.columns(2, gap="large")
        with spalte_a:
            st.markdown("### Regelbasiert")
            for tipp in ergebnis["a"]:
                st.markdown(f"- {tipp}")
            if entwickler:
                st.caption(f"System A, Antwortzeit {de_zahl(ergebnis['zeit_a'] * 1000, 1)} ms")
        with spalte_b:
            st.markdown("### KI-Coach")
            if ergebnis["fehler_b"] == KI_LIMIT_TEXT:
                st.info(KI_LIMIT_TEXT)
            elif ergebnis["fehler_b"]:
                meldung = verstaendlicher_fehler(ergebnis["fehler_b"])
                if meldung == NUR_HOCHSCHULNETZ:
                    st.info(meldung + " Die regelbasierten Tipps links sind trotzdem vollständig.")
                else:
                    st.error(meldung)
            elif ergebnis["b"] is None:
                st.info(NUR_HOCHSCHULNETZ + " Die regelbasierten Tipps links sind trotzdem vollständig.")
            else:
                emp = ergebnis["b"]["empfehlungen"] or {}
                if emp.get("rahmenbedingungen"):
                    st.markdown("**Das hat der Coach aus deinen Angaben übernommen:** "
                                + "; ".join(map(str, emp["rahmenbedingungen"])))
                if emp.get("bewertung"):
                    st.write(emp["bewertung"])
                if emp.get("groesste_quellen"):
                    st.markdown("**Größte Quellen:** " + ", ".join(map(str, emp["groesste_quellen"])))
                for nr, v in enumerate(emp.get("vorschlaege", []), start=1):
                    if isinstance(v, dict):
                        st.markdown(f"{nr}. **{v.get('titel', '')}**: {v.get('erklaerung', '')}"
                                    + (f"  \n   *Passt zu dir, weil: {v['bezug']}*" if v.get("bezug") else ""))
                if emp.get("prognose"):
                    st.markdown(f"**Prognose:** {emp['prognose']}")
                if entwickler:
                    st.caption(f"System B, Modell {ergebnis['b']['modell']}, Prompt {ergebnis['b']['prompt_version']}, "
                               f"Antwortzeit {de_zahl(ergebnis['b']['antwortzeit_s'], 2)} s")

    if entwickler:
        with st.expander("Entwickleransicht: Welche Daten die beiden Systeme bekommen", expanded=True):
            st.caption("Die CO₂e-Werte berechnet Python. Die KI bekommt sie fertig und rechnet nicht selbst.")
            st.markdown("**System A (Regeln)** bekommt die Zusammenfassung:")
            st.code(json.dumps(summary, ensure_ascii=False, indent=2), language="json")
            st.markdown("**System B (KI)** bekommt daraus kg CO₂e pro Bereich, deine Aktivitäten und Angaben "
                        "(gleiches Format wie in der Evaluation):")
            emissionen_b, angaben_b = ki_eingaben(summary, oepnv, build_summary(vorwoche) if vorwoche else None)
            st.code(json.dumps({"emissionen": emissionen_b, "angaben": angaben_b},
                               ensure_ascii=False, indent=2), language="json")


# ---------------------------------------------------------------------------
# Erfolge: Challenges werden automatisch aus den Einträgen erkannt (gamification.py)
# ---------------------------------------------------------------------------
elif seite == "Erfolge":
    seitenkopf("Erfolge", "Du sammelst Punkte automatisch: EcoTrack erkennt aus deinen Einträgen, "
                          "welche Challenges du geschafft hast. Jede Woche gibt es neue Punkte.")
    try:
        alle = get_activities(nutzer())
    except psycopg.Error:
        st.error(DB_FEHLER)
        st.stop()

    heute = date.today()
    spiel = spielstand(alle)
    links, rechts = st.columns([1.3, 1], gap="large")
    with links:
        maskottchen(gami.maskottchen_text(spiel, bool(alle)))
    with rechts:
        st.markdown(f'<p class="et-level">Level {spiel["level"]} <small>{spiel["punkte"]} Punkte</small></p>',
                    unsafe_allow_html=True)
        st.markdown(f"**{spiel['badge']}**")
        if spiel["max_level"]:
            st.progress(1.0, text="Höchstes Level erreicht")
        else:
            st.progress(spiel["fortschritt"],
                        text=f"Noch {spiel['bis_naechstes_level']} Punkte bis Level {spiel['level'] + 1}")

    # Nachhaltige Belohnungen (Aiza)
    st.divider()
    st.markdown("## 🎁 EcoRewards")
    st.write(
        "Sammle Punkte und entdecke nachhaltige Belohnungen "
        "für deinen Alltag."
    )

    belohnungen = spiel["belohnungen"]
    freie = [b for b in belohnungen if b["freigeschaltet"]]

    spalte1, spalte2 = st.columns(2)

    spalte1.metric(
        "Freigeschaltete Gutscheine",
        f"{len(freie)} / {len(belohnungen)}"
    )

    spalte2.metric(
        "Freigeschalteter Gutscheinwert",
        f"{sum(b['wert'] for b in freie)} €"
    )

    st.caption(
        "Demo-Gutscheine im Rahmen des EcoTrack-Prototyps. "
        "Keine tatsächliche Einlösung möglich."
    )

    spalten = st.columns(3)

    for i, belohnung in enumerate(belohnungen):
        with spalten[i % 3]:
            with st.container(border=True):
                st.markdown(f"## {belohnung['emoji']}")
                st.markdown(f"**{belohnung['name']}**")
                st.markdown(f"### {belohnung['wert']} €")
                st.caption(f"Ab Level {belohnung['level']}")

                
                if belohnung["freigeschaltet"]:

                    if belohnung["eingeloest"]:
                        st.success("✓ Bereits eingelöst")

                    else:
                        st.success("✓ Freigeschaltet")

                        if st.button(
                            "Demo-Gutschein einlösen",
                            key=f"gutschein_{belohnung['level']}",
                            disabled=not spiel["belohnungen_db_ok"]
                        ):
                            try:
                                gami.gutschein_einloesen(
                                    belohnung["level"], nutzer()
                                )
                                st.rerun()

                            except psycopg.Error:
                                st.error(DB_FEHLER)
                                
                else:
                    fehlende_punkte = max(
                        0,
                        (belohnung["level"] - 1)
                        * gami.PUNKTE_PRO_LEVEL
                        - spiel["punkte"]
                    )

                    st.caption(
                        f"🔒 Noch {fehlende_punkte} Punkte"
                    )

    st.divider()

    def zeile(erledigt, name, punkte, sub):
        haken = '<span class="et-check done">✓</span>' if erledigt else '<span class="et-check"></span>'
        klasse = "pts done" if erledigt else "pts"
        return (f'<div class="et-row"><span class="name">{haken}{escape(name)}</span>'
                f'<span class="{klasse}">+{punkte}</span>'
                f'<span class="sub" style="padding-left:30px">{escape(sub)}</span></div>')

    st.markdown(f"### Diese Woche, KW {heute.isocalendar().week}")
    html = ""
    for cid, info in gami.WOCHEN_CHALLENGES.items():
        r = spiel["diese_woche"][cid]
        sub = r["stand"] if r["erledigt"] else f"{r['stand'][:1].upper() + r['stand'][1:]}. {info['hinweis']}"
        html += zeile(r["erledigt"], info["name"], info["punkte"], sub)
    st.markdown(html, unsafe_allow_html=True)
    st.button("Aktivität erfassen", on_click=gehe_zu, args=("Erfassen",))

    st.markdown("### Erfolge")
    st.caption("Einmalige Erfolge. Einmal freigeschaltet, bleiben sie gespeichert.")
    html = ""
    for cid, info in gami.CHALLENGES.items():
        frei = cid in spiel["freigeschaltet"]
        html += zeile(frei, info["name"], info["punkte"], "freigeschaltet" if frei else "noch offen")
    st.markdown(html, unsafe_allow_html=True)

    spalte_regeln, spalte_wochen = st.columns(2, gap="large")
    with spalte_regeln:
        st.markdown("### So steigst du auf")
        st.markdown(
            f"- Alle **{gami.PUNKTE_PRO_LEVEL} Punkte** steigst du ein Level auf, "
            f"höchstens bis Level {gami.MAX_LEVEL}.\n"
            "- Wochen-Challenges gibt es **jede Woche neu**, du kannst sie also immer wieder schaffen.\n"
            "- Erfolge bekommst du **einmal**, sie bleiben dauerhaft freigeschaltet.\n"
            "- Mit jedem neuen Level erhältst du ein neues Abzeichen.\n"
            "- Ab Level 5 schaltest du nachhaltige Demo-Gutscheine frei.\n"
            "- Bei Level 10 erreichst du das höchste Abzeichen: 👑 Klima-Legende."
        )
    with spalte_wochen:
        st.markdown("### Deine Wochen")
        if not spiel["verlauf"]:
            st.write("Noch keine Wochen erfasst.")
        else:
            html = ""
            for w in reversed(spiel["verlauf"][-8:]):
                namen = ", ".join(gami.WOCHEN_CHALLENGES[c]["name"] for c in w["geschafft"]) or "keine Challenge geschafft"
                html += (f'<div class="et-row"><span class="name">KW {w["kw"]}'
                         f'{" (läuft)" if w["laufend"] else ""}</span>'
                         f'<span class="pts{" done" if w["punkte"] else ""}">+{w["punkte"]}</span>'
                         f'<span class="sub">{escape(namen)}</span></div>')
            st.markdown(html, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# So rechnen wir: Formel, Faktoren und Quellen (vorher eine lange Fußnote)
# ---------------------------------------------------------------------------
elif seite == "So rechnen wir":
    seitenkopf("So rechnen wir",
               "Alle Werte in EcoTrack sind Schätzungen. Hier siehst du, mit welchen Durchschnittswerten "
               "wir rechnen und woher sie stammen.")

    st.markdown('<p class="et-formula">Menge × Faktor = CO₂e</p>', unsafe_allow_html=True)
    st.write(f"Beispiel: 20 km mit dem Auto × {de_zahl(MOBILITY_FACTORS['Auto'], 3)} kg pro km "
             f"= {format_co2e(20 * MOBILITY_FACTORS['Auto'])}. Beim Fleisch rechnen wir Gramm vorher in "
             "Kilogramm um. Diese Rechnung macht immer Python, nie die KI.")

    def tabelle(kopf, zeilen):
        html = '<table class="et-table"><tr>' + "".join(f"<th>{k}</th>" for k in kopf) + "</tr>"
        for name, wert, quelle in zeilen:
            html += (f'<tr><td>{escape(name)}</td><td class="num">{wert}</td>'
                     f'<td class="src">{escape(quelle)}</td></tr>')
        st.markdown(html + "</table>", unsafe_allow_html=True)

    st.markdown("### Mobilität")
    tabelle(["Verkehrsmittel", "pro km und Person", "Quelle"],
            [(m, f"{de_zahl(f, 3)} kg CO₂e", QUELLEN.get(m, "keine direkten Emissionen im Betrieb"))
             for m, f in MOBILITY_FACTORS.items()])

    st.markdown("### Fleischkonsum")
    tabelle(["Fleischart", "pro kg Fleisch", "Quelle"],
            [(m, f"{de_zahl(f, 1)} kg CO₂e", QUELLEN.get(m, ""))
             for m, f in MEAT_FACTORS.items() if m != "Kein Fleisch"])

    st.markdown("### KI-Nutzung")
    tabelle(["Art der Nutzung", "pro Vorgang", "Quelle"],
            [(m, f"{de_zahl(f * 1000, 2)} g " + ("CO₂e" if m.startswith("Gemini") else "CO₂"),
              QUELLEN.get(m, "")) for m, f in KI_FACTORS.items()])

    st.markdown("### Sonstiges")
    st.write("Für frei eingegebene Käufe oder Tätigkeiten gibt es keine feste Tabelle. Die KI schlägt "
             "Menge, Einheit und einen Faktor vor, Python rechnet, und du kannst alles vor dem Speichern "
             "ändern. Diese Einträge sind als „geschätzt“ markiert.")

    st.markdown("### Gut zu wissen")
    st.markdown(
        "- **Unterschiedliche Grenzen:** Bei Auto, Bus, Bahn und Flugzeug ist die Herstellung der Fahrzeuge "
        "nicht enthalten, beim E-Roller schon (Lebenszyklus).\n"
        "- **KI-Werte:** Nur der Gemini-Wert ist echtes CO₂e. Die anderen KI-Werte sind CO₂ aus dem "
        "Stromverbrauch.\n"
        "- **Flüge:** Inland nach UBA Deutschland, Ausland nach Umweltbundesamt Österreich. Beide rechnen "
        "die Nicht-CO₂-Effekte (z. B. Kondensstreifen) mit ein, deshalb sind die Werte vergleichbar.\n"
        "- **Fahrrad und zu Fuß** zählen mit 0 kg, weil sie im Betrieb keine direkten Emissionen verursachen.\n"
        "- **Nicht berechenbare Einträge** fließen nicht in die Summen ein."
    )


# ---------------------------------------------------------------------------
# Datenschutz
# ---------------------------------------------------------------------------
elif seite == "Datenschutz":
    seitenkopf("Datenschutz", "Was EcoTrack über dich speichert und was mit deinen Angaben passiert.")
    st.markdown(DATENSCHUTZ_TEXT)
