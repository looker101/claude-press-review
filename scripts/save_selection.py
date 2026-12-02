#!/usr/bin/env python3
"""Save the articles chosen for the press review.

Input: <press-review>/<YYYY-MM-DD>/selection.json, e.g.
    [{"url": "https://...", "why_it_matters": "One sentence on why this is useful."}]
Article metadata (title, source, date) comes from candidates.json of the same day.

For each article:
  1. downloads the page and saves the text under the articles directory with YAML frontmatter
  2. writes the row to <press-review>/<YYYY-MM-DD>/press-review.csv
  3. appends the link to seen.txt
No AI involved.

Usage:
    python3 save_selection.py              # today
    python3 save_selection.py --date 2026-11-09

Environment:
    PRESS_REVIEW_DIR            Data directory (default: the folder that contains this scripts/ directory)
    PRESS_REVIEW_ARTICLES_DIR   Where article texts are written (default: <PRESS_REVIEW_DIR>/articles)
"""
import argparse
import csv
import json
import os
import re
import sys
import unicodedata
import urllib.request
from datetime import date
from pathlib import Path

from bs4 import BeautifulSoup

BASE = Path(os.environ.get("PRESS_REVIEW_DIR", Path(__file__).resolve().parent.parent)).expanduser()
ARTICLES = Path(os.environ.get("PRESS_REVIEW_ARTICLES_DIR", BASE / "articles")).expanduser()
UA = "claude-press-review/1.0 (+https://github.com/looker101/claude-press-review)"
MIN_TEXT_CHARS = 500  # below this the extraction probably failed


def slugify(text, max_len=60):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text[:max_len].rstrip("-") or "article"


def extract_text(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as resp:
        soup = BeautifulSoup(resp.read(), "lxml")
    for tag in soup(["script", "style", "noscript", "nav", "header", "footer", "aside", "form", "svg", "iframe"]):
        tag.decompose()
    node = soup.find("article") or soup.find("main") or soup.body or soup
    lines = [l.strip() for l in node.get_text("\n").splitlines()]
    text = "\n".join(l for l in lines if l)
    return re.sub(r"\n{3,}", "\n\n", text)


def yaml_str(value):
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"') + '"'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=date.today().isoformat(), help="YYYY-MM-DD (default: today)")
    args = ap.parse_args()

    ARTICLES.mkdir(parents=True, exist_ok=True)

    day_dir = BASE / args.date
    day_dir.mkdir(parents=True, exist_ok=True)
    selection = json.loads((day_dir / "selection.json").read_text(encoding="utf-8"))
    candidates = json.loads((day_dir / "candidates.json").read_text(encoding="utf-8"))["candidates"]
    meta = {c["url"].rstrip("/"): c for c in candidates}

    rows, links, problems = [], [], []
    for sel in selection:
        url = sel["url"].strip()
        c = meta.get(url.rstrip("/"))
        if not c:
            problems.append(f"not in candidates.json, skipped: {url}")
            continue

        name = f"{args.date}-{slugify(c['title'])}.md"
        target = ARTICLES / name
        if target.exists():
            problems.append(f"already present, not overwritten: {name}")
        else:
            partial = False
            try:
                body = extract_text(url)
                if len(body) < MIN_TEXT_CHARS:
                    body, partial = c["abstract"], True
            except Exception as exc:
                body, partial = c["abstract"], True
                problems.append(f"download failed ({type(exc).__name__}), saved abstract only: {url}")
            front = [
                "---",
                f"title: {yaml_str(c['title'])}",
                f"source: {yaml_str(c['source'])}",
                f"url: {yaml_str(url)}",
                f"published: {c['date']}",
                f"extracted: {args.date}",
            ]
            if partial:
                front.append("full_text: false")
                problems.append(f"partial text: {name}")
            front.append("---")
            target.write_text("\n".join(front) + "\n\n" + body + "\n", encoding="utf-8")

        rows.append([c["source"], c["title"], url, sel["why_it_matters"]])
        links.append(url)

    with open(day_dir / "press-review.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, delimiter=",")
        w.writerow(["site", "title", "link", "why_it_matters"])
        w.writerows(rows)

    seen_file = BASE / "seen.txt"
    seen = set(seen_file.read_text(encoding="utf-8").split()) if seen_file.exists() else set()
    with open(seen_file, "a", encoding="utf-8") as fh:
        for l in links:
            if l not in seen:
                fh.write(l + "\n")

    print(f"articles saved: {len(rows)} -> {day_dir / 'press-review.csv'}")
    for p in problems:
        print(p, file=sys.stderr)


if __name__ == "__main__":
    main()
