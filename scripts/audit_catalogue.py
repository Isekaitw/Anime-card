#!/usr/bin/env python3
"""Cross-check a reproducible sample of the Wikidata anime/manga character catalogue.

Sources:
1) DuckDuckGo HTML search results (browser-search evidence: title, snippet, URL).
2) AniList GraphQL public API (independent character/work catalogue).

The script never edits the website catalogue. It writes resumable JSONL progress,
CSV detail, and a JSON summary.
"""
import argparse
import csv
import difflib
import html
from html.parser import HTMLParser
import json
import random
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ANILIST_URL = "https://graphql.anilist.co"
DDG_URL = "https://html.duckduckgo.com/html/"
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"
LANGUAGES = ("zh-tw", "zh-hant", "zh-hk", "zh-mo", "zh", "zh-cn", "en", "en-gb", "ja")

GRAPHQL = """
query ($search: String) {
  Character(search: $search, sort: SEARCH_MATCH) {
    id
    name { full native alternative }
    media(perPage: 30) {
      nodes {
        type
        title { romaji english native }
      }
    }
  }
}
"""

def norm(value):
    value = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return "".join(ch for ch in value if ch.isalnum())

def similarity(a, b):
    aa, bb = norm(a), norm(b)
    if not aa or not bb:
        return 0.0
    if aa == bb or aa in bb or bb in aa:
        return 1.0
    return difflib.SequenceMatcher(None, aa, bb).ratio()

def preferred(entity, field):
    terms = entity.get(field, {})
    for language in LANGUAGES:
        value = terms.get(language, {}).get("value", "")
        if value and value.strip():
            return value.strip()
    return ""

def raw_records(path):
    records = {}
    with Path(path).open(encoding="utf-8") as source:
        for line in source:
            if not line.strip():
                continue
            item = json.loads(line)
            if item.get("type") != "record":
                continue
            row = item.get("row", {})
            entities = item.get("entities", {})
            char_uri = row.get("character", {}).get("value", "")
            work_value = row.get("works", {}).get("value", "")
            if not char_uri or not work_value:
                continue
            qid = char_uri.rsplit("/", 1)[-1]
            name = preferred(entities.get(qid, {}), "labels")
            roman = entities.get(qid, {}).get("labels", {}).get("en", {}).get("value", "")
            work = ""
            for uri in work_value.split("|"):
                if uri.startswith("http"):
                    work = preferred(entities.get(uri.rsplit("/", 1)[-1], {}), "labels")
                    if work:
                        break
            if not name or not work or re.fullmatch(r"Q\d+", name) or re.fullmatch(r"Q\d+", work):
                continue
            records[qid] = {
                "id": qid, "name": name, "roman": roman if roman != name else "",
                "work": work, "description": preferred(entities.get(qid, {}), "descriptions"),
                "source_url": "https://www.wikidata.org/wiki/" + qid,
            }
    return list(records.values())

class DDGParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.results = []
        self.current = None
        self.capture = None
        self.depth = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = attrs.get("class", "").split()
        if tag == "div" and "result" in classes and "result__body" not in classes:
            self.current = {"title": "", "snippet": "", "url": ""}
        elif self.current is not None and tag == "a" and "result__a" in classes:
            self.current["url"] = attrs.get("href", "")
            self.capture = "title"
            self.depth = 0
        elif self.current is not None and tag in ("a", "div") and "result__snippet" in classes:
            self.capture = "snippet"
            self.depth = 0
        elif self.capture:
            self.depth += 1

    def handle_endtag(self, tag):
        if self.capture:
            if tag in ("a", "div") and self.depth <= 0:
                self.capture = None
            else:
                self.depth -= 1
        if tag == "div" and self.current is not None:
            if self.current.get("title") or self.current.get("snippet"):
                self.results.append(self.current)
            self.current = None

    def handle_data(self, data):
        if self.current is not None and self.capture:
            self.current[self.capture] += data

def http_json(url, payload=None, headers=None, retries=5):
    body = None
    request_headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        request_headers.update(headers)
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        request_headers["Content-Type"] = "application/json"
    for attempt in range(retries):
        req = urllib.request.Request(url, data=body, headers=request_headers)
        try:
            with urllib.request.urlopen(req, timeout=35) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or attempt + 1 >= retries:
                raise
            wait = min(90, 10 * (2 ** attempt))
            print(f"HTTP {exc.code}; retrying in {wait}s", flush=True)
            time.sleep(wait)
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
            if attempt + 1 >= retries:
                raise
            time.sleep(min(45, 5 * (2 ** attempt)))
    raise RuntimeError("HTTP retry loop exhausted")

def anilist_lookup(record):
    search = record["roman"] or record["name"]
    payload = http_json(ANILIST_URL, {"query": GRAPHQL, "variables": {"search": search}})
    char = payload.get("data", {}).get("Character")
    if not char:
        return {"found": False, "character_id": "", "matched_name": "", "name_score": 0,
                "work_match": False, "matched_work": "", "work_score": 0, "titles": []}
    names = [char.get("name", {}).get("full", ""), char.get("name", {}).get("native", "")]
    names += char.get("name", {}).get("alternative", []) or []
    name_score = max([similarity(record["name"], n) for n in names] +
                     [similarity(record["roman"], n) for n in names if record["roman"]] + [0])
    media = []
    for node in (char.get("media") or {}).get("nodes", []):
        titles = node.get("title") or {}
        media.extend([titles.get("romaji", ""), titles.get("english", ""), titles.get("native", "")])
    work_score = max([similarity(record["work"], title) for title in media if title] + [0])
    best_work = max(media, key=lambda title: similarity(record["work"], title), default="")
    return {
        "found": True, "character_id": char.get("id", ""),
        "matched_name": char.get("name", {}).get("full", ""),
        "name_score": round(name_score, 3),
        "work_match": work_score >= 0.78, "matched_work": best_work,
        "work_score": round(work_score, 3), "titles": media[:30],
    }

def browser_search(record):
    terms = [record["roman"], record["name"], record["work"]]
    terms = [x for x in terms if x]
    query = '"' + '" "'.join(terms[:2]) + '" ' + '"' + record["work"] + '" character anime manga'
    url = DDG_URL + "?" + urllib.parse.urlencode({"q": query, "kl": "wt-wt"})
    request = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "en-US,en;q=0.9,zh-TW;q=0.8",
    })
    with urllib.request.urlopen(request, timeout=35) as response:
        page = response.read().decode("utf-8", errors="replace")
    parser = DDGParser()
    parser.feed(page)
    results = parser.results[:8]
    cleaned = []
    for result in results:
        link = html.unescape(result.get("url", ""))
        if link.startswith("//"):
            link = "https:" + link
        if "uddg=" in link:
            try:
                link = urllib.parse.parse_qs(urllib.parse.urlparse(link).query).get("uddg", [link])[0]
            except Exception:
                pass
        cleaned.append({
            "title": " ".join(result.get("title", "").split()),
            "snippet": " ".join(result.get("snippet", "").split()),
            "url": link,
        })
    combined = norm(" ".join(x["title"] + " " + x["snippet"] for x in cleaned))
    name_terms = [norm(record["roman"]), norm(record["name"])]
    name_hit = any(term and (term in combined or similarity(term, combined) > 0.82) for term in name_terms)
    work_term = norm(record["work"])
    work_hit = bool(work_term and (work_term in combined or similarity(work_term, combined) > 0.82))
    return {"results": cleaned, "name_hit": name_hit, "work_hit": work_hit,
            "result_count": len(cleaned)}

def classify(anilist, browser):
    third_name = anilist["found"] and anilist["name_score"] >= 0.78
    third_work = third_name and anilist["work_match"]
    search_both = browser["name_hit"] and browser["work_hit"]
    if third_work and search_both:
        return "confirmed"
    if (third_work and browser["name_hit"]) or (third_name and search_both):
        return "probable"
    if third_name or browser["name_hit"] or browser["work_hit"]:
        if third_name and anilist["work_score"] < 0.45 and browser["work_hit"]:
            return "needs_review"
        return "partial"
    if anilist["found"] or browser["result_count"]:
        return "needs_review"
    return "not_found"

def self_test():
    assert similarity("進擊的巨人", "進擊的巨人") == 1
    assert similarity("Attack on Titan", "Attack on Titan") == 1
    a = {"found": True, "name_score": .99, "work_match": True, "work_score": .99}
    b = {"name_hit": True, "work_hit": True}
    assert classify(a, b) == "confirmed"
    assert classify({"found": False, "name_score": 0, "work_match": False, "work_score": 0},
                    {"name_hit": False, "work_hit": False, "result_count": 0}) == "not_found"
    print("Audit self-tests passed.")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input")
    parser.add_argument("--sample-size", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=20261230)
    parser.add_argument("--output", default="audit-output")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    if not args.input:
        parser.error("--input is required")
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    all_records = raw_records(args.input)
    if len(all_records) < args.sample_size:
        raise RuntimeError(f"Only {len(all_records)} unique valid records; need {args.sample_size}")
    sample = sorted(random.Random(args.seed).sample(all_records, args.sample_size), key=lambda x: x["id"])
    sample_file = out / "sample_manifest.json"
    sample_file.write_text(json.dumps({"seed": args.seed, "population": len(all_records),
        "sample_size": len(sample), "records": sample}, ensure_ascii=False, indent=2), encoding="utf-8")
    progress = out / "audit-progress.jsonl"
    completed = {}
    if progress.exists():
        with progress.open(encoding="utf-8") as stream:
            for line in stream:
                if line.strip():
                    item = json.loads(line)
                    completed[item["id"]] = item
    print(f"Population={len(all_records)}; sample={len(sample)}; resumed={len(completed)}", flush=True)
    with progress.open("a", encoding="utf-8") as sink:
        for index, record in enumerate(sample, 1):
            if record["id"] in completed:
                continue
            result = {"id": record["id"], "name": record["name"], "roman": record["roman"],
                      "work": record["work"], "wikidata_url": record["source_url"]}
            try:
                result["anilist"] = anilist_lookup(record)
            except Exception as exc:
                result["anilist"] = {"error": type(exc).__name__ + ": " + str(exc)}
            time.sleep(0.85)
            try:
                result["browser"] = browser_search(record)
            except Exception as exc:
                result["browser"] = {"error": type(exc).__name__ + ": " + str(exc),
                                     "results": [], "name_hit": False, "work_hit": False, "result_count": 0}
            if "error" in result["anilist"]:
                result["status"] = "source_error"
            elif "error" in result["browser"]:
                result["status"] = "search_error"
            else:
                result["status"] = classify(result["anilist"], result["browser"])
            sink.write(json.dumps(result, ensure_ascii=False) + "\n")
            sink.flush()
            completed[result["id"]] = result
            if len(completed) % 10 == 0:
                print(f"Audited {len(completed)}/{len(sample)}; latest={record['id']} {result['status']}", flush=True)
            time.sleep(1.15)
    ordered = [completed[x["id"]] for x in sample if x["id"] in completed]
    counts = {}
    for item in ordered:
        counts[item["status"]] = counts.get(item["status"], 0) + 1
    summary = {
        "population_unique_valid_records": len(all_records),
        "sample_size": len(sample), "seed": args.seed,
        "completed": len(ordered), "status_counts": counts,
        "method": "Fixed-seed random sample; DuckDuckGo browser-search snippets/URLs cross-checked against AniList GraphQL character and associated media titles.",
        "caveat": "Automated cross-check, not a human-certified ground-truth audit. Partial, ambiguous, source-error, and search-error records require manual review.",
    }
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    with (out / "audit-details.csv").open("w", encoding="utf-8-sig", newline="") as target:
        fields = ["id", "name", "roman", "work", "status", "anilist_name", "anilist_name_score",
                  "anilist_work", "anilist_work_score", "browser_name_hit", "browser_work_hit",
                  "browser_results", "wikidata_url"]
        writer = csv.DictWriter(target, fieldnames=fields)
        writer.writeheader()
        for item in ordered:
            ani = item.get("anilist", {})
            browser = item.get("browser", {})
            writer.writerow({
                "id": item["id"], "name": item["name"], "roman": item["roman"], "work": item["work"],
                "status": item["status"], "anilist_name": ani.get("matched_name", ""),
                "anilist_name_score": ani.get("name_score", ""), "anilist_work": ani.get("matched_work", ""),
                "anilist_work_score": ani.get("work_score", ""), "browser_name_hit": browser.get("name_hit", ""),
                "browser_work_hit": browser.get("work_hit", ""),
                "browser_results": json.dumps(browser.get("results", []), ensure_ascii=False),
                "wikidata_url": item["wikidata_url"],
            })
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    if len(ordered) != len(sample):
        raise RuntimeError(f"Audit incomplete: {len(ordered)}/{len(sample)}")

if __name__ == "__main__":
    main()
