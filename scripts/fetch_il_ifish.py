"""Scrape IDNR iFish Illinois lake/reservoir pages -> data/raw/il_ifish.jsonl (resumable).
Public pages, robots.txt allows crawling; 4 polite workers."""
import re, json, html, sys, time, pathlib, urllib.request
from concurrent.futures import ThreadPoolExecutor
RAW = pathlib.Path(__file__).resolve().parent.parent / "data" / "raw"; RAW.mkdir(parents=True, exist_ok=True)
OUT = RAW / "il_ifish.jsonl"; BASE = "https://ifishillinois.org"
UA = {"User-Agent": "fishing-map-hobby-project/1.0"}
def get(u):
    for i in range(4):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=40).read().decode("utf8", "ignore")
        except Exception: time.sleep(2 + i * 3)
def txt(s): return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s))).strip()
def parse(guid, t):
    d = {"guid": guid}
    m = re.search(r'<h1[^>]*>(.*?)</h1>', t, re.S) or re.search(r'<title>iFish - (.*?)</title>', t, re.S)
    d["name"] = txt(m.group(1)).replace("iFish - ", "") if m else None
    m = re.search(r"Info\s*/\s*</?[^>]*>?\s*([A-Za-z .'-]+?) County", txt(t[t.find("Back to Lakes"):][:1500]))
    cm = re.search(r"([A-Z][A-Za-z. '-]+?) County", txt(t[t.find("Back to Lakes"):][:1500])); d["county"] = cm.group(1) if cm else None
    am = {}
    for k, v in re.findall(r'<p class="fs-lg fw-semibold mb-0 ?">\s*(.*?)\s*</p>\s*<p class="mb-0 ?">\s*(.*?)\s*</p>', t, re.S): am[txt(k)] = txt(v)
    d["amen"] = am
    m = re.search(r"Location\s*<strong><small><mark>([\d,\.]+) acres", t); d["acres"] = float(m.group(1).replace(",", "")) if m else None
    m = re.search(r"google\.com/maps/dir//(-?[\d.]+),(-?[\d.]+)", t)
    if m: d["la"], d["lo"] = float(m.group(1)), float(m.group(2))
    out = []
    i = t.find("Fishing Outlook")
    if i > 0:
        seg = t[i:]; j = seg.find("Contact"); seg = seg[: j if j > 0 else 20000]
        for a, b, c in re.findall(r'<p class="text-white fs-3 fw-light mb-0">\s*(.*?)\s*</p>.*?<p class="text-white-75 fs-3 fw-light mb-0">\s*(.*?)\s*</p>.*?<p class="text-white fs-5 fw-light mb-0">(.*?)</p>', seg, re.S):
            out.append([txt(a), txt(b), txt(c)[:600]])
    d["outlook"] = out
    m = re.search(r"Description\s*</h2>(.*?)</div>", t, re.S); d["desc"] = txt(m.group(1)) if m else ""
    m = re.search(r"Fishery History\s*</h2>(.*?)</div>", t, re.S); d["hist"] = txt(m.group(1))[:900] if m else ""
    m = re.search(r"Site Regulations\s*</h2>(.*?)</div>", t, re.S); d["regs"] = txt(m.group(1)) if m else ""
    d["depthmap"] = [BASE + u for u in re.findall(r'<a href="(/Images/Load/[^"]+)"', t)][:2]
    return d
def main():
    lst = get(BASE + "/Waterbodies/LakesAndReservoirs")
    guids = list(dict.fromkeys(re.findall(r"/Waterbodies/Details/([0-9a-f-]{36})", lst)))
    done = set()
    if OUT.exists(): done = {json.loads(l)["guid"] for l in OUT.open() if l.strip()}
    todo = [g for g in guids if g not in done]; print(len(guids), "waters;", len(todo), "to fetch", flush=True)
    lim = int(sys.argv[1]) if len(sys.argv) > 1 else None
    if lim: todo = todo[:lim]
    def work(g):
        t = get(f"{BASE}/Waterbodies/Details/{g}"); time.sleep(0.4)
        return parse(g, t) if t else None
    with ThreadPoolExecutor(4) as ex, OUT.open("a") as f:
        for n, r in enumerate(ex.map(work, todo)):
            if r: f.write(json.dumps(r) + "\n"); f.flush()
            if n % 50 == 0: print(n, flush=True)
main()
