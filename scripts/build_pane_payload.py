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
from tariff_state import row_state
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
        if r["utility_key"].isdigit(): dg[r["utility_key"]] = {"c": r["structure"], "b": r["credit_basis"], **({"u": r["source_url"], "g": "third-party" in r["method"]} if r.get("source_url") else {})}; continue   # keyed by EIA ID
        if r["utility_key"] not in d["utilities"]: print("WARN no programs.json key:", r["utility_key"]); continue
        dg[r["utility_key"]] = {"c": r["structure"], "b": r["credit_basis"]}
    st = {s: [{"c": ST[s][0], "b": ST[s][1]} for _ in (v if isinstance(v, list) else [v])] for s, v in d["icStates"].items() if s in ST}
    hc = {}
    for r in rd("data/processed/hosting_capacity.csv"): hc.setdefault(r["eia_id"], []).append({"k": r["use"], "u": r["url"], "nt": r["note"]})
    f = lambda x: float(x) if isinstance(x, (int, float)) else 0.0
    dr, drs = {}, {}
    for r in list(openpyxl.load_workbook(P("data/raw/eia861/Demand_Response_2025.xlsx"), read_only=True).worksheets[0].iter_rows(values_only=True))[3:]:
        if not r or not isinstance(r[1], (int, float)): continue
        for o in (dr.setdefault(str(int(r[1])), [0.0] * 5), drs.setdefault((str(int(r[1])), r[3]), [0.0] * 5)):
          for i, c in enumerate((5, 9, 19, 25, 29)): o[i] += f(r[c])      # res cust, all cust, potential MW, res incentives k$, all incentives k$
    pack = lambda v: {"rc": round(v[0]), "c": round(v[1]), "mw": round(v[2], 1), "ri": round(v[3], 1), "i": round(v[4], 1)}
    dyn = {}
    for r in list(openpyxl.load_workbook(P("data/raw/eia861/Dynamic_Pricing_2025.xlsx"), read_only=True).worksheets[0].iter_rows(values_only=True))[3:]:
        if r and isinstance(r[1], (int, float)): dyn.setdefault((str(int(r[1])), r[4]), []).extend(l for l, c in (("TOU", 11), ("RTP", 15), ("Variable peak", 19), ("CPP", 23), ("PTR", 27)) if r[c] == "Y")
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
    # Heat-pump-only and space-heating-only schedules are used only when the utility has no general one.
    lim = lambda t: bool(re.search(r"heat pump|geothermal|space heating|heating service|water heating", t["rate_schedule"], re.I))
    gen = {(t["eia_id"], row_state(t)) for t in tou.values() if not lim(t)}
    tou = {k: t for k, t in tou.items() if not lim(t) or (t["eia_id"], row_state(t)) not in gen}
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
    best, sp, sps = {}, {}, {}
    for (k, m), v in grp.items(): best.setdefault(k, {})[m] = max(v) - min(v)
    for k, d2 in best.items():
        s, e = max(d2.values()), tou[k]["eia_id"]
        ms = sorted(m for m, x in d2.items() if abs(x - s) < 1e-6)
        lab = "all year" if len(ms) == 12 else MON[ms[0]] + "-" + MON[ms[-1]] if ms == list(range(ms[0], ms[-1] + 1)) and len(ms) > 1 else ", ".join(MON[m] for m in ms)
        if s > 0.002 and s > sp.get(e, {"s": 0})["s"]:
            sp[e] = {"s": round(s, 4), "n": tou[k]["rate_schedule"][:70], "m": lab}
        w = (e, row_state(tou[k]))
        if s > 0.002 and s > sps.get(w, {"s": 0})["s"]:
            sps[w] = {"s": round(s, 4), "n": tou[k]["rate_schedule"][:70], "m": lab}
    ev = {r["eia_id_or_key"]: {"v": float(r["cents_per_kwh"]), "lo": float(r["low"]), "hi": float(r["high"]), "n": r["note"], "cf": r["confidence"],
                              "u": r["source_url"] if r["source_url"].startswith("http") else ""} for r in rd("data/processed/export_value.csv")}
    # volumetric residential price = (revenue - fixed charges) / kWh, EIA-861 2025; median fixed charge where ours is missing
    fx = {}
    for t in rd("data/processed/tariffs_merged.csv"):
        if t["sector"] == "Residential" and t["fixed_monthly_usd"] and (t["is_default"] == "Yes" or t["eia_id"] not in fx):
            v = float(t["fixed_monthly_usd"]) * (30.4 if t["fixed_units"] == "$/day" or (t["eia_id"] in ("7140", "16609", "20860") and float(t["fixed_monthly_usd"]) < 2) else 1)
            if 0 < v < 80 and (t["is_default"] == "Yes" or t["eia_id"] not in fx): fx[t["eia_id"]] = v
    med = sorted(fx.values())[len(fx) // 2]
    # Fixed charge, best source first: current tariff file, charge read from the rate page, then a dated URDB schedule (2018 or later)
    rs = {r["eia_id"]: r for r in rd("data/processed/res_schedule.csv")}
    fsrc = {k: ("tariff", "") for k in fx}
    day = {t["eia_id"] for t in rd("data/processed/tariffs_merged.csv") if t["sector"] == "Residential" and t["fixed_units"] == "$/day" and t["method"] == "URDB"}
    for r in rd("data/processed/res_charge_read.csv"):
        if r["eia_id"] not in fx or r["eia_id"] in day: fx[r["eia_id"]] = float(r["fixed_usd_month"]); fsrc[r["eia_id"]] = ("page", r["document_year"])
    for k, r in rs.items():
        if k not in fx and r["fixed"] and r["effective"] >= "2018":
            v = float(r["fixed"]) * (30.4 if "day" in r["fixed_units"] else 1)
            if 0 < v < 90: fx[k] = v; fsrc[k] = ("dated", r["effective"][:4])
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
    if "66073" in rv: rv["14557"] = [rv["66073"][0], 0]     # Pee Dee and Marlboro (SC) merged into MPD Electric
    ovr = {r["eia_id"]: r for r in rd("data/processed/price_override.csv")}   # EIA figure shown to be wrong; rate sheet used
    for k, r in ovr.items(): rv[k] = [float(r["volumetric_c_kwh"]), 1]
    # Texas retail choice: the wires utility sells no energy, so use the average of all retailers (EIA-861 Part D, power marketers)
    tx = [0.0] * 3
    for r in list(openpyxl.load_workbook(P("data/raw/eia861/Sales_Ult_Cust_2025.xlsx"), read_only=True).worksheets[0].iter_rows(values_only=True))[3:]:
        if r and r[6] == "TX" and r[3] == "D" and r[7] == "Retail Power Marketer":
            for i, c in enumerate((9, 10, 11)): tx[i] += f(r[c])
    rm = {k: round(tx[0] / tx[1] * 100, 1) for k in ("44372", "8901", "3278", "20404", "40051", "11292")}
    for k in rm: rv[k] = [round((tx[0] * 1000 - 12 * med * tx[2]) / (tx[1] * 1000) * 100, 1), 0]
    print("export values", len(ev), "volumetric prices", len(rv), "median fixed", med)
    # Average home bill, 2025: EIA-861 revenue, sales and customers, split with the fixed charge and the delivery price where known
    TDU = {"44372": (4.06, 6.8673), "8901": (4.90, 6.5611), "3278": (3.24, 5.6898), "20404": (3.24, 5.5751), "40051": (7.56, 7.7710), "11292": (2.50, 6.0080)}  # Nov 2026
    dl = {r["eia_id"]: float(r["delivery_res_cents_kwh"]) for r in rd("data/processed/eia861_rates.csv") if r["delivery_res_cents_kwh"] and float(r["delivery_res_customers"] or 0) > .03 * float(r["bundled_res_customers"] or 0)}  # a handful of delivery-only homes is not a delivery price
    bl = {}
    def bill(k, rev, mwh, cust):
        u, b = mwh * 1000 / cust / 12, rev * 1000 / cust / 12
        if not (200 < u < 3500 and 25 < b < 900): return
        o = {"b": round(b, 1), "u": round(u)}
        if k in TDU: o.update(f=TDU[k][0], s="delivery", y="2026", d=round(TDU[k][0] + TDU[k][1] * u / 100, 1))
        elif k in fx and fx[k] < b * .75: o.update(f=round(fx[k], 2), s=fsrc[k][0], y=fsrc[k][1])
        if k in dl and k not in TDU and dl[k] * u / 100 < b * .95: o["d"] = round(dl[k] * u / 100, 1)
        r = rs.get(k)
        if r and r["effective"] >= "2025" and r["base_c_kwh"] and "f" in o and "d" not in o and fsrc.get(k, ("",))[0] == "tariff":
            e, a = float(r["base_c_kwh"]) * u / 100, float(r["adj_c_kwh"] or 0) * u / 100
            if .4 < (e + a + o["f"]) / b < 1.2: o.update(e=round(e, 1), a=round(a, 1), n=r["schedule"][:60])
        bl[k] = o
    for k, (rev, mwh, cust) in agg.items():
        if mwh > 500 and cust > 0: bill(k, rev, mwh, cust)
    if "66101" in agg:
        for k in ("12390", "14711", "14716", "20387"): bill(k, *agg["66101"])
    if "66073" in agg: bill("14557", *agg["66073"])
    for k, r in ovr.items():
        u, fc = float(r["kwh_month"]), float(r["fixed_usd_month"]); bl[k] = {"b": round(fc + float(r["volumetric_c_kwh"]) * u / 100, 1), "u": round(u), "f": fc, "s": "tariff", "y": "", "ov": r["note"]}
    for k in rm: bill(k, *tx)
    # Audit: the first residential schedule on file against what homes actually paid in 2025
    part = {r["eia_id"]: r["note"] for r in rd("data/processed/schedule_fixes.csv") if r["op"] == "partial"}
    sus = {}
    for i, u in json.load(open(P("docs/data/tariffs.json"))).items():
        t = next((x for x in u.get("t", []) if x["s"] == "R"), None)
        if not t or t["lo"] is None or i not in bl or i in rm: continue
        fc = (t["fx"] or 0) * (30.4 if t["fu"] == "$/day" else 1)
        paid = (bl[i]["b"] - (fc if 0 < fc < bl[i]["b"] * .5 else fx.get(i, med))) / bl[i]["u"] * 100
        if paid > t["hi"] * 160 or paid < t["lo"] * 75: sus[i] = [round(paid, 1), round(t["lo"] * 100, 1), round(t["hi"] * 100, 1), part.get(i, "")]
    print("schedule price does not match bills:", len(sus), "explained", sum(bool(v[3]) for v in sus.values()), [k for k, v in sus.items() if not v[3]])
    ids = {r["eia_id"] for r in rd("data/processed/presence.csv")}; bl = {k: v for k, v in bl.items() if k in ids}
    # Utilities serving more than one state: share of customers, largest first (EIA-861)
    sc = {}
    for r in list(openpyxl.load_workbook(P("data/raw/eia861/Sales_Ult_Cust_2025.xlsx"), read_only=True).worksheets[0].iter_rows(values_only=True))[3:]:
        if r and r[1] is not None and r[4] in ("Bundled", "Delivery"): d = sc.setdefault(str(r[1]), {}); d[r[6]] = d.get(r[6], 0) + f(r[11])
    ms = {k: [[s, round(100 * v / sum(d.values()))] for s, v in sorted(d.items(), key=lambda x: -x[1]) if v / sum(d.values()) >= .01] for k, d in sc.items() if len(d) > 1 and sum(d.values()) and k in ids}
    ms = {k: v for k, v in ms.items() if len(v) > 1}
    cm = {r["state"]: [r["name"], r["url"]] for r in rd("data/processed/commission_links.csv")}
    rdoc = {r["eia_id"]: [r["rate_document_url"], r["document_type"], r["link_check"], r["rate_authority"], r["authority_name"], r["commission_document_url"], r["newest_date"]] for r in rd("data/processed/rate_document.csv")}
    # Utilities in more than one state: what changes when the reader picks a state
    terms, stf, stb = {(r["eia_id"], r["state"]): r for r in rd("data/processed/state_terms.csv")}, {}, {}
    for t in rd("data/processed/tariffs_merged.csv"):
        if t["eia_id"] in ms and t["sector"] == "Residential" and t["fixed_monthly_usd"]:
            w = (t["eia_id"], row_state(t)); v = float(t["fixed_monthly_usd"]) * (30.4 if t["fixed_units"] == "$/day" else 1)
            if 0 < v < 80 and (w not in stf or t["is_default"] == "Yes"): stf[w] = v
    for r in list(openpyxl.load_workbook(P("data/raw/eia861/Sales_Ult_Cust_2025.xlsx"), read_only=True).worksheets[0].iter_rows(values_only=True))[3:]:
        if r and r[1] is not None and str(r[1]) in ms and r[4] == "Bundled":
            o = stb.setdefault((str(r[1]), r[6]), [0.0] * 3)
            for i, c in enumerate((9, 10, 11)): o[i] += f(r[c])
    mx = {}
    for i, sts in ms.items():
        # The utility-wide peak gap must come from its largest state, not from whichever state has the widest gap.
        if i in sp:
            h = sps.get((i, sts[0][0]))
            if h: sp[i] = dict(sps[(i, sts[0][0])])
            elif any(k[0] == i and k[1] for k in sps): sp.pop(i)
        for s, share in sts:
            T, o = terms.get((i, s)), {}
            rev, mwh, cust = stb.get((i, s), (0, 0, 0)); fc = stf.get((i, s))
            if mwh > 100 and cust > 0:
                v = (rev * 1000 - 12 * (fc or med) * cust) / (mwh * 1000) * 100
                if v > 2: o["rv"] = [round(v, 1), 1 if fc else 0]
                o["av"], o["bl"] = round(rev / mwh * 100, 1), {"b": round(rev * 1000 / cust / 12, 1), "u": round(mwh * 1000 / cust / 12)}
                if fc and fc < o["bl"]["b"] * .75: o["bl"].update(f=round(fc, 2), s="tariff", y="")
            if (i, s) in sps: o["tou"] = sps[(i, s)]
            own = dg.get(i)
            if T and T["structure"]: o["dg"] = {"c": T["structure"], "b": T["credit_basis"]}
            elif own and "TVA" in own.get("b", ""): o["dg"] = own
            elif own and s == sts[0][0] and not any(k[0] == i for k in terms): o["dg"] = own
            if T and T["cents_per_kwh"]: o["ev"] = {"v": float(T["cents_per_kwh"]), "lo": float(T["low"]), "hi": float(T["high"]), "n": T["note"], "cf": T["confidence"], "u": T["source_url"]}
            elif own and "TVA" in own.get("b", "") and i in ev: o["ev"] = ev[i]
            d = rdoc.get(i, [""] * 6)
            if T and T["rate_document_url"]: o["doc"] = [T["rate_document_url"], T["document_type"], T["link_check"], d[3], cm.get(s, [d[4]])[0], ""]
            else:
                home = next((x["state"] for x in rd("data/processed/rate_document.csv") if x["eia_id"] == i), "") == s
                o["doc"] = [d[0] if home or d[3] not in ("commission",) else "", d[1], d[2], d[3], cm.get(s, [d[4]])[0] if d[3] in ("commission", "filed") else d[4], d[5] if home else ""]
            if drs.get((i, s), [0, 0])[1] > 0: o["dr"] = pack(drs[(i, s)])
            o["dyn"] = dyn.get((i, s), [])
            mx.setdefault(i, {})[s] = o
    # Every peak gap was checked by hand or against the live tariff; this file holds the result and its source.
    for r in rd("data/processed/tou_check.csv"):
        t = {"s": float(r["gap_usd_per_kwh"]), "n": r["schedule"][:70], "m": r["months"], "u": r["source_url"], "k": r["source_type"], "c": r["status"] != "Not confirmed", "x": r["note"]}
        if ":" in r["eia_id"]:
            i, s = r["eia_id"].split(":"); mx[i][s]["tou"] = t
        elif r["eia_id"] in sp:
            sp[r["eia_id"]] = t
            h = ms.get(r["eia_id"])
            if h and h[0][0] in mx.get(r["eia_id"], {}): mx[r["eia_id"]][h[0][0]]["tou"] = t
    print("multi-state", len(mx), "with a rate document in every state", sum(all(o["doc"][0] for o in v.values()) for v in mx.values()))
    print("bills", len(bl), "with fixed", sum("f" in v for v in bl.values()), "supply/delivery", sum("d" in v for v in bl.values()), "itemized", sum("e" in v for v in bl.values()), "rate documents", sum(bool(v[0]) for v in rdoc.values()))
    # Customers with net-metered or net-billed solar, 2025 (EIA-861)
    nm = {}
    for r in list(openpyxl.load_workbook(P("data/raw/eia861/Net_Metering_2025.xlsx"), read_only=True).worksheets[0].iter_rows(values_only=True))[3:]:
        if isinstance(r[2], (int, float)) and f(r[15]) > 0: nm[str(int(r[2]))] = nm.get(str(int(r[2])), 0) + round(f(r[11]))
    nm = {k: v for k, v in nm.items() if k in ids and v}
    rb = {}
    for r in rd("data/processed/rebates.csv"):
        rb.setdefault(r["eia_id"], []).append({"n": r["program_name"], "cat": "Rebate", "struct": "upfront rebate", "val": r["incentive_value"], "seg": r["customer_segment"],
                                               "status": r["program_status"], "end": r["valid_through"], "url": r["source_url"], "tier": r["tier"], "tech": [r["technology"]], **({"st": r["states"]} if r["states"] else {})})
    json.dump({"rb": rb, "ev": ev, "rv": rv, "rm": rm, "sus": sus, "bl": bl, "cm": cm, "ms": ms, "mx": mx, "nm": nm, "avo": {k: round(bl[k]["b"] / bl[k]["u"] * 100, 1) for k in ovr}, "doc": rdoc, "dg": dg, "st": st, "hc": hc, "dr": dr, "tou": sp}, open(P("docs/data/pane.json"), "w"), separators=(",", ":"))
    print("dg", len(dg), "states", len(st), "hc", len(hc), "dr", len(dr), "tou", len(sp), "KB", os.path.getsize(P("docs/data/pane.json")) // 1024)
if __name__ == "__main__":
    main()
