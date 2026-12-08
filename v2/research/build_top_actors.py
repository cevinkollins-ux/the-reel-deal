#!/usr/bin/env python3
"""Rank the actor pool by star power and write the top 50 into index.html.

    python3 v2/research/build_top_actors.py            # print the ranking, change nothing
    python3 v2/research/build_top_actors.py --write    # replace the <top-actors> block

Sandbox's "Top 50 only" box limits "Fill in grid" to these actors.

The score: an actor's 20 biggest films (eligible credits only, the same rules
the page uses for answers), each counted by the game's own link strength
(model.link_strength): TMDB votes corrected for the film's era, times how high
the actor is billed in it. Then the geometric mean of those 20.

  - Era correction: TMDB's voters arrived around 2010, so a 1970s classic has
    a fraction of the votes of a 2015 hit. Without it Al Pacino, Clint Eastwood
    and Sean Connery all fall outside the top 150.
  - Billing: a pile of cameos in big films shouldn't outrank leading roles.
  - Geometric, not plain, mean: one huge franchise can't carry a thin career
    (a plain mean ranks Rupert Grint 20th, on Harry Potter alone). Twenty
    solid hits beat eight giant ones and twelve small films.

An actor with fewer than 20 films is averaged over 20 all the same, so the
list favors long careers. TMDB's voters lean toward action and franchise
films, and the ranking inherits that lean.

Kept apart from build_data.py so refreshing it never changes anything the
Daily dealer reads. Re-run it whenever ACTORS changes, or every few months.
"""
import json
import math
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import tmdbcache  # noqa: E402
import model  # noqa: E402

PAGE = tmdbcache.ROOT / "index.html"
TOP_N = 50
FILMS_PER_ACTOR = 20


def js_object(html, name):
    return json.loads(re.search(r"const %s = (\{.*?\});" % name, html).group(1))


def star_power(table, name, pid, today):
    cast = tmdbcache.get("/person/%d/movie_credits" % pid).get("cast", [])
    links = sorted((model.link_strength(table, m) for m in model.eligible_credits(name, cast, today)), reverse=True)
    links = (links[:FILMS_PER_ACTOR] + [1.0] * FILMS_PER_ACTOR)[:FILMS_PER_ACTOR]
    return math.exp(sum(math.log(max(x, 1.0)) for x in links) / FILMS_PER_ACTOR)


def main():
    html = PAGE.read_text(encoding="utf-8")
    actor_ids = js_object(html, "ACTOR_IDS")  # every name in ACTORS, in ACTORS order
    table = model.YearTable(js_object(html, "YEAR_VOTES"))  # the table build_data.py wrote
    today = date.today().isoformat()
    with ThreadPoolExecutor(10) as ex:
        scores = list(ex.map(lambda item: star_power(table, item[0], item[1], today), actor_ids.items()))
    ranked = sorted(zip(actor_ids, scores), key=lambda pair: -pair[1])

    for i, (name, score) in enumerate(ranked, 1):
        if i == TOP_N + 1:
            print("  ---- cut ----")
        print("%3d  %-26s %8.0f" % (i, name, score))

    top = [name for name, _ in ranked[:TOP_N]]
    block = "\n".join([
        "// <top-actors>",
        "// Built by v2/research/build_top_actors.py: the %d pool actors with the biggest" % TOP_N,
        "// careers (era-corrected, billing-weighted votes over their %d biggest films), most first." % FILMS_PER_ACTOR,
        "// Sandbox's \"Top 50 only\" box fills from these. Don't edit by hand; re-run the script.",
        "const TOP_ACTORS = %s;" % json.dumps(top, ensure_ascii=False, separators=(",", ":")),
        "// </top-actors>",
    ])

    if "--write" in sys.argv:
        new, n = re.subn(r"// <top-actors>.*?// </top-actors>", lambda _: block, html, flags=re.S)
        if n != 1:
            raise SystemExit("Expected exactly one <top-actors> block in index.html")
        PAGE.write_text(new, encoding="utf-8")
        print("written to %s" % PAGE)


if __name__ == "__main__":
    main()
