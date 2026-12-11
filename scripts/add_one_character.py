#!/usr/bin/env python3
"""Fully refresh the anime/manga character catalogue from Wikidata.

Each run replaces src/data.js only after every result page has been fetched.
If Wikidata fails or returns no eligible records, the existing catalogue is kept.
This script maintains encyclopedia data only; it does not implement random draws.
"""
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_FILE = ROOT / "src" / "data.js"
ENDPOINT = "https://query.wikidata.org/sparql"
PAGE_SIZE = 500
MAX_RETRIES = 5

QUERY_TEMPLATE = """
SELECT ?character
       (SAMPLE(?characterLabel) AS ?characterLabel)
       (SAMPLE(?workLabel) AS ?workLabel)
       (SAMPLE(?characterDescription) AS ?characterDescription)
WHERE {
  ?character wdt:P31/wdt:P279* wd:Q95074 .
  ?character wdt:P1441 ?work .
  ?work wdt:P31/wdt:P279* ?workType .
  VALUES ?workType { wd:Q1107 wd:Q8274 }
  SERVICE wikibase:label {
    bd:serviceParam wikibase:language "zh-tw,zh-hant,zh,en,ja".
  }
  OPTIONAL {
    ?character schema:description ?characterDescription .
    FILTER(LANG(?characterDescription) IN ("zh", "zh-tw", "zh-hant", "en", "ja"))
  }
  FILTER(STR(?character) > "__CURSOR__")
}
GROUP BY ?character
ORDER BY ?character
LIMIT __LIMIT__
"""

def fetch_page(cursor):
    query = QUERY_TEMPLATE.replace("__CURSOR__", cursor).replace("__LIMIT__", str(PAGE_SIZE))
    url = ENDPOINT + "?" + urllib.parse.urlencode({"query": query, "format": "json"})
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/sparql-results+json",
            "User-Agent": "SweetPotatoAnimeArchive/1.0 (GitHub Actions; full daily catalogue refresh)"
        },
    )
    last_error = None
    for attempt in range(MAX_RETRIES):
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                payload = json.loads(response.read().decode("utf-8"))
            return payload["results"]["bindings"]
        except Exception as error:
            last_error = error
            if attempt + 1 < MAX_RETRIES:
                time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"Wikidata page request failed after {MAX_RETRIES} attempts: {last_error}")

def build_record(item):
    qid = item["character"]["value"].rsplit("/", 1)[-1]
    name = item.get("characterLabel", {}).get("value", "").strip()
    work = item.get("workLabel", {}).get("value", "").strip()
    if not name or not work:
        return None
    description = item.get("characterDescription", {}).get("value", "").strip()
    return {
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

def main():
    records = {}
    cursor = ""
    pages = 0

    while True:
        rows = fetch_page(cursor)
        pages += 1
        if not rows:
            break

        for item in rows:
            record = build_record(item)
            if record:
                records[record["sourceId"]] = record

        next_cursor = rows[-1]["character"]["value"]
        if next_cursor <= cursor:
            raise RuntimeError("Wikidata pagination cursor did not advance.")
        cursor = next_cursor
        print(f"Fetched page {pages}; unique eligible characters: {len(records)}")

        if len(rows) < PAGE_SIZE:
            break
        time.sleep(1)

    if not records:
        raise RuntimeError("Wikidata returned zero eligible characters; keeping existing catalogue unchanged.")

    ordered = sorted(records.values(), key=lambda record: (record["name"].casefold(), record["sourceId"]))
    output = (
        "// Fully refreshed from Wikidata on each scheduled run.\n"
        "// Each record retains its source link; structured data is CC0.\n"
        "export const CHARACTERS = " + json.dumps(ordered, ensure_ascii=False, indent=2) + ";\n"
        "export const RARITY_ORDER = {UR:5,SSR:4,SR:3,R:2,N:1};\n"
        "export const RARITY_RATES = [];\n"
    )
    temp_file = DATA_FILE.with_suffix(".js.tmp")
    temp_file.write_text(output, encoding="utf-8")
    temp_file.replace(DATA_FILE)
    print(f"Full refresh complete: {len(ordered)} characters from {pages} result page(s).")

if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print(f"Daily full catalogue refresh failed: {error}", file=sys.stderr)
        sys.exit(1)
