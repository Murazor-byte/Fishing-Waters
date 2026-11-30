"""Build Illinois data -> data/il/*.js (same globals as Wisconsin so index.html is state-agnostic).
Sources: USGS NHD outlines (named lakes >=10 ac), IDNR iFish pages (fish outlook, acres, coords, depth maps),
IDNR LakeDepthAndCapacity (44 surveyed lakes), Census counties.   Run: python3 -I scripts/build_il.py"""
import json, math, pathlib, re, zlib, datetime, collections
ROOT = pathlib.Path(__file__).resolve().parent.parent; RAW = ROOT / "data/raw"; OUT = ROOT / "data/il"; OUT.mkdir(exist_ok=True)
jl = lambda n: json.loads((RAW / n).read_text())

def polys_of(g):
    return [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"] if g["type"] == "MultiPolygon" else []
def rnd(ring, nd=5):
    out = []
    for x, y in ring:
        p = [round(x, nd), round(y, nd)]
        if not out or p != out[-1]: out.append(p)
    if len(out) > 1 and out[0] != out[-1]: out.append(out[0])
    return out if len(out) >= 4 else None
def ring_c(ring):
    a = cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(ring, ring[1:]):
        c = x0 * y1 - x1 * y0; a += c; cx += (x0 + x1) * c; cy += (y0 + y1) * c
    if abs(a) < 1e-14: return sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring), 0.0
    return cx / (3 * a), cy / (3 * a), abs(a) / 2
def in_ring(x, y, ring):
    ins = False; j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]; xj, yj = ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi: ins = not ins
        j = i
    return ins
def in_poly(x, y, poly):
    return in_ring(x, y, poly[0]) and not any(in_ring(x, y, h) for h in poly[1:])
def bbox(polys):
    xs = [p[0] for pl in polys for p in pl[0]]; ys = [p[1] for pl in polys for p in pl[0]]
    return min(xs), min(ys), max(xs), max(ys)
def inside(x, y, polys, bb):
    return bb[0] <= x <= bb[2] and bb[1] <= y <= bb[3] and any(in_poly(x, y, pl) for pl in polys)
def hav_km(la1, lo1, la2, lo2):
    p = math.pi / 180; a = math.sin((la2 - la1) * p / 2) ** 2 + math.cos(la1 * p) * math.cos(la2 * p) * math.sin((lo2 - lo1) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(a))
norm = lambda s: re.sub(r"\b(lake|pond|reservoir|the|fwa|fpdcc|fvpd|sfwa|state park)\b|[^a-z0-9 ]", " ", re.sub(r" - [A-Z0-9]+$", "", s or "").lower()).split()
def hid(s): return 10_000_000 + zlib.crc32(s.encode()) % 8_000_000   # stable numeric id (WI WBICs are < 10M)

# ---------------------------------------------------------------- load
nhd, ifs, dep, cnt = jl("il_nhd.json"), [json.loads(l) for l in (RAW / "il_ifish.jsonl").open() if l.strip()], jl("il_depth.json"), jl("il_counties.json")
counties = [(f["properties"]["BASENAME"], polys_of(f["geometry"]), bbox(polys_of(f["geometry"]))) for f in cnt]
def county_of(x, y):
    for n, pl, bb in counties:
        if inside(x, y, pl, bb): return n
depths = [(polys_of(f["geometry"]), bbox(polys_of(f["geometry"])), f["properties"]) for f in dep]

# ---------------------------------------------------------------- iFish parsing
RATE = {"poor": 1, "developing": 1, "improving": 1, "fair": 2, "average": 2, "good": 3, "very good": 3, "excellent": 3}
def fish_key(n):
    n = n.lower()
    if "largemouth" in n: return "lmb"
    if "smallmouth" in n: return "smb"
    if "northern pike" in n: return "pike"
    if "muskellunge" in n or "musky" in n: return "musky"
    if "saugeye" in n: return "saugeye"
    if n.startswith("walleye") or n == "sauger": return "walleye"
    if "trout" in n: return "trout"
    if "wiper" in n or "white bass" in n or "striped bass" in n or "yellow bass" in n: return "wbass"
    if "catfish" in n: return "catfish"
    if any(w in n for w in ("bluegill", "crappie", "sunfish", "perch", "pumpkinseed")): return "panfish"
    if "bullhead" in n: return "bullhead"
def parse_depth(d):
    mx = re.search(r"maximum depth (?:of|or|is|was)(?: about| approximately)? ([\d.]+) f", d) or re.search(r"max(?:imum)? depth (?:of |is )?([\d.]+)", d)
    av = re.search(r"(?:average|mean) depth (?:of|or|is|was)(?: about)? ([\d.]+) f", d)
    return (float(mx.group(1)) if mx else None, float(av.group(1)) if av else None)

# ---------------------------------------------------------------- NHD records
recs, shapes = [], {}
byname = collections.defaultdict(list)
for f in nhd:
    polys = [[r for r in (rnd(r) for r in pl) if r] for pl in polys_of(f["geometry"])]
    polys = [pl for pl in polys if pl]
    if not polys: continue
    p = f["properties"]; big = max(polys, key=lambda pl: ring_c(pl[0])[2]); cx, cy, _ = ring_c(big[0])
    if (p.get("AREASQKM") or 0) > 800: continue   # Lake Michigan: not a fishable "lake" dot
    p["GNIS_NAME"] = re.sub(r"^(.+), (Lake|Pond|Reservoir)$", r"\2 \1", p["GNIS_NAME"])   # GNIS inverts some names
    co = county_of(cx, cy)
    if not co: continue          # the request envelope also caught lakes in neighbouring states
    pid = p.get("PERMANENT_IDENTIFIER") or str(f["id"] if "id" in f else p.get("GNIS_NAME"))
    r = {"id": hid("nhd" + pid), "n": p["GNIS_NAME"], "la": round(cy, 5), "lo": round(cx, 5), "a": round((p.get("AREASQKM") or 0) * 247.105),
         "w": "lake", "c": co, "_poly": polys, "_bb": bbox(polys), "_ft": p.get("FTYPE")}
    if r["_ft"] == 436: r["t"] = "Reservoir"
    recs.append(r); byname[tuple(norm(r["n"]))].append(r)
print(len(recs), "NHD lakes")

# ---------------------------------------------------------------- merge iFish
used, extra = set(), []
cands = collections.defaultdict(list)
for w in ifs:
    if "la" not in w: extra.append(w); continue
    hit = [r for r in recs if inside(w["lo"], w["la"], r["_poly"], r["_bb"])]
    if not hit:   # point just off the outline: same name within 3 km
        hit = [r for r in recs if norm(r["n"]) == norm(w["name"]) and hav_km(r["la"], r["lo"], w["la"], w["lo"]) < max(3, 2 * math.sqrt((r["a"] or 0) * 0.004047))]
    if hit:
        hit.sort(key=lambda r: (-len(set(norm(r["n"])) & set(norm(w["name"]))), abs(math.log((r["a"] or 1) / (w["acres"] or 1)))))
        cands[id(hit[0])].append((w, hit[0]))
    else: extra.append(w)
matched = 0
for k, lst in cands.items():
    r = lst[0][1]
    lst.sort(key=lambda t: (-len(set(norm(r["n"])) & set(norm(t[0]["name"]))), -(t[0]["acres"] or 0)))
    r["_w"] = lst[0][0]; matched += 1; used.add(lst[0][0]["guid"])
    extra += [t[0] for t in lst[1:]]
print(matched, "iFish waters matched to outlines;", len(extra), "kept as points")
extra_nhd = jl("il_nhd_extra.json") if (RAW / "il_nhd_extra.json").exists() else {}
named = [(r["_poly"], r["_bb"]) for r in recs]
def pick_outline(w):
    """NHD polygon at an iFish point that is not already one of the named lakes on the map."""
    best = None
    for f in extra_nhd.get(w["guid"], []):
        polys = [[q for q in (rnd(q) for q in pl) if q] for pl in polys_of(f["geometry"])]; polys = [pl for pl in polys if pl]
        if not polys: continue
        ac = (f["properties"].get("AREASQKM") or 0) * 247.105
        if w["acres"] and ac and not (0.33 <= ac / w["acres"] <= 3): continue   # a neighbour, not this water
        bb = bbox(polys); cx, cy, _ = ring_c(max(polys, key=lambda pl: ring_c(pl[0])[2])[0])
        if any(inside(cx, cy, np_, nb) for np_, nb in named): continue
        hit = inside(w["lo"], w["la"], polys, bb)
        d = 0 if hit else hav_km(cy, cx, w["la"], w["lo"])
        if best is None or d < best[0]: best = (d, polys, bb)
    return best
gained = 0
for w in extra:
    o = pick_outline(w) if "la" in w else None
    if o: gained += 1
    recs.append({"id": hid("ifish" + w["guid"]), "n": w["name"], "la": round(w.get("la", 40), 5), "lo": round(w.get("lo", -89), 5), "a": round(w["acres"]) if w["acres"] else None,
                 "w": "lake", "_w": w, "_poly": o[1] if o else None, "_bb": o[2] if o else None})
print(gained, "of", len(extra), "point-only iFish waters got an outline")

# ---------------------------------------------------------------- finish records
out, ids = [], set()
for r in recs:
    w = r.pop("_w", None); poly = r.pop("_poly", None); bb = r.pop("_bb", None); ft = r.pop("_ft", None)
    if r["id"] in ids: r["id"] += 1
    ids.add(r["id"])
    if w:
        r["n"] = re.sub(r"^(.+), (Lake|Pond|Reservoir)$", r"\2 \1", re.sub(r" - [A-Z0-9]{2,8}$", "", w["name"])) if w["name"] else r["n"]
        if w["acres"]: r["a"] = round(w["acres"])
        if w.get("county"): r["c"] = w["county"]
        mx, av = parse_depth(w.get("desc", ""))
        if mx: r["d"] = round(mx)
        if av: r["md"] = round(av)
        f = {}; fo = []
        for nme, rate, note in w["outlook"]:
            fo.append([nme, rate, note]); k = fish_key(nme); v = RATE.get(rate.lower(), 1)
            if k: f[k] = max(f.get(k, 0), v)
        if f: r["f"] = f
        if fo: r["fo"] = fo
        am = w.get("amen", {})
        if am.get("Boat Ramps", "").lower().startswith("yes"): r["ld"] = [["Boat ramp (listed by IDNR iFish)", "RAMP", ""]]
        if am.get("Zebra Mussels", "").lower().startswith("yes"): r["zm"] = 1
        if am.get("Trout Stocking", "").lower().startswith("yes"): r["ts"] = 1
        if am.get("Family Friendly", "").lower().startswith("yes"): r["ff"] = 1
        if w.get("regs"): r["rt"] = w["regs"][:700]
        if w.get("hist"): r["hx"] = w["hist"]
        if w.get("depthmap"): r["ct"] = w["depthmap"][0]; r["ctt"] = "i"
        r["ig"] = w["guid"]
    else:
        r["lim"] = 1
    if not r.get("c"): r["c"] = county_of(r["lo"], r["la"]) or None
    if not r["c"]: r.pop("c")
    for polys, b, p in depths:   # IDNR surveyed-lake depth polygons
        if "d" not in r and (inside(r["lo"], r["la"], polys, b)):
            if p.get("max_dpth"): r["d"] = round(p["max_dpth"])
            if p.get("mean_dpth"): r["md"] = round(p["mean_dpth"])
    if not r.get("fo") and "d" not in r: r["lim"] = 1
    if poly: shapes[str(r["id"])] = poly
    out.append({k: v for k, v in r.items() if v is not None})
out.sort(key=lambda r: -(r.get("a") or 0))

def write_js(name, var, obj):
    (OUT / name).write_text("window.%s=%s;\n" % (var, json.dumps(obj, separators=(",", ":"), ensure_ascii=False)))
write_js("lakes_meta.js", "WI_LAKES", out)
write_js("lake_shapes.js", "WI_SHAPES", shapes)
write_js("trout_streams.js", "WI_TROUT", {"type": "FeatureCollection", "features": []})
write_js("access.js", "WI_ACCESS", {"boat": [], "shore": []})
write_js("trout_access.js", "WI_TACCESS", {"type": "FeatureCollection", "features": []})
write_js("regs.js", "WI_REGS", [])
cov = lambda k: round(100 * sum(1 for r in out if k in r) / len(out))
write_js("build_info.js", "WI_BUILD", {"built": datetime.date.today().isoformat(), "lakes": len(out), "trout_streams": 0, "boat": sum(1 for r in out if r.get("ld")), "shore": 0,
          "detailed": sum(1 for r in out if r.get("fo"))})
print(len(out), "lakes |", "with fish", cov("f"), "% | depth", cov("d"), "% | county", cov("c"), "% | ramp", cov("ld"), "% | contour map", cov("ct"), "% | limited data", cov("lim"), "%")
