#!/usr/bin/env python3
"""Sum TMDB vote_count per release year, using /discover sorted by votes."""
import json, sys, time, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

KEY = Path(sys.argv[1]).read_text().strip()
OUT = Path(sys.argv[2])
YEARS = range(1950, 2026)
PAGES = 50  # 20 per page -> top 1000 films per year

def get(year, page):
    q = urllib.parse.urlencode({
        "api_key": KEY, "primary_release_year": year, "sort_by": "vote_count.desc",
        "include_adult": "false", "include_video": "false", "page": page})
    url = f"https://api.themoviedb.org/3/discover/movie?{q}"
    for attempt in range(5):
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                return year, page, json.load(r)
        except Exception as e:
            time.sleep(1 + attempt * 2)
    raise RuntimeError(f"failed {year} p{page}")

jobs = [(y, p) for y in YEARS for p in range(1, PAGES + 1)]
data = {y: {"total_results": None, "films": []} for y in YEARS}
with ThreadPoolExecutor(16) as ex:
    for y, p, js in ex.map(lambda a: get(*a), jobs):
        data[y]["total_results"] = js["total_results"]
        for m in js["results"]:
            data[y]["films"].append((m["vote_count"], m["title"]))

rows = []
for y in YEARS:
    v = sorted((f[0] for f in data[y]["films"]), reverse=True)
    top = lambda n: sum(v[:n])
    rows.append({
        "year": y, "films_in_year": data[y]["total_results"],
        "top50": top(50), "top100": top(100), "top1000": top(1000),
        "votes_at_rank_1000": v[999] if len(v) >= 1000 else 0,
        "films_5k_plus": sum(1 for x in v if x >= 5000),
        "films_1500_plus": sum(1 for x in v if x >= 1500),
        "top_film": max(data[y]["films"])[1] if data[y]["films"] else "",
        "top_film_votes": v[0] if v else 0,
    })
OUT.write_text(json.dumps(rows, indent=1))
for r in rows:
    print(r)
