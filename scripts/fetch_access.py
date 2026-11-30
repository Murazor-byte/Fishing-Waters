"""Download DNR public boat access sites and shore fishing sites."""
import json, sys, time, urllib.parse, urllib.request, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent / "data/raw"
B = "https://dnrmaps.wi.gov/arcgis2/rest/services/PR_Recreation/PR_Boat_Access_Shore_Fishing_WTM_Ext/MapServer/%d/query"

def pull(layer, name, where="1=1"):
    feats, off = [], 0
    while True:
        p = {"f": "json", "where": where, "outFields": "*", "returnGeometry": "false", "resultOffset": off, "resultRecordCount": 1000, "orderByFields": "OBJECTID"}
        for a in range(4):
            try:
                with urllib.request.urlopen(urllib.request.Request(B % layer + "?" + urllib.parse.urlencode(p), headers={"User-Agent": "wi-fishing-map-hobby/0.1"}), timeout=60) as r:
                    d = json.load(r); break
            except Exception as e:
                print("retry", e, file=sys.stderr); time.sleep(3)
        else: raise SystemExit("failed")
        f = [x["attributes"] for x in d.get("features", [])]; feats += f
        if len(f) < 1000: break
        off += len(f)
    (ROOT / (name + ".json")).write_text(json.dumps(feats)); print(name, len(feats))

pull(2, "boat_access")
pull(1, "shore_fishing")
