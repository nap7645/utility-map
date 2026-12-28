"""Which state a rate schedule belongs to, for utilities that serve more than one. '' when the row does not say."""
import re
NAMES = {"Alabama": "AL", "Arizona": "AZ", "Arkansas": "AR", "California": "CA", "Colorado": "CO", "Delaware": "DE", "Florida": "FL", "Georgia": "GA", "Idaho": "ID",
         "Illinois": "IL", "Indiana": "IN", "Iowa": "IA", "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA", "Maryland": "MD", "Michigan": "MI", "Minnesota": "MN",
         "Missouri": "MO", "Montana": "MT", "Nebraska": "NE", "New Mexico": "NM", "North Carolina": "NC", "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK", "Oregon": "OR",
         "Pennsylvania": "PA", "South Carolina": "SC", "South Dakota": "SD", "Tennessee": "TN", "Texas": "TX", "Utah": "UT", "Virginia": "VA", "Washington": "WA",
         "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY", "District of Columbia": "DC"}
URL = [(re.compile(r"[/_-]" + n.replace(" ", r"[-_ ]?(?:%20)?") + r"(?:[/_.-]|electric|elec)", re.I), a) for n, a in sorted(NAMES.items(), key=lambda x: -len(x[0]))]
CODE = re.compile(r"/rates/([A-Z]{2})/|/(?:dep|dec|electric)-(nc|sc)/|/(wa|id)/(?:wa|id)_|/(mn|nd|sd)_\d|TariffsDC|tariffs/pdfs/([a-z]{2})/|kansas-metro|(psc\.ky\.gov)")
# Schedules whose link names no state: the state the document was read for
HOME = {"10171": "KY", "13781": "MN", "14063": "OK", "9191": "ID", "5701": "TX", "15270": "DC", "5027": "DE", "17718": "TX", "13337": "NE", "14289": "AR", "15263": "MD", "5860": "MO", "3093": "AR"}
def row_state(r): return state_of(r["utility_name"], r["source_url"]) or HOME.get(r["eia_id"], "")
def state_of(name, url):
    m = re.search(r"\(([A-Z][A-Za-z ]+)\)\s*$", name or "")
    if m and m.group(1) in NAMES: return NAMES[m.group(1)]
    m = CODE.search(url or "")
    if m:
        if "kansas-metro" in m.group(0): return "KS"
        if "psc.ky" in m.group(0): return "KY"
        if "TariffsDC" in m.group(0): return "DC"
        return next(g for g in m.groups() if g).upper()
    for rx, a in URL:
        if rx.search(url or ""): return a
    return ""
