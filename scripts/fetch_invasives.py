"""Download DNR invasive aquatic plant records (attributes only, all species, verified + no-longer-observed)."""
import json, sys, time, urllib.parse, urllib.request, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent / "data/raw"
B = "https://dnrmaps.wi.gov/arcgis/rest/services/WY_Lakes_AIS/WY_INVASIVE_AQUATIC_PLANT_LOCATIONS/MapServer"

def get(url, params):
    for a in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url + "?" + urllib.parse.urlencode(params), headers={"User-Agent": "wi-fishing-map-hobby/0.1"}), timeout=90) as r:
                return json.load(r)
        except Exception as e:
            print("retry", e, file=sys.stderr); time.sleep(3 * (a + 1))
    raise SystemExit("failed " + url)

svc = get(B, {"f": "json"})
# leaf layers = those that are not group layers (they carry geometry)
leaves = [l for l in svc["layers"] if get("%s/%d" % (B, l["id"]), {"f": "json"}).get("geometryType")]
print(len(leaves), "leaf layers")
rows = []
for l in leaves:
    off = 0
    while True:
        d = get("%s/%d/query" % (B, l["id"]), {"f": "json", "where": "1=1", "outFields": "ROI_CODE_DESC,ROI_START_DATE,ROI_STATUS_DESC,ROI_SHORT_NAME,WBIC",
                                               "returnGeometry": "false", "resultOffset": off, "resultRecordCount": 1000, "orderByFields": "OBJECTID"})
        f = [x["attributes"] for x in d.get("features", [])]
        for a in f: a["_layer"] = l["name"]
        rows += f
        if len(f) < 1000: break
        off += len(f)
    print(l["id"], l["name"], len(rows), flush=True)
(ROOT / "invasive_plants.json").write_text(json.dumps(rows))
print("saved", len(rows))
