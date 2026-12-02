---
name: press-review
description: Generate a daily press review on topics you choose in fonti.xml. Scripts collect articles from RSS/Atom feeds and sitemaps and save the texts; Claude picks the articles and writes why they matter. Produces a summary CSV. Use when /press-review is invoked.
---

<goal>
Pick up to 15 articles published in the last 24 hours (on Monday: since Friday)
that are relevant to your work or that might change how you work.
Few useful articles beat filler: if only 4 are relevant, pick 4.
</goal>

<context>
Press review folder: the directory that contains this SKILL.md (override with the PRESS_REVIEW_DIR environment variable).

- Sources, topics and priorities: `fonti.xml` (the script reads it; you do not need to open it)
- Scripts: `scripts/fetch_feeds.py` and `scripts/save_selection.py`
- Output for the day: `YYYY-MM-DD/` (today's date)
</context>

<token_rules>
This skill should stay cheap in tokens:
- Do not use WebFetch, WebSearch, or a subagent. The scripts find the articles.
- Do not open the downloaded article files.
- Read `candidates.json` once.
- You may run the two scripts named below: they read feeds and write local files.
</token_rules>

<process>
1. Run, from this skill's directory (or pass the full path to the script; the data directory is resolved relative to the script unless PRESS_REVIEW_DIR is set):
   `python3 scripts/fetch_feeds.py`
   The script writes `YYYY-MM-DD/candidates.json` with the articles in the time window, already excluding URLs listed in `seen.txt`.
2. Read `YYYY-MM-DD/candidates.json`. Each candidate has source, title, url, date, priority, and an abstract.
   - Start with `high` candidates, then look at `medium` and `low`.
   - For sitemap sources (`date_type` = `lastmod` or `new_in_sitemap`) the title is derived from the URL and the date may be a modification date, not a publication date: pick the item only if the title makes it clear that it is a relevant update.
3. Choose articles according to <goal> and <criteria>.
4. Write `YYYY-MM-DD/selection.json` according to <selection_format>.
5. Run:
   `python3 scripts/save_selection.py`
   The script saves the texts in the articles directory (default: `articles/`, override with PRESS_REVIEW_ARTICLES_DIR), writes `YYYY-MM-DD/press-review.csv`, and appends the links to `seen.txt`.
6. Reply using <response_format>.
</process>

<criteria>
Example work context (replace this with your own): you work on SEO and e-commerce — technical SEO, search-engine changes, AI search, and e-commerce platforms and APIs.

Prioritize: technical SEO and Google changes, AI search, e-commerce platforms and APIs, tools for AI agents.
Skip: funding news, generic hype, pure PPC, local SEO that does not apply, evergreen content with no news.
</criteria>

<selection_format>
JSON, a list of objects with two fields:

```json
[
  {"url": "https://... (copied exactly from candidates.json)",
   "why_it_matters": "One sentence on how the article can help your work or change your standards."}
]
```
</selection_format>

<response_format>
- Number of candidates read and of articles chosen.
- List of the chosen articles: title, source, one line on why.
- Any errors printed by the scripts (sources that could not be read, partial texts).
</response_format>

<constraints>
- No articles that are not in `candidates.json`
- At most 15 articles
- Write the `why_it_matters` field in the same language the user is working in
</constraints>
