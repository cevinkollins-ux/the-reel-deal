#!/usr/bin/env python3
"""Most popular and lowest-percentage answers of MovieGrid puzzles, as Markdown.

    python3 v2/research/build_moviegrid_answers.py <dir of saved pages>

Reads pages saved from https://moviegrid.io/archived/N (*.html) and prints the
table in moviegrid_categories.md, one line per square, newest puzzle first. It
fetches nothing: save the pages slowly (one every 15-25 seconds), and only the
ones the table doesn't have yet.

Each page carries, for each of its nine squares (0-8, left to right, top to
bottom), the most picked film with its count (popularMovies) and the film with
the lowest percentage (lowestPercentages). It has no full answer list.
"""
import json
import re
import sys
from pathlib import Path

CHUNK = re.compile(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)')


def value_after(text, key):
    """The JSON value that follows "key": in text."""
    at = text.index(f'"{key}":') + len(key) + 3
    return json.JSONDecoder().raw_decode(text[at:].lstrip())[0]


def read_page(path):
    text = "".join(json.loads(f'"{m}"') for m in CHUNK.findall(path.read_text()))
    game = value_after(text, "gameData")
    clues = {c["location"]: c["name"] for c in game["clues"]}
    popular = {int(p["gridBoxLocation"]): p for p in value_after(text, "popularMovies")}
    lowest = {int(p["gridboxlocation"]): p for p in value_after(text, "lowestPercentages")}
    month, day, year = game["gameDate"].split("/")
    squares = []
    for box in range(9):
        row, col = divmod(box, 3)
        squares.append((clues[f"y{row + 1}"], clues[f"x{col + 1}"], popular.get(box), lowest.get(box)))
    return f"{year}-{month}-{day}", game["id"], squares


def main():
    pages = sorted((read_page(p) for p in Path(sys.argv[1]).glob("*.html")), reverse=True)
    print("| Date | # | Actor | Column | Most popular | Lowest percentage |")
    print("|---|---|---|---|---|---|")
    for date, number, squares in pages:
        for actor, column, top, low in squares:
            top_text = low_text = "—"
            if top:
                share = 100 * top["movieCount"] / top["totalGuessCount"]
                top_text = f'{top["movie"]} ({top["movieCount"]:,}, {share:.1f}%)'
            if low:
                low_text = f'{low["movie"]} ({low["percentage"]}%)'
            cells = [date, str(number), actor, column, top_text, low_text]
            print("| " + " | ".join(c.replace("|", "\\|") for c in cells) + " |")


if __name__ == "__main__":
    main()
