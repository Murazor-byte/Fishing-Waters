"""Download trout-stream public access easements (non-DNR) (with geometry)."""
import json, sys, time, urllib.parse, urllib.request, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent / "data/raw"
B = "https://dnrmaps.wi.gov/arcgis/rest/services/FM_Trout/%s/MapServer/%d/query"
def pull(svc, layer, fields, name, offset_simplify=0.0001):
    feats, off = [], 0
    while True:
        p = {"f": "geojson", "where": "1=1", "outFields": fields, "outSR": 4326, "maxAllowableOffset": offset_simplify, "geometryPrecision": 5,
             "resultOffset": off, "resultRecordCount": 500, "orderByFields": "OBJECTID"}
        for a in range(4):
            try:
                with urllib.request.urlopen(urllib.request.Request(B % (svc, layer) + "?" + urllib.parse.urlencode(p), headers={"User-Agent": "wi-fishing-map-hobby/0.1"}), timeout=120) as r:
                    d = json.load(r); break
            except Exception as e:
                print("retry", e, file=sys.stderr); time.sleep(3)
        else: raise SystemExit("failed")
        f = d.get("features", []); feats += f
        if len(f) < 500 and not d.get("exceededTransferLimit"): break
        off += len(f)
    (ROOT / (name + ".json")).write_text(json.dumps(feats)); print(name, len(feats))
pull("FM_TROUT_NONDNR_EASEMENTS_WTM_Ext", 0, "STREAM_NAM,GRANTOR,ESTABLISHM,EXPIREDATE,COUNTY,EASEMENTAC", "trout_easements")
