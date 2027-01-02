"""System A: regelbasierte Empfehlungen (Bereich Aiza).

Die Oberfläche ruft nur regelbasierte_empfehlungen(summary) auf und zeigt die
zurückgegebene Liste an. Die Regeln unten sind ein einfacher Startpunkt und
können frei ergänzt oder ersetzt werden.
"""


def regelbasierte_empfehlungen(summary):
    """Gibt eine Liste mit kurzen Empfehlungstexten zurück."""
    tipps = []

    km = summary["km_nach_verkehrsmittel"]
    km_gesamt = sum(km.values())
    if km_gesamt > 0 and km.get("Auto", 0) / km_gesamt > 0.5:
        tipps.append("Du legst die meisten Kilometer mit dem Auto zurück. "
                     "Nutze für einige Strecken häufiger Bus oder Bahn.")

    flug_km = sum(v for k, v in km.items() if k.startswith("Flugzeug"))
    if flug_km > 0:
        tipps.append("Flüge verursachen pro Kilometer die meisten Emissionen. "
                     "Prüfe, ob die Strecke auch mit der Bahn gut machbar ist.")

    fleisch = summary["fleisch_g_nach_art"]
    if fleisch.get("Rindfleisch", 0) > 0:
        tipps.append("Rindfleisch hat den höchsten Emissionsfaktor. "
                     "Ersetze es öfter durch Geflügel oder pflanzliche Gerichte.")
    elif sum(fleisch.values()) > 0:
        tipps.append("Plane einen oder mehrere fleischfreie Tage pro Woche ein.")

    if summary["ki_anfragen"] > 0:
        tipps.append("Formuliere KI-Anfragen gezielt, damit du weniger Nachfragen brauchst.")

    if not tipps:
        tipps.append("Für diesen Zeitraum gibt es keine Auffälligkeiten. Weiter so!")

    return tipps
