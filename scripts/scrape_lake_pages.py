"""Scrape DNR lake pages (Overview + Facts) for every WBIC in lake_polygons.json.
Resumable: results append to data/raw/lake_pages.jsonl; already-done WBICs are skipped.
Polite: few workers + small delay. Usage: scrape_lake_pages.py [limit]"""
import json, re, sys, time, html, pathlib, threading, urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parent.parent
POLY = ROOT / "data/raw/lake_polygons.json"
OUT = ROOT / "data/raw/lake_pages.jsonl"
URL = "https://apps.dnr.wi.gov/lakes/lakepages/LakeDetail.aspx?wbic=%d"
WORKERS, DELAY = 4, 0.15
lock = threading.Lock()

def fetch(url):
    for a in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "wi-fishing-map-hobby/0.1"})
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception as e:
            time.sleep(2 * (a + 1))
    return None

def text(h):
    h = re.sub(r"<script.*?</script>|<style.*?</style>", "", h, flags=re.S)
    h = re.sub(r"<[^>]+>", "|", h)
    h = html.unescape(h)
    return re.sub(r"(\|\s*)+", "|", re.sub(r"\s+", " ", h))

def parse_facts(h):
    body = h[h.find("<!-- /navbar -->"):]
    t = text(body)
    out = {}
    labels = {"Area": "area", "Maximum Depth": "max_depth", "Mean Depth": "mean_depth", "Bottom": "bottom",
              "Waterbody Type": "wb_type", "Hydrologic Lake Type": "lake_type", "County": "county",
              "Region": "region", "Latitude, Longitude": "latlon", "Name": "name"}
    for lab, key in labels.items():
        m = re.search(r"\|\s*%s\s*\|([^|]*)" % re.escape(lab), t)
        if m:
            v = m.group(1).strip()
            if v and v not in labels and v not in ("Waterbody ID (WBIC)", "Contour (Bathymetric) Map", "Lake Management"):
                out[key] = v
    return out

def parse_overview(h):
    out = {}
    m = re.search(r"<h3>Fish</h3>\s*<ul class='fishBullets'>(.*?)</ul>", h, flags=re.S)
    out["fish"] = []
    if m:
        for li in re.findall(r"<li>(.*?)</li>", m.group(1), flags=re.S):
            li = html.unescape(re.sub(r"<[^>]+>", "", li)).strip()
            mm = re.match(r"(.*?)\s*\((.*?)\)$", li)
            out["fish"].append({"species": mm.group(1), "abundance": mm.group(2)} if mm else {"species": li, "abundance": ""})
    m = re.search(r"Public\s+land or park within 1000 feet of the lake \((\d+)\)", h)
    out["parks"] = int(m.group(1)) if m else 0
    m = re.search(r"href='(https://apps\.dnr\.wi\.gov/swims/Documents/DownloadDocument\?id=\d+)'>Contour", h)
    out["contour_url"] = m.group(1) if m else None
    m = re.search(r'href="(https://apps\.dnr\.wi\.gov/fisheriesmanagement/Public/LakeRegulation/Details[^"]+)"', h)
    out["regs_url"] = html.unescape(m.group(1)).replace(" ", "%20") if m else None
    return out

def work(wbic):
    time.sleep(DELAY)
    ov, fa = fetch(URL % wbic), fetch((URL % wbic) + "&page=facts")
    rec = {"wbic": wbic, "ok": bool(ov and fa)}
    if ov: rec.update(parse_overview(ov))
    if fa: rec["facts"] = parse_facts(fa)
    with lock:
        with OUT.open("a") as f: f.write(json.dumps(rec) + "\n")
    return rec

if __name__ == "__main__":
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else None
    wbics = sorted({f["properties"]["WATERBODY_WBIC"] for f in json.loads(POLY.read_text())["features"]})
    done = set()
    if OUT.exists():
        for line in OUT.open():
            r = json.loads(line)
            if r.get("ok"): done.add(r["wbic"])
    todo = [w for w in wbics if w not in done][:limit]
    print("total", len(wbics), "done", len(done), "todo", len(todo), flush=True)
    t0 = time.time()
    with ThreadPoolExecutor(WORKERS) as ex:
        for i, _ in enumerate(ex.map(work, todo), 1):
            if i % 100 == 0: print(i, "%.0fs" % (time.time() - t0), flush=True)
    print("finished in %.0fs" % (time.time() - t0))
