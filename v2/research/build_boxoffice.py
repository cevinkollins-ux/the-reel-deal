#!/usr/bin/env python3
"""Build the list of films with a $100M+ worldwide box office that index.html carries.

    python3 v2/research/build_boxoffice.py          # print a summary, change nothing
    python3 v2/research/build_boxoffice.py --write  # replace the <boxoffice-data> block

An actor's TMDB credits don't include box office; only each film's own page has
it. So the page stores the ids of every film TMDB puts at $100M or more
worldwide (not adjusted for inflation). Films released since about a year before
the list was built are looked up live by the page, so a new hit counts before
the list is refreshed. Re-run this every few months.

TMDB's figures are typed in by its users and some are wrong. ADD and DROP fix the
ones found by comparing them with Wikipedia's worldwide gross on 2026-12-11.
"""
import datetime
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "v2" / "tools"))
import tmdbcache  # noqa: E402

PAGE = ROOT / "index.html"
THRESHOLD = 100_000_000
DAY = 86400
# Made $100M+, but TMDB has less (often the US figure alone) or nothing.
ADD = {
    185: "A Clockwork Orange",
    62: "2001: A Space Odyssey",
    600: "Full Metal Jacket",
    59967: "Looper",
    9479: "The Nightmare Before Christmas",
    137: "Groundhog Day",
    117: "The Untouchables",
    10340: "Lady and the Tramp",
    813: "Airplane!",
    1885: "The Karate Kid",
    639: "When Harry Met Sally...",
    291870: "Dirty Grandpa",
    34584: "The NeverEnding Story",
    1621: "Trading Places",
    9361: "The Last of the Mohicans",
    2758: "Addams Family Values",
    9336: "Police Academy",
    610150: "Dragon Ball Super: Super Hero",
    11005: "Awakenings",
    2976: "Hairspray",
    783: "Gandhi",
    4032: "My Girl",
    847: "Willow",
    9618: "Tango & Cash",
    9461: "Enter the Dragon",
    9326: "Romancing the Stone",
    9874: "Cobra",
    6279: "Sister Act 2: Back in the Habit",
    9437: "Kiss the Girls",
    10157: "Police Academy 2: Their First Assignment",
    454293: "Night School",
    9647: "Scrooged",
    8007: "Behind Enemy Lines",
    713: "The Piano",
    6069: "The Witches of Eastwick",
    9462: "The Way of the Dragon",
    535167: "The Wandering Earth",
    10136: "The Golden Child",
    13767: "The Santa Clause 3: The Escape Clause",
    10015: "Heartbreak Ridge",
    10068: "Nine 1/2 Weeks",
    551: "The Poseidon Adventure",
    12589: "Jimmy Neutron: Boy Genius",
    329263: "Suck Me Shakespeer 2",
    211954: "Instructions Not Included",
    11888: "Snow Dogs",
    11286: "The Cannonball Run",
    11455: "Up in Smoke",
    265712: "Stand by Me Doraemon",
    15417: "Every Which Way but Loose",
    923667: "Twilight of the Warriors: Walled In",
    10765: "Private Benjamin",
    10449: "When a Man Loves a Woman",
    11123: "Earthquake",
}
# TMDB says $100M+, but the film made less.
DROP = {
    503736: "Army of the Dead",
    19404: "Dilwale Dulhania Le Jayenge",
    346: "Seven Samurai",
    591273: "Fear Street: 1994",
    21407: "The Collector",
    729720: "The Last Mercenary",
    11349: "Cape Fear",
    6116: "Spice World",
    28510: "Universal Soldier: Regeneration",
    122857: "Universal Soldier: Day of Reckoning",
    61202: "Zindagi Na Milegi Dobara",
    12312: "Joe Somebody",
    519255: "Bel Canto",
    495278: "Limonov: The Ballad",
    372399: "A Aa",
    387949: "Royal Treasure",
    170882: "The Black Hand",
    366056: "Seven Steps",
    71677: "Assassination Games",
    56427: "Baywatch: Hawaiian Wedding",
}


def films_by_revenue():
    """Films from the top down, until a whole page is under the threshold."""
    over = {}
    with ThreadPoolExecutor(8) as ex:
        for page in range(1, 501):
            results = tmdbcache.get("/discover/movie", {
                "sort_by": "revenue.desc", "include_adult": "false", "page": page})["results"]
            details = list(ex.map(lambda m: tmdbcache.get("/movie/%d" % m["id"], max_age=7 * DAY), results))
            hits = [d for d in details if (d.get("revenue") or 0) >= THRESHOLD]
            for d in hits:
                over[d["id"]] = d
            if page % 20 == 0:
                print("page %d, %d films" % (page, len(over)), flush=True)
            if not hits:
                return over
    raise SystemExit("Still over the threshold after 500 pages; TMDB's sort may have changed.")


def main():
    over = films_by_revenue()
    for i, title in DROP.items():
        if i not in over:
            print("DROP no longer needed:", title)
    for i, title in ADD.items():
        if i in over:
            print("ADD no longer needed:", title)
    # No votes at all: entries nobody has seen, with made-up figures. The game
    # doesn't count those films anyway.
    ids = {i for i, d in over.items() if d["vote_count"] and d.get("release_date")} - set(DROP) | set(ADD)
    print("%d films at $100M+ on TMDB, %d listed" % (len(over), len(ids)))
    block = "\n".join([
        "// <boxoffice-data>",
        "// Built by v2/research/build_boxoffice.py. TMDb ids of every film that made $100",
        "// million or more worldwide. Don't edit by hand; re-run the script to refresh.",
        'const BOX_OFFICE_LISTED = "%s"; // the day the list was built' % datetime.date.today().isoformat(),
        "const BOX_OFFICE_100M_IDS = %s;" % json.dumps(sorted(ids), separators=(",", ":")),
        "// </boxoffice-data>"])
    if "--write" in sys.argv:
        html = PAGE.read_text(encoding="utf-8")
        html, n = re.subn(r"// <boxoffice-data>.*?// </boxoffice-data>", lambda m: block, html, flags=re.S)
        if n != 1:
            raise SystemExit("Expected one <boxoffice-data> block, found %d." % n)
        PAGE.write_text(html, encoding="utf-8")
        print("index.html updated (%d KB of ids)" % (len(block) // 1024))


if __name__ == "__main__":
    main()
