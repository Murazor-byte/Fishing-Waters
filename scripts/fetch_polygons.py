"""Download named lake/pond/flowage polygons from the WI DNR 24K hydrography layer."""
import json, sys, time, urllib.parse, urllib.request, pathlib

BASE = "https://dnrmaps.wi.gov/arcgis/rest/services/WT_SWDV/WY_INLAND_WATER_RESOURCES/MapServer/3/query"
OUT = pathlib.Path(__file__).resolve().parent.parent / "data/raw/lake_polygons.json"
# 706 lake/pond, 701 reservoir/flowage, 707, 710, 704, 703, 702, 705 other open-water types
WHERE = ("WATERBODY_ROW_NAME <> 'Unnamed' AND WATERBODY_WBIC > 0 "
         "AND HYDROTYPE IN (701,702,703,704,705,706,707,710)")

def get(offset):
    params = {"f": "geojson", "where": WHERE, "outFields": "WATERBODY_ROW_NAME,WATERBODY_WBIC,HYDROTYPE",
              "outSR": 4326, "maxAllowableOffset": 0.0001, "geometryPrecision": 5,
              "resultOffset": offset, "resultRecordCount": 1000, "orderByFields": "OBJECTID"}
    url = BASE + "?" + urllib.parse.urlencode(params)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "wi-fishing-map-hobby/0.1"}), timeout=120) as r:
                return json.load(r)
        except Exception as e:
            print("retry", offset, e, file=sys.stderr); time.sleep(3 * (attempt + 1))
    raise SystemExit("failed at offset %d" % offset)

feats, off = [], 0
while True:
    d = get(off)
    f = d.get("features", [])
    feats += f
    print(off, len(f), flush=True)
    if not f or (len(f) < 1000 and not d.get("exceededTransferLimit")): break
    off += len(f)
OUT.write_text(json.dumps({"type": "FeatureCollection", "features": feats}))
print("saved", len(feats), "->", OUT)
