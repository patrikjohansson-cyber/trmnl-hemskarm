"""Hämtar SL:s störningsmeddelanden och lägger de som berör våra resor i data.json.

Ett meddelande tas med om det
  1. gäller trafiken (hissar och rulltrappor sorteras bort),
  2. nämner en hållplats på vår sträcka, eller gäller hela linjen,
  3. gäller just nu.

Hållplatserna längs sträckan hämtas från SL:s reseplanerare, så listan
följer med om linjen ändras.

Användning: python hamta_storningar.py <data.json>  (filen fylls på, inte ersätts)
"""

import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Stockholm")
STORNINGAR = "https://deviations.integration.sl.se/v1/messages"
RESEPLANERARE = "https://journeyplanner.integration.sl.se/v2/trips"

# Samma resor som på skärmen
GRUPPER = {
    "bus119": {"linjer": ["119"], "fran": "9091001000003832", "till": "9091001000003835"},
    "busFrihet": {"linjer": ["541", "543"], "fran": "9091001000003832", "till": "9091001000005875"},
    "busVallingby": {"linjer": ["541", "543", "518"], "fran": "9091001000003832", "till": "9091001000009103"},
    # Bara 19: linje 17 och 18 ger mest meddelanden om turer söderifrån som inte når Hässelby gård
    "metro": {"linjer": ["19"], "fran": "9091001000009101", "till": "9091001000009001"},
}


def hamta_json(url: str):
    with urllib.request.urlopen(url, timeout=30) as svar:
        return json.load(svar)


def hallplatsnamn(namn: str) -> str:
    # "Hässelby gård, Stockholm" -> "hässelby gård"
    return namn.split(",")[0].strip().lower()


def hallplatser_pa_stracka(g: dict) -> set[str]:
    nu = datetime.now(TZ)
    fraga = urllib.parse.urlencode({
        "type_origin": "any", "name_origin": g["fran"],
        "type_destination": "any", "name_destination": g["till"],
        "calc_number_of_trips": "1", "max_changes": "0",
        "itd_date": nu.strftime("%Y%m%d"), "itd_time": nu.strftime("%H%M"),
    })
    data = hamta_json(f"{RESEPLANERARE}?{fraga}")
    for resa in data.get("journeys", []):
        ben = resa["legs"]
        if len(ben) == 1:
            return {hallplatsnamn(s.get("name", "")) for s in ben[0].get("stopSequence", [])}
    return set()


def galler_nu(meddelande: dict, nu: datetime) -> bool:
    period = meddelande.get("publish") or {}
    try:
        fran = datetime.fromisoformat(period["from"]) if period.get("from") else None
        till = datetime.fromisoformat(period["upto"]) if period.get("upto") else None
    except ValueError:
        return True
    return (fran is None or fran <= nu) and (till is None or nu <= till)


def ar_anlaggning(meddelande: dict) -> bool:
    # Hissar, rulltrappor och liknande
    return any((k or {}).get("group") == "FACILITY" for k in (meddelande.get("categories") or []))


def main() -> None:
    utfil = sys.argv[1] if len(sys.argv) > 1 else "data.json"
    data = {}
    if os.path.exists(utfil):
        with open(utfil, encoding="utf-8") as f:
            data = json.load(f)

    nu = datetime.now(TZ)
    resultat = {}
    try:
        linjer = "&".join(f"line={l}" for l in sorted({l for g in GRUPPER.values() for l in g["linjer"]}))
        meddelanden = hamta_json(f"{STORNINGAR}?future=false&{linjer}")
        for namn, g in GRUPPER.items():
            stracka = hallplatser_pa_stracka(g)
            rubriker = []
            for m in meddelanden:
                omfang = m.get("scope") or {}
                if not set(g["linjer"]) & {str(l.get("designation")) for l in omfang.get("lines", [])}:
                    continue
                if ar_anlaggning(m) or not galler_nu(m, nu):
                    continue
                hallplatser = {hallplatsnamn(s.get("name", "")) for s in omfang.get("stop_areas", [])}
                # Inga hållplatser angivna = gäller hela linjen
                if hallplatser and not (hallplatser & stracka):
                    continue
                variant = (m.get("message_variants") or [{}])[0]
                rubrik = (variant.get("header") or "").strip()
                if rubrik and rubrik not in rubriker:
                    rubriker.append(rubrik)
            resultat[namn] = rubriker
    except Exception as fel:  # störningar får aldrig stoppa resten av sidan
        print(f"Kunde inte hämta störningar: {fel}")

    data["storningar"] = resultat
    with open(utfil, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("Störningar:", {k: len(v) for k, v in resultat.items()})


if __name__ == "__main__":
    main()
