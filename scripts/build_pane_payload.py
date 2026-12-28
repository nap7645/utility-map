#!/usr/bin/env python3
"""Build docs/data/pane.json: the extra facts the redesigned drawer needs.
    python3 scripts/build_pane_payload.py      (run after build_map_payload.py and merge_tariffs.py)
  dg   programs.json utility key -> export-credit structure (data/processed/dg_structure.csv)
  st   state -> [structure per interconnection_state row, same order as programs.json icStates]
  hc   eia_id -> hosting capacity links (DOE atlas, table updated Jul 2025)
  dr   eia_id -> EIA-861 2025 demand response: customers, potential peak MW, incentives paid
  tou  eia_id -> largest same-day weekday price spread among residential non-EV TOU schedules
Structure labels are hand-read summaries for new residential customers; the linked tariff is the authority."""
import csv, json, os, re
import openpyxl
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); P = lambda *a: os.path.join(ROOT, *a)
rd = lambda p: list(csv.DictReader(open(P(p), encoding="utf-8-sig")))
# States: hand-read from interconnection_state.csv (new residential customers), keyed by row order within state
ST = {"MN": ("Net metering", "retail rate"), "WI": ("Set by utility", ""), "IA": ("Net billing", "retail rate (inflow/outflow)"),
 "ND": ("Net metering", "monthly netting; excess at avoided cost"), "SD": ("Avoided-cost purchase", "avoided cost / wholesale"), "MI": ("Net billing", "power-supply rate"),
 "IN": ("Net billing", "125% of wholesale"), "OH": ("Net metering", "energy-only supply rate for excess"), "KY": ("Net billing", "commission-set export rate"),
 "IL": ("Net billing", "supply rate only"), "MO": ("Net metering", "retail rate; excess at avoided cost"), "AR": ("Net billing", "avoided cost / wholesale"),
 "LA": ("Net billing", "avoided cost / wholesale"), "MS": ("Net billing", "avoided cost + DG adder"), "TX": ("Set by utility", "or by retail supplier in ERCOT"),
 "PA": ("Net metering", "retail rate"), "NJ": ("Net metering", "retail rate"), "DE": ("Net metering", "retail rate"), "MD": ("Net metering", "retail rate"),
 "DC": ("Net metering", "retail rate"), "VA": ("Net metering", "retail rate"), "WV": ("Net billing", "fixed export rate"), "NY": ("Net metering", "retail rate; Value Stack for larger projects"),
 "CA": ("Net billing", "hourly avoided cost"), "NC": ("Net metering", "retail within each time-of-use period; excess at avoided cost"), "SC": ("Net metering", "retail within each time-of-use period; excess at avoided cost"),
 "GA": ("Net billing", "avoided cost, instantaneous netting"), "FL": ("Net metering", "retail rate; annual excess at avoided cost"), "AL": ("Set by utility", "avoided cost"),
 "TN": ("Set by utility", "avoided cost (TVA)"), "MA": ("Net metering", "most of retail rate"), "RI": ("Net metering", "retail rate"),
 "CT": ("Net billing", "retail netting or buy-all tariff"), "NH": ("Net billing", "supply + transmission + 25% of distribution"), "VT": ("Net billing", "blended residential rate"),
 "ME": ("Net metering", "retail rate"),
 "AK": ("Net metering", "monthly netting; excess at non-firm power rate"), "AZ": ("Net billing", "export rate set per utility"), "CO": ("Net metering", "retail rate; annual settlement"),
 "HI": ("Net billing", "time-varying export rate"), "ID": ("Set by utility", ""), "KS": ("Net metering", "monthly netting; excess at average energy cost"), "MT": ("Net metering", "retail rate; annual excess forfeited"),
 "NE": ("Net metering", "retail rate; excess at avoided cost"), "NM": ("Net metering", "retail rate; excess at avoided cost or kWh credit"), "NV": ("Net metering", "monthly netting; excess at 75% of retail"),
 "OK": ("Net metering", "retail rate; excess at avoided cost"), "OR": ("Net metering", "retail rate; annual excess forfeited"), "UT": ("Net billing", "export rate, avoided cost based"),
 "WA": ("Net metering", "retail rate; annual reset"), "WY": ("Net metering", "retail rate; annual excess at avoided cost")}

def main():
    d = json.load(open(P("docs/data/programs.json")))
    dg = {}
    for r in rd("data/processed/dg_structure.csv"):
        if r["utility_key"].isdigit(): dg[r["utility_key"]] = {"c": r["structure"], "b": r["credit_basis"]}; continue   # keyed by EIA ID
        if r["utility_key"] not in d["utilities"]: print("WARN no programs.json key:", r["utility_key"]); continue
        dg[r["utility_key"]] = {"c": r["structure"], "b": r["credit_basis"]}
    st = {s: [{"c": ST[s][0], "b": ST[s][1]} for _ in (v if isinstance(v, list) else [v])] for s, v in d["icStates"].items() if s in ST}
    hc = {}
    for r in rd("data/processed/hosting_capacity.csv"): hc.setdefault(r["eia_id"], []).append({"k": r["use"], "u": r["url"], "nt": r["note"]})
    f = lambda x: float(x) if isinstance(x, (int, float)) else 0.0
    dr = {}
    for r in list(openpyxl.load_workbook(P("data/raw/eia861/Demand_Response_2025.xlsx"), read_only=True).worksheets[0].iter_rows(values_only=True))[3:]:
        if not r or not isinstance(r[1], (int, float)): continue
        o = dr.setdefault(str(int(r[1])), [0.0] * 5)
        for i, c in enumerate((5, 9, 19, 25, 29)): o[i] += f(r[c])      # res cust, all cust, potential MW, res incentives k$, all incentives k$
    dr = {k: {"rc": round(v[0]), "c": round(v[1]), "mw": round(v[2], 1), "ri": round(v[3], 1), "i": round(v[4], 1)} for k, v in dr.items() if v[1] > 0}
    key = lambda r: r["urdb_label"] or r["eia_id"] + "|" + r["rate_schedule"]
    tou = {key(t): t for t in rd("data/processed/tariffs_merged.csv") if t["sector"] == "Residential" and t["rate_type"] == "TOU" and t["scope"] in ("", "core")
           and not re.search(r"\bEV\b|vehicle|electric car|closed|frozen|legacy|pilot|three[- ]phase", t["rate_schedule"], re.I)}
    # keep only the newest version of each schedule name
    new = {}
    for k, t in tou.items():
        n = (t["eia_id"], t["rate_schedule"])
        new[n] = max(new.get(n, ""), t["effective_date"])
    tou = {k: t for k, t in tou.items() if t["effective_date"] == new[(t["eia_id"], t["rate_schedule"])]}
    MON = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    def months(x):
        out = []
        for part in x.split(","):
            m = [MON.index(z.strip()[:3]) for z in part.split("-")]
            out += m if len(m) == 1 else list(range(m[0], m[1] + 1)) if m[0] <= m[1] else list(range(m[0], 12)) + list(range(m[1] + 1))
        return out
    grp = {}
    for r in rd("data/processed/tariff_periods_merged.csv"):
        if key(r) in tou and r["day_type"] == "weekday" and r["tier"] == "0":
            for m in months(r["months"]): grp.setdefault((key(r), m), []).append(float(r["energy_usd_per_kwh"]))
    # Same name + same date twice = delivery-only and delivery+supply versions; the wider gap is the bundled bill.
    best, sp = {}, {}
    for (k, m), v in grp.items(): best.setdefault(k, {})[m] = max(v) - min(v)
    for k, d2 in best.items():
        s, e = max(d2.values()), tou[k]["eia_id"]
        if s > 0.002 and s > sp.get(e, {"s": 0})["s"]:
            ms = sorted(m for m, x in d2.items() if abs(x - s) < 1e-6)
            lab = "all year" if len(ms) == 12 else MON[ms[0]] + "-" + MON[ms[-1]] if ms == list(range(ms[0], ms[-1] + 1)) and len(ms) > 1 else ", ".join(MON[m] for m in ms)
            sp[e] = {"s": round(s, 4), "n": tou[k]["rate_schedule"][:70], "m": lab}
    ev = {r["eia_id_or_key"]: {"v": float(r["cents_per_kwh"]), "lo": float(r["low"]), "hi": float(r["high"]), "n": r["note"], "cf": r["confidence"],
                              "u": r["source_url"] if r["source_url"].startswith("http") else ""} for r in rd("data/processed/export_value.csv")}
    # volumetric residential price = (revenue - fixed charges) / kWh, EIA-861 2025; median fixed charge where ours is missing
    fx = {}
    for t in rd("data/processed/tariffs_merged.csv"):
        if t["sector"] == "Residential" and t["fixed_monthly_usd"] and (t["is_default"] == "Yes" or t["eia_id"] not in fx):
            v = float(t["fixed_monthly_usd"]) * (30.4 if t["fixed_units"] == "$/day" or (t["eia_id"] in ("7140", "16609", "20860") and float(t["fixed_monthly_usd"]) < 2) else 1)
            if 0 < v < 80 and (t["is_default"] == "Yes" or t["eia_id"] not in fx): fx[t["eia_id"]] = v
    med = sorted(fx.values())[len(fx) // 2]
    agg = {}
    for r in list(openpyxl.load_workbook(P("data/raw/eia861/Sales_Ult_Cust_2025.xlsx"), read_only=True).worksheets[0].iter_rows(values_only=True))[3:]:
        if not r or r[1] is None or r[4] != "Bundled": continue
        o = agg.setdefault(str(r[1]), [0.0] * 3)
        for i, c in enumerate((9, 10, 11)): o[i] += f(r[c])
    rv = {}
    for k, (rev, mwh, cust) in agg.items():
        if mwh > 500 and cust > 0:
            v = (rev * 1000 - 12 * fx.get(k, med) * cust) / (mwh * 1000) * 100
            if v > 2: rv[k] = [round(v, 1), 1 if k in fx else 0]
    for k in ("12390", "14711", "14716", "20387"):          # merged 2024 into FirstEnergy Pennsylvania Electric (66101)
        if "66101" in rv: rv[k] = [rv["66101"][0], 0]
    # Texas retail choice: the wires utility sells no energy, so use the average of all retailers (EIA-861 Part D, power marketers)
    tx = [0.0] * 3
    for r in list(openpyxl.load_workbook(P("data/raw/eia861/Sales_Ult_Cust_2025.xlsx"), read_only=True).worksheets[0].iter_rows(values_only=True))[3:]:
        if r and r[6] == "TX" and r[3] == "D" and r[7] == "Retail Power Marketer":
            for i, c in enumerate((9, 10, 11)): tx[i] += f(r[c])
    rm = {k: round(tx[0] / tx[1] * 100, 1) for k in ("44372", "8901", "3278", "20404", "40051")}
    for k in rm: rv[k] = [round((tx[0] * 1000 - 12 * med * tx[2]) / (tx[1] * 1000) * 100, 1), 0]
    print("export values", len(ev), "volumetric prices", len(rv), "median fixed", med)
    rb = {}
    for r in rd("data/processed/rebates.csv"):
        rb.setdefault(r["eia_id"], []).append({"n": r["program_name"], "cat": "Rebate", "struct": "upfront rebate", "val": r["incentive_value"], "seg": r["customer_segment"],
                                               "status": r["program_status"], "end": r["valid_through"], "url": r["source_url"], "tier": r["tier"], "tech": [r["technology"]]})
    json.dump({"rb": rb, "ev": ev, "rv": rv, "rm": rm, "dg": dg, "st": st, "hc": hc, "dr": dr, "tou": sp}, open(P("docs/data/pane.json"), "w"), separators=(",", ":"))
    print("dg", len(dg), "states", len(st), "hc", len(hc), "dr", len(dr), "tou", len(sp), "KB", os.path.getsize(P("docs/data/pane.json")) // 1024)
if __name__ == "__main__":
    main()
