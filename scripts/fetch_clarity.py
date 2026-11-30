"""Download Landsat-derived lake-average water clarity polygons (feet of Secchi-equivalent clarity)."""
import json, sys, time, urllib.parse, urllib.request, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent / "data/raw"
URL = "https://dnrmaps.wi.gov/arcgis/rest/services/WY_Lakes_AIS/WY_LAKE_SATELLITE_WATER_CLARITY_RESULTS/MapServer/9/query"
feats, off = [], 0
while True:
    p = {"f": "geojson", "where": "1=1", "outFields": "AREA_SEQ_NO,SATELLITE_CLARITY_FEET,YEAR", "outSR": 4326,
         "maxAllowableOffset": 0.0003, "geometryPrecision": 5, "resultOffset": off, "resultRecordCount": 1000, "orderByFields": "OBJECTID"}
    for a in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(URL + "?" + urllib.parse.urlencode(p), headers={"User-Agent": "wi-fishing-map-hobby/0.1"}), timeout=120) as r:
                d = json.load(r); break
        except Exception as e:
            print("retry", e, file=sys.stderr); time.sleep(3 * (a + 1))
    else: raise SystemExit("failed")
    f = d.get("features", []); feats += f; print(off, len(f), flush=True)
    if len(f) < 1000: break
    off += len(f)
(ROOT / "clarity_polygons.json").write_text(json.dumps(feats))
print("saved", len(feats))
