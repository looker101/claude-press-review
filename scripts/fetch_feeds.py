#!/usr/bin/env python3
"""Collect press-review candidates from the RSS/Atom feeds and sitemaps listed in fonti.xml.

Writes <press-review>/<YYYY-MM-DD>/candidates.json with the articles published inside the
time window (last 24h, on Monday since Friday 00:00) that are not already in seen.txt.
No AI involved: this is the cheap, mechanical part of /press-review.

Usage:
    python3 fetch_feeds.py              # today
    python3 fetch_feeds.py --date 2026-11-09

Environment:
    PRESS_REVIEW_DIR   Data directory (default: the folder that contains this scripts/ directory)
"""
import argparse
import html
import json
import os
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

BASE = Path(os.environ.get("PRESS_REVIEW_DIR", Path(__file__).resolve().parent.parent)).expanduser()
UA = "claude-press-review/1.0 (+https://github.com/looker101/claude-press-review)"
PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}
ABSTRACT_CHARS = 300


# ---------- helpers ----------

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read()


def local(tag):
    """Strip the XML namespace: '{http://www.w3.org/2005/Atom}entry' -> 'entry'."""
    return tag.rsplit("}", 1)[-1]


def child(el, *names):
    for c in el:
        if local(c.tag) in names:
            return c
    return None


def text_of(el, *names):
    c = child(el, *names)
    return (c.text or "").strip() if c is not None else ""


def parse_date(value):
    if not value:
        return None
    value = value.strip()
    try:
        dt = parsedate_to_datetime(value)  # RFC 822 (RSS pubDate)
    except (TypeError, ValueError):
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))  # ISO 8601 (Atom, sitemap)
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def clean(raw_html):
    txt = re.sub(r"<[^>]+>", " ", html.unescape(raw_html or ""))
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt[:ABSTRACT_CHARS] + ("…" if len(txt) > ABSTRACT_CHARS else "")


def norm(url):
    return url.strip().rstrip("/")


# ---------- fonti.xml ----------

def load_sources(path):
    root = ET.fromstring(path.read_text(encoding="utf-8"))
    sources = []

    def walk(node, topics, priority):
        for el in node:
            if not isinstance(el.tag, str):  # XML comments
                continue
            if el.tag == "topic":
                walk(el, topics + [el.get("name")], el.get("priority", priority))
            elif el.tag == "source":
                sources.append({
                    "name": el.get("name"),
                    "url": el.get("url"),
                    "feed": el.get("feed"),
                    "sitemap": el.get("sitemap"),
                    "match": el.get("match"),
                    "topic": " / ".join(topics),
                    "priority": priority or "low",
                })

    walk(root, [], None)
    return sources


# ---------- feed / sitemap parsing ----------

def parse_feed(data):
    root = ET.fromstring(data)
    items = [e for e in root.iter() if local(e.tag) in ("item", "entry")]
    out = []
    for it in items:
        link = text_of(it, "link")
        if not link:  # Atom: <link rel="alternate" href="..."/>
            for c in it:
                if local(c.tag) == "link" and c.get("rel", "alternate") == "alternate" and c.get("href"):
                    link = c.get("href")
                    break
        if not link:
            link = text_of(it, "guid", "id")
        date = parse_date(text_of(it, "pubDate", "published", "date", "updated"))
        out.append({
            "title": clean(text_of(it, "title")),
            "url": link.strip(),
            "date": date,
            "abstract": clean(text_of(it, "description", "summary", "content", "encoded")),
        })
    return out


def parse_sitemap(data, match):
    root = ET.fromstring(data)
    out = []
    for u in root:
        if local(u.tag) != "url":
            continue
        loc = text_of(u, "loc")
        if match and match not in loc:
            continue
        slug = norm(loc).rsplit("/", 1)[-1]
        out.append({
            "title": slug.replace("-", " ").capitalize(),  # sitemaps have no title
            "url": loc,
            "date": parse_date(text_of(u, "lastmod")),
            "abstract": "",
        })
    return out


def new_since_last_run(src, items):
    """Sitemaps without lastmod: report URLs never seen in previous runs."""
    state_dir = BASE / "state"
    state_dir.mkdir(parents=True, exist_ok=True)
    state = state_dir / (re.sub(r"[^a-z0-9]+", "-", src["name"].lower()).strip("-") + ".txt")
    known = set(state.read_text(encoding="utf-8").split()) if state.exists() else None
    state.write_text("\n".join(sorted(norm(i["url"]) for i in items)) + "\n", encoding="utf-8")
    if known is None:  # first run: just take the snapshot
        return []
    return [i for i in items if norm(i["url"]) not in known]


def collect(src, start, end):
    try:
        if src["feed"]:
            items = parse_feed(fetch(src["feed"]))
            dated = True
        else:
            items = parse_sitemap(fetch(src["sitemap"]), src.get("match"))
            dated = any(i["date"] for i in items)
            if not dated:
                items = new_since_last_run(src, items)
    except Exception as exc:  # network or XML error: report it, don't stop the run
        return [], f"{type(exc).__name__}: {exc}"

    picked = []
    for i in items:
        if dated and not (i["date"] and start <= i["date"] <= end):
            continue
        picked.append({
            "source": src["name"],
            "title": i["title"],
            "url": i["url"],
            "date": i["date"].strftime("%Y-%m-%d") if i["date"] else "",
            "date_type": "lastmod" if src["sitemap"] and dated else ("new_in_sitemap" if src["sitemap"] else "publication"),
            "topic": src["topic"],
            "priority": src["priority"],
            "abstract": i["abstract"],
        })
    return picked, None


# ---------- main ----------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="YYYY-MM-DD (default: today)")
    args = ap.parse_args()

    now = datetime.now().astimezone()
    if args.date:
        day = datetime.strptime(args.date, "%Y-%m-%d").replace(tzinfo=now.tzinfo)
        end = day.replace(hour=23, minute=59, second=59)
    else:
        day, end = now, now
    if day.weekday() == 0:  # Monday: from Friday 00:00
        start = (day - timedelta(days=3)).replace(hour=0, minute=0, second=0, microsecond=0)
    else:
        start = end - timedelta(hours=24)
    start_utc, end_utc = start.astimezone(timezone.utc), end.astimezone(timezone.utc)

    sources = load_sources(BASE / "fonti.xml")
    usable = [s for s in sources if s["feed"] or s["sitemap"]]
    no_feed = [s["name"] for s in sources if not (s["feed"] or s["sitemap"])]

    seen_file = BASE / "seen.txt"
    seen = {norm(l) for l in seen_file.read_text(encoding="utf-8").split()} if seen_file.exists() else set()

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda s: collect(s, start_utc, end_utc), usable))

    candidates, errors, by_url = [], [], {}
    for src, (picked, err) in zip(usable, results):
        if err:
            errors.append({"source": src["name"], "url": src["feed"] or src["sitemap"], "error": err})
        for c in picked:
            key = norm(c["url"])
            if key in seen:
                continue
            if key in by_url:  # same article in two feeds (e.g. SEJ SEO + AI)
                prev = by_url[key]
                if c["topic"] not in prev["topic"]:
                    prev["topic"] += " + " + c["topic"]
                if PRIORITY_ORDER[c["priority"]] < PRIORITY_ORDER[prev["priority"]]:
                    prev["priority"] = c["priority"]
                continue
            by_url[key] = c
            candidates.append(c)

    # two stable sorts: priority first (high on top), newest first inside each priority
    candidates.sort(key=lambda c: c["date"], reverse=True)
    candidates.sort(key=lambda c: PRIORITY_ORDER[c["priority"]])

    out_dir = BASE / day.strftime("%Y-%m-%d")
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "candidates.json"
    out.write_text(json.dumps({
        "generated": now.isoformat(timespec="seconds"),
        "window": {"from": start.isoformat(timespec="minutes"), "to": end.isoformat(timespec="minutes")},
        "candidates": candidates,
        "errors": errors,
        "no_feed": no_feed,
    }, ensure_ascii=False, indent=1), encoding="utf-8")

    counts = {p: sum(c["priority"] == p for c in candidates) for p in PRIORITY_ORDER}
    print(f"{out}")
    print(f"candidates: {len(candidates)} (high {counts['high']}, medium {counts['medium']}, low {counts['low']})")
    print(f"sources read: {len(usable) - len(errors)}/{len(usable)}, no feed: {len(no_feed)}")
    for e in errors:
        print(f"ERROR {e['source']}: {e['error']}", file=sys.stderr)


if __name__ == "__main__":
    main()
