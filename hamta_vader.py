"""Sparar dagens och morgondagens väder timme för timme i data.json.

Skärmen hämtar själv färsk prognos från SMHI, men prognosen gäller bara framåt.
Därför sparas timmarna här, så att den del av dagen som har passerat kan
visas i grått. Timmar som inte längre finns i prognosen tas från den
data.json som redan är publicerad.

Varje timme anges med sin sluttid (UTC), som hos SMHI: nederbörden gäller
timmen fram till dess.

Användning: python hamta_vader.py <data.json>  (filen fylls på, inte ersätts)
"""

import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Stockholm")
# Hässelby gård
PROGNOS = ("https://opendata-download-metfcst.smhi.se/api/category/snow1g/version/1"
           "/geotype/point/lon/17.844/lat/59.367/data.json")
PUBLICERAD = "https://patrikjohansson-cyber.github.io/trmnl-hemskarm/data.json"
# Vårt namn -> SMHI:s namn
FALT = {
    "temp": "air_temperature",
    "mm": "precipitation_amount_mean",
    "vind": "wind_speed",
    "symbol": "symbol_code",
}
SAKNAS = 9999  # SMHI:s markering för värden som saknas


def hamta_json(url: str):
    for forsok in range(3):
        try:
            with urllib.request.urlopen(url, timeout=20) as svar:
                return json.load(svar)
        except Exception:
            if forsok == 2:
                raise
            time.sleep(2)


def las_prognos() -> dict[str, dict]:
    timmar = {}
    for steg in hamta_json(PROGNOS)["timeSeries"]:
        varden = {namn: steg["data"].get(smhi) for namn, smhi in FALT.items()}
        timmar[steg["time"]] = {n: None if v == SAKNAS else v for n, v in varden.items()}
    return timmar


def las_sparade() -> dict[str, dict]:
    data = hamta_json(f"{PUBLICERAD}?t={int(time.time())}")
    return (data.get("vader") or {}).get("timmar") or {}


def sla_ihop(sparade: dict, prognos: dict, nu: datetime) -> dict[str, dict]:
    """Prognosen går före. Bara timmar som slutar idag eller i morgon (svensk tid) behålls."""
    idag = nu.astimezone(TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    slut = idag + timedelta(days=2)
    alla = {**sparade, **prognos}
    return {tid: alla[tid] for tid in sorted(alla) if idag < datetime.fromisoformat(tid) <= slut}


def forsok(namn: str, funktion) -> dict:
    # Ett fel här får aldrig stoppa kalendern
    try:
        return funktion()
    except Exception as fel:
        print(f"Kunde inte hämta {namn}: {fel}")
        return {}


def main() -> None:
    utfil = sys.argv[1] if len(sys.argv) > 1 else "data.json"
    data = {}
    if os.path.exists(utfil):
        with open(utfil, encoding="utf-8") as f:
            data = json.load(f)

    sparade = forsok("sparat väder", las_sparade)
    prognos = forsok("prognosen från SMHI", las_prognos)
    timmar = sla_ihop(sparade, prognos, datetime.now(timezone.utc))

    data["vader"] = {"timmar": timmar}
    with open(utfil, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"Väder: {len(timmar)} timmar, varav {len(set(timmar) - set(prognos))} sparade sedan tidigare")


if __name__ == "__main__":
    main()
