#!/usr/bin/env python3
"""Build the publication pages (plain HTML + CSS, no JavaScript) from data/*.json.

Writes index.html (sorted by year), sort-cited.html and sort-title.html; the
TITLE / CITED BY / YEAR column headers link between them.

Usage:
    python scripts/build.py

Edit data/profile.json or data/publications.json, then re-run this script.
Only the Python standard library is used.
"""
import hashlib
import json
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

# One static page per sort order; the column headers link between them.
SORTS = {
    "year":  ("index.html",
              lambda x: (-(x.get("year") or 0),)),
    "cited": ("sort-cited.html",
              lambda x: (-(x.get("cited_by") or 0), -(x.get("year") or 0))),
    "title": ("sort-title.html",
              lambda x: (x.get("title", "").casefold(),)),
}

# Avatar background colours (white initials stay readable on all of them).
PALETTE = ["#1a73e8", "#d93025", "#188038", "#e37400", "#9334e6",
           "#c5221f", "#129eaf", "#5f6368", "#b06000", "#3949ab"]


def e(s):
    return escape(str(s if s is not None else ""), quote=True)


TITLES = {"phd", "ph.d.", "dr", "dr.", "prof", "prof.", "jr", "jr.", "sr", "sr.", "md", "ii", "iii"}


def initials(name):
    words = [w for w in name.replace(",", " ").split()
             if w[:1].isalpha() and w.lower() not in TITLES]
    if not words:
        return "?"
    if len(words) == 1:
        return words[0][:2].upper()
    return (words[0][0] + words[-1][0]).upper()


def sort_name(name):
    """Sort key: last name, then the full name ('Naresh Kshetri, PhD' -> 'kshetri')."""
    words = [w for w in name.replace(",", " ").split() if w.lower() not in TITLES]
    return ((words[-1] if words else name).casefold(), name.casefold())


def color(name):
    h = int(hashlib.md5(name.encode("utf-8")).hexdigest(), 16)
    return PALETTE[h % len(PALETTE)]


def avatar(name, cls, override=None):
    return (f'<span class="avatar {cls}" style="background:{color(name)}" '
            f'aria-hidden="true">{e(override or initials(name))}</span>')


def link(url, text, cls=""):
    c = f' class="{cls}"' if cls else ""
    if not url:
        return f"<span{c}>{e(text)}</span>"
    return f'<a href="{e(url)}"{c}>{e(text)}</a>'


def render_profile(p):
    lines = []
    if p.get("affiliation"):
        lines.append(f'<div class="prf-line"><span class="u">{e(p["affiliation"])}</span></div>')
    v = []
    if p.get("verified_email_domain"):
        v.append(f'Verified email at {e(p["verified_email_domain"])}')
    if p.get("homepage"):
        v.append(f'<a class="u" href="{e(p["homepage"])}">Homepage</a>')
    if v:
        lines.append(f'<div class="prf-line">{" - ".join(v)}</div>')
    if p.get("interests"):
        tags = "".join(f'<span class="interest">{e(i)}</span>' for i in p["interests"])
        lines.append(f'<div class="prf-line interests">{tags}</div>')
    return f"""
    <section class="profile">
      {avatar(p.get("name", ""), "avatar-lg", p.get("initials"))}
      <div class="prf-info">
        <h1>{e(p.get("name", ""))}</h1>
        {"".join(lines)}
      </div>
    </section>"""


def sort_header(label, key, active, cls):
    href = SORTS[key][0]
    cur = ' aria-current="page"' if key == active else ""
    arrow = '<span class="arrow">&#9660;</span>' if key == active and key != "title" else (
        '<span class="arrow">&#9650;</span>' if key == active else "")
    return (f'<th class="{cls}{" sorted" if key == active else ""}">'
            f'<a href="{href}"{cur} title="Sort by {label.lower()}">{label}{arrow}</a></th>')


def render_articles(pubs, active="year"):
    # Python's sort is stable: ties keep the order used in publications.json
    pubs = sorted(pubs, key=SORTS[active][1])
    rows = []
    for x in pubs:
        venue = x.get("venue", "")
        cited = x.get("cited_by") or ""
        rows.append(f"""
        <tr>
          <td class="c-title">
            {link(x.get("url"), x.get("title", ""), "art-title")}
            <div class="gray">{e(x.get("authors", ""))}</div>
            <div class="gray">{e(venue)}</div>
          </td>
          <td class="c-cited">{e(cited)}</td>
          <td class="c-year">{e(x.get("year") or "")}</td>
        </tr>""")
    return f"""
    <section class="articles">
      <table class="art-table">
        <thead>
          <tr>{sort_header("Title", "title", active, "c-title")}{sort_header("Cited by", "cited", active, "c-cited")}{sort_header("Year", "year", active, "c-year")}</tr>
        </thead>
        <tbody>{"".join(rows)}
        </tbody>
      </table>
      <div class="art-foot">Articles 1&ndash;{len(pubs)}</div>
    </section>"""


def render_metrics(p):
    m = p.get("metrics") or {}
    rows = "".join(
        f'<tr><td class="m-label">{e(r["label"])}</td><td class="m-num">{r["all"]}</td>'
        f'<td class="m-num">{r["since"]}</td></tr>' for r in m.get("rows", []))
    return f"""
      <div class="box">
        <h2 class="box-title">Cited by</h2>
        <table class="metrics">
          <thead><tr><th></th><th>All</th><th>{e(m.get("since_label", "Recent"))}</th></tr></thead>
          <tbody>{rows}</tbody>
        </table>
        {render_chart(p.get("citations_per_year") or [])}
      </div>"""


def render_chart(data):
    if not data:
        return ""
    top = max(d["citations"] for d in data) or 1
    # round the axis max up to a "nice" number
    step = 10 ** (len(str(top)) - 1)
    axis = -(-top // step) * step
    if axis / step <= 3:
        step //= 2 or 1
        axis = -(-top // step) * step
    bars = "".join(
        f'<div class="bar-col" title="{d["year"]}: {d["citations"]} citations">'
        f'<div class="bar" style="height:{d["citations"] / axis * 100:.1f}%"></div>'
        f'<span class="bar-val">{d["citations"]}</span></div>' for d in data)
    show_every = max(1, round(len(data) / 8))
    labels = "".join(
        f'<span class="yr">{d["year"] if (len(data) - 1 - i) % show_every == 0 else ""}</span>'
        for i, d in enumerate(data))
    ticks = "".join(f'<span style="bottom:{f * 100}%">{round(axis * f)}</span>'
                    for f in (0, .25, .5, .75, 1))
    return f"""
        <div class="chart" role="img" aria-label="Citations per year, {data[0]["year"]} to {data[-1]["year"]}">
          <div class="plot">
            <div class="grid"></div>
            <div class="bars">{bars}</div>
            <div class="ticks">{ticks}</div>
          </div>
          <div class="years">{labels}</div>
        </div>"""


def render_coauthors(p):
    items = []
    for c in sorted(p.get("coauthors") or [], key=lambda c: sort_name(c["name"])):
        items.append(f"""
          <li>
            {avatar(c["name"], "avatar-sm", c.get("initials"))}
            <div class="co-desc">
              {link(c.get("url"), c["name"], "co-name")}
              <span class="co-ext">{e(c.get("affiliation", ""))}</span>
              <span class="co-ext">{e(c.get("email", ""))}</span>
            </div>
          </li>""")
    if not items:
        return ""
    return f"""
      <div class="box">
        <h2 class="box-title">Co-authors</h2>
        <ul class="coauthors">{"".join(items)}
        </ul>
      </div>"""


CSS = """
*{box-sizing:border-box}
html,body{margin:0;padding:0}
body{font:13px/1.24 Arial,sans-serif;color:#222;background:#fff}
a{color:#1a0dab;text-decoration:none}
a:visited{color:#660099}
a:hover{text-decoration:underline}
.u,a.u,a.u:visited{color:#222;text-decoration:underline}
.gray{color:#777}
.topbar{height:64px;border-bottom:1px solid #e5e5e5;display:flex;align-items:center;padding:0 24px;font-size:20px;color:#4d5156}
.topbar b{color:#222;font-weight:normal}
.wrap{max-width:1200px;margin:0 auto;padding:0 16px;display:flex;gap:32px;align-items:flex-start}
.main{flex:1;min-width:0}
.side{width:340px;flex:none;padding-top:32px}
.avatar{display:inline-flex;align-items:center;justify-content:center;border-radius:50%;color:#fff;font-weight:bold;flex:none;user-select:none}
.avatar-lg{width:128px;height:128px;font-size:46px}
.avatar-sm{width:32px;height:32px;font-size:12px}
.profile{display:flex;gap:32px;padding:32px 0}
.prf-info h1{font-size:24px;font-weight:normal;line-height:24px;margin:3px 0 12px}
.prf-line{font-size:15px;line-height:18px;padding:1px 0}
.interests{margin-top:5px}
.interest{display:inline-block;margin-right:16px;color:#1a0dab}
.art-table{width:100%;border-collapse:collapse;table-layout:fixed}
.art-table th{background:#f5f5f5;height:42px;font-weight:normal;text-transform:uppercase;color:#777;font-size:11px;letter-spacing:.3px;padding:0 16px;text-align:right;border-bottom:1px solid #e5e5e5}
.art-table td{padding:16px 16px 0;vertical-align:top;text-align:right}
.art-table .c-title{text-align:left;overflow-wrap:break-word}
.art-table td.c-title{padding-bottom:0}
.art-table th.c-cited{width:100px;white-space:nowrap}
.art-table th.c-year{width:88px}
.art-table td.c-cited,.art-table td.c-year{color:#222}
.art-title{font-size:16px;line-height:1.4}
.art-table tbody tr:last-child td{padding-bottom:16px}
.art-table th a,.art-table th a:visited{color:#777;display:inline-block;padding:13px 0}
.art-table th a:hover{color:#222;text-decoration:none}
.art-table th.sorted a{color:#222;font-weight:bold}
.arrow{font-size:9px;margin-left:4px;vertical-align:1px}
.art-foot{text-align:center;color:#777;border-top:1px solid #e5e5e5;padding:16px 0 32px}
.box{margin-bottom:24px}
.box-title{font-size:15px;font-weight:normal;line-height:42px;margin:0;padding:0 8px;border-bottom:1px solid #e5e5e5}
.metrics{width:100%;border-collapse:collapse;margin:8px 0}
.metrics th{font-weight:normal;text-align:right;padding:8px 8px 8px 0;border-bottom:1px solid #e5e5e5;color:#777}
.metrics td{padding:4px 8px 4px 0}
.metrics .m-label{text-align:left;padding-left:8px;color:#1a0dab}
.metrics .m-num{text-align:right}
.chart{padding:24px 40px 0 8px}
.plot{position:relative;height:160px}
.grid{position:absolute;inset:0;background:repeating-linear-gradient(to top,#e5e5e5 0 1px,transparent 1px 25%);border-top:1px solid #e5e5e5}
.bars{position:absolute;inset:0;display:flex;align-items:flex-end;gap:2px}
.bar-col{flex:1;height:100%;display:flex;align-items:flex-end;position:relative}
.bar{width:100%;background:#777}
.bar-col:hover .bar{background:#1a73e8}
.bar-val{position:absolute;bottom:calc(100% + 2px);left:50%;transform:translateX(-50%);font-size:11px;background:#fff;border:1px solid #777;padding:1px 2px;display:none;z-index:2;white-space:nowrap}
.bar-col:hover .bar-val{display:block;bottom:auto;top:-22px}
.ticks{position:absolute;top:0;bottom:0;left:100%;width:40px}
.ticks span{position:absolute;left:6px;transform:translateY(50%);color:#777;font-size:11px}
.years{display:flex;gap:2px;margin-top:4px}
.yr{flex:1;font-size:11px;color:#777;text-align:center;white-space:nowrap;overflow:visible;display:flex;justify-content:center}
.coauthors{list-style:none;margin:8px 0 0;padding:0}
.coauthors li{display:flex;gap:16px;padding:8px}
.coauthors li:hover{background:#f1f1f1}
.co-desc{min-width:0}
.co-name,.co-name:visited{color:#222}
.co-ext{display:block;color:#777;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.footer{border-top:1px solid #e5e5e5;color:#777;text-align:center;padding:16px;font-size:12px}
@media (max-width:900px){
  .wrap{flex-direction:column;gap:0}
  .side{width:100%;padding-top:0}
  .profile{gap:16px}
  .avatar-lg{width:80px;height:80px;font-size:30px}
  .art-table th.c-cited{width:64px}
  .art-table th.c-year{width:56px}
  .art-table td,.art-table th{padding-left:8px;padding-right:8px}
}
"""


def main():
    profile = json.loads((DATA / "profile.json").read_text(encoding="utf-8"))
    pubs = json.loads((DATA / "publications.json").read_text(encoding="utf-8"))
    name = profile.get("name", "Publications")
    source = ""
    if profile.get("scholar_url"):
        source = f' &middot; Source: <a href="{e(profile["scholar_url"])}">Google Scholar profile</a>'
    for key, (filename, _) in SORTS.items():
        write_page(ROOT / filename, key, profile, pubs, name, source)


def write_page(out, active, profile, pubs, name, source):
    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(name)} - Publications</title>
<meta name="description" content="Publications by {e(name)}, {e(profile.get("affiliation", ""))}">
<style>{CSS}</style>
</head>
<body>
<!-- Generated by scripts/build.py from data/*.json. Edit the JSON, not this file. -->
<header class="topbar"><b>{e(name)}</b>&nbsp;&middot; Publications</header>
<div class="wrap">
  <main class="main">{render_profile(profile)}{render_articles(pubs, active)}
  </main>
  <aside class="side">{render_metrics(profile)}{render_coauthors(profile)}
  </aside>
</div>
<footer class="footer">{len(pubs)} articles{source}</footer>
</body>
</html>
"""
    out.write_text(page, encoding="utf-8")
    print(f"Wrote {out.relative_to(ROOT)} ({len(pubs)} publications, sorted by {active})")


if __name__ == "__main__":
    main()
