# umsl-cs-publications

Publications page for UMSL Computer Science, laid out like a Google Scholar
profile. `index.html` is plain HTML + CSS (no JavaScript), generated from the
JSON files in `data/`. The articles come from the department's Scholar
profile plus any individual faculty pages you import.

```
data/profile.json        name, affiliation, interests, citation metrics,
                         citations per year, co-authors
data/publications.json   one entry per article
scripts/build.py         data/*.json  ->  the three HTML pages below
scripts/import_scholar.py  saved Scholar pages  ->  data/*.json
index.html               sorted by year       (generated, don't edit)
sort-cited.html          sorted by citations  (generated, don't edit)
sort-title.html          sorted by title      (generated, don't edit)
```

Both scripts use only the Python standard library.

## Updating

**By hand:** edit the JSON, then rebuild:

```sh
python scripts/build.py
```

A publication entry looks like this (`url` and `cited_by` are optional):

```json
{
  "title": "Paper title",
  "authors": "A Author, B Author",
  "venue": "Journal 12 (3), 45-67",
  "year": 2026,
  "cited_by": 0,
  "url": "https://..."
}
```

Click TITLE, CITED BY or YEAR in the table header to switch sort order. Each
order is its own static page, so no JavaScript is needed. Ties keep their order
in the file. Avatars show the person's initials. To set them yourself, add
`"initials": "XY"` to the profile or to a co-author.

**From Google Scholar:** save each profile page in your browser
(Ctrl+S, "Webpage, HTML only"), then run:

```sh
python scripts/import_scholar.py "UMSL CS page.html" "Faculty page.html" ...
python scripts/build.py
```

The header, metrics, chart and co-authors come only from the page whose Scholar
user matches `scholar_url` in `profile.json` (the department profile). Faculty
pages only add articles. Their citations are **not** added to the department
totals, which are Scholar's own numbers. If the same paper (same title and
year) is on both the department's and a faculty member's profile, it is listed
once.

The importer merges articles by their Scholar ID (or by title for entries
without a Scholar link). It updates the ones already in the file, adds new
ones, and deletes nothing. To also drop articles that are no longer on Scholar,
add `--replace` and pass **every** page (department and all faculty) in the
same run, because anything not on the given pages is removed. Extra fields you
added by hand to the remaining entries are kept.

Scholar shows 20 articles at a time, so click "Show more" until the whole list
is loaded before saving.

## Publishing

The site is served by GitHub Pages from the root of the `main` branch:
https://ba-lab.github.io/umsl-cs-publications/

To enable it once: repo **Settings → Pages → Build and deployment → Deploy from
a branch → `main` / `(root)`**. After that, every push to `main` updates the
site. Only `index.html`, `sort-cited.html` and `sort-title.html` are served
pages. `data/` and `scripts/` are the sources used to regenerate them.
`.nojekyll` makes GitHub serve the files as they are.

Don't commit the saved Scholar pages you import from. Delete them after
running the importer.
