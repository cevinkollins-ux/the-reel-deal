#!/usr/bin/env python3
"""Build the list behind the "Character Name in Title" category in index.html.

    python3 v2/research/build_characters.py            # print a summary, change nothing
    python3 v2/research/build_characters.py --write    # replace the <character-data> block
    python3 v2/research/build_characters.py --show 1933   # why one film (TMDB id) fits or doesn't

The rule: the title has the first or last name of a character in the film, going
by the character names TMDB credits, for anyone in the cast. So "Batman Begins"
fits ("Bruce Wayne / Batman") and "Iron Man" doesn't (only "Tony Stark").

  - Each name in a credit counts: "X / Y", and a nickname in quotes.
  - A credit that is the whole title counts whatever it is: "The Substance"
    (a voice), "The Counselor", "Chef".
  - A family name in the plural counts: "Meet the Fockers".
  - Otherwise a job or description isn't a name, so a "Train Passenger" doesn't
    make "The Girl on the Train" fit. JOB_WORDS tells them apart: words that
    credits number ("Cop #2"), plus EXTRA, minus NAMES. The first LEADS people
    billed are characters even so: Danny Ocean, Baby in "Baby Driver".

Documentaries never count; the page checks that itself by genre.

An actor's TMDB credits only have their own character, so this reads the cast of
every film in the pool (about 11,000 calls, 6 minutes the first time) and stores
the ids that fit. The page runs the same rule live (titleHasCharacter) on films
newer than the list, and on actors from outside the pool. Change one, change the
other. Re-run this every few months, or when ACTORS changes.
"""
import datetime
import json
import re
import sys
import unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import tmdbcache  # noqa: E402
import model  # noqa: E402

PAGE = tmdbcache.ROOT / "index.html"
CAST_MAX_AGE = 14 * 86400
LEADS = 15
JOB_MIN = 6  # a word in this many numbered credits is a job or description

# Never a name by themselves, but they can come before one ("Captain Phillips").
TITLES = set("""
mr mrs ms miss mister dr doctor prof professor sir lady lord captain capt cpt sgt sergeant lt
lieutenant col colonel major maj general gen officer detective det agent inspector insp king
queen prince princess president senator sen judge father sister brother mother reverend rev
uncle aunt auntie mayor sheriff deputy commander cmdr admiral corporal cpl private pvt coach
chief special count countess duke duchess baron baroness emperor empress saint st madame madam
monsieur master constable trooper nurse secretary governor grandpa grandma granny papa mama
pastor bishop pope cardinal warden sensei lil
""".split())
SMALL_WORDS = set("""
the a an of and or in on at to for from with by de la le du da di del der den van von el al bin
ibn los las jr sr ii iii iv vi no not is it its as be one two three
""".split())
EXTRA = set("""
actor actress additional adult african aide air airport alien american anchor anchorman android
angel angry announcer another ape arab army artist asian assassin assistant athlete attorney
baby bad bailiff bald band bank banker bar barbarian barmaid barman bartender baseball
basketball bathroom beach bearded beautiful bee big bird birthday black blue boat body bodyguard
boss bottle bouncer boxer boy boyfriend boys bride bridesmaid british broker brother bureau
burger bus business bystander cadet cafe caller cameraman campaign car carrot casino castle cat
catcher center centurion chancellor cheerleader chef chess child children chinese christmas
church citizen classmate clerk clinic clone clown club command commander computer contest
contestant contraband control convict cook cool cop cops corpse couch court cow cowgirl crazy
creature crew crewman crewmember crying customer cute cyclist dad dancer dancing daughter day
dead dealer delivery demon devil diner dj doctor dog donkey donor dont door double downsizing
dream driver drunk duck dwarf elder elderly elephant elevator elf employee english ensemble
european evil extra factory fake fan farm fat father female fighter figure fire firefighter
fireman first fish fleet folk football force foreign foreman frat fraternity french friend frog
funeral galaxy gambler game games gang gangster garage gate german ghost giant girl girlfriend
girls gladiator goblin good goon grad grandfather grandmother grape gravedigger green groom
group guard guards guest guide gun gunman guy guys gym hacker handler handsome happy harem head
henchman herald herself himself hitman hobbit holland home homeless hooded horse hospital host
hostage hostess hotel house husband hustler ice immigrant indian inmate inspector intern
interpreter interview interviewer irish island italian jail japanese journalist junior juror
keeper kid kids killer kissing kitchen knight korean ladies lady landlord last lawyer lead
little lobby local lover machine maid mail mailman mailroom main male man manager marine masked
media member men mermaid mexican milkman mime minister mirror mission model mom monkey monster
moon mother mourner mouse movie mum museum musician mysterious naked nativity navy neighbor new
news newscaster next night ninja nun nurse ocean office old onlooker operator opponent orc other
owner pageant pain palace pallbearer paparazzi paramedic parent parents party partygoer
passenger passerby patient patriot patron pd penguin people performer phone phony photographer
pig pilot planet planner player poker police policeman politician pool poor porter postman
presenter press pretty priest prison prisoner prom protester protestor pupil puppet puppy purge
queen radio ranch rat rebel receptionist recruit red referee reflection refugee removal reporter
resident restaurant rich rider road robber robot royal running russian sad sailor samurai
sausage school screaming sea second security senior servant shadow sheep ship shop show
silhouette singer singing sister skeleton skinny slave sleeping snake sniper soldier soldiers
son sorority space spanish spectator spy squad staff staffer stage stand star station store
stork storks stranger street student studio stunt subway supervisor supporter surgeon survivor
suspect swimmer system talking tall tattoo teacher team teen teenage teenager tele television
temple terminal terrorist testing thief thin third thug thugs tiger time titan toilet tourist
tower town townsperson trader train trainee trainer translator trash treasure trek tv universe
vampire various victim villager visitor voice voices volunteer waiter waitress wannabee war
warrior watchman water weasel wedding white widow wife witch witness woman women worker world
wrestler yellow young zoo zookeeper
""".split())
# Words credits do number, but that are somebody's name more often.
NAMES = set("""
adam alex amber amy angela anna annie austin baker barbie bart batman baxter beauty ben bill
billy bob boba bravo brown bruce carolyn carter charlie chloe christian christopher chuck claire
clark cooper daisy dallas dan daniel dave david diana dick diego dixon dora drake ed edoardo
elizabeth ella elvis emma eric eve felicity footnote ford frank frankie fred george giorgio
gloria grace hank hannah harry harvard hazel henry holmes hood hoover hope houston hutterite ivy
jack jackie james jane jason jay jenny jerry jesse jim jimmy joan joe john johnny joker jonathan
jordan josh juke kagan karen kay kelly ken kevin kitty lad lance lee life love lucy luis marcy
maria marie mario mark marshall martin mary mason mathilda max mccann michael mike morgan noble
olive oliver pam parker patrick paul perez peter ray ricky rita robert robin rose roy ruby sam
sarah schultz scott sean sheila sherlock shrek simone soccer steve stratton susan sydney taylor
tina titorelli tom tommy tony torre tyler victoria violet walter watson william
""".split())
# The rule says yes, but only because of an extra or a coincidence.
DROP = {
    646380: "Don't Look Up",
    782: "Gattaca",
    10637: "Remember the Titans",
    2330: "Taxi",
    294963: "Bone Tomahawk",
    18947: "The Boat That Rocked",
    243: "High Fidelity",
    310133: "Cop Car",
    11517: "Money Train",
    433501: "City of Lies",
    9683: "Bubble Boy",
    713: "The Piano",
    989662: "A Different Man",
    774531: "Young Woman and the Sea",
    9555: "Rabbit-Proof Fence",
    95608: "The Only Living Boy in New York",
    26593: "Rio Lobo",
    345934: "Air Strike",
    625651: "Family Guy Presents: Something, Something, Something, Dark Side",
    44465: "The Rich Man's Wife",
    1008102: "Rally Road Racers",
    20173: "The Barefoot Executive",
    47232: "Hotel",
    1084153: "Sneaks",
    99729: "Central Airport",
    129597: "A Woman",
    343073: "A Man of Few Words",
    1357305: "Detective Chinatown 1900",
    32274: "Cradle Will Rock",
    15264: "Tall in the Saddle",
    332210: "Storks",
    401200: "Kursk",
    5559: "Bee Movie",
    34592: "ZMD: Zombies of Mass Destruction",
    51051: "Dead Man's Bounty",
    70954: "The Hunter",
}


def fold(text):
    text = unicodedata.normalize("NFD", text or "")
    text = "".join(c for c in text if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"[’‘`´]", "'", text)


def words(text):
    text = re.sub(r"'s\b", "", fold(text))
    text = re.sub(r"(\w)['.](?=\w)", r"\1", text)
    return re.findall(r"[^\W_]+", text)


def credited_names(character):
    """"Bruce Wayne / Batman (voice)" -> ["Bruce Wayne", "Batman"]"""
    text = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", character or "")
    text = re.sub(r"\b(?:aged?|at)\s+\d+\b|\b\d+\s+years?(?:\s+old)?\b", " ", text, flags=re.I)
    return [p for p in re.split(r"\s*/\s*|\s+a\.?k\.?a\.?\s+|;|,\s+|\s+-\s+", text, flags=re.I) if p.strip()]


def job_words(characters):
    counts = Counter()
    for c in characters:
        m = re.match(r"^(.*?[^\W\d_])\s*(?:#|no\.?\s*)?\s*\d+\s*(?:\(.*)?$", c or "", re.I)
        if m:
            counts.update(set(words(m.group(1))))
    return ({w for w, n in counts.items() if n >= JOB_MIN and w not in SMALL_WORDS} | EXTRA) - NAMES


QUOTED = re.compile(r"""(^|\s)["“”'‘]([^"“”]{2,}?)["“”'’](?=\s|$)""")


def contains(title, name):
    return any(title[i:i + len(name)] == name for i in range(len(title) - len(name) + 1))


def without_article(w):
    return w[1:] if w and w[0] in ("the", "a", "an") else w


def why(title, characters, jobs):
    """The first credit that puts a character's name in the title, or None.
    characters are in billing order. Mirrors titleHasCharacter in index.html."""
    t = words(title)
    whole, in_title = without_article(t), set(t)
    heading = lambda x: x in TITLES or x in SMALL_WORDS
    plain = lambda x: x not in jobs and not heading(x) and len(x) > 1
    for order, character in enumerate(characters):
        if re.match(r"\s*(self|himself|herself|themselves|narrator)\b", character or "", re.I):
            continue
        if not any(x in in_title or x + "s" in in_title or x + "es" in in_title for x in words(character)):
            continue
        lead = order < LEADS
        for credit in credited_names(character):
            for part in [QUOTED.sub(" ", credit)] + [m[1] for m in QUOTED.findall(credit)]:
                w = without_article(words(part))
                if not w:
                    continue
                if w == whole:
                    return character
                if contains(t, w):
                    if len(w) > 1 and not all(heading(x) or (x in jobs and not lead) for x in w):
                        return character
                    if len(w) == 1 and (plain(w[0]) or (lead and not heading(w[0]))):
                        return character
                # A first or last name. "Robin of Loxley" is Robin; "Frank the Doorman" is Frank.
                name = re.split(r"\s+(?:of|the|from|in|at|on|with|for|by|and|&)\s+", part.strip())[0]
                name = re.sub(r"^(?:the|an?)\s+", "", name, flags=re.I)
                if re.search(r"\d|#|'s\b", name):
                    continue
                cased = re.sub(r"(\w)['’.](?=\w)", r"\1", unicodedata.normalize("NFC", name))
                if any(x[0].islower() and x not in SMALL_WORDS for x in re.findall(r"[^\W\d_]+", cased)):
                    continue  # "Woman buying coffee"
                n = words(name)
                if len(n) > 6 or not any(plain(x) for x in n):
                    continue
                if not lead and (len(n) < 2 or n[-1] in TITLES or any(x in jobs and x not in TITLES for x in n)):
                    continue
                if any(x in in_title and not heading(x) and len(x) > 1 for x in n):
                    return character
                last = n[-1]
                if plain(last) and len(last) > 2 and (last + "s" in in_title or last + "es" in in_title):
                    return character  # "Meet the Fockers"
    return None


def characters_of(film_id):
    return [c.get("character") or "" for c in tmdbcache.get("/movie/%d/credits" % film_id, max_age=CAST_MAX_AGE)["cast"]]


def pool_films(html):
    actor_ids = json.loads(re.search(r"const ACTOR_IDS = (\{.*?\});", html).group(1))
    today = datetime.date.today().isoformat()
    films = {}
    with ThreadPoolExecutor(10) as ex:
        casts = ex.map(lambda i: tmdbcache.get("/person/%d/movie_credits" % i).get("cast", []), actor_ids.values())
        for name, cast in zip(actor_ids, casts):
            for m in model.eligible_credits(name, cast, today):
                films[m["id"]] = m["title"]
    return films


def main():
    html = PAGE.read_text(encoding="utf-8")
    films = pool_films(html)
    casts = {}
    with ThreadPoolExecutor(12) as ex:
        for n, (i, c) in enumerate(zip(films, ex.map(characters_of, films)), 1):
            casts[i] = c
            if n % 1000 == 0:
                print("%d / %d films" % (n, len(films)), flush=True)
    jobs = job_words(c for cast in casts.values() for c in cast)

    if "--show" in sys.argv:
        i = int(sys.argv[sys.argv.index("--show") + 1])
        title = films.get(i) or tmdbcache.get("/movie/%d" % i)["title"]
        print(title, "->", "dropped by hand" if i in DROP else why(title, characters_of(i), jobs))
        return

    fits = {i for i, title in films.items() if why(title, casts[i], jobs)}
    for i in set(DROP) - fits:
        print("DROP no longer needed:", DROP[i])
    ids = fits - set(DROP)
    print("%d films, %d with a character's name in the title, %d job words" % (len(films), len(ids), len(jobs)))
    block = "\n".join([
        "// <character-data>",
        "// Built by v2/research/build_characters.py. TMDb ids of the pool's films with a",
        "// character's name in the title, and the words the rule treats as jobs or",
        "// descriptions rather than names. Don't edit by hand; re-run the script to refresh.",
        'const CHARACTERS_LISTED = "%s"; // the day the list was built' % datetime.date.today().isoformat(),
        "const CHARACTER_TITLE_IDS = %s;" % json.dumps(sorted(ids), separators=(",", ":")),
        "const CHARACTER_TITLE_NOT = %s; // ruled out by hand" % json.dumps(sorted(DROP), separators=(",", ":")),
        'const CHARACTER_JOB_WORDS = new Set("%s".split(" "));' % " ".join(sorted(jobs)),
        'const CHARACTER_TITLES = new Set("%s".split(" "));' % " ".join(sorted(TITLES)),
        'const CHARACTER_SMALL_WORDS = new Set("%s".split(" "));' % " ".join(sorted(SMALL_WORDS)),
        "// </character-data>"])
    if "--write" in sys.argv:
        html, n = re.subn(r"// <character-data>.*?// </character-data>", lambda m: block, html, flags=re.S)
        if n != 1:
            raise SystemExit("Expected one <character-data> block, found %d." % n)
        PAGE.write_text(html, encoding="utf-8")
        print("index.html updated (%d KB)" % (len(block) // 1024))


if __name__ == "__main__":
    main()
