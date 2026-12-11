#!/usr/bin/env python3
"""Append at most one sourced character record from Wikidata per scheduled run.

This only updates the encyclopedia data file. It does not enable or implement
random draws, paid features, or any gameplay economy.
"""
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_FILE = ROOT / "src" / "data.js"
ENDPOINT = "https://query.wikidata.org/sparql"
QUERY = """
SELECT ?character ?characterLabel ?workLabel ?characterDescription WHERE {
  ?character wdt:P31/wdt:P279* wd:Q95074 .
  ?character wdt:P1441 ?work .
  SERVICE wikibase:label { bd:serviceParam wikibase:language "zh-tw,zh-hant,zh,en,ja". }
  OPTIONAL {
    ?character schema:description ?characterDescription .
    FILTER(LANG(?characterDescription) IN ("zh", "zh-tw", "zh-hant", "en", "ja"))
  }
}
LIMIT 100
"""

def load_characters():
    source = DATA_FILE.read_text(encoding="utf-8")
    match = re.search(r"export const CHARACTERS = (\[.*?\]);", source, re.S)
    if not match:
        raise RuntimeError("Could not find CHARACTERS array in src/data.js")
    return json.loads(match.group(1))

def fetch_candidates():
    url = ENDPOINT + "?" + urllib.parse.urlencode({"query": QUERY, "format": "json"})
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/sparql-results+json",
            "User-Agent": "SweetPotatoAnimeArchive/1.0 (GitHub Actions; daily catalogue sync)"
        },
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        payload = json.loads(response.read().decode("utf-8"))
    return payload["results"]["bindings"]

def main():
    characters = load_characters()
    known = {c.get("sourceId") for c in characters if c.get("sourceId")}
    candidates = fetch_candidates()

    for item in candidates:
        qid = item["character"]["value"].rsplit("/", 1)[-1]
        if qid in known:
            continue
        name = item.get("characterLabel", {}).get("value", "").strip()
        work = item.get("workLabel", {}).get("value", "").strip()
        if not name or not work:
            continue
        description = item.get("characterDescription", {}).get("value", "").strip()
        record = {
            "id": qid,
            "sourceId": qid,
            "sourceUrl": "https://www.wikidata.org/wiki/" + qid,
            "name": name,
            "roman": "",
            "anime": work,
            "rarity": "R",
            "symbol": "✦",
            "element": "待分類",
            "bio": description or ("資料來源：Wikidata。作品：" + work),
            "bg": "linear-gradient(145deg,#4b638b,#26324e)"
        }
        characters.append(record)
        DATA_FILE.write_text(
            "// Automatically maintained: at most one new record is appended per daily run.\n"
            "// Source: Wikidata structured data (CC0); each record retains its source link.\n"
            "export const CHARACTERS = " + json.dumps(characters, ensure_ascii=False, indent=2) + ";\n"
            "export const RARITY_ORDER = {UR:5,SSR:4,SR:3,R:2,N:1};\n"
            "export const RARITY_RATES = [];\n",
            encoding="utf-8",
        )
        print(f"Added one character: {name} ({qid}) from {work}")
        return 0

    print("No new eligible character found in this run; data file unchanged.")
    return 0

if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print(f"Daily character sync failed: {error}", file=sys.stderr)
        sys.exit(1)
