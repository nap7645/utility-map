#!/usr/bin/env python3
"""Pick one representative residential schedule per target territory from the URDB bulk CSV, current or dated.
    python3 scripts/urdb_bill.py [data/usurdb.csv]
Writes data/processed/res_schedule.csv: fixed charge, average base energy rate, average rate adjustment (riders URDB folds in),
effective date, and every distinct source link on file for the utility. Used for the bill breakdown and ratebook link."""
import ast, os, re, sys
import pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); P = lambda *a: os.path.join(ROOT, *a)
src = sys.argv[1] if len(sys.argv) > 1 else P("data/usurdb.csv")
hdr = pd.read_csv(src, nrows=0).columns
base = ["label", "eiaid", "name", "is_default", "startdate", "enddate", "utility", "sector", "servicetype", "source", "sourceparent",
        "fixedchargefirstmeter", "fixedchargeunits", "energyweekdayschedule", "energyweekendschedule"]
en = [c for c in hdr if re.fullmatch(r"energyratestructure/period\d+/tier[0-5](max|rate|adj)", c)]
den = pd.read_csv(P("data/raw/hifld_over10k.csv"), dtype=str); want = set(den.eia_id)
xw = pd.read_csv(P("data/crosswalk/urdb_eia_map.csv"), dtype=str)
parts = []
for ch in pd.read_csv(src, usecols=base + en, low_memory=False, chunksize=4000):
    ch["eiaid"] = pd.to_numeric(ch.eiaid, errors="coerce").astype("Int64").astype(str)
    for _, x in xw.iterrows():
        ch.loc[(ch.eiaid == x.urdb_eiaid) & ch.utility.fillna("").str.startswith(x.urdb_utility_prefix), "eiaid"] = x.target_eia
    parts.append(ch[ch.eiaid.isin(want)])
u = pd.concat(parts, ignore_index=True)
for c in ("startdate", "enddate"): u[c] = pd.to_datetime(u[c], errors="coerce", utc=True)
now = pd.Timestamp.now(tz="UTC")
u["active"] = u.enddate.isna() | (u.enddate > now)
BAD = [(r"time.?of|tou\b|peak|demand|real.?time|critical|variable", 6), (r"electric vehicle|\bev\b|plug.?in", 8), (r"heat|all.?electric|water|geotherm|storage", 5),
       (r"multi|apartment|three.?phase|3.?phase|large|farm|seasonal service|cottage|vacation", 4), (r"low.?income|care\b|fera|senior|assist|employee|medical|lifeline", 7),
       (r"net.?meter|solar|generation|green|renewable|prepay|pre-pay|pilot|optional|experimental|interrupt|control|light|unmetered|outdoor", 7), (r"delivery only|\brds\b|transport", 6)]
GOOD = [(r"\bresidential\b", 3), (r"\bstandard|general|regular|basic\b", 2), (r"single.?phase|inside|city|year.?round", 1)]
def score(r):
    n = str(r["name"]).lower()
    s = sum(w for p, w in GOOD if re.search(p, n)) - sum(w for p, w in BAD if re.search(p, n))
    if str(r.is_default).lower() in ("true", "1", "yes"): s += 4
    if str(r.servicetype).lower().startswith("deliv"): s -= 6
    s -= 4 if pd.isna(r.startdate) else min(14, (now - r.startdate).days / 365.25 * 1.2)
    return s
def avg(r, use):
    try: wd, we = ast.literal_eval(r.energyweekdayschedule), ast.literal_eval(r.energyweekendschedule)
    except Exception: wd = we = [[0] * 24] * 12
    w = {}
    for m, f in ((wd, 5), (we, 2)):
        for row in m:
            for x in row: w[int(x)] = w.get(int(x), 0) + f
    tot = sum(w.values()); R = A = 0.0; ok = False
    for p, k in w.items():
        lo = rr = aa = 0.0; last = None
        for t in range(6):
            rate, adj, mx = (r.get(f"energyratestructure/period{p}/tier{t}{s}") for s in ("rate", "adj", "max"))
            if rate is None or pd.isna(rate):
                if last is None: break
                rate, adj = last
            last = (rate, adj); ok = True
            top = mx if mx is not None and pd.notna(mx) else float("inf")
            q = min(use, top) - lo
            if q > 0: rr += q * rate; aa += q * (adj if adj is not None and pd.notna(adj) else 0); lo += q
            if lo >= use: break
        R += k / tot * rr / use; A += k / tot * aa / use
    return (round(R * 100, 3), round(A * 100, 3)) if ok else ("", "")
out = []
for _, d in den.iterrows():
    g = u[u.eiaid == d.eia_id]; row = {"eia_id": d.eia_id}
    s = g[(g.sector == "Residential") & g.active]
    if len(s):
        s = s.assign(_s=s.apply(score, axis=1)).sort_values(["_s", "startdate"], ascending=False); r = s.iloc[0]
        R, A = avg(r, 900)
        row.update(schedule=str(r["name"])[:90], effective="" if pd.isna(r.startdate) else r.startdate.date().isoformat(),
                   fixed="" if pd.isna(r.fixedchargefirstmeter) else r.fixedchargefirstmeter, fixed_units=r.fixedchargeunits if isinstance(r.fixedchargeunits, str) else "",
                   base_c_kwh=R, adj_c_kwh=A, label=r.label, score=round(r._s, 1))
    q = g.sort_values("startdate", ascending=False); links = []
    for sub in (q[q.sector == "Residential"], q):
        for c in ("source", "sourceparent"):
            for v in sub[c].dropna():
                for w_ in re.findall(r"https?://[^\s\"'<>]+", str(v)):
                    if w_ not in links and "openei.org" not in w_: links.append(w_)
    pr = [v.strip() for v in q.sourceparent.dropna().astype(str) if v.startswith("http") and " " not in v.strip()]
    row["links"] = " ".join(list(dict.fromkeys(links[:6] + pr[:3])))
    row["latest_any"] = "" if q.startdate.dropna().empty else q.startdate.max().date().isoformat()
    out.append(row)
o = pd.DataFrame(out).fillna(""); o.to_csv(P("data/processed/res_schedule.csv"), index=False)
print(len(o), "with schedule", (o.schedule != "").sum(), "with links", (o.links != "").sum(), "effective 2024+", (o.effective >= "2024").sum(), "2018+", (o.effective >= "2018").sum())
