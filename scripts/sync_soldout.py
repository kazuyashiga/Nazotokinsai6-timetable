#!/usr/bin/env python3
"""Fetch escape.id vacancy and write sold-out flags into public/data.json."""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "public" / "data.json"

DATE_TO_DAY = {
    "2027-01-16": "1日目",
    "2027-01-17": "2日目",
}
SOLD = {"FULL", "FULL_PENDING"}
HEADERS = {
    "Accept": "application/json",
    "Content-Type": "application/json",
    "Origin": "https://escape.id",
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
}


def norm_url(url: str | None) -> str:
    url = (url or "").strip()
    return url.rstrip("/") + "/" if url else ""


def parse_url(url: str) -> tuple[str, str]:
    match = re.search(r"escape\.id/([^/]+)-org/e-([^/]+)/?", url)
    if not match:
        raise ValueError(f"unsupported booking URL: {url}")
    return match.group(1), match.group(2)


def decode_devalue(text: str):
    data = json.loads(text)
    hydrated = [None] * len(data)
    seen: set[int] = set()

    def hydrate(index: int):
        if index in seen:
            return hydrated[index]
        seen.add(index)
        value = data[index]
        if isinstance(value, (str, int, float, bool)) or value is None:
            hydrated[index] = value
            return value
        if isinstance(value, list):
            out = []
            hydrated[index] = out
            for item in value:
                out.append(hydrate(item) if isinstance(item, int) and 0 <= item < len(data) else item)
            return out
        if isinstance(value, dict):
            out = {}
            hydrated[index] = out
            for key, item in value.items():
                out[key] = hydrate(item) if isinstance(item, int) and 0 <= item < len(data) else item
            return out
        hydrated[index] = value
        return value

    return hydrate(0)


def fetch_slots(org_slug: str, event_slug: str, referer: str) -> list[dict]:
    body = json.dumps(
        {
            "orgSlug": org_slug,
            "eventSlug": event_slug,
            "dateFrom": "2027-01-01",
            "dateTo": "2027-01-31",
            "locationUid": None,
            "locationAreaUid": None,
        }
    ).encode()
    request = urllib.request.Request(
        "https://escape.id/_actions/getEventSlotList",
        data=body,
        headers={**HEADERS, "Referer": referer},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=45) as response:
        raw = response.read().decode()
    root = decode_devalue(raw)
    slots = []
    for day in root.get("dates") or []:
        for slot in day.get("slots") or []:
            slots.append(
                {
                    "date": day["date"],
                    "time": slot.get("startTimeString"),
                    "vacancy": slot.get("vacancyType"),
                    "remaining": slot.get("remaining"),
                }
            )
    return slots


def write_github_output(changed: bool) -> None:
    output_path = os.environ.get("GITHUB_OUTPUT")
    if not output_path:
        return
    with open(output_path, "a", encoding="utf-8") as handle:
        handle.write(f"changed={'true' if changed else 'false'}\n")


def main() -> int:
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    urls = sorted(
        {
            norm_url(show.get("予約URL"))
            for show in data["shows"]
            if "escape.id" in (show.get("予約URL") or "")
        }
    )
    if not urls:
        print("no escape.id booking URLs found", file=sys.stderr)
        return 1

    sold_keys: dict[str, set[tuple[str, str]]] = defaultdict(set)
    errors: list[str] = []
    for url in urls:
        org_slug, event_slug = parse_url(url)
        try:
            slots = fetch_slots(org_slug, event_slug, url)
        except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
            errors.append(f"{url}: {exc}")
            print(f"ERR {org_slug}/{event_slug} {exc}")
            continue
        sold = [slot for slot in slots if slot["vacancy"] in SOLD]
        print(f"OK {org_slug}/{event_slug} n={len(slots)} sold={len(sold)}")
        for slot in sold:
            day = DATE_TO_DAY.get(slot["date"])
            if day and slot.get("time"):
                sold_keys[url].add((day, slot["time"]))
                print(f"  SOLD {slot['date']} {slot['time']} {slot['vacancy']}")

    if errors:
        print("fetch failed; data.json was not changed", file=sys.stderr)
        for error in errors:
            print(error, file=sys.stderr)
        return 1

    previous = {
        (show["団体名"], show["公演名"], show["日程"], show["開始時間(hh:mm)"])
        for show in data["shows"]
        if show.get("完売設定") == "完売"
    }

    shows_by_url: dict[str, list[dict]] = defaultdict(list)
    for show in data["shows"]:
        show["完売設定"] = ""
        shows_by_url[norm_url(show.get("予約URL"))].append(show)

    matched: list[tuple[str, str, str, str]] = []
    unmatched: list[tuple[str, str, str, str]] = []
    for url, sold in sold_keys.items():
        rows = shows_by_url.get(url, [])
        for day, time in sorted(sold):
            hits = [show for show in rows if show["日程"] == day and show["開始時間(hh:mm)"] == time]
            if not hits:
                org = rows[0]["団体名"] if rows else "?"
                title = rows[0]["公演名"] if rows else "?"
                unmatched.append((org, title, day, time))
                continue
            for show in hits:
                show["完売設定"] = "完売"
                matched.append((show["団体名"], show["公演名"], day, time))

    current = set(matched)
    added = sorted(current - previous)
    removed = sorted(previous - current)
    changed = bool(added or removed)

    DATA_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"完売: {len(matched)} / {len(data['shows'])} (前回 {len(previous)})")
    print(f"新規完売: {len(added)} / 完売解除: {len(removed)}")
    if added:
        print("新たに完売:")
        for row in added:
            print(" ", *row)
    if removed:
        print("完売解除:")
        for row in removed:
            print(" ", *row)
    if unmatched:
        print("escape上は完売だがタイムテーブルに無い枠:")
        for row in unmatched:
            print(" ", *row)

    write_github_output(changed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
