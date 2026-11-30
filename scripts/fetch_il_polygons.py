"""Illinois lake outlines: USGS NHD large-scale waterbodies (named, >= ~10 acres) + IDNR surveyed-lake depth polygons."""
import json, pathlib, urllib.parse, urllib.request
RAW = pathlib.Path(__file__).resolve().parent.parent / "data" / "raw"; RAW.mkdir(parents=True, exist_ok=True)
def q(url, **p):
    p.setdefault("f", "json")
    return json.load(urllib.request.urlopen(url + "?" + urllib.parse.urlencode(p), timeout=120))
NHD = "https://hydro.nationalmap.gov/arcgis/rest/services/nhd/MapServer/12/query"
ENV = json.dumps({"xmin": -91.6, "ymin": 36.9, "xmax": -87.4, "ymax": 42.55, "spatialReference": {"wkid": 4326}})
ids = q(NHD, where="GNIS_NAME IS NOT NULL AND AREASQKM > 0.04", geometry=ENV, geometryType="esriGeometryEnvelope", inSR=4326, spatialRel="esriSpatialRelIntersects", returnIdsOnly="true")["objectIds"]
print(len(ids), "NHD ids"); feats = []
for i in range(0, len(ids), 200):
    chunk = ids[i:i+200]
    r = q(NHD, objectIds=",".join(map(str, chunk)), outFields="GNIS_NAME,FTYPE,AREASQKM,PERMANENT_IDENTIFIER", outSR=4326, returnGeometry="true", geometryPrecision=5, maxAllowableOffset=0.0001, f="geojson")
    feats += r["features"]; print(len(feats), flush=True)
json.dump(feats, open(RAW / "il_nhd.json", "w"))
D = "https://maps.dnr.illinois.gov/geoservices/rest/services/WaterResources/LakeDepthAndCapacity/MapServer/1/query"
r = q(D, where="1=1", outFields="*", outSR=4326, returnGeometry="true", geometryPrecision=5, f="geojson")
json.dump(r["features"], open(RAW / "il_depth.json", "w")); print(len(r["features"]), "IDNR surveyed lakes")
C = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/State_County/MapServer/11/query"
r = q(C, where="STATE='17'", outFields="BASENAME", outSR=4326, returnGeometry="true", geometryPrecision=3, maxAllowableOffset=0.002, f="geojson")
json.dump(r["features"], open(RAW / "il_counties.json", "w")); print(len(r["features"]), "Illinois counties")
