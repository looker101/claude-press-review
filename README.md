# claude-press-review

A small, local press-review pipeline: Python scripts collect today's articles from RSS/Atom feeds and sitemaps, you (or [Claude Code](https://docs.anthropic.com/en/docs/claude-code)) pick the useful ones, and a second script saves the texts plus a summary CSV.

The `/press-review` skill in `SKILL.md` is optional. The scripts run on their own.

## Requirements

- Python 3.9+
- `beautifulsoup4` and `lxml` (needed only by `save_selection.py`)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Try it without Claude

```bash
git clone https://github.com/looker101/claude-press-review
cd claude-press-review
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 1. Collect candidates (no AI)
python3 scripts/fetch_feeds.py
# -> YYYY-MM-DD/candidates.json

# 2. Write a selection file by hand: copy a URL from candidates.json
mkdir -p "$(date +%F)"
cp examples/selection.example.json "$(date +%F)/selection.json"
# Edit that file and replace the example URL with one from candidates.json

# 3. Save texts + CSV
python3 scripts/save_selection.py
# -> YYYY-MM-DD/press-review.csv, articles/YYYY-MM-DD-*.md
```

`examples/selection.example.json` only shows the shape of the file. `save_selection.py` looks up each URL in that day's `candidates.json`, so the URL you keep must come from there.

## Use it with Claude Code

Copy this folder to `~/.claude/skills/press-review/` (or add a symlink) and run `/press-review`. Claude will call the two scripts, read `candidates.json`, write `selection.json`, and summarise the result.

If you want the data files to live outside the skill folder, set `PRESS_REVIEW_DIR`.

## fonti.xml

The source list is **XML**, not Markdown, even though the filename is Italian (`fonti` = sources). `fetch_feeds.py` parses it with the standard library XML parser. A raw `&` in a URL, comment, or attribute will break parsing; write `&amp;` instead, for example `https://example.com/foo?a=1&amp;b=2`.

Attributes the script reads:

- `feed` — RSS/Atom feed URL
- `sitemap` — XML sitemap URL, when there is no feed
- `match` — with a sitemap, keep only URLs that contain this text

Sources with neither `feed` nor `sitemap` are ignored by the script and listed in `candidates.json` under `no_feed`. Sitemap sources that have no dates produce results only from the second run (the first run stores a snapshot in `state/`).

## Environment variables

| Variable | Default | Role |
|---|---|---|
| `PRESS_REVIEW_DIR` | The folder that contains `scripts/` (the skill or repo root) | Data directory: `fonti.xml`, `seen.txt`, `state/`, and the `YYYY-MM-DD/` output folders |
| `PRESS_REVIEW_ARTICLES_DIR` | `$PRESS_REVIEW_DIR/articles` | Where downloaded article texts are written |

Both scripts also accept `--date YYYY-MM-DD`.

## Output

- `YYYY-MM-DD/candidates.json` — articles in the time window (last 24 hours; on Monday, since Friday 00:00), minus URLs already in `seen.txt`
- `YYYY-MM-DD/selection.json` — the URLs you chose, each with a `why_it_matters` sentence
- `YYYY-MM-DD/press-review.csv` — summary table (`site`, `title`, `link`, `why_it_matters`)
- `articles/YYYY-MM-DD-title.md` — extracted text with YAML frontmatter
- `seen.txt` — URLs already processed, so they are not offered again

## Copyright

The scripts are yours to use under the MIT license. The article texts they save remain copyrighted by their publishers and are for **personal use only**. Do not redistribute those files.

## License

See [LICENSE](LICENSE).
