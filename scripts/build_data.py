"""Merge all raw downloads into compact JS data files for index.html.

Outputs (data/wi/*.js; loaded with plain <script> tags so index.html also works from file://):
  lakes_meta.js   window.WI_LAKES   one record per named lake/flowage (attributes only)
  lake_shapes.js  window.WI_SHAPES  {wbic: [polygon, ...]}  polygon = [ring, ...], ring = [[lng,lat],...]
  trout_streams.js window.WI_TROUT  GeoJSON of classified trout streams (merged per stream)
  access.js       window.WI_ACCESS  {boat: [...], shore: [...]}
Run with: python3 -I scripts/build_data.py
"""
import json, math, pathlib, re, collections, datetime

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw"
OUT = ROOT / "data/wi"

def jload(name):
    return json.loads((RAW / name).read_text())

def num(s):
    m = re.search(r"[\d.]+", s or "")
    return float(m.group()) if m else None

# ---------------------------------------------------------------- geometry helpers
def round_ring(ring, nd=5):
    out = []
    for x, y in ring:
        p = [round(x, nd), round(y, nd)]
        if not out or p != out[-1]:
            out.append(p)
    if len(out) > 1 and out[0] != out[-1]:
        out.append(out[0])
    return out if len(out) >= 4 else None

def polys_of(geom):
    if geom["type"] == "Polygon":
        return [geom["coordinates"]]
    if geom["type"] == "MultiPolygon":
        return geom["coordinates"]
    return []

def ring_centroid(ring):
    a = cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(ring, ring[1:]):
        c = x0 * y1 - x1 * y0
        a += c; cx += (x0 + x1) * c; cy += (y0 + y1) * c
    if abs(a) < 1e-14:
        xs = [p[0] for p in ring]; ys = [p[1] for p in ring]
        return sum(xs) / len(xs), sum(ys) / len(ys), 0.0
    return cx / (3 * a), cy / (3 * a), abs(a) / 2

def point_in_ring(x, y, ring):
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]; xj, yj = ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside

def point_in_poly(x, y, poly):
    if not point_in_ring(x, y, poly[0]):
        return False
    return not any(point_in_ring(x, y, h) for h in poly[1:])

def bbox_of(poly):
    xs = [p[0] for p in poly[0]]; ys = [p[1] for p in poly[0]]
    return min(xs), min(ys), max(xs), max(ys)

def km(lat1, lon1, lat2, lon2):
    dx = (lon2 - lon1) * math.cos(math.radians((lat1 + lat2) / 2)) * 111.32
    dy = (lat2 - lat1) * 110.57
    return math.hypot(dx, dy)

# ---------------------------------------------------------------- lake polygons
shapes = collections.defaultdict(list)
poly_name = {}
for f in jload("lake_polygons.json")["features"]:
    wb = f["properties"]["WATERBODY_WBIC"]
    poly_name.setdefault(wb, f["properties"]["WATERBODY_ROW_NAME"])
    for poly in polys_of(f["geometry"]):
        rings = [round_ring(r) for r in poly]
        if rings[0] is None:
            continue
        shapes[wb].append([r for r in rings if r])

# ---------------------------------------------------------------- scraped DNR lake pages
pages = {}
for line in (RAW / "lake_pages.jsonl").open():
    r = json.loads(line)
    if r.get("ok"):
        pages[r["wbic"]] = r

LAKE_TYPE = {"SEEPAGE": "Seepage", "DRAINAGE": "Drainage", "SPRING": "Spring", "DRAINED": "Drained"}
FISH_KEY = {"Panfish": "panfish", "Largemouth Bass": "lmb", "Smallmouth Bass": "smb", "Northern Pike": "pike",
            "Walleye": "walleye", "Musky": "musky", "Trout": "trout", "Catfish": "catfish", "Sturgeon": "sturgeon"}
LEVEL = {"Present": 1, "Common": 2, "Abundant": 3}

# ---------------------------------------------------------------- fishery designations (join by WBIC)
def wbic_set(s):
    return {int(x) for x in re.findall(r"\d+", str(s or ""))}

def designation_map(files):
    m = collections.defaultdict(list)
    for fn in files:
        for rec in jload(fn):
            a = rec.get("attributes", rec)
            if a.get("ROI_STATUS_DESC") not in (None, "Confirmed"):
                continue
            for wb in wbic_set(a.get("WBIC")):
                m[wb].append((a.get("ROI_SUBTYPE_DESC") or "").strip())
    return m

musky_d = designation_map(["musky_areas.json", "musky_streams.json"])
walleye_d = designation_map(["walleye_waters.json"])
sturgeon_d = designation_map(["sturgeon_areas.json", "sturgeon_streams.json"])

def repro(desc):
    d = desc.lower()
    if "unk" in d: return "Stocked; natural reproduction unknown"
    if "plus" in d or "cat. 2" in d or "stocking plus" in d: return "Natural reproduction plus stocking"
    if "only" in d and "natural" in d: return "Self-sustaining (natural reproduction)"
    if "self-sustaining" in d or "cat. 1" in d or "naturally" in d: return "Self-sustaining (natural reproduction)"
    if "stock" in d: return "Maintained by stocking"
    return desc or "Designated water"

trout_ponds = {}
for f in jload("trout_spring_ponds.json"):
    p = f["properties"]
    for wb in wbic_set(p["WBIC"]):
        trout_ponds[wb] = p["TROUT_CLASS_CODE"]

# ---------------------------------------------------------------- invasive aquatic plants (join by WBIC)
INV_CODES = [("curly", "clp"), ("hybrid", "hwm"), ("eurasian", "ewm"), ("starry", "ssw"), ("frogbit", "efb"), ("hyacinth", "whc"),
             ("lettuce", "wlt"), ("floating heart", "yfh"), ("waternymph", "bwn"), ("java", "jwd"), ("brazilian", "bwd"),
             ("parrot", "pf"), ("hydrilla", "hyd")]
inv = collections.defaultdict(dict)   # wbic -> code -> [status, first_year]
for a in jload("invasive_plants.json"):
    name = (a.get("ROI_CODE_DESC") or "").lower()
    code = next((c for k, c in INV_CODES if k in name), None)
    if not code:
        continue
    st = "N" if "no longer" in (a.get("ROI_STATUS_DESC") or "").lower() else "V"
    yr = None
    if a.get("ROI_START_DATE"):
        yr = datetime.datetime.fromtimestamp(a["ROI_START_DATE"] / 1000, datetime.timezone.utc).year
    for wb in wbic_set(a.get("WBIC")):
        cur = inv[wb].get(code)
        if cur is None:
            inv[wb][code] = [st, yr]
        else:
            if st == "V": cur[0] = "V"            # any verified record wins over "no longer observed"
            if yr and (cur[1] is None or yr < cur[1]): cur[1] = yr

# ---------------------------------------------------------------- per-lake regulations (deduplicated into shared rule sets)
reg_sets, reg_index, lake_reg = [], {}, {}
if (RAW / "regs.jsonl").exists():
    for line in (RAW / "regs.jsonl").open():
        r = json.loads(line)
        if not r.get("ok") or not (r.get("r") or r.get("g")):
            continue
        key = json.dumps([r.get("g", []), r.get("r", [])], sort_keys=True)
        if key not in reg_index:
            reg_index[key] = len(reg_sets)
            reg_sets.append({"g": r.get("g", []), "r": r.get("r", [])})
        lake_reg[r["wbic"]] = reg_index[key]

# ---------------------------------------------------------------- satellite clarity (spatial join)
clar = []
for f in jload("clarity_polygons.json"):
    for poly in polys_of(f["geometry"]):
        b = bbox_of(poly)
        clar.append((b, poly, f["properties"]["SATELLITE_CLARITY_FEET"], f["properties"]["YEAR"], (b[2] - b[0]) * (b[3] - b[1])))
CELL = 0.05
grid = collections.defaultdict(list)
for i, (b, *_r) in enumerate(clar):
    for gx in range(int(b[0] / CELL), int(b[2] / CELL) + 1):
        for gy in range(int(b[1] / CELL), int(b[3] / CELL) + 1):
            grid[(gx, gy)].append(i)

def clarity_at(points):
    votes = collections.Counter()
    for x, y in points:
        best = None
        for i in grid.get((int(x / CELL), int(y / CELL)), []):
            b, poly, ft, yr, area = clar[i]
            if b[0] <= x <= b[2] and b[1] <= y <= b[3] and point_in_poly(x, y, poly):
                if best is None or area < clar[best][4]:
                    best = i
        if best is not None:
            votes[best] += 1
    if not votes:
        return None
    i = votes.most_common(1)[0][0]
    return round(clar[i][2], 1), int(clar[i][3]) if clar[i][3] else None

CONTOUR_TYPES = json.loads((RAW / "contour_types.json").read_text()) if (RAW / "contour_types.json").exists() else {}

# ---------------------------------------------------------------- build lake records
lakes = []
for wb in sorted(shapes):
    polys = shapes[wb]
    page = pages.get(wb, {})
    fa = page.get("facts", {})
    # centroid of the largest outer ring
    big = max(polys, key=lambda p: ring_centroid(p[0])[2])
    cx, cy, _a = ring_centroid(big[0])
    xs = [p[0] for pl in polys for p in pl[0]]; ys = [p[1] for pl in polys for p in pl[0]]
    bbox = (min(xs) - .01, min(ys) - .01, max(xs) + .01, max(ys) + .01)
    lat, lng = cy, cx
    if fa.get("latlon"):
        try:
            la, lo = [float(v) for v in fa["latlon"].split(",")]
            if bbox[0] <= lo <= bbox[2] and bbox[1] <= la <= bbox[3]:
                lat, lng = la, lo
        except ValueError:
            pass
    rec = {"id": wb, "n": fa.get("name") or poly_name.get(wb) or "Unnamed", "la": round(lat, 5), "lo": round(lng, 5)}
    if fa.get("county"): rec["c"] = fa["county"]
    if fa.get("region"): rec["rg"] = fa["region"]
    if num(fa.get("area")) is not None: rec["a"] = int(round(num(fa["area"])))
    if num(fa.get("max_depth")) is not None: rec["d"] = int(round(num(fa["max_depth"])))
    if num(fa.get("mean_depth")) is not None: rec["md"] = int(round(num(fa["mean_depth"])))
    if fa.get("lake_type"): rec["t"] = LAKE_TYPE.get(fa["lake_type"], fa["lake_type"].title())
    if fa.get("wb_type"): rec["w"] = fa["wb_type"].lower()
    if fa.get("bottom"):
        bt = {k: int(v) for v, k in re.findall(r"(\d+)%\s*(\w+)", fa["bottom"])}
        if bt: rec["b"] = bt
    fish = {}
    for x in page.get("fish", []):
        k = FISH_KEY.get(x["species"])
        if k: fish[k] = LEVEL.get(x["abundance"], 1)
    desig = {}
    if wb in musky_d:
        desig["musky"] = repro(musky_d[wb][0]); fish.setdefault("musky", 1)
    if wb in walleye_d:
        desig["walleye"] = repro(walleye_d[wb][0]); fish.setdefault("walleye", 1)
    if wb in sturgeon_d:
        desig["sturgeon"] = repro(sturgeon_d[wb][0]); fish.setdefault("sturgeon", 1)
    if wb in trout_ponds:
        rec["tc"] = trout_ponds[wb]; fish.setdefault("trout", 1)
    if fish: rec["f"] = fish
    if desig: rec["ds"] = desig
    # satellite clarity: centroid, DNR point, and vertices pulled toward the centroid (handles odd shapes)
    ring = big[0]; step = max(1, len(ring) // 6)
    pts = [(cx, cy), (lng, lat)] + [(cx + (x - cx) * .85, cy + (y - cy) * .85) for x, y in ring[::step][:6]]
    cl = clarity_at(pts)
    if cl: rec["cl"], rec["cly"] = cl
    if wb in inv:
        rec["iv"] = [[c, v[0], v[1]] for c, v in sorted(inv[wb].items())]
    if wb in lake_reg: rec["rs"] = lake_reg[wb]
    if page.get("parks"): rec["pk"] = page["parks"]
    if page.get("contour_url"):
        rec["ct"] = page["contour_url"]
        t = CONTOUR_TYPES.get(page["contour_url"])      # from scripts/classify_contours.py
        if t:
            if t["type"].startswith("image/"): rec["ctt"] = "i"                  # show with <img> (works even if sent as attachment)
            elif t["type"] == "application/pdf" and not t.get("attach"): pass    # inline PDF: frame it (default)
            else: rec["ctt"] = "d"                                                # download-only: can't be embedded
    if page.get("regs_url"): rec["rg_url"] = page["regs_url"]
    lakes.append(rec)

# ---------------------------------------------------------------- boat access / shore fishing
def norm(s):
    return re.sub(r"[^a-z0-9 ]", "", (s or "").lower()).strip()

by_name = collections.defaultdict(list)
for r in lakes:
    by_name[norm(r["n"])].append(r)

boat = []
for a in jload("boat_access.json"):
    if not a.get("LL_LAT_DD_AMT") or not a.get("LL_LONG_DD_AMT") or a.get("ABANDON_FLAG") == "Yes":
        continue
    t = (a.get("LANDING_TYPE_CODE") or "UNKNOWN").upper()
    item = {"n": a.get("LMS_BOAT_LANDING_NAME") or "Boat access", "la": round(a["LL_LAT_DD_AMT"], 5), "lo": round(a["LL_LONG_DD_AMT"], 5),
            "t": t, "w": a.get("WATERBODY_NAME_TEXT") or "", "c": a.get("COUNTY_NAME_TEXT") or ""}
    if a.get("RAMP_TYPE_CODE"): item["r"] = a["RAMP_TYPE_CODE"]
    if a.get("ADA_ACCESSIBLE_FEATURE_CODE"): item["ada"] = a["ADA_ACCESSIBLE_FEATURE_CODE"]
    if a.get("OWNERSHIP_MANAGER_NAME_TEXT"): item["o"] = a["OWNERSHIP_MANAGER_NAME_TEXT"]
    if a.get("OWNERSHIP_MANAGER_PHONE_TEXT"): item["ph"] = a["OWNERSHIP_MANAGER_PHONE_TEXT"]
    boat.append(item)
    cands = by_name.get(norm(item["w"]), [])
    cands = [(km(item["la"], item["lo"], r["la"], r["lo"]), r) for r in cands]
    cands = [c for c in cands if c[0] < 30]
    if cands:
        r = min(cands, key=lambda c: c[0])[1]
        r.setdefault("ld", []).append([item["n"], t, item.get("r", "")])
shore = []
for a in jload("shore_fishing.json"):
    if not a.get("LL_LAT_DD_AMT"):
        continue
    shore.append({"n": (a.get("FACILITY_NAME_TEXT") or "").title(), "la": round(a["LL_LAT_DD_AMT"], 5), "lo": round(a["LL_LONG_DD_AMT"], 5),
                  "w": (a.get("WATERBODY_NAME_TEXT") or "").title(), "c": (a.get("COUNTY_NAME_TEXT") or "").title(),
                  "u": a.get("MORE_INFO_URL") or ""})

# ---------------------------------------------------------------- trout streams (merge segments per stream+class)
groups = {}
for f in jload("trout_streams.json"):
    p = f["properties"]
    code = {"CLASS I": 1, "CLASS II": 2, "CLASS III": 3}.get(p["TROUT_CLASS_CODE"])
    if not code:
        continue
    key = (p["WBIC"], p["OFFICIAL_NAME"] or p["LOCAL_NAME"] or "Unnamed stream", code)
    g = groups.setdefault(key, {"mi": 0.0, "lines": []})
    g["mi"] += p["WATER_TYPE_SIZE_AMT"] or 0
    geom = f["geometry"]
    for line in ([geom["coordinates"]] if geom["type"] == "LineString" else geom["coordinates"]):
        pts = []
        for x, y in line:
            q = [round(x, 4), round(y, 4)]
            if not pts or q != pts[-1]:
                pts.append(q)
        if len(pts) >= 2:
            g["lines"].append(pts)
trout = {"type": "FeatureCollection", "features": [
    {"type": "Feature", "properties": {"n": k[1], "k": k[2], "mi": round(g["mi"], 1), "wb": k[0]},
     "geometry": {"type": "MultiLineString", "coordinates": g["lines"]}} for k, g in groups.items() if g["lines"]]}

# ---------------------------------------------------------------- trout public-fishing easements
def year_of(ms):
    return datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc).year if ms else None
def small(g, nd=5):
    def r(c): return [round(c[0], nd), round(c[1], nd)] if isinstance(c[0], (int, float)) else [r(x) for x in c]
    return {"type": g["type"], "coordinates": r(g["coordinates"])}
easements = []
for f in jload("trout_easements.json"):          # landowner (grantor) names are intentionally NOT included
    p = f["properties"]
    easements.append({"type": "Feature", "geometry": small(f["geometry"]), "properties": {
        "n": (p.get("STREAM_NAM") or "").strip(), "co": p.get("COUNTY") or "", "ex": year_of(p.get("EXPIREDATE")), "ac": round(p.get("EASEMENTAC") or 0, 1)}})

# ---------------------------------------------------------------- write
def write_js(name, var, obj):
    s = json.dumps(obj, separators=(",", ":"), ensure_ascii=False)
    (OUT / name).write_text("window.%s=%s;\n" % (var, s))
    print("%-18s %7.2f MB" % (name, len(s) / 1e6))

write_js("lakes_meta.js", "WI_LAKES", lakes)
write_js("lake_shapes.js", "WI_SHAPES", {str(k): v for k, v in shapes.items()})
write_js("trout_streams.js", "WI_TROUT", trout)
write_js("access.js", "WI_ACCESS", {"boat": boat, "shore": shore})
write_js("trout_access.js", "WI_TACCESS", {"easements": {"type": "FeatureCollection", "features": easements}})
write_js("regs.js", "WI_REGS", reg_sets)
write_js("build_info.js", "WI_BUILD", {"built": datetime.date.today().isoformat(), "lakes": len(lakes),
         "trout_streams": len(trout["features"]), "boat": len(boat), "shore": len(shore)})

# quick coverage report
def pct(k): return "%d%%" % (100 * sum(1 for r in lakes if k in r) / len(lakes))
print("lakes", len(lakes), "| area", pct("a"), "| max depth", pct("d"), "| fish", pct("f"), "| clarity", pct("cl"),
      "| invasive plants", pct("iv"), "| regs", pct("rs"), "| landings", pct("ld"), "| regs", pct("rg_url"), "| trout streams", len(trout["features"]))
