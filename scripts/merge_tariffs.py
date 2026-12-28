#!/usr/bin/env python3
"""Combine URDB-extracted tariffs with agent-researched rows (data/raw/tariffs/*_tariffs.csv, *_periods.csv).
Agent rows (tier Primary) replace all URDB rows for the same eia_id. Writes data/processed/tariffs_merged.csv and
tariff_periods_merged.csv. URDB-only files (tariffs.csv, tariff_periods.csv) are left untouched.
    python3 scripts/merge_tariffs.py"""
import glob, os
import pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda *a: os.path.join(ROOT, *a)
ut = pd.read_csv(P("data/processed/tariffs.csv"), dtype=str, keep_default_na=False)
up = pd.read_csv(P("data/processed/tariff_periods.csv"), dtype=str, keep_default_na=False)
at = pd.concat([pd.read_csv(f, dtype=str, keep_default_na=False) for f in sorted(glob.glob(P("data/raw/tariffs/*_tariffs.csv")))], ignore_index=True)
ap = pd.concat([pd.read_csv(f, dtype=str, keep_default_na=False) for f in sorted(glob.glob(P("data/raw/tariffs/*_periods.csv")))], ignore_index=True)
agent_ids = set(at.eia_id)
t = pd.concat([ut[~ut.eia_id.isin(agent_ids)], at], ignore_index=True).fillna("")
p = pd.concat([up[~up.eia_id.isin(agent_ids)], ap], ignore_index=True).fillna("")
if "scope" in t: t["scope"] = t["scope"].replace("", "core")
# Per-day customer charges the URDB extract left blank
daily = pd.read_csv(P("data/processed/urdb_daily_fixed.csv"), dtype=str).set_index("urdb_label").fixed_usd_per_day
m = (t.fixed_monthly_usd == "") & t.urdb_label.isin(daily.index)
t.loc[m, "fixed_monthly_usd"] = t.urdb_label[m].map(daily); t.loc[m, "fixed_units"] = "$/day"
# Corrections found by comparing schedules with 2025 bills. Values are $/kWh ("fixed" is $/day)
fx = pd.read_csv(P("data/processed/schedule_fixes.csv"), dtype=str, keep_default_na=False)
for r in fx[fx.op != "partial"].itertuples():
    tm, pm = t.urdb_label == r.urdb_label, (p.urdb_label == r.urdb_label) & ((r.period == "") | (p.period.astype(str) == r.period))
    if not tm.any(): print("schedule fix no longer matches:", r.eia_id, r.urdb_label); continue
    if r.op == "drop": t, p = t[~tm], p[p.urdb_label != r.urdb_label]; continue
    if r.op == "default": t.loc[(t.eia_id == r.eia_id) & (t.sector == "Residential"), "is_default"] = ""; t.loc[tm, "is_default"] = "Yes"; continue
    if r.op == "fixed": t.loc[tm, "fixed_monthly_usd"] = r.value; t.loc[tm, "fixed_units"] = "$/day"
    elif r.op == "set": p.loc[pm, "energy_usd_per_kwh"] = r.value
    elif r.op == "add": p.loc[pm, "energy_usd_per_kwh"] = (p[pm].energy_usd_per_kwh.astype(float) + float(r.value)).round(6).astype(str)
    if r.effective: t.loc[tm, "effective_date"] = r.effective
    if r.source_url: t.loc[tm, "source_url"] = r.source_url
t.to_csv(P("data/processed/tariffs_merged.csv"), index=False); p.to_csv(P("data/processed/tariff_periods_merged.csv"), index=False)
print("territories", t.eia_id.nunique(), "(agent", len(agent_ids), ") schedules", len(t), "period rows", len(p))
