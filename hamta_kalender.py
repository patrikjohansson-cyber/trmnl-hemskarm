"""Hämtar den gemensamma Google-kalendern och skriver data.json för skärmen.

Kalenderns hemliga iCal-adress läses från miljövariabeln GOOGLE_ICAL_URL
(en hemlighet i GitHub). Bara titel och tid för de närmaste sju dagarna skrivs ut,
eftersom sidan är publik.

Användning: python hamta_kalender.py <utfil>
"""

import json
import os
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
    adress = os.environ.get("GOOGLE_ICAL_URL", "").strip()
    if not adress:
        sys.exit("GOOGLE_ICAL_URL saknas – lägg in kalenderns hemliga adress som hemlighet i GitHub.")

    with urllib.request.urlopen(adress, timeout=30) as svar:
        innehall = svar.read()
    if not innehall.lstrip().startswith(b"BEGIN:VCALENDAR"):
        # Google svarar med en inloggningssida om adressen inte är den hemliga iCal-adressen
        sys.exit("Svaret är ingen kalenderfil. Kontrollera att GOOGLE_ICAL_URL är kalenderns "
                 "\"Hemlig adress i iCal-format\" och inte den offentliga adressen.")
    kalender = icalendar.Calendar.from_ical(innehall)

    idag = datetime.now(TZ).date()
    dagar = [idag + timedelta(days=n) for n in range(ANTAL_DAGAR)]
    start = datetime.combine(idag, datetime.min.time(), TZ)
    slut = start + timedelta(days=ANTAL_DAGAR)

    handelser = []
    # Återkommande händelser räknas ut av recurring_ical_events
    for h in recurring_ical_events.of(kalender).between(start, slut):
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

    handelser.sort(key=lambda x: (x["datum"], x["tid"] or ""))
    data = {"uppdaterad": datetime.now(TZ).isoformat(timespec="seconds"), "kalender": handelser}
    with open(utfil, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"Skrev {len(handelser)} händelser till {utfil}")


if __name__ == "__main__":
    main()
