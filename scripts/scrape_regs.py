"""Scrape DNR per-lake fishing regulations (general restrictions + species/season/limit table).
Resumable: appends to data/raw/regs.jsonl. Polite: 4 workers + small delay."""
import json, re, sys, time, html, pathlib, threading, urllib.request
from concurrent.futures import ThreadPoolExecutor
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data/raw/regs.jsonl"
lock = threading.Lock()

def fetch(url):
    for a in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "wi-fishing-map-hobby/0.1"}), timeout=40) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception:
            time.sleep(2 * (a + 1))
    return None

def clean(x):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip()

def parse(h):
    out = {"g": [], "r": []}
    m = re.search(r"General Waterbody Restrictions</b>\s*</div>\s*<div class=\"sub-instructions\"[^>]*>(.*?)</div>", h, flags=re.S)
    if m:
        out["g"] = [clean(p) for p in re.split(r"<br\s*/?>", m.group(1)) if clean(p)]
    t = re.search(r'<table id="tblRegulations".*?</table>', h, flags=re.S)
    if t:
        for tr in re.findall(r"<tr>(.*?)</tr>", t.group(0), flags=re.S):
            tds = [clean(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, flags=re.S)]
            if len(tds) == 3: out["r"].append(tds)
    return out

def work(item):
    wbic, url = item
    time.sleep(0.12)
    h = fetch(url)
    rec = {"wbic": wbic, "ok": h is not None}
    if h: rec.update(parse(h))
    with lock:
        with OUT.open("a") as f: f.write(json.dumps(rec) + "\n")

if __name__ == "__main__":
    s = (ROOT / "data/wi/lakes_meta.js").read_text()
    lakes = json.loads(s[s.index("=") + 1:].rstrip().rstrip(";"))
    items = [(r["id"], r["rg_url"]) for r in lakes if r.get("rg_url")]
    done = set()
    if OUT.exists():
        for line in OUT.open():
            r = json.loads(line)
            if r.get("ok"): done.add(r["wbic"])
    todo = [i for i in items if i[0] not in done]
    lim = int(sys.argv[1]) if len(sys.argv) > 1 else None
    todo = todo[:lim]
    print("total", len(items), "todo", len(todo), flush=True)
    t0 = time.time()
    with ThreadPoolExecutor(4) as ex:
        for i, _ in enumerate(ex.map(work, todo), 1):
            if i % 200 == 0: print(i, "%.0fs" % (time.time() - t0), flush=True)
    print("finished in %.0fs" % (time.time() - t0))
