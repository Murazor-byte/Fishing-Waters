"""For iFish waters that fall outside the named NHD outlines, look up any NHD waterbody polygon at the iFish point (<= ~250 m, more for big lakes)."""
import json, pathlib, urllib.parse, urllib.request
RAW = pathlib.Path(__file__).resolve().parent.parent / "data" / "raw"
NHD = "https://hydro.nationalmap.gov/arcgis/rest/services/nhd/MapServer/12/query"
out = {}
for l in (RAW / "il_ifish.jsonl").open():
    w = json.loads(l)
    if "la" not in w: continue
    p = dict(f="geojson", geometry=f"{w['lo']},{w['la']}", geometryType="esriGeometryPoint", inSR=4326, spatialRel="esriSpatialRelIntersects", distance=round(min(5000, max(250, 0.5 * (max(w.get("acres") or 0, 1) * 4047) ** 0.5))), units="esriSRUnit_Meter",
             outFields="GNIS_NAME,FTYPE,AREASQKM", outSR=4326, returnGeometry="true", geometryPrecision=5, maxAllowableOffset=0.0001)
    try: fs = json.load(urllib.request.urlopen("https://hydro.nationalmap.gov/arcgis/rest/services/nhd/MapServer/12/query?" + urllib.parse.urlencode(p), timeout=60)).get("features", [])
    except Exception as e: fs = []
    fs = [f for f in fs if f["properties"].get("FTYPE") in (390, 436)]   # lake/pond, reservoir
    if fs: out[w["guid"]] = fs
print(len(out), "iFish waters with a nearby NHD waterbody")
json.dump(out, open(RAW / "il_nhd_extra.json", "w"))
