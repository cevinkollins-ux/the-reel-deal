#!/usr/bin/env python3
"""Build the list of Oscar-nominated films that index.html carries.

    python3 v2/research/build_oscars.py            # print a summary, change nothing
    python3 v2/research/build_oscars.py --write    # replace the <oscar-data> block
    python3 v2/research/build_oscars.py --refresh  # re-read the newest ceremonies first

TMDB has no awards data, so this reads the competitive-awards table on each
ceremony's Wikipedia page (every nominee and winner, all categories; honorary
awards sit in a separate table), and turns the film links into TMDB ids through
Wikidata, or by IMDb id where Wikidata has no TMDB id.

Re-run it with --refresh when nominations come out (January or February) and
raise LAST_CEREMONY. Wikipedia and Wikidata answers are cached under
v2/.cache/oscars/ without expiry; requests are paced, so a first run takes
several minutes.
"""
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "v2" / "tools"))
import tmdbcache  # noqa: E402

PAGE = ROOT / "index.html"
CACHE = ROOT / "v2" / ".cache" / "oscars"
LAST_CEREMONY = 98
LAST_CEREMONY_LABEL = "the 98th (2026)"
UA = {"User-Agent": "movie-grid-research/1.0"}
WIKI = "https://en.wikipedia.org/w/api.php?"
SPARQL = "https://query.wikidata.org/sparql?"
# Linked in the tables but not nominated: films a nominated screenplay was based
# on, and two nominations that were withdrawn. Checked against Wikidata's award
# data on 2026-11-29; after a refresh, look for new ones among the adapted
# screenplay nominees.
NOT_NOMINATED = {
    "Before Sunrise", "Ikiru", "Infernal Affairs", "La Famille Bélier", "Marty (teleplay)",
    "Save the Green Planet!", "Some Folks Call It a Sling Blade",
    "Alone yet Not Alone", "Terminus (1961 film)",
}
# Nominated, but the link doesn't lead to an id.
EXTRA = {826338: "Diane Warren: Relentless"}
PAUSE = 2.5  # seconds between requests to one service


def fetch(url):
    for attempt in range(8):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
                data = json.load(r)
            time.sleep(PAUSE)
            return data
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504):
                raise
            wait = min(60, int(e.headers.get("Retry-After") or 0) or 10 * (attempt + 1))
            print("HTTP %d, waiting %ds" % (e.code, wait), flush=True)
            time.sleep(wait)
        except OSError as e:
            print("network: %s, retrying" % e, flush=True)
            time.sleep(5)
    raise SystemExit("Gave up on " + url[:120])


def cached(name, load, refresh=False):
    path = CACHE / (name + ".json")
    if path.exists() and not refresh:
        return json.loads(path.read_text(encoding="utf-8"))
    data = load()
    CACHE.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


def ordinal(n):
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return "%d%s" % (n, suffix)


class ItalicLinks(HTMLParser):
    """Wikipedia titles linked in italics: films (songs are in quotes, people upright)."""

    def __init__(self):
        super().__init__()
        self.depth = 0
        self.titles = set()

    def handle_starttag(self, tag, attrs):
        if tag == "i":
            self.depth += 1
        href = dict(attrs).get("href", "")
        if tag == "a" and self.depth and href.startswith("/wiki/"):
            self.titles.add(urllib.parse.unquote(href[6:].split("#")[0]).replace("_", " "))

    def handle_endtag(self, tag):
        if tag == "i" and self.depth:
            self.depth -= 1


def ceremony_titles(n, refresh):
    def load():
        html = fetch(WIKI + urllib.parse.urlencode({
            "action": "parse", "page": ordinal(n) + " Academy Awards", "prop": "text",
            "format": "json", "formatversion": 2, "redirects": 1}))["parse"]["text"]
        tables = re.findall(r'<table[^>]*class="wikitable.*?</table>', html, re.S)

        def links(table):
            p = ItalicLinks()
            p.feed(table)
            return p.titles
        # The nominations table is the one with the most films in it.
        return sorted(max((links(t) for t in tables), key=len))
    titles = cached("ceremony-%02d" % n, load, refresh)
    if len(titles) < 20:
        raise SystemExit("Only %d films found for the %s ceremony; its page may have changed." % (len(titles), ordinal(n)))
    return titles


def batches(items, size):
    return [items[i:i + size] for i in range(0, len(items), size)]


def wikidata_items(titles):
    """Wikipedia title -> Wikidata item."""
    out = {}
    for batch in batches(titles, 50):
        key = "items-%08x" % hash_of("|".join(batch))

        def load():
            q = fetch(WIKI + urllib.parse.urlencode({
                "action": "query", "titles": "|".join(batch), "prop": "pageprops", "ppprop": "wikibase_item",
                "redirects": 1, "format": "json", "formatversion": 2}))["query"]
            hop = {m["from"]: m["to"] for m in q.get("normalized", []) + q.get("redirects", [])}
            item = {p["title"]: p.get("pageprops", {}).get("wikibase_item") for p in q["pages"]}
            found = {}
            for t in batch:
                end = t
                for _ in range(4):
                    end = hop.get(end, end)
                found[t] = item.get(end)
            return found
        out.update(cached(key, load))
    return out


def hash_of(text):
    import zlib
    return zlib.crc32(text.encode())


def film_ids(items):
    """Wikidata item -> {"tmdb": [...], "imdb": [...]}."""
    out = {}
    groups = batches(sorted(items), 100)
    for i, batch in enumerate(groups):
        def load():
            print("ids %d/%d" % (i + 1, len(groups)), flush=True)
            rows = fetch(SPARQL + urllib.parse.urlencode({"format": "json", "query":
                "SELECT ?f ?tmdb ?imdb WHERE { VALUES ?f {%s} OPTIONAL{?f wdt:P4947 ?tmdb} OPTIONAL{?f wdt:P345 ?imdb} }"
                % " ".join("wd:" + q for q in batch)}))["results"]["bindings"]
            found = {}
            for b in rows:
                f = found.setdefault(b["f"]["value"].rsplit("/", 1)[1], {"tmdb": [], "imdb": []})
                for k in ("tmdb", "imdb"):
                    if k in b and b[k]["value"] not in f[k]:
                        f[k].append(b[k]["value"])
            return found
        out.update(cached("ids-%08x" % hash_of("|".join(batch)), load))
    return out


def by_imdb(imdb_id):
    hits = tmdbcache.get("/find/" + imdb_id, {"external_source": "imdb_id"}, max_age=30 * 86400).get("movie_results", [])
    return hits[0]["id"] if hits else None


def collect(refresh=False):
    titles = {}
    for n in range(1, LAST_CEREMONY + 1):
        for t in ceremony_titles(n, refresh and n > LAST_CEREMONY - 2):
            titles.setdefault(t, n)
    items = wikidata_items(sorted(titles))
    ids = film_ids({q for q in items.values() if q})
    tmdb, need_imdb, unresolved = dict(EXTRA), {}, []
    for t in sorted(set(titles) - NOT_NOMINATED):
        f = ids.get(items.get(t) or "", {"tmdb": [], "imdb": []})
        if f["tmdb"]:
            for i in f["tmdb"]:
                tmdb[int(i)] = t
        elif [i for i in f["imdb"] if i.startswith("tt")]:
            need_imdb[t] = [i for i in f["imdb"] if i.startswith("tt")][0]
        else:
            unresolved.append(t)
    with ThreadPoolExecutor(8) as ex:
        for t, found in zip(need_imdb, ex.map(by_imdb, need_imdb.values())):
            if found:
                tmdb[found] = t
            else:
                unresolved.append(t)
    return titles, tmdb, unresolved


def main():
    titles, tmdb, unresolved = collect("--refresh" in sys.argv)
    print("%d linked titles, %d TMDB films, %d not resolved" % (len(titles), len(tmdb), len(unresolved)))
    print("not resolved (shorts, songs, books and the like):", "; ".join(unresolved[:40]))
    block = "\n".join([
        "// <oscar-data>",
        "// Built by v2/research/build_oscars.py. TMDb ids of every film nominated for a",
        "// competitive Academy Award. Don't edit by hand; re-run the script to refresh.",
        'const OSCARS_THROUGH = "%s";' % LAST_CEREMONY_LABEL,
        "const OSCAR_FILM_IDS = %s;" % json.dumps(sorted(tmdb), separators=(",", ":")),
        "// </oscar-data>"])
    if "--write" in sys.argv:
        html = PAGE.read_text(encoding="utf-8")
        html, n = re.subn(r"// <oscar-data>.*?// </oscar-data>", lambda m: block, html, flags=re.S)
        if n != 1:
            raise SystemExit("Expected one <oscar-data> block, found %d." % n)
        PAGE.write_text(html, encoding="utf-8")
        print("index.html updated (%d KB of ids)" % (len(block) // 1024))


if __name__ == "__main__":
    main()
