#!/usr/bin/env python3
"""Import Wikidata character records into the site's stable catalogue schema.

SPARQL discovers character/work IDs; the Wikidata Action API supplies labels
and descriptions in batches. Records without human-readable character and work
labels are skipped rather than being stored with QIDs as display names.
"""
import argparse
import email.utils
import json
import re
import sys
import time
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from unittest import mock
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_FILE = ROOT / "src" / "data.js"
PENDING_FILE = ROOT / "scripts" / "pending_characters.json"
RAW_FILE = ROOT / "scripts" / "wikidata_raw_snapshot.jsonl"
SPARQL_ENDPOINT = "https://query.wikidata.org/sparql"
API_ENDPOINT = "https://www.wikidata.org/w/api.php"
PAGE_SIZE = 100
API_BATCH_SIZE = 50
MAX_RETRIES = 10
PAGE_DELAY_SECONDS = 3
API_BATCH_DELAY_SECONDS = 1
LANGUAGES = ("zh-tw", "zh-hant", "zh-hk", "zh-mo", "zh", "zh-cn", "en", "en-gb", "ja")
USER_AGENT = (
    "SweetPotatoAnimeArchive/1.1 "
    "(https://github.com/Isekaitw/Anime-card; GitHub Actions catalogue sync)"
)

BASE_QUERY = """
PREFIX schema: <http://schema.org/>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
SELECT ?character (GROUP_CONCAT(DISTINCT STR(?work); SEPARATOR="|") AS ?works)
WHERE {
  ?character wdt:P31/wdt:P279* wd:Q95074 .
  ?character wdt:P1441 ?work .
  ?work wdt:P31/wdt:P279* ?workType .
  VALUES ?workType { wd:Q1107 wd:Q8274 }
  __DATE_FILTER__
  FILTER(STR(?character) > "__CURSOR__")
}
GROUP BY ?character
ORDER BY ?character
LIMIT __LIMIT__
"""


def is_retryable_api_error(payload):
    """Wikidata can report transient failures in HTTP 200 JSON responses."""
    if not isinstance(payload, dict):
        return False
    error = payload.get("error")
    if not isinstance(error, dict):
        return False
    return str(error.get("code", "")).lower() in {
        "maxlag", "readonly", "ratelimited", "throttled",
    }


def retry_delay(error, attempt):
    retry_after = None
    if isinstance(error, urllib.error.HTTPError):
        retry_after = error.headers.get("Retry-After")
    elif isinstance(error, dict):
        # maxlag responses include the service lag in seconds. Wait a little
        # longer than the reported lag, while retaining a bounded backoff.
        try:
            lag = float(error.get("lag", 0))
            if lag > 0:
                # Wikidata can keep reporting the same lag while its query
                # service is overloaded. Increase the wait on each retry
                # instead of retrying at the same short interval.
                lag_delay = max(5, int(lag) + 5)
                backoff_delay = min(180, 15 * (2 ** attempt))
                return min(180, max(lag_delay, backoff_delay))
        except (TypeError, ValueError, OverflowError):
            pass
    if retry_after:
        try:
            return max(1, int(retry_after))
        except ValueError:
            try:
                retry_date = email.utils.parsedate_to_datetime(retry_after)
                return max(1, int(retry_date.timestamp() - time.time()))
            except (TypeError, ValueError, OverflowError):
                pass
    return min(180, 15 * (2 ** attempt))


def request_json(url, data=None, description="Wikidata request"):
    last_error = None
    for attempt in range(MAX_RETRIES):
        request = urllib.request.Request(
            url,
            data=data,
            headers={
                "Accept": "application/sparql-results+json, application/json",
                "User-Agent": USER_AGENT,
            },
            method="POST" if data is not None else "GET",
        )
        try:
            with urllib.request.urlopen(request, timeout=180) as response:
                payload = json.loads(response.read().decode("utf-8"))
            if is_retryable_api_error(payload):
                last_error = payload["error"]
            else:
                return payload
        except urllib.error.HTTPError as error:
            last_error = error
            if error.code not in (429, 500, 502, 503, 504):
                raise RuntimeError(f"{description} failed: HTTP {error.code}") from error
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as error:
            # RemoteDisconnected / connection resets may escape urllib as
            # http.client errors rather than URLError. Treat them as transient
            # so the same request is retried without advancing pagination.
            last_error = error

        if attempt + 1 < MAX_RETRIES:
            delay = retry_delay(last_error, attempt)
            print(
                f"{description} temporarily unavailable ({last_error}); "
                f"retrying in {delay}s ({attempt + 1}/{MAX_RETRIES - 1}).",
                flush=True,
            )
            time.sleep(delay)

    raise RuntimeError(
        f"{description} failed after {MAX_RETRIES} attempts: {last_error}"
    )


def read_database():
    source = DATA_FILE.read_text(encoding="utf-8")
    match = re.search(r"export const CHARACTERS = (\[.*?\]);", source, re.S)
    if not match:
        raise RuntimeError("Could not parse CHARACTERS array in src/data.js")
    characters = json.loads(match.group(1))
    sync_match = re.search(r'export const LAST_SYNC = "([^"]*)";', source)
    last_sync = sync_match.group(1) if sync_match else ""
    return characters, last_sync


def fetch_page(cursor, last_sync, limit=PAGE_SIZE):
    date_filter = ""
    if last_sync:
        date_filter = (
            '?character schema:dateModified ?modified .\n'
            f'  FILTER(?modified > "{last_sync}"^^xsd:dateTime)'
        )
    query = BASE_QUERY.replace("__DATE_FILTER__", date_filter)
    query = query.replace("__CURSOR__", cursor).replace("__LIMIT__", str(limit))
    body = urllib.parse.urlencode({"query": query, "format": "json"}).encode("utf-8")
    payload = request_json(
        SPARQL_ENDPOINT,
        data=body,
        description="Wikidata SPARQL query",
    )
    return payload["results"]["bindings"]


def fetch_entities(qids):
    entities = {}
    unique_ids = sorted(set(qids))
    for start in range(0, len(unique_ids), API_BATCH_SIZE):
        batch = unique_ids[start:start + API_BATCH_SIZE]
        params = {
            "action": "wbgetentities",
            "ids": "|".join(batch),
            "props": "labels|descriptions",
            "languages": "|".join(LANGUAGES),
            "format": "json",
            "maxlag": "5",
        }
        url = API_ENDPOINT + "?" + urllib.parse.urlencode(params)
        payload = request_json(url, description="Wikidata entity API")
        if payload.get("error"):
            raise RuntimeError("Wikidata entity API returned an error: " + str(payload["error"]))
        batch_entities = payload.get("entities")
        if not isinstance(batch_entities, dict):
            raise RuntimeError("Wikidata entity API returned no entities object.")
        missing = sorted(set(batch) - set(batch_entities))
        if missing:
            raise RuntimeError("Wikidata entity API omitted requested ID " + missing[0])
        entities.update(batch_entities)
        if start + API_BATCH_SIZE < len(unique_ids):
            time.sleep(API_BATCH_DELAY_SECONDS)
    return entities


def preferred_text(entity, field):
    terms = entity.get(field, {})
    for language in LANGUAGES:
        term = terms.get(language, {})
        value = term.get("value", "")
        if value and value.strip():
            return value.strip()
    return ""


def work_uris(row):
    # New query returns all related works; retain compatibility with older responses.
    grouped = row.get("works", {}).get("value", "")
    if grouped:
        return [value for value in grouped.split("|") if value.startswith("http")]
    legacy = (row.get("work") or row.get("sampleWork") or {}).get("value", "")
    return [legacy] if legacy else []


def build_record(row, entities):
    character_uri = row.get("character", {}).get("value", "")
    candidate_work_uris = work_uris(row)
    if not character_uri or not candidate_work_uris:
        return None

    qid = character_uri.rsplit("/", 1)[-1]
    character_entity = entities.get(qid, {})
    name = preferred_text(character_entity, "labels")
    work = ""
    for work_uri in candidate_work_uris:
        work_qid = work_uri.rsplit("/", 1)[-1]
        work = preferred_text(entities.get(work_qid, {}), "labels")
        if work:
            break

    # Never turn an identifier into a display name or invent a work title.
    if not name or not work or re.fullmatch(r"Q\d+", name) or re.fullmatch(r"Q\d+", work):
        return None

    description = preferred_text(character_entity, "descriptions")
    roman = character_entity.get("labels", {}).get("en", {}).get("value", "")
    return {
        "id": qid,
        "sourceId": qid,
        "sourceUrl": "https://www.wikidata.org/wiki/" + qid,
        "name": name,
        "roman": roman if roman and roman != name else "",
        "anime": work,
        "rarity": "R",
        "symbol": "✦",
        "element": "待分類",
        "bio": description or ("資料來源：Wikidata。作品：" + work),
        "bg": "linear-gradient(145deg,#4b638b,#26324e)",
    }


def run_sample(sample_limit):
    # Scan a small candidate window and return the first fully labelled records.
    # A valid SPARQL row can still lack a label in the selected languages.
    # This mode deliberately does not modify src/data.js.
    candidate_limit = min(50, max(sample_limit * 10, 10))
    rows = fetch_page("", "", limit=candidate_limit)
    if not rows:
        raise RuntimeError("Sample query returned no candidate rows.")

    qids = []
    for row in rows:
        character_uri = row.get("character", {}).get("value", "")
        if character_uri:
            qids.append(character_uri.rsplit("/", 1)[-1])
        qids.extend(uri.rsplit("/", 1)[-1] for uri in work_uris(row))
    entities = fetch_entities(qids)

    records = []
    missing_character_labels = 0
    missing_work_labels = 0
    for row in rows:
        character_uri = row.get("character", {}).get("value", "")
        character_qid = character_uri.rsplit("/", 1)[-1] if character_uri else ""
        character_name = preferred_text(entities.get(character_qid, {}), "labels")
        work_name = next((
            preferred_text(entities.get(uri.rsplit("/", 1)[-1], {}), "labels")
            for uri in work_uris(row)
            if preferred_text(entities.get(uri.rsplit("/", 1)[-1], {}), "labels")
        ), "")
        if not character_name:
            missing_character_labels += 1
        if not work_name:
            missing_work_labels += 1

        record = build_record(row, entities)
        if record:
            records.append(record)
            if len(records) >= sample_limit:
                break

    print("Sample result fields: " + ", ".join(sorted(rows[0].keys())), flush=True)
    print(
        f"Sample candidates={len(rows)}, missing_character_labels={missing_character_labels}, "
        f"missing_work_labels={missing_work_labels}",
        flush=True,
    )
    for index, record in enumerate(records, 1):
        print(
            f"SAMPLE {index}: {json.dumps({'id': record['id'], 'name': record['name'], 'anime': record['anime']}, ensure_ascii=False)}",
            flush=True,
        )
    if len(records) != sample_limit:
        raise RuntimeError(
            f"Sample validation failed: found {len(records)}/{sample_limit} fully labelled "
            f"records among {len(rows)} candidates. Database was not changed."
        )
    print(
        f"Sample validation passed: {len(records)} records have character names "
        f"and work titles. src/data.js was not modified.",
        flush=True,
    )



def run_import_one():
    """Fetch and persist exactly one complete, previously unseen character."""
    existing, _last_sync = read_database()
    known_ids = {
        str(item.get("sourceId") or item.get("id"))
        for item in existing
        if item.get("sourceId") or item.get("id")
    }
    rows = fetch_page("", "", limit=10)
    if not rows:
        raise RuntimeError("Wikidata returned no candidates; database was not changed.")

    qids = []
    for row in rows:
        character_uri = row.get("character", {}).get("value", "")
        if character_uri:
            qids.append(character_uri.rsplit("/", 1)[-1])
        qids.extend(uri.rsplit("/", 1)[-1] for uri in work_uris(row))
    entities = fetch_entities(qids)

    record = None
    for row in rows:
        candidate = build_record(row, entities)
        if candidate and candidate["sourceId"] not in known_ids:
            record = candidate
            break
    if not record:
        raise RuntimeError(
            "No complete, unseen character was found among 10 candidates; "
            "database was not changed."
        )

    combined = existing + [record]
    combined.sort(
        key=lambda item: (
            item.get("name", "").casefold(),
            str(item.get("sourceId") or item.get("id")),
        )
    )
    sync_started = (
        datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    )
    output = (
        "// Wikidata character catalogue; records follow the website's character schema.\n"
        "// Weekly sync appends unseen IDs only; existing records are not overwritten.\n"
        "export const CHARACTERS = "
        + json.dumps(combined, ensure_ascii=False, indent=2)
        + ";\n"
        + f'export const LAST_SYNC = "{sync_started}";\n'
        + "export const RARITY_ORDER = {UR:5,SSR:4,SR:3,R:2,N:1};\n"
        + "export const RARITY_RATES = [];\n"
    )
    temp_file = DATA_FILE.with_suffix(".js.tmp")
    temp_file.write_text(output, encoding="utf-8")
    temp_file.replace(DATA_FILE)
    print(
        "One-record import complete: "
        + json.dumps(
            {"id": record["id"], "name": record["name"], "anime": record["anime"],
             "total": len(combined)},
            ensure_ascii=False,
        ),
        flush=True,
    )


def checkpoint_manifest_path(run_dir):
    return run_dir / "manifest.json"


def commit_checkpoint(checkpoint_dir, run_dir, message):
    """Persist a checkpoint batch on the dedicated checkpoint branch."""
    relative = str(run_dir.relative_to(checkpoint_dir))
    subprocess.run(
        ["git", "-C", str(checkpoint_dir), "add", relative],
        check=True,
    )
    status = subprocess.run(
        ["git", "-C", str(checkpoint_dir), "diff", "--cached", "--quiet"]
    )
    if status.returncode == 0:
        return
    if status.returncode != 1:
        raise RuntimeError("Could not inspect staged checkpoint changes.")
    subprocess.run(
        ["git", "-C", str(checkpoint_dir), "commit", "-m", message],
        check=True,
    )
    subprocess.run(
        ["git", "-C", str(checkpoint_dir), "push", "origin", "HEAD:wikidata-snapshot-checkpoint"],
        check=True,
    )


def save_checkpoint_batch(checkpoint_dir, run_dir, batch_number, rows,
                          pages, total_rows, cursor, run_id, complete=False):
    """Write one immutable row batch and atomically advance its manifest."""
    run_dir.mkdir(parents=True, exist_ok=True)
    if rows:
        batch_path = run_dir / f"batch-{batch_number:04d}.jsonl"
        temp_batch = batch_path.with_suffix(".jsonl.tmp")
        with temp_batch.open("w", encoding="utf-8") as output:
            for row in rows:
                output.write(json.dumps(
                    {"type": "record", "row": row, "entities": {}},
                    ensure_ascii=False,
                ) + "\n")
            output.flush()
        temp_batch.replace(batch_path)

    manifest = {
        "format": 1,
        "run_id": str(run_id),
        "pages": pages,
        "rows": total_rows,
        "cursor": cursor,
        "batch_count": batch_number,
        "complete": complete,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    manifest_path = checkpoint_manifest_path(run_dir)
    temp_manifest = manifest_path.with_suffix(".json.tmp")
    temp_manifest.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temp_manifest.replace(manifest_path)
    commit_checkpoint(
        checkpoint_dir,
        run_dir,
        f"Wikidata snapshot checkpoint {run_id}: {pages} pages",
    )
    return manifest


def run_download_raw(checkpoint_dir=None, checkpoint_id=None):
    """Capture SPARQL rows in durable batches that can resume after interruption."""
    if checkpoint_dir is None or not checkpoint_id:
        raise RuntimeError(
            "Resumable raw capture requires --checkpoint-dir and --checkpoint-id."
        )
    checkpoint_dir = Path(checkpoint_dir).resolve()
    run_dir = checkpoint_dir / "snapshot-checkpoints" / str(checkpoint_id)
    manifest_path = checkpoint_manifest_path(run_dir)
    batch_rows = []
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("format") != 1 or str(manifest.get("run_id")) != str(checkpoint_id):
            raise RuntimeError("Checkpoint manifest format or run ID is invalid.")
        pages = int(manifest.get("pages", 0))
        total_rows = int(manifest.get("rows", 0))
        cursor = str(manifest.get("cursor", ""))
        batch_number = int(manifest.get("batch_count", 0))
        if pages < 0 or total_rows < 0 or batch_number < 0:
            raise RuntimeError("Checkpoint manifest contains invalid counters.")
        verified_rows = 0
        for number in range(1, batch_number + 1):
            batch_path = run_dir / f"batch-{number:04d}.jsonl"
            if not batch_path.exists():
                raise RuntimeError(f"Checkpoint batch is missing: {batch_path.name}")
            with batch_path.open(encoding="utf-8") as source:
                for line in source:
                    item = json.loads(line)
                    if item.get("type") != "record" or not isinstance(item.get("row"), dict):
                        raise RuntimeError(f"Checkpoint batch is corrupt: {batch_path.name}")
                    verified_rows += 1
        if verified_rows != total_rows:
            raise RuntimeError(
                f"Checkpoint row count mismatch: manifest={total_rows}, files={verified_rows}."
            )
        print(
            f"Resuming snapshot {checkpoint_id}: pages={pages}, rows={total_rows}, "
            f"batches={batch_number}, cursor={cursor}",
            flush=True,
        )
    else:
        pages = total_rows = batch_number = 0
        cursor = ""
        run_dir.mkdir(parents=True, exist_ok=True)
        print(f"Starting new resumable snapshot {checkpoint_id}.", flush=True)

    if manifest_path.exists() and manifest.get("complete"):
        print("Checkpoint already marks this snapshot complete; rebuilding raw file.", flush=True)
    else:
        while True:
            rows = fetch_page(cursor, "")
            if not rows:
                break
            next_cursor = rows[-1]["character"]["value"]
            if next_cursor <= cursor:
                raise RuntimeError("Wikidata pagination cursor did not advance.")
            batch_rows.extend(rows)
            pages += 1
            total_rows += len(rows)
            cursor = next_cursor
            print(
                f"Raw capture page {pages}: {len(rows)} rows; total={total_rows}",
                flush=True,
            )
            # Commit each page before requesting the next SPARQL page.
            batch_number += 1
            save_checkpoint_batch(
                checkpoint_dir, run_dir, batch_number, batch_rows,
                pages, total_rows, cursor, checkpoint_id,
            )
            print(
                f"Checkpoint saved immediately: page={pages}, batch={batch_number}, "
                f"rows={total_rows}.",
                flush=True,
            )
            batch_rows = []
            if len(rows) < PAGE_SIZE:
                break
            time.sleep(PAGE_DELAY_SECONDS)

        if batch_rows:
            batch_number += 1
            save_checkpoint_batch(
                checkpoint_dir, run_dir, batch_number, batch_rows,
                pages, total_rows, cursor, checkpoint_id,
            )
            print(
                f"Final partial checkpoint saved: batch={batch_number}, "
                f"pages={pages}, rows={total_rows}.",
                flush=True,
            )

        save_checkpoint_batch(
            checkpoint_dir, run_dir, batch_number, [],
            pages, total_rows, cursor, checkpoint_id, complete=True,
        )

    temp_raw = RAW_FILE.with_suffix(".jsonl.tmp")
    with temp_raw.open("w", encoding="utf-8") as raw:
        raw.write(json.dumps({
            "type": "metadata", "format": 2, "checkpoint_id": str(checkpoint_id),
            "captured_at": datetime.now(timezone.utc).isoformat(),
        }, ensure_ascii=False) + "\n")
        for number in range(1, batch_number + 1):
            batch_path = run_dir / f"batch-{number:04d}.jsonl"
            with batch_path.open(encoding="utf-8") as source:
                for line in source:
                    raw.write(line)
        raw.write(json.dumps(
            {"type": "complete", "pages": pages, "rows": total_rows},
            ensure_ascii=False,
        ) + "\n")
        raw.flush()
    temp_raw.replace(RAW_FILE)
    print(
        f"Raw capture complete: {pages} pages, {total_rows} rows rebuilt from "
        f"{batch_number} durable checkpoint batch(es).",
        flush=True,
    )


def run_hydrate_raw():
    """Restore labels for a saved snapshot without repeating the SPARQL download."""
    if not RAW_FILE.exists():
        raise RuntimeError("Raw snapshot not found.")
    metadata = None
    complete = None
    rows = []
    with RAW_FILE.open(encoding="utf-8") as source:
        for line in source:
            if not line.strip():
                continue
            item = json.loads(line)
            if item.get("type") == "metadata":
                metadata = item
            elif item.get("type") == "record":
                rows.append(item)
            elif item.get("type") == "complete":
                complete = item
    if not metadata or not complete or complete.get("rows") != len(rows):
        raise RuntimeError("Saved snapshot is incomplete or corrupt; hydration stopped.")

    temp = RAW_FILE.with_suffix(".hydrated.jsonl.tmp")
    hydrated = 0
    saved_entities = 0
    try:
        with temp.open("w", encoding="utf-8") as output:
            output.write(json.dumps(metadata, ensure_ascii=False) + "\n")
            for start in range(0, len(rows), 50):
                chunk = rows[start:start + 50]
                qids = []
                for item in chunk:
                    row = item.get("row", {})
                    char_uri = row.get("character", {}).get("value", "")
                    if char_uri:
                        qids.append(char_uri.rsplit("/", 1)[-1])
                    qids.extend(uri.rsplit("/", 1)[-1] for uri in work_uris(row))
                entities = fetch_entities(qids)
                for item in chunk:
                    row = item.get("row", {})
                    needed = []
                    char_uri = row.get("character", {}).get("value", "")
                    if char_uri:
                        needed.append(char_uri.rsplit("/", 1)[-1])
                    needed.extend(uri.rsplit("/", 1)[-1] for uri in work_uris(row))
                    subset = {qid: entities[qid] for qid in set(needed) if qid in entities}
                    item["entities"] = subset
                    saved_entities += len(subset)
                    output.write(json.dumps(item, ensure_ascii=False) + "\n")
                    hydrated += 1
                print(f"Hydrated {hydrated}/{len(rows)} rows; entity records saved={saved_entities}", flush=True)
            if hydrated != complete["rows"] or not saved_entities:
                raise RuntimeError(f"Hydration incomplete: rows={hydrated}, entity records={saved_entities}.")
            output.write(json.dumps(complete, ensure_ascii=False) + "\n")
        temp.replace(RAW_FILE)
    except Exception:
        if temp.exists():
            temp.unlink()
        raise
    print(f"Snapshot hydrated: {hydrated} rows; SPARQL was not queried again.", flush=True)



def run_import_one_raw():
    if not RAW_FILE.exists():
        raise RuntimeError("Raw snapshot not found.")
    existing, _ = read_database()
    known = {str(x.get("sourceId") or x.get("id")) for x in existing}
    candidate = None
    count = 0
    complete = None
    with RAW_FILE.open(encoding="utf-8") as stream:
        for line in stream:
            if not line.strip(): continue
            item = json.loads(line)
            if item.get("type") == "record":
                count += 1
                if candidate is None:
                    rec = build_record(item.get("row", {}), item.get("entities", {}))
                    if rec and rec["sourceId"] not in known: candidate = rec
            elif item.get("type") == "complete": complete = item
    if not complete or complete.get("rows") != count:
        raise RuntimeError("Snapshot incomplete; database unchanged.")
    if not candidate:
        raise RuntimeError("No complete unseen record; database unchanged.")
    combined = sorted(existing + [candidate], key=lambda x: (x.get("name", "").casefold(), str(x.get("sourceId") or x.get("id"))))
    stamp = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    output = "// Wikidata character catalogue.\nexport const CHARACTERS = " + json.dumps(combined, ensure_ascii=False, indent=2) + ";\n" + f'export const LAST_SYNC = "{stamp}";\n' + "export const RARITY_ORDER = {UR:5,SSR:4,SR:3,R:2,N:1};\nexport const RARITY_RATES = [];\n"
    temp = DATA_FILE.with_suffix(".js.tmp")
    temp.write_text(output, encoding="utf-8")
    temp.replace(DATA_FILE)
    print("Wrote exactly one snapshot record: " + json.dumps({"id": candidate["id"], "name": candidate["name"], "anime": candidate["anime"], "total": len(combined)}, ensure_ascii=False), flush=True)


def run_import_n_raw(limit):
    if not RAW_FILE.exists() or limit <= 0:
        raise RuntimeError("A saved snapshot and positive import limit are required.")
    existing, _ = read_database()
    known = {str(x.get("sourceId") or x.get("id")) for x in existing}
    selected, count, complete = [], 0, None
    with RAW_FILE.open(encoding="utf-8") as stream:
        for line in stream:
            if not line.strip(): continue
            item = json.loads(line)
            if item.get("type") == "record":
                count += 1
                if len(selected) < limit:
                    rec = build_record(item.get("row", {}), item.get("entities", {}))
                    if rec and rec["sourceId"] not in known:
                        selected.append(rec)
                        known.add(rec["sourceId"])
            elif item.get("type") == "complete": complete = item
    if not complete or complete.get("rows") != count:
        raise RuntimeError("Snapshot incomplete; database unchanged.")
    if not selected:
        raise RuntimeError("No complete unseen records found; database unchanged.")
    combined = sorted(existing + selected, key=lambda x: (x.get("name", "").casefold(), str(x.get("sourceId") or x.get("id"))))
    stamp = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    output = "// Wikidata character catalogue.\nexport const CHARACTERS = " + json.dumps(combined, ensure_ascii=False, indent=2) + ";\n" + f'export const LAST_SYNC = "{stamp}";\n' + "export const RARITY_ORDER = {UR:5,SSR:4,SR:3,R:2,N:1};\nexport const RARITY_RATES = [];\n"
    temp = DATA_FILE.with_suffix(".js.tmp")
    temp.write_text(output, encoding="utf-8")
    temp.replace(DATA_FILE)
    print("Snapshot batch import complete: " + json.dumps({"added": len(selected), "total": len(combined), "records": [{"id": x["id"], "name": x["name"], "anime": x["anime"]} for x in selected]}, ensure_ascii=False), flush=True)


def run_parse_raw():
    """Parse only a fully completed raw snapshot; write the catalogue after validation."""
    if not RAW_FILE.exists():
        raise RuntimeError("Raw snapshot not found; run --download-raw first.")
    existing, _last_sync = read_database()
    known_ids = {
        str(item.get("sourceId") or item.get("id"))
        for item in existing
        if item.get("sourceId") or item.get("id")
    }
    records = []
    complete = None
    row_count = 0
    with RAW_FILE.open(encoding="utf-8") as raw:
        for line_number, line in enumerate(raw, 1):
            if not line.strip():
                continue
            item = json.loads(line)
            if item.get("type") == "record":
                row_count += 1
                record = build_record(item.get("row", {}), item.get("entities", {}))
                if record and record["sourceId"] not in known_ids:
                    known_ids.add(record["sourceId"])
                    records.append(record)
            elif item.get("type") == "complete":
                complete = item
    if not complete or complete.get("rows") != row_count:
        raise RuntimeError(
            f"Raw snapshot is incomplete or corrupt ({row_count} rows parsed); "
            "formal database was not changed."
        )
    combined = existing + records
    combined.sort(key=lambda item: (
        item.get("name", "").casefold(),
        str(item.get("sourceId") or item.get("id")),
    ))
    if not records and not existing:
        raise RuntimeError(
            "Complete raw snapshot produced zero valid records; formal database was not changed."
        )
    sync_started = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    output = (
        "// Wikidata character catalogue; records follow the website's character schema.\n"
        "// Weekly sync appends unseen IDs only; existing records are not overwritten.\n"
        "export const CHARACTERS = "
        + json.dumps(combined, ensure_ascii=False, indent=2)
        + ";\n"
        + f'export const LAST_SYNC = "{sync_started}";\n'
        + "export const RARITY_ORDER = {UR:5,SSR:4,SR:3,R:2,N:1};\n"
        + "export const RARITY_RATES = [];\n"
    )
    temp_file = DATA_FILE.with_suffix(".js.tmp")
    temp_file.write_text(output, encoding="utf-8")
    temp_file.replace(DATA_FILE)
    print(
        f"Offline parse complete: raw_rows={row_count}, valid_new={len(records)}, "
        f"duplicates_or_invalid={row_count - len(records)}, total={len(combined)}.",
        flush=True,
    )


def serialize_pending_queue(pending):
    """Return stable JSON for the retry queue without writing to disk."""
    return json.dumps(pending, ensure_ascii=False, indent=2) + "\n"


def run_self_test():
    """Exercise importer logic and checkpoint serialization without network or repository writes."""
    character_qid = "Q123"
    first_work_qid = "Q456"
    second_work_qid = "Q789"
    row = {
        "character": {"value": f"http://www.wikidata.org/entity/{character_qid}"},
        "works": {"value": "|".join((
            f"http://www.wikidata.org/entity/{first_work_qid}",
            f"http://www.wikidata.org/entity/{second_work_qid}",
        ))},
    }
    entities = {
        character_qid: {
            "labels": {"zh-tw": {"value": "測試角色"}},
            "descriptions": {"zh-tw": {"value": "測試描述"}},
        },
        first_work_qid: {"labels": {}},
        second_work_qid: {"labels": {"zh-hant": {"value": "測試作品"}}},
    }
    record = build_record(row, entities)
    assert record and record["name"] == "測試角色"
    assert record["anime"] == "測試作品"
    assert record["id"] == character_qid

    legacy_row = {
        "character": row["character"],
        "work": {"value": f"http://www.wikidata.org/entity/{second_work_qid}"},
    }
    assert work_uris(legacy_row) == [legacy_row["work"]["value"]]

    incomplete = {"Q999": ["Q456"]}
    assert json.loads(serialize_pending_queue(incomplete)) == incomplete
    assert build_record(row, {character_qid: entities[character_qid]}) is None

    # Wikidata's maxlag is commonly returned as HTTP 200 with an error object.
    assert is_retryable_api_error({
        "error": {"code": "maxlag", "lag": 9.0, "info": "service is lagged"}
    })
    assert retry_delay({"code": "maxlag", "lag": 9.0}, 0) == 15
    assert retry_delay({"code": "maxlag", "lag": 9.0}, 1) == 30
    assert not is_retryable_api_error({
        "error": {"code": "unknown-action", "info": "not transient"}
    })

    # Checkpoint batches and manifests must be readable and internally consistent.
    with tempfile.TemporaryDirectory() as temp_dir:
        checkpoint_root = Path(temp_dir)
        run_dir = checkpoint_root / "snapshot-checkpoints" / "self-test"
        with mock.patch(__name__ + ".commit_checkpoint") as mocked_commit:
            manifest = save_checkpoint_batch(
                checkpoint_root, run_dir, 1, [row], 1, 1,
                "http://www.wikidata.org/entity/Q123", "self-test",
            )
        assert manifest["batch_count"] == 1 and manifest["rows"] == 1
        saved = json.loads((run_dir / "batch-0001.jsonl").read_text(encoding="utf-8"))
        assert saved["row"] == row and saved["entities"] == {}
        loaded_manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
        assert loaded_manifest["cursor"].endswith("Q123")
        mocked_commit.assert_called_once()

    # Simulate an interruption after ten individually committed pages, then
    # resume from the last saved cursor without requesting earlier pages again.
    with tempfile.TemporaryDirectory() as temp_dir:
        root = Path(temp_dir)
        checkpoint_root = root / "checkpoint"
        raw_path = root / "resumed_snapshot.jsonl"
        fake_pages = []
        for number in range(1, 11):
            qid = f"Q{number:03d}"
            fake_pages.append([{
                "character": {"value": "http://www.wikidata.org/entity/" + qid},
                "works": {"value": "http://www.wikidata.org/entity/Q900"},
            }])
        with mock.patch(__name__ + ".PAGE_SIZE", 1), \
             mock.patch(__name__ + ".RAW_FILE", raw_path), \
             mock.patch(__name__ + ".commit_checkpoint") as mocked_commit, \
             mock.patch.object(time, "sleep"):
            with mock.patch(__name__ + ".fetch_page", side_effect=fake_pages + [RuntimeError("simulated interruption")]):
                try:
                    run_download_raw(checkpoint_root, "resume-self-test")
                    raise AssertionError("Simulated interruption did not occur.")
                except RuntimeError as error:
                    assert "simulated interruption" in str(error)
            with mock.patch(__name__ + ".fetch_page", return_value=[]) as resumed_fetch:
                run_download_raw(checkpoint_root, "resume-self-test")
                assert resumed_fetch.call_count == 1
                assert resumed_fetch.call_args.args[0].endswith("Q010")
            saved_lines = [json.loads(line) for line in raw_path.read_text(encoding="utf-8").splitlines()]
            assert saved_lines[-1] == {"type": "complete", "pages": 10, "rows": 10}
            assert sum(item.get("type") == "record" for item in saved_lines) == 10
            assert mocked_commit.call_count == 11  # ten pages plus completion manifest
            saved_batches = sorted((checkpoint_root / "snapshot-checkpoints" / "resume-self-test").glob("batch-*.jsonl"))
            assert len(saved_batches) == 10

    # Exercise the complete request loop: HTTP 200 maxlag, then a valid reply.
    class FakeResponse:
        def __init__(self, payload):
            self.payload = json.dumps(payload).encode("utf-8")

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return self.payload

    with mock.patch.object(
        urllib.request,
        "urlopen",
        side_effect=[
            FakeResponse({"error": {"code": "maxlag", "lag": 9.0}}),
            FakeResponse({"query": {"ok": True}}),
        ],
    ) as mocked_urlopen, mock.patch.object(time, "sleep") as mocked_sleep:
        response = request_json("https://example.invalid/api", description="self-test")
        assert response == {"query": {"ok": True}}
        assert mocked_urlopen.call_count == 2
        mocked_sleep.assert_called_once_with(15)

    print(
        "Self-test passed: multilingual labels, fallback across works, "
        "legacy SPARQL shape, incomplete-record handling, retry-queue JSON, "
        "and HTTP-200 maxlag retry handling.",
        flush=True,
    )


def main(sample_limit=None, self_test=False, preflight=False, import_one=False, download_raw=False, hydrate_raw=False, parse_raw=False, import_one_raw=False, import_raw_limit=None, checkpoint_dir=None, checkpoint_id=None):
    # These modes must run before read_database(): raw capture is read-only,
    # while offline parsing is the only mode allowed to write the catalogue.
    if sum((download_raw, hydrate_raw, parse_raw, import_one_raw, import_raw_limit is not None)) > 1:
        raise RuntimeError("Raw download, hydration, and parsing are separate modes.")
    if download_raw:
        run_download_raw(checkpoint_dir, checkpoint_id)
        return
    if hydrate_raw:
        run_hydrate_raw()
        return
    if parse_raw:
        run_parse_raw()
        return
    if import_one_raw:
        run_import_one_raw()
        return
    if import_raw_limit is not None:
        run_import_n_raw(import_raw_limit)
        return
    if self_test:
        run_self_test()
        return
    if import_one:
        run_import_one()
        return
    if sample_limit:
        run_sample(sample_limit)
        return

    existing, last_sync = read_database()
    known_ids = {
        str(item.get("sourceId") or item.get("id"))
        for item in existing
        if item.get("sourceId") or item.get("id")
    }
    first_import = not existing
    sync_started = (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )
    cursor = ""
    pages = 0
    added = []
    skipped_missing_labels = 0
    duplicate_rows = 0
    retry_recovered = 0
    pending = {}
    if PENDING_FILE.exists():
        try:
            previous_pending = json.loads(PENDING_FILE.read_text(encoding="utf-8"))
            if isinstance(previous_pending, dict):
                pending.update(previous_pending)
        except (json.JSONDecodeError, OSError) as error:
            raise RuntimeError(f"Could not read pending retry file: {error}") from error

    # Retry incomplete records saved by the previous sync.
    if pending:
        retry_qids = []
        for qid, work_ids in pending.items():
            retry_qids.append(qid)
            retry_qids.extend(work_ids if isinstance(work_ids, list) else [])
        retry_entities = fetch_entities(retry_qids)
        still_pending = {}
        for qid, work_ids in pending.items():
            work_ids = work_ids if isinstance(work_ids, list) else []
            row = {
                "character": {"value": "http://www.wikidata.org/entity/" + qid},
                "works": {"value": "|".join(
                    "http://www.wikidata.org/entity/" + wid for wid in work_ids
                )},
            }
            record = build_record(row, retry_entities)
            if record and qid not in known_ids:
                added.append(record)
                retry_recovered += 1
                known_ids.add(qid)
            elif not record:
                still_pending[qid] = work_ids
        pending = still_pending
        print(f"Pending retry: recovered={len(added)}, still_pending={len(pending)}", flush=True)

    while True:
        rows = fetch_page(cursor, "" if first_import else last_sync)
        pages += 1
        if not rows:
            break

        qids = []
        for row in rows:
            character_uri = row.get("character", {}).get("value", "")
            if character_uri:
                qids.append(character_uri.rsplit("/", 1)[-1])
            qids.extend(uri.rsplit("/", 1)[-1] for uri in work_uris(row))
        entities = fetch_entities(qids)

        page_added = 0
        page_skipped = 0
        for row in rows:
            character_uri = row.get("character", {}).get("value", "")
            qid = character_uri.rsplit("/", 1)[-1] if character_uri else ""
            if qid in known_ids:
                duplicate_rows += 1
                continue
            record = build_record(row, entities)
            if not record:
                page_skipped += 1
                skipped_missing_labels += 1
                if qid:
                    pending[qid] = [uri.rsplit("/", 1)[-1] for uri in work_uris(row)]
                continue
            known_ids.add(record["sourceId"])
            added.append(record)
            page_added += 1

        if pages == 1:
            print("SPARQL first-row fields: " + ", ".join(sorted(rows[0].keys())))
        print(
            f"Page {pages}: rows={len(rows)}, new={page_added}, "
            f"missing_labels={page_skipped}, total_new={len(added)}",
            flush=True,
        )

        next_cursor = rows[-1]["character"]["value"]
        if next_cursor <= cursor:
            raise RuntimeError("Wikidata pagination cursor did not advance.")
        cursor = next_cursor
        if len(rows) < PAGE_SIZE:
            break
        time.sleep(PAGE_DELAY_SECONDS)

    if preflight:
        print(
            f"Preflight complete (read-only): source_pages={pages}, "
            f"new_records={len(added)}, recovered_from_retry={retry_recovered}, "
            f"duplicate_rows={duplicate_rows}, missing_label_rows={skipped_missing_labels}, "
            f"pending_retry_ids={len(pending)}, existing_records={len(existing)}, "
            f"projected_total={len(existing) + len(added)}.",
            flush=True,
        )
        print("Preflight did not modify src/data.js or scripts/pending_characters.json.", flush=True)
        return

    pending_output = serialize_pending_queue(pending)
    pending_temp = PENDING_FILE.with_suffix(".json.tmp")
    pending_temp.write_text(pending_output, encoding="utf-8")
    pending_temp.replace(PENDING_FILE)

    if first_import and not added and not pending:
        raise RuntimeError(
            f"Initial import found no records with both character and work labels "
            f"after {pages} page(s); database left unchanged. "
            f"Rows skipped for missing labels: {skipped_missing_labels}."
        )

    combined = existing + added
    combined.sort(
        key=lambda record: (
            record.get("name", "").casefold(),
            str(record.get("sourceId") or record.get("id")),
        )
    )
    output = (
        "// Wikidata character catalogue; records follow the website's character schema.\n"
        "// Weekly sync appends unseen IDs only; existing records are not overwritten.\n"
        "export const CHARACTERS = "
        + json.dumps(combined, ensure_ascii=False, indent=2)
        + ";\n"
        f'export const LAST_SYNC = "{sync_started}";\n'
        "export const RARITY_ORDER = {UR:5,SSR:4,SR:3,R:2,N:1};\n"
        "export const RARITY_RATES = [];\n"
    )
    temp_file = DATA_FILE.with_suffix(".js.tmp")
    temp_file.write_text(output, encoding="utf-8")
    temp_file.replace(DATA_FILE)
    mode = "initial full import" if first_import else "weekly incremental import"
    print(
        f"{mode} complete: {len(added)} new records added; "
        f"{len(combined)} total characters across {pages} page(s). "
        f"Skipped {skipped_missing_labels} rows with missing labels; "
        f"{len(pending)} IDs saved for retry.",
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Sync the Wikidata character catalogue.")
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="run offline importer logic tests without network or file writes",
    )
    parser.add_argument(
        "--import-one",
        action="store_true",
        help="fetch and save exactly one complete, unseen character",
    )
    parser.add_argument(
        "--download-raw", action="store_true",
        help="capture all matching Wikidata rows and labels into a raw JSONL snapshot",
    )
    parser.add_argument("--checkpoint-dir", help="checked-out directory for durable resumable snapshot batches")
    parser.add_argument("--checkpoint-id", help="stable snapshot key shared across workflow retries")
    parser.add_argument(
        "--hydrate-raw", action="store_true",
        help="restore entity labels in an existing raw snapshot without re-running SPARQL",
    )
    parser.add_argument(
        "--parse-raw", action="store_true",
        help="parse a completed local raw snapshot and update the catalogue",
    )
    parser.add_argument("--import-one-raw", action="store_true")
    parser.add_argument("--import-raw", type=int, metavar="N", help="append at most N complete unseen records from the saved snapshot")
    parser.add_argument(
        "--preflight",
        action="store_true",
        help="scan the full Wikidata catalogue and report import counts without writing files",
    )
    parser.add_argument(
        "--sample",
        type=int,
        metavar="N",
        help="validate N character/work records without changing src/data.js",
    )
    args = parser.parse_args()
    try:
        if args.sample is not None and args.sample <= 0:
            parser.error("--sample must be a positive integer")
        if args.self_test and (args.sample is not None or args.preflight or args.import_one or args.download_raw or args.hydrate_raw or args.parse_raw or args.import_one_raw or args.import_raw is not None):
            parser.error("--self-test cannot be combined with --sample or --preflight")
        if args.sample is not None and (args.preflight or args.import_one or args.download_raw or args.hydrate_raw or args.parse_raw):
            parser.error("--sample cannot be combined with --preflight")
        sys.exit(main(sample_limit=args.sample, self_test=args.self_test, preflight=args.preflight, import_one=args.import_one, download_raw=args.download_raw, hydrate_raw=args.hydrate_raw, parse_raw=args.parse_raw, import_one_raw=args.import_one_raw, import_raw_limit=args.import_raw, checkpoint_dir=args.checkpoint_dir, checkpoint_id=args.checkpoint_id))
    except Exception as error:
        print(f"Wikidata catalogue sync failed: {error}", file=sys.stderr)
        sys.exit(1)
# Snapshot capture is triggered by the dedicated [run-snapshot] commit marker.
