---
name: update-publications
description: Semester update of the UMSL CS publications page. Collect each included person's Google Scholar profile, import it, review what changed, rebuild the pages, and report. Use when asked to update, refresh or pull new publications.
---

# Update the publications page

Run this once a semester. The page is built from `data/profile.json` and
`data/publications.json`, which come from saved Google Scholar profile pages.
`data/people.json` lists the profiles; only those with `"include": true` are
used. Scholar blocks automated downloads, so never fetch Scholar with
curl/Python. The pages are saved from a real browser.

## 1. Get the saved pages

1. Read `data/people.json`. For every included profile, the URL is
   `https://scholar.google.com/citations?user=<scholar>&hl=en`.
2. Ask the user to open each URL, click **Show more** at the bottom of the
   article list until it greys out, and save with Ctrl+S ("Webpage, HTML only")
   into the `imports/` folder at the repo root. That folder is gitignored. Give
   them the list of URLs with names. If a browser tool (Claude in Chrome or
   the built-in browser) is available, you can open the pages and click
   "Show more" for them, but the user does the saving.
3. Wait until the user says the files are there.

## 2. Check the files before importing

Run the importer in dry form by reading its first output lines (step 3 prints
them), or check directly:

- every included profile has a file (match by the Scholar user ID, not the
  file name), and no file belongs to someone not included
- no file triggers the importer's "Show more was still clickable" warning
- article counts look plausible against the last run (`git show
  HEAD:data/publications.json`)

If something is wrong, tell the user exactly which page to re-save, then stop.

## 3. Import and build

Back up the current data first so you can compare:

```sh
cp data/publications.json imports/previous-publications.json
cp data/profile.json imports/previous-profile.json
python scripts/import_scholar.py --replace imports/<department>.html imports/<each faculty>.html ...
python scripts/build.py
```

Use `--replace` and pass **all** included profiles in one run. Anything not on
those pages is dropped (that is how deleted or merged Scholar entries leave
the page).

## 4. Review the changes

Compare the previous files with the new ones (a short Python script is the
easiest way). Report:

- new articles (title, year), and articles that disappeared
- the department's Cited by / h-index / i10-index, before → after
- articles whose citation count went **down** noticeably (usually Scholar
  merging or splitting entries, worth a look)
- articles listed twice under slightly different titles across profiles

Then look at the built page (`index.html`; a headless Chrome screenshot is
fine) to confirm it renders.

## 5. Finish

- Give the user the summary from step 4.
- Do **not** commit or push unless the user asks. When they do, commit only
  `data/`, `index.html`, `sort-cited.html` and `sort-title.html`.
- Afterwards, ask whether to delete `imports/`. It holds the user's saved
  pages, so don't delete it without asking.

## Adding or removing a person

Edit `data/people.json`: add `{"name", "scholar", "role": "faculty",
"include": true}` or set `"include": false`, then run the update. A paper
that is on both the department's and a faculty member's profile is listed
once.
