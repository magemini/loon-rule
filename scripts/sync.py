#!/usr/bin/env python3
"""Sync selected Loon rules from MagicRule into rules/.

Upstream direct links contain a content hash and are only shown on the
MagicRule site after human verification, so they are recorded manually in
sources.json. This script fetches those links daily, checks the public
index for upstream updates, and flags rules whose link may be stale
(upstream updated but the fetched content did not change, or link failed).
Flagged rules keep their last good file until sources.json is refreshed.
"""

import hashlib
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCES_FILE = ROOT / "sources.json"
INDEX_OUT = ROOT / "index.json"
RULES_DIR = ROOT / "rules"
MAGICRULE_INDEX = "https://magicrule.pages.dev/data/index/Loon.json"
USER_AGENT = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
)


def fetch(url: str, retries: int = 0) -> bytes:
    last_err = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "*/*",
                    "Referer": "https://magicrule.pages.dev/",
                },
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.read()
        except Exception as err:  # noqa: BLE001 - report and retry
            last_err = err
            if attempt < retries:
                time.sleep(2 * (attempt + 1))
    raise last_err


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def looks_like_rule_list(data: bytes) -> bool:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    if "<html" in text[:512].lower():
        return False
    markers = ("DOMAIN,", "DOMAIN-SUFFIX,", "DOMAIN-KEYWORD,", "IP-CIDR,", "IP-CIDR6,", "URL-REGEX,")
    return any(marker in text for marker in markers)


MAX_FILE_BYTES = 50_000_000  # keep each rule in a single file


def rule_files(name: str, data: bytes) -> list:
    """Return [(filename, content)] splitting oversized lists into parts.

    A single huge file (e.g. Advertising, ~11 MB) cannot be pushed through
    the GitHub connector (HTTP 413), so it is stored as name-1.list,
    name-2.list, ... and referenced as several filter_remote entries.
    """
    if len(data) <= MAX_FILE_BYTES:
        return [(f"{name}.list", data)]
    lines = data.splitlines(keepends=True)
    parts = []
    current = []
    size = 0
    for line in lines:
        if size + len(line) > MAX_FILE_BYTES and current:
            parts.append(b"".join(current))
            current, size = [], 0
        current.append(line)
        size += len(line)
    if current:
        parts.append(b"".join(current))
    total = len(parts)
    result = []
    for i, part in enumerate(parts, 1):
        header = f"# NAME: {name} (part {i}/{total})\n".encode()
        result.append((f"{name}-{i}.list", header + part))
    return result


def main() -> int:
    if os.environ.get("GITHUB_ACTIONS"):
        # MagicRule returns 404 to GitHub Actions IPs, so the workflow in
        # this repo cannot pull upstream. Sync runs elsewhere instead;
        # exit cleanly without touching index.json.
        print("skip: upstream blocks GitHub Actions IPs; sync runs outside CI")
        return 0
    sources = load_json(SOURCES_FILE, {}).get("rules", [])
    if not sources:
        print("sources.json has no rules", file=sys.stderr)
        return 1

    # Public index: names / counts / update times for all Loon rules.
    index_by_name = {}
    try:
        index = json.loads(fetch(MAGICRULE_INDEX).decode("utf-8"))
        for rule in index.get("rules", []):
            index_by_name[rule.get("name")] = rule
        print(f"index ok: {index.get('total')} rules, updated {index.get('updated_at')}")
    except Exception as err:  # noqa: BLE001
        print(f"warning: could not fetch MagicRule index: {err}", file=sys.stderr)

    previous = {r["name"]: r for r in load_json(INDEX_OUT, {}).get("rules", [])}
    RULES_DIR.mkdir(exist_ok=True)

    results = []
    for source in sources:
        name = source["name"]
        url = source["url"]
        meta = index_by_name.get(name, {})
        prev = previous.get(name, {})
        entry = {
            "name": name,
            "chinese_name": meta.get("chinese_name"),
            "file": prev.get("file", f"rules/{name}.list"),
            "upstream_url": url,
            "index_total_line_count": meta.get("total_line_count"),
            "index_rule_updated_at": meta.get("rule_updated_at"),
            "content_sha256": prev.get("content_sha256"),
            "content_index_updated_at": prev.get("content_index_updated_at"),
            "needs_link_refresh": False,
            "status": "ok",
        }

        try:
            data = fetch(url)
            if not looks_like_rule_list(data):
                raise ValueError("response does not look like a Loon rule list")
        except Exception as err:  # noqa: BLE001
            entry["status"] = "fetch_failed_kept_previous"
            entry["needs_link_refresh"] = True
            entry["error"] = str(err)
            print(f"{name}: fetch failed ({err}); keeping previous file")
            results.append(entry)
            time.sleep(0.5)
            continue

        sha = hashlib.sha256(data).hexdigest()
        files = rule_files(name, data)
        entry["file"] = [f"rules/{fn}" for fn, _ in files]
        if len(files) == 1:
            entry["file"] = entry["file"][0]
        changed = sha != prev.get("content_sha256") or any(
            not (RULES_DIR / fn).exists() for fn, _ in files
        )
        if changed:
            for fn, content in files:
                target = RULES_DIR / fn
                tmp = target.with_suffix(".list.tmp")
                tmp.write_bytes(content)
                tmp.replace(target)
            entry["content_index_updated_at"] = meta.get("rule_updated_at")
            print(f"{name}: updated ({len(data)} bytes, {len(files)} file(s))")
        else:
            # Content unchanged. If the index says the rule was updated
            # after the version we hold, the hashed link is probably stale.
            idx_time = meta.get("rule_updated_at")
            held_time = prev.get("content_index_updated_at")
            if idx_time and held_time and idx_time > held_time:
                entry["needs_link_refresh"] = True
                entry["status"] = "upstream_updated_link_may_be_stale"
                print(f"{name}: upstream updated at {idx_time}, link may be stale")
            else:
                print(f"{name}: unchanged")
        entry["content_sha256"] = sha
        results.append(entry)
        time.sleep(0.5)  # be gentle with the upstream site

    output = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": "https://magicrule.pages.dev/#/c/Loon",
        "rules": results,
    }
    INDEX_OUT.write_text(
        json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    stale = [r["name"] for r in results if r["needs_link_refresh"]]
    if stale:
        print(f"needs link refresh: {', '.join(stale)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
