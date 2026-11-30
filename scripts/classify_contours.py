"""Find out what kind of file each DNR 'contour map' link points to (PDF vs image vs other),
so the page can embed PDFs in a frame and show images with <img> (attachment-style downloads can't be framed)."""
import json, re, sys, time, pathlib, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data/raw/contour_types.json"

def classify(url):
    for method in ("HEAD", "GET"):
        for a in range(3):
            try:
                req = urllib.request.Request(url, method=method, headers={"User-Agent": "wi-fishing-map-hobby/0.1"})
                with urllib.request.urlopen(req, timeout=40) as r:
                    ct = (r.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                    cd = (r.headers.get("Content-Disposition") or "").lower()
                    return {"type": ct, "attach": "attachment" in cd, "final": r.geturl()}
            except urllib.error.HTTPError as e:
                if method == "HEAD" and e.code in (405, 501): break
                return {"type": "error", "code": e.code}
            except Exception as e:
                time.sleep(2)
    return {"type": "error"}

s = (ROOT / "data/wi/lakes_meta.js").read_text()
lakes = json.loads(s[s.index("=") + 1:].rstrip().rstrip(";"))
urls = sorted({r["ct"] for r in lakes if r.get("ct")})
done = json.loads(OUT.read_text()) if OUT.exists() else {}
todo = [u for u in urls if u not in done]
print(len(urls), "urls,", len(todo), "to check", flush=True)
with ThreadPoolExecutor(6) as ex:
    for i, (u, res) in enumerate(zip(todo, ex.map(classify, todo)), 1):
        done[u] = res
        if i % 200 == 0:
            print(i, flush=True); OUT.write_text(json.dumps(done))
OUT.write_text(json.dumps(done))
import collections
print(collections.Counter((v["type"], v.get("attach")) for v in done.values()))
