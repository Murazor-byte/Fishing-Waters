"""Download DNR fishery designations (musky/walleye/sturgeon: attributes only) and trout streams (with geometry)."""
import json, sys, time, urllib.parse, urllib.request, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent / "data/raw"
FW = "https://dnrmaps.wi.gov/arcgis/rest/services/WT_SWDV/WY_FISHERIES_WATERS/MapServer/%d/query"

def get(url, params):
    full = url + "?" + urllib.parse.urlencode(params)
    for a in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(full, headers={"User-Agent": "wi-fishing-map-hobby/0.1"}), timeout=120) as r:
                return json.load(r)
        except Exception as e:
            print("retry", e, file=sys.stderr); time.sleep(3 * (a + 1))
    raise SystemExit("failed " + url)

def pull(layer, fields, geometry, name):
    feats, off = [], 0
    while True:
        p = {"f": "geojson" if geometry else "json", "where": "1=1", "outFields": fields,
             "returnGeometry": str(geometry).lower(), "resultOffset": off, "resultRecordCount": 1000, "orderByFields": "OBJECTID"}
        if geometry: p.update({"outSR": 4326, "maxAllowableOffset": 0.0002, "geometryPrecision": 5})
        d = get(FW % layer, p)
        f = d.get("features", [])
        feats += f
        if len(f) < 1000: break
        off += len(f)
    (ROOT / (name + ".json")).write_text(json.dumps(feats))
    print(name, len(feats), flush=True)

attr = "ROI_SHORT_NAME,WBIC,ROI_STATUS_DESC,ROI_SUBTYPE_DESC,ROI_CODE_DESC"
pull(2, attr, False, "musky_areas")
pull(1, attr, False, "musky_streams")
pull(7, attr, False, "walleye_waters")
pull(5, attr, False, "sturgeon_areas")
pull(4, attr, False, "sturgeon_streams")
tattr = "OFFICIAL_NAME,LOCAL_NAME,WATER_TYPE,START_MILE_NO,END_MILE_NO,WATER_TYPE_SIZE_AMT,TROUT_CLASS_CODE,WBIC,CLASSIFICATION,CLASSIFICATION_STATUS,MEASUREMENT_UNIT"
pull(9, tattr, True, "trout_streams")
pull(10, tattr, True, "trout_spring_ponds")
