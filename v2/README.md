# The Reel Deal v2: notes, research and tools

v2 is now the game. The game itself is [`index.html`](../index.html) at the repo
root (still one file, no build step), which is what GitHub Pages serves at
<https://cevinkollins-ux.github.io/the-reel-deal/>. The original game is kept,
unchanged, at [`v1/index.html`](../v1/index.html), playable at `/the-reel-deal/v1/`.
This folder holds the research and tooling behind v2.

- **What was found, and why v2 does what it does:** [FINDINGS.md](FINDINGS.md)

## Trying it

**Without pasting a key** (uses the key in the repo's `.env`):

```bash
python3 v2/tools/dev_server.py
```

Then open <http://localhost:8744/>. The same server also shows the original
game at <http://localhost:8744/v1/> for side-by-side checks, and the original
with the optional hotfix at <http://localhost:8744/v1-hotfix/>. Neither changes
any file.

**The usual way:** open `index.html` in a browser and paste a TMDb key. On the
live site the game is at the root and the original is at `/v1/`. They share the
saved key, so nobody has to paste it twice, but their Dailies are saved
separately.

## What's different from the original

| | Original | v2 |
|---|---|---|
| Points | 50 + 1–50 by raw TMDb votes | 50 + 0–50 **deep-cut bonus**: the film's votes adjusted for its release year × the actor's billing |
| Who the actor is | First hit of a name search, then names compared | TMDb person id, checked by id |
| What counts | Any cast credit with a vote | A role in a released feature: no documentaries-as-self, archive footage, shorts or unreleased films |
| A typed title | First hit of TMDb's search | The actor's own filmography first |
| Director / franchise | The actor's 50 most popular films, one lookup each | The director's or franchise's full film list |
| "Well known" (dealer) | 5,000 raw votes | Link strength of 3,000: famous for its year *and* a real role |
| Category mix | First three categories that pass, so mostly genre + decade | One genre, one time and one title column, or an Oscar or $100M+ box office column in place of one (director, franchise and co-star are retired) |
| Whole-grid check | None | Nine different well-known films must exist |
| The Daily | Dealt live in each browser | Next 60 days dealt ahead and stored in the page; live dealing after that |
| TMDb calls per deal | about 120 (up to 795) | about 13 (up to 33) |

Also new: a **Scoring lab** (footer link) that shows any actor's films with old
and new points and lets you move the scoring sliders, a guess counter, a
phone-sized typing box, arrow keys in the suggestion list, and a message that
names the film that was checked.

**Import from MovieGrid** copies a [moviegrid.io](https://moviegrid.io/) puzzle's
actors and categories. The box takes nothing (today's puzzle), a link
(`https://moviegrid.io/archived/1997`), an archive number (`1997`), or a date
(`2026-12-06`). A date can't be counted back from today's number, because
moviegrid's Deep Cut, Classic, Off Script and TV Grid puzzles share the
numbering (#1995 is TV Grid 165). So the page looks the number up instead: it
guesses from dailies whose numbers it knows, reads that page, and narrows in.
Every daily it reads is remembered in the browser, so most dates take one to
three reads. TV Grid puzzles are refused, since their answers are TV shows. Columns with an equivalent here come across: title letters and word
counts, "Title contains", double letters, year ranges, genre, Oscar nominated, $100M+ box office, character name in title, title contains "The".
Actors outside the pool are looked up on TMDb (by the photo moviegrid shows, when
two people share a name), and share links carry their TMDb ids. "Director/Actor"
rows count only acting roles. If everything matches, the grid starts right away.
If anything doesn't ("Set Before 1980", "Plays a real person", a director's row, ...),
it opens in Sandbox mode with those spots blank. moviegrid.io doesn't allow
cross-site reads, so the page is fetched through a public reader proxy
(`r.jina.ai`, then `api.allorigins.win`). Only the moviegrid address is sent.

**Top 50 only** (Sandbox, next to Fill in grid) makes **Fill in grid** pick its
actors from the 50 biggest stars in the pool (`TOP_ACTORS`); actors you set by
hand are left alone. The ranking scores each actor's 20 biggest films by
era-corrected votes times billing (the same link strength the scoring uses) and
takes the geometric mean, so a long run of hits beats one giant franchise:
Rupert Grint misses on Harry Potter alone, and Al Pacino and Clint Eastwood
make it despite 1970s vote counts. Two hand-made rules sit on top
(`EXCLUDED` and `MIN_WOMEN` in the script): stars carried by one or two giant
series (Stallone, Schwarzenegger, Eastwood, Vin Diesel, Dwayne Johnson,
Statham) are left out, as is Keanu Reeves; Nicole Kidman is always in
(`INCLUDED`); and the list keeps at least 10 ranked women besides, since
TMDb's voters lean toward action and franchise films and the plain ranking had 4.

## Keeping it current

Three things in the root `index.html` are snapshots of TMDb and want refreshing every
month or two, and whenever `ACTORS`, `DIRECTORS` or `COLLECTIONS` change:

```bash
python3 v2/research/build_data.py --write
```

That rewrites the `<generated-data>` block: actor and director ids, franchise
definitions, the votes-by-year table behind the scoring, and the director /
franchise / co-star lists (unused since those types were retired). Adding a franchise means adding it
to `FRANCHISES` at the top of that script as well as to `COLLECTIONS`.

**Oscar nominations** are their own block, refreshed once a year when nominations
come out (raise `LAST_CEREMONY` and its label in the script first):

```bash
python3 v2/research/build_oscars.py --refresh --write
```

**Top 50** is its own block (`<top-actors>`), and dealing never reads it.
Refresh it whenever `ACTORS` changes, after `build_data.py`:

```bash
python3 v2/research/build_top_actors.py --write
```

**$100M+ box office** is a block of its own too. The page looks up recent films
itself, so every few months is enough:

```bash
python3 v2/research/build_boxoffice.py --write
```

**Character Name in Title** is a block too. It reads every pool film's cast
(about 6 minutes the first time), so run it every few months or when `ACTORS`
changes. Its rule is written twice, in the script and in the page
(`titleHasCharacter`); change both:

```bash
python3 v2/research/build_characters.py --write
```

**Pre-dealt Dailies** run out on 2027-01-14. To add more, open the Scoring lab,
expand "Deal upcoming Dailies ahead of time", and paste the block it prints
over `PREDEALT_DAILIES`. With the dev server running, the same list can be
written without copying by hand (see `/__save/` in `tools/dev_server.py`). A
date that isn't listed is simply dealt live, as in the original.

**Tuning.** Scoring constants are in `SCORING`, the dealer's mix in `DEAL`,
both near the top of the script with comments. Try a scoring change in the lab
first. If you change a scoring constant, change it in `research/model.py` too,
then run `research/crosscheck.py` to confirm the page and the script agree.

## What's in here

```
../index.html              the game (v2), served by GitHub Pages
../v1/index.html           the original game, kept as it was
FINDINGS.md                the audit and the scoring write-up
patches/v1-hotfix.patch    optional three-line fix for the original (not applied;
                           apply with: git apply --directory=v1 v2/patches/v1-hotfix.patch)
tools/dev_server.py        local server: static files + TMDb proxy that adds the key
tools/tmdbcache.py         TMDb client with a one-day disk cache (v2/.cache/, ignored by git)
research/build_data.py     builds the <generated-data> block in index.html
research/build_oscars.py   builds the <oscar-data> block (Wikipedia + Wikidata)
research/build_boxoffice.py  builds the <boxoffice-data> block (TMDb, plus corrections)
research/build_characters.py builds the <character-data> block (every pool film's cast)
research/model.py          the scoring model in Python, mirroring the page
research/crosscheck.py     confirms the page's scoring and model.py agree
research/audit_pool.py     re-runs the audit of the original's actor and category pools
research/check_title_search.py   how often a typed title finds the wrong film
research/compare_scoring.py      old vs new points for example films, and pool-wide stats
research/fetch_pool.py, fetch_year_table.py   raw data pulls used early in the research
```

## Letting friends play without a key

The page has one hook for this. If whatever serves it sets
`window.REEL_DEAL_TMDB_PROXY` to the address of a proxy that adds the TMDb key
itself, the key box disappears and everything goes through the proxy. The dev
server does exactly that locally. Hosting such a proxy publicly (a small
serverless function would do) would let friends open a link and play. That
part isn't built: it needs somewhere to run and a decision about putting your
key behind a public endpoint.
