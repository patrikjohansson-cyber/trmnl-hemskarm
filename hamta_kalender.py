"""Hämtar den gemensamma Google-kalendern och skriver data.json för skärmen.

Kalenderns hemliga iCal-adress läses från miljövariabeln GOOGLE_ICAL_URL
(en hemlighet i GitHub). Bara titel och tid för de närmaste sju dagarna skrivs ut,
eftersom sidan är publik.

Användning: python hamta_kalender.py <utfil>
"""

import json
import os
import re
import sys
import urllib.request
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import icalendar
import recurring_ical_events

TZ = ZoneInfo("Europe/Stockholm")
ANTAL_DAGAR = 7   # idag och sex dagar framåt; skärmen visar så många som får plats


def main() -> None:
    utfil = sys.argv[1] if len(sys.argv) > 1 else "data.json"
    # Flera kalendrar går bra: adresserna skiljs åt med radbrytning, mellanslag eller komma
    # Klarar även adresser som klistrats in direkt efter varandra utan mellanrum
    adresser = re.findall(r"https?://.+?(?=https?://|[\s,;\"'<>]|$)", os.environ.get("GOOGLE_ICAL_URL", ""))
    if not adresser:
        sys.exit("GOOGLE_ICAL_URL saknas – lägg in kalenderns hemliga adress som hemlighet i GitHub.")

    kalendrar = []
    for nr, adress in enumerate(adresser, start=1):
        # Adresserna är hemliga, så bara kalenderns nummer skrivs ut i loggen
        try:
            with urllib.request.urlopen(adress, timeout=30) as svar:
                innehall = svar.read()
        except Exception as fel:
            kod = getattr(fel, "code", None)
            # Ofarlig felsökning: visar bara adressens form, aldrig själva adressen
            form = "ical-adress" if "/calendar/ical/" in adress else "INTE en ical-adress"
            slut = "slutar på .ics" if adress.endswith(".ics") else "slutar INTE på .ics"
            print(f"Kalender {nr}: {form}, {slut}, {len(adress)} tecken")
            print(f"Kalender {nr}: kunde inte hämtas ({type(fel).__name__}"
                  f"{f' {kod}' if kod else ''}), hoppar över den")
            continue
        if not innehall.lstrip().startswith(b"BEGIN:VCALENDAR"):
            # Google svarar med en inloggningssida om adressen inte är den hemliga iCal-adressen
            print(f"Kalender {nr}: svaret är ingen kalenderfil. Kontrollera att adressen är "
                  "\"Hemlig adress i iCal-format\" eller en offentlig .ics-adress. Hoppar över den.")
            continue
        kalendrar.append(icalendar.Calendar.from_ical(innehall))
    if not kalendrar:
        sys.exit("Ingen av kalendrarna kunde läsas.")
    print(f"Läste {len(kalendrar)} av {len(adresser)} kalendrar")

    idag = datetime.now(TZ).date()
    dagar = [idag + timedelta(days=n) for n in range(ANTAL_DAGAR)]
    start = datetime.combine(idag, datetime.min.time(), TZ)
    slut = start + timedelta(days=ANTAL_DAGAR)

    handelser = []
    # Återkommande händelser räknas ut av recurring_ical_events
    alla = [h for k in kalendrar for h in recurring_ical_events.of(k).between(start, slut)]
    for h in alla:
        titel = str(h.get("SUMMARY", "")).strip() or "(utan titel)"
        borjar = h.get("DTSTART").dt
        slutar = h.get("DTEND").dt if h.get("DTEND") else None

        if isinstance(borjar, datetime):
            lokal = borjar.astimezone(TZ) if borjar.tzinfo else borjar.replace(tzinfo=TZ)
            if lokal.date() in dagar:
                handelser.append({"datum": lokal.date().isoformat(), "tid": lokal.strftime("%H:%M"), "titel": titel})
        else:
            # Heldagshändelse – kan sträcka sig över flera dagar (slutdatum är exklusivt)
            sista = (slutar - timedelta(days=1)) if isinstance(slutar, date) else borjar
            for dag in dagar:
                if borjar <= dag <= sista:
                    handelser.append({"datum": dag.isoformat(), "tid": None, "titel": titel})

    # Samma händelse kan finnas i flera kalendrar – visa den bara en gång
    unika = {(h["datum"], h["tid"], h["titel"]): h for h in handelser}
    handelser = sorted(unika.values(), key=lambda x: (x["datum"], x["tid"] or ""))
    data = {"uppdaterad": datetime.now(TZ).isoformat(timespec="seconds"), "kalender": handelser}
    with open(utfil, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"Skrev {len(handelser)} händelser till {utfil}")


if __name__ == "__main__":
    main()
