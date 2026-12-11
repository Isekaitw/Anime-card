#!/usr/bin/env python3
"""Initial full import, then weekly incremental additions from Wikidata.

The first successful run imports all matching anime/manga character entries.
Later runs query entries modified since the last successful sync and append
only QIDs not already present. Existing records are deliberately not replaced.
The data is encyclopedia content only; no random draw logic is included.
"""
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_FILE = ROOT / "src" / "data.js"
ENDPOINT = "https://query.wikidata.org/sparql"
PAGE_SIZE = 300
MAX_RETRIES = 5

BASE_QUERY = """
SELECT ?character
       (SAMPLE(?characterLabel) AS ?characterName)
       (SAMPLE(?workLabel) AS ?workName)
       (SAMPLE(?characterDescription) AS ?characterBio)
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
  __DATE_FILTER__
  FILTER(STR(?character) > "__CURSOR__")
}
GROUP BY ?character
ORDER BY ?character
LIMIT __LIMIT__
"""

def read_database():
    source = DATA_FILE.read_text(encoding="utf-8")
    match = re.search(r"export const CHARACTERS = (\[.*?\]);", source, re.S)
    if not match:
        raise RuntimeError("Could not parse CHARACTERS array in src/data.js")
    characters = json.loads(match.group(1))
    sync_match = re.search(r'export const LAST_SYNC = "([^"]*)";', source)
    last_sync = sync_match.group(1) if sync_match else ""
    return characters, last_sync

def fetch_page(cursor, last_sync):
    date_filter = ""
    if last_sync:
        date_filter = (
            '?character schema:dateModified ?modified .\n'
            f'  FILTER(?modified > "{last_sync}"^^xsd:dateTime)'
        )
    query = BASE_QUERY.replace("__DATE_FILTER__", date_filter)
    query = query.replace("__CURSOR__", cursor).replace("__LIMIT__", str(PAGE_SIZE))
    url = ENDPOINT + "?" + urllib.parse.urlencode({"query": query, "format": "json"})
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/sparql-results+json",
            "User-Agent": "SweetPotatoAnimeArchive/1.0 (GitHub Actions; weekly incremental catalogue sync)"
        },
    )
    last_error = None
    for attempt in range(MAX_RETRIES):
        try:
            with urllib.request.urlopen(request, timeout=180) as response:
                payload = json.loads(response.read().decode("utf-8"))
            return payload["results"]["bindings"]
        except Exception as error:
            last_error = error
            if attempt + 1 < MAX_RETRIES:
                time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"Wikidata request failed after {MAX_RETRIES} attempts: {last_error}")

def value_of(item, *keys):
    """Return the first non-empty SPARQL binding value."""
    for key in keys:
        value = item.get(key, {}).get("value", "")
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""

def build_record(item):
    character_uri = value_of(item, "character")
    if not character_uri:
        return None

    qid = character_uri.rsplit("/", 1)[-1]
    # Label-service output aliases are deliberately distinct from the
    # automatically generated ?characterLabel / ?workLabel variables.
    name = value_of(item, "characterName", "characterLabel") or qid
    work_uri = value_of(item, "work")
    work = value_of(item, "workName", "workLabel")
    if not work:
        work = work_uri.rsplit("/", 1)[-1] if work_uri else "作品未標示"

    description = value_of(item, "characterBio", "characterDescription")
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
    existing, last_sync = read_database()
    known_ids = {
        str(item.get("sourceId") or item.get("id"))
        for item in existing
        if item.get("sourceId") or item.get("id")
    }
    first_import = not existing
    sync_started = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    cursor = ""
    pages = 0
    added = []

    while True:
        rows = fetch_page(cursor, "" if first_import else last_sync)
        pages += 1
        if not rows:
            break

        page_added = 0
        page_skipped = 0
        for item in rows:
            record = build_record(item)
            if not record:
                page_skipped += 1
                continue
            if record["sourceId"] not in known_ids:
                known_ids.add(record["sourceId"])
                added.append(record)
                page_added += 1

        if pages == 1:
            sample = rows[0]
            print("SPARQL first-row fields: " + ", ".join(sorted(sample.keys())))
        print(
            f"Fetched page {pages}: rows={len(rows)}, "
            f"new={page_added}, skipped={page_skipped}, total_new={len(added)}"
        )

        next_cursor = rows[-1]["character"]["value"]
        if next_cursor <= cursor:
            raise RuntimeError("Wikidata pagination cursor did not advance.")
        cursor = next_cursor
        print(f"Fetched page {pages}; new records found: {len(added)}")
        if len(rows) < PAGE_SIZE:
            break
        time.sleep(1)

    if first_import and not added:
        raise RuntimeError(
            f"Initial Wikidata import returned zero usable records after {pages} page(s); "
            "database left unchanged. Check the per-page field diagnostics above."
        )

    combined = existing + added
    combined.sort(key=lambda record: (record.get("name", "").casefold(), str(record.get("sourceId") or record.get("id"))))
    output = (
        "// Initial full import; subsequent weekly runs append only unseen Wikidata character IDs.\n"
        "// Existing records are not downloaded again or overwritten.\n"
        "export const CHARACTERS = " + json.dumps(combined, ensure_ascii=False, indent=2) + ";\n"
        f'export const LAST_SYNC = "{sync_started}";\n'
        "export const RARITY_ORDER = {UR:5,SSR:4,SR:3,R:2,N:1};\n"
        "export const RARITY_RATES = [];\n"
    )
    temp_file = DATA_FILE.with_suffix(".js.tmp")
    temp_file.write_text(output, encoding="utf-8")
    temp_file.replace(DATA_FILE)
    mode = "initial full import" if first_import else "weekly incremental import"
    print(f"{mode} complete: {len(added)} new records added; {len(combined)} total characters across {pages} page(s).")

if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print(f"Weekly catalogue sync failed: {error}", file=sys.stderr)
        sys.exit(1)
