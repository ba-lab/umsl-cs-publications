#!/usr/bin/env python3
"""Import data from a saved Google Scholar profile page into data/*.json.

Usage:
    python scripts/import_scholar.py [--replace] path/to/saved_profile.html [more_pages.html ...]

    --replace   rebuild data/publications.json from the given pages only
                (entries no longer on Scholar are dropped; hand-added extra
                fields on entries that remain are kept)

What it does:
  * data/profile.json      - updated with the header, metrics, citations-per-year
                             chart and co-author list, but only from the page of
                             the profile's own Scholar user (its "scholar_url").
                             Pages of other people (e.g. individual faculty) only
                             add articles. (Fields you added by hand that the
                             importer does not produce are kept.)
  * data/publications.json - merged: articles are matched by their Scholar id
                             (from the link), or by title if there is no link.
                             An article from another person's page whose title
                             and year match an existing entry from a different
                             Scholar profile is treated as the same paper and
                             skipped (the entry already in the list wins).
                             Existing entries are updated (citations, venue, ...),
                             new ones are added, and nothing is deleted. Fields you
                             added by hand (e.g. "pdf", "tags") are kept.

Only the Python standard library is used.
"""
import html
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SCHOLAR = "https://scholar.google.com"


class Node:
    __slots__ = ("tag", "attrs", "children", "parent")

    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.parent = tag, dict(attrs), parent
        self.children = []

    def text(self):
        out = []
        for c in self.children:
            out.append(c if isinstance(c, str) else c.text())
        return "".join(out)

    def classes(self):
        return (self.attrs.get("class") or "").split()

    def find_all(self, pred):
        for c in self.children:
            if isinstance(c, Node):
                if pred(c):
                    yield c
                yield from c.find_all(pred)

    def find(self, pred):
        return next(self.find_all(pred), None)

    def by_id(self, id_):
        return self.find(lambda n: n.attrs.get("id") == id_)

    def by_class(self, cls):
        return list(self.find_all(lambda n: cls in n.classes()))


VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
        "meta", "source", "track", "wbr"}


class TreeBuilder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("root", [], None)
        self.cur = self.root

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.cur)
        self.cur.children.append(node)
        if tag not in VOID:
            self.cur = node

    def handle_startendtag(self, tag, attrs):
        self.cur.children.append(Node(tag, attrs, self.cur))

    def handle_endtag(self, tag):
        n = self.cur
        while n is not None and n.tag != tag:
            n = n.parent
        if n is not None and n.parent is not None:
            self.cur = n.parent

    def handle_data(self, data):
        if self.cur.tag not in ("script", "style"):
            self.cur.children.append(data)


def clean(s):
    return re.sub(r"\s+", " ", (s or "").replace("‪", "").replace("‬", "")).strip()


def absolute(href):
    if not href or href.startswith("javascript"):
        return ""
    href = html.unescape(href)
    return SCHOLAR + href if href.startswith("/") else href


def to_int(s):
    s = re.sub(r"[^\d]", "", s or "")
    return int(s) if s else 0


def parse(path):
    tb = TreeBuilder()
    tb.feed(Path(path).read_text(encoding="utf-8"))
    root = tb.root

    profile = {}
    name = root.by_id("gsc_prf_in")
    if name:
        profile["name"] = clean(name.text())
        info = root.by_id("gsc_prf_i")
        lines = [n for n in (info.children if info else []) if isinstance(n, Node) and "gsc_prf_il" in n.classes()]
        for ln in lines:
            id_ = ln.attrs.get("id")
            if id_ == "gsc_prf_ivh":
                txt = clean(ln.text())
                m = re.search(r"Verified email at (\S+)", txt)
                if m:
                    profile["verified_email_domain"] = m.group(1)
                a = ln.find(lambda n: n.tag == "a")
                if a is not None:
                    profile["homepage"] = a.attrs.get("href", "")
            elif id_ == "gsc_prf_int":
                profile["interests"] = [clean(a.text()) for a in ln.find_all(lambda n: n.tag == "a")]
            else:
                profile["affiliation"] = clean(ln.text())
        canon = re.search(r'<link rel="canonical" href="([^"]+)"', Path(path).read_text(encoding="utf-8"))
        if canon:
            profile["scholar_url"] = html.unescape(canon.group(1))

        # metrics table
        table = root.by_id("gsc_rsb_st")
        if table is not None:
            heads = [clean(th.text()) for th in table.find_all(lambda n: n.tag == "th")]
            since = next((h for h in heads if h.lower().startswith("since")), "Recent")
            profile["metrics"] = {"since_label": since, "rows": []}
            for tr in table.find_all(lambda n: n.tag == "tr"):
                tds = [clean(td.text()) for td in tr.find_all(lambda n: n.tag == "td")]
                if len(tds) == 3:
                    profile["metrics"]["rows"].append(
                        {"label": tds[0], "all": to_int(tds[1]), "since": to_int(tds[2])})

        # citations per year: year labels and bars are positioned by `right:Npx`
        years = {}
        for t in root.by_class("gsc_g_t"):
            m = re.search(r"right:(\d+)px", t.attrs.get("style", ""))
            if m:
                years[int(m.group(1))] = int(clean(t.text()))
        cites = []
        for a in root.by_class("gsc_g_a"):
            m = re.search(r"right:(\d+)px", a.attrs.get("style", ""))
            lbl = a.find(lambda n: "gsc_g_al" in n.classes())
            if m and lbl is not None:
                cites.append((int(m.group(1)), to_int(lbl.text())))
        # Each bar sits in the same column as a year label; match every bar
        # to the label with the nearest horizontal offset.
        per_year = {}
        if years:
            offset = min(cites)[0] - min(years) if cites else 0
            for right, val in cites:
                nearest = min(years, key=lambda r: abs(r + offset - right))
                per_year[years[nearest]] = val
        profile["citations_per_year"] = [{"year": y, "citations": c}
                                         for y, c in sorted(per_year.items())]

        # co-authors
        co = []
        box = root.by_id("gsc_rsb_co")
        if box is not None:
            for li in box.find_all(lambda n: n.tag == "li"):
                desc = li.find(lambda n: "gsc_rsb_a_desc" in n.classes())
                if desc is None:
                    continue
                a = desc.find(lambda n: n.tag == "a")
                exts = [clean(e.text()) for e in desc.find_all(lambda n: "gsc_rsb_a_ext" in n.classes())]
                co.append({
                    "name": clean(a.text()) if a is not None else "",
                    "affiliation": exts[0] if exts else "",
                    "email": exts[1] if len(exts) > 1 else "",
                    "url": absolute(a.attrs.get("href")) if a is not None else "",
                })
        profile["coauthors"] = co

    pubs = []
    for tr in root.by_class("gsc_a_tr"):
        a = tr.find(lambda n: "gsc_a_at" in n.classes())
        if a is None:
            continue
        grays = [n for n in tr.find_all(lambda n: n.tag == "div" and "gs_gray" in n.classes())]
        venue = ""
        if len(grays) > 1:
            # venue line has ", YEAR" in a hidden span; drop it
            parts = [c if isinstance(c, str) else ("" if "gs_oph" in c.classes() else c.text())
                     for c in grays[1].children]
            venue = clean("".join(parts))
        c = tr.find(lambda n: "gsc_a_ac" in n.classes())
        y = tr.find(lambda n: "gsc_a_hc" in n.classes())
        pubs.append({
            "title": clean(a.text()),
            "authors": clean(grays[0].text()) if grays else "",
            "venue": venue,
            "year": (to_int(y.text()) or None) if y is not None else None,
            "cited_by": to_int(c.text()) if c is not None else 0,
            "url": absolute(a.attrs.get("href")),
        })
    return profile, pubs


def load(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def pub_key(p):
    """Scholar's per-article id when the entry links to Scholar, else the title.

    Scholar can list several entries with the same title (e.g. a conference
    and a journal version), so the id is the reliable key.
    """
    m = re.search(r"citation_for_view=([^&]+)", p.get("url") or "")
    return m.group(1) if m else "title:" + p.get("title", "").lower()


def all_loaded(path):
    """True if the page's 'Show more' button was disabled (every article loaded)."""
    m = re.search(r"<button[^>]*\bid=\"gsc_bpf_more\"[^>]*>", Path(path).read_text(encoding="utf-8"))
    return m is None or "disabled" in m.group(0)


def scholar_user(url):
    m = re.search(r"[?&]user=([^&]+)", url or "")
    return m.group(1) if m else None


def keep_full_interests(old, new):
    """Scholar truncates long interest labels; keep a hand-completed label."""
    return [next((o for o in old if o.startswith(n) and o != n), n) for n in new]


def main(args):
    replace = "--replace" in args
    files = [a for a in args if a != "--replace"]
    if not files:
        sys.exit(__doc__)
    prof_path, pub_path = DATA / "profile.json", DATA / "publications.json"
    profile = load(prof_path, {})
    old = load(pub_path, [])
    if replace:
        # Rebuild the list from the given pages, but carry over any extra
        # fields added by hand to entries that are still present.
        extras = {pub_key(p): {k: v for k, v in p.items()
                               if k not in ("title", "authors", "venue", "year", "cited_by", "url")}
                  for p in old}
        pubs = []
    else:
        extras, pubs = {}, old
    index = {pub_key(p): p for p in pubs}
    # (normalised title, year) -> Scholar user of the entry, to spot the same
    # paper listed on two different people's profiles
    def paper(p):
        return re.sub(r"[^a-z0-9]", "", p.get("title", "").lower()), p.get("year")
    seen = {paper(p): scholar_user(p.get("url")) for p in pubs}
    added = updated = skipped = 0
    for f in files:
        prof, new = parse(f)
        # Only the page of the profile itself (same Scholar user) updates the
        # header, metrics, chart and co-authors; other people's pages (e.g. a
        # faculty member's) just contribute articles.
        print(f"{Path(f).name}: {prof.get('name', '?')} ({scholar_user(prof.get('scholar_url'))}), "
              f"{len(new)} articles")
        if not all_loaded(f):
            print(f"  WARNING: 'Show more' was still clickable when this page was saved, "
                  f"so it may be missing articles. Re-save it after loading everything.")
        same_user = not profile.get("scholar_url") or (
            scholar_user(prof.get("scholar_url")) == scholar_user(profile["scholar_url"]))
        if prof.get("name") and same_user:
            if "interests" in prof:
                prof["interests"] = keep_full_interests(profile.get("interests", []), prof["interests"])
            profile.update(prof)
        for p in new:
            key = pub_key(p)
            if key in index:
                index[key].update({k: v for k, v in p.items() if v not in ("", None)})
                updated += 1
            elif paper(p) in seen and seen[paper(p)] != scholar_user(p.get("url")):
                skipped += 1        # same paper, already listed from another profile
            else:
                p.update(extras.get(key, {}))
                pubs.append(p)
                index[key] = p
                seen.setdefault(paper(p), scholar_user(p.get("url")))
                added += 1
    save(prof_path, profile)
    save(pub_path, pubs)
    print(f"profile.json written; publications.json: {added} added, {updated} updated, "
          f"{skipped} skipped as duplicates from another profile, {len(pubs)} total")


if __name__ == "__main__":
    main(sys.argv[1:])
