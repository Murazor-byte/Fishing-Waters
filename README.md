# Wisconsin & Illinois Fishing Map
Open `index.html` in a browser (needs internet for map tiles and the town search). Wisconsin is the default; the header switch (or `index.html?state=il`) loads Illinois.

## Wisconsin data

Refresh data (run from this folder, in this order; the scrapers take ~10 min each):
```
python3 -I scripts/fetch_polygons.py
python3 -I scripts/fetch_fisheries.py
python3 -I scripts/fetch_clarity.py
python3 -I scripts/fetch_access.py
python3 -I scripts/fetch_invasives.py
python3 -I scripts/fetch_trout_access.py
python3 -I scripts/scrape_lake_pages.py
python3 -I scripts/build_data.py
python3 -I scripts/scrape_regs.py      # needs lakes_meta.js from the build above; delete data/raw/regs.jsonl first to refresh
python3 -I scripts/classify_contours.py
python3 -I scripts/build_data.py       # final build picks up regs + contour types
```
Fishing-season dates change every year, so re-scrape regulations each spring.
Raw downloads live in `data/raw/`; the page reads `data/wi/*.js`.

## Illinois data
Sources: USGS NHD outlines, IDNR iFish Illinois pages (fish outlook, ramps, depth maps), IDNR lake depth layer, Census counties.
```
python3 -I scripts/fetch_il_polygons.py
python3 -I scripts/fetch_il_ifish.py     # ~400 pages, resumable; delete data/raw/il_ifish.jsonl to refresh
python3 -I scripts/build_il.py           # writes data/il/*.js
```
Illinois has no public clarity, invasive-plant, trout-stream or ramp-location data, so those sections are hidden for it; waters without an iFish page show a "limited data" note.
