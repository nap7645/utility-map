#!/usr/bin/env python3
"""Replace wrong HIFLD shapes in docs/data/territories.geojson with data/processed/boundary_fixes.geojson.
Run after snapshot_boundaries.py. Standard library only.
    python3 scripts/apply_boundary_fixes.py"""
import json, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); P = lambda *a: os.path.join(ROOT, *a)
fx = {f["properties"]["ID"]: f for f in json.load(open(P("data/processed/boundary_fixes.geojson")))["features"]}
g = json.load(open(P("docs/data/territories.geojson"))); n = 0
for f in g["features"]:
    k = fx.get(str(f["properties"]["ID"]))
    if k: f["geometry"] = k["geometry"]; f["properties"]["FIX"] = k["properties"]["fix"]; n += 1
json.dump(g, open(P("docs/data/territories.geojson"), "w"), separators=(",", ":"))
print("shapes replaced", n)
