#!/usr/bin/env python3
"""Build the static site into _site/ from data/ and site/.

  python scripts/build.py

No network access is needed: it reads the committed DfE and ONS extracts
(data/dfe/, data/ons/) and the curated local figures (data/local/).
"""
import csv
import datetime as dt
import email.utils
import hashlib
import io
import json
import os
import re
import shutil
import sys
from html import escape, unescape
from html.parser import HTMLParser
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from markupsafe import Markup

sys.path.insert(0, str(Path(__file__).resolve().parent))
import charts  # noqa: E402
import metrics as M  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "_site"
SITE = ROOT / "site"
DOMAIN = "wfsenddata.org.uk"
CONTACT_EMAIL = f"info@{DOMAIN}"
SITE_URL = f"https://{DOMAIN}/"
ORG_ID = SITE_URL + "#organization"
LICENCE_URL = "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/"

AREAS = (M.WF, "London", "England", M.SN)


def read_yaml(name):
    return yaml.safe_load((ROOT / "data" / "local" / name).read_text())


SOURCES = read_yaml("sources.yaml")
MANIFEST = json.loads((ROOT / "data" / "dfe" / "manifest.json").read_text())
LGO_MANIFEST = json.loads((ROOT / "data" / "lgo" / "manifest.json").read_text())
ONS_MANIFEST = json.loads((ROOT / "data" / "ons" / "manifest.json").read_text())
DFE_CFG = yaml.safe_load((ROOT / "data" / "dfe_sources.yaml").read_text())
PUBS = DFE_CFG["publications"]
SN_CFG = DFE_CFG["statistical_neighbours"]

# Every citation used on the site, so sources.html can list exactly those.
USED = {"local": set(), "dfe": set()}
# Dates of the data on the page being rendered: when each DfE, NHS or other file
# was last downloaded with changed figures, or the date of each document quoted.
# The latest is the page's "figures last updated" date.
PAGE_DATES = set()
# Documents cited in short form since the last table_sources(), in order
SHORT_CITED = []
# Footnotes on the page being rendered: (source, page) -> (number, full citation)
PAGE_REFS = {}
# Placeholders filled in once a page has rendered and its dates are known
JSONLD = Markup("<!--jsonld-->")
UPDATED = Markup("<!--updated-->")


def fmt(v, unit="percent"):
    return charts._fmt(v, unit)


def short_cite(href, where, document, key):
    """A citation cut down to where in the document ("Slide 4"), for table
    cells. The document's name pops over on hover or focus (site.js), and is
    read out by screen readers. table_sources() lists the documents in full
    under the table, for touch screens and print."""
    if key not in SHORT_CITED:
        SHORT_CITED.append(key)
    return Markup(f'<a class="cite cite-short" href="{escape(href)}" rel="noopener" data-tip="{escape(document)}">'
                  f'{escape(where[:1].upper() + where[1:])}<span class="vh">, {escape(document)}</span></a>')


def cite(source, page=None, short=False):
    """Inline citation link for a local document. With short=True, only the
    page shows, with the document in a pop-over (see short_cite)."""
    s = SOURCES[source]
    USED["local"].add(source)
    if "short" not in s:  # legislation is not data, and would date a page to 2014
        PAGE_DATES.add(str(s["date"]))
    # `page_label` in sources.yaml: "slide" for slide packs, where "p." would mislead
    if isinstance(page, int):
        where = f"{s.get('page_label', 'p.')} {page}"
        if short and where.startswith("p. "):
            where = f"page {page}"
    else:
        where = page or ""
    if "short" in s:  # legislation: "SEND Regulations 2014, regulation 5"; full title on sources.html
        href, document, attrs = s["url"], s["short"], f' title="{escape(s["title"])}" rel="noopener"'
    elif s.get("kind") == "correspondence":  # a letter or email to us: attributed, not linked
        day = dt.date.fromisoformat(str(s["date"])).strftime("%-d %B %Y")
        href, document, attrs = "sources.html#correspondence", f"{s['publisher']}, {s['title']}, {day}", ""
    else:
        href, document, attrs = s["url"], f"{s['publisher']}, {s['title']} ({dt.date.fromisoformat(str(s['date'])).strftime('%B %Y')})", ' rel="noopener"'
    if short:
        return short_cite(href, where or "source", document, ("local", source))
    label = document + (f", {where}" if where else "")
    return Markup(f'<a class="cite" href="{escape(href)}"{attrs}>{escape(label)}</a>')


def footnote(key, full):
    """A numbered footnote marker for a citation; full() makes the citation
    the first time the key is seen. A key cited twice shares a number."""
    if key not in PAGE_REFS:
        PAGE_REFS[key] = (len(PAGE_REFS) + 1, full())
    n = PAGE_REFS[key][0]
    return Markup(f'<sup class="ref"><a href="#ref-{n}" data-ref="ref-{n}"><span class="vh">Source </span>{n}</a></sup>')


def ref(source, page=None):
    """A citation in running text, as a numbered footnote marker. The full
    citation pops over on hover or focus (site.js), with a link to the
    document, and add_references() lists it under "Sources for this page".
    A document and page cited twice share a number."""
    return footnote((source, page), lambda: cite(source, page))


# NHS England publications whose files are extracted into data/nhs/<dataset>/
NHS_PUBS = {
    "autism": ("Autism waiting time statistics",
               "https://digital.nhs.uk/data-and-information/publications/statistical/autism-statistics"),
    "adhd": ("ADHD management information",
             "https://digital.nhs.uk/data-and-information/publications/statistical/mi-adhd"),
    "community_waits": ("Community health services waiting lists",
                        "https://digital.nhs.uk/data-and-information/publications/statistical/mi-nhse-community-health-service-waiting-lists"),
    "mhsds": ("Mental Health Services Monthly Statistics",
              "https://digital.nhs.uk/data-and-information/publications/statistical/mental-health-services-monthly-statistics"),
}


def cite_nhs(dataset, folder):
    """An NHS England publication and the file a figure was taken from: the
    folder of data/nhs/<dataset>/ the file was extracted into."""
    src = json.loads((ROOT / "data" / "nhs" / dataset / folder / "source.json").read_text())
    PAGE_DATES.add(src["extracted"])
    title, url = NHS_PUBS[dataset]
    return Markup(f'NHS England, <a class="cite" href="{escape(url)}" rel="noopener">{escape(title)}</a>: '
                  f'{escape(src["original_file"])}')


def nhs_ref(dataset, folder):
    """cite_nhs() as a footnote in running text, like ref()."""
    return footnote(("nhs", dataset, folder), lambda: cite_nhs(dataset, folder))


def dfe_ref(key):
    """A DfE data set as a footnote in running text, like ref()."""
    return footnote(("dfe", key), lambda: Markup(dfe_parts([key])[0]))


def add_references(page):
    """The footnotes from ref(), as a numbered list at the end of the page."""
    if not PAGE_REFS:
        return page
    items = "".join(f'<li id="ref-{n}">{full}</li>' for n, full in PAGE_REFS.values())
    box = ('<section class="references" aria-labelledby="sources-for-this-page">'
           '<h2 id="sources-for-this-page">Sources for this page</h2>'
           '<p class="note">The numbers in the text point to these documents. Each links to the publisher\'s own copy.</p>'
           f'<ol>{items}</ol></section>\n')
    return page.replace("</main>", box + "</main>", 1)


def fold_sources(name, page):
    """Fold each source line under a chart or table into a disclosure whose
    label names the publishers ("Source: DfE"), so the full citation is one
    click away rather than in the way. Download links stay visible. Print
    opens every disclosure (style.css), and the Markdown copies keep the text."""
    if name == "sources.html":  # the sources are the content there
        return page

    def fold(m):
        inner = m.group(1).strip()
        download = ""
        at = inner.find('<a href="data/')
        if at > 0:  # keep "Download the figures (CSV)" out of the fold
            cut = inner.rfind(". ", 0, at)
            if cut > 0:
                inner, download = inner[:cut + 1], inner[cut + 2:]
        body = re.sub(r"^(Sources?)(?: for [^:]*)?:\s*", "", inner)
        # each cited document's publisher: the words before a link ("DfE, <a>"),
        # or the start of the link itself ("London Borough of Waltham Forest, ...")
        publishers, last = [], 0
        for a in re.finditer(r'<a class="cite[^"]*"[^>]*>(.*?)</a>', body, re.S):
            before = text_of(body[last:a.start()])
            last = a.end()
            lead = re.search(r"([A-Z][^,;:()]{1,60}),$", before)
            if lead:
                publishers.append(lead.group(1).strip())
            elif before.endswith(":") and publishers and not re.search(r"Sources?(?: for [^:]*)?:$", before):
                continue  # the data set after its release: "DfE, <a>release</a>: <a>data set</a>"
            else:
                publishers.append(text_of(re.sub(r'<span class="vh">.*?</span>', "", a.group(1))).split(",")[0].strip())
        publishers = unique(publishers)
        plural = len(publishers) > 1
        label = "Sources" if plural else "Source"
        if publishers and len(", ".join(publishers)) <= 80:  # longer labels would be as hard to read as the line
            label += ": " + ", ".join(publishers)
        # opened, one document to a line: break at the "; " between citations
        body = re.sub(r'(</a>|\))\s*;\s*(?=<a class="cite|[A-Z][^<;]{0,60}, <a class="cite)', r"\1<br>", body)
        out = (f'<details class="source"><summary>{escape(label)}</summary>'
               f'<p><span class="vh">{"Sources" if plural else "Source"}: </span>{body}</p></details>')
        if download:
            out += f'<p class="source download">{download}</p>'
        return out

    return re.sub(r'<p class="source">(.*?)</p>', fold, page, flags=re.S)


def inline_references(main):
    """Put each footnote's full citation back in brackets where it was cited,
    and drop the list: for the Markdown copies, read by AI tools without the page."""
    refs = dict(re.findall(r'<li id="(ref-\d+)">(.*?)</li>', main))
    main = re.sub(r'<section class="references".*?</section>', "", main, flags=re.S)
    return re.sub(r'<sup class="ref"><a href="#(ref-\d+)".*?</sup>', lambda m: f" ({refs[m.group(1)]})", main)


def dfe_parts(keys, short=False):
    parts = []
    for k in keys:
        USED["dfe"].add(k)
        m = MANIFEST[k]
        PAGE_DATES.add(m["fetched"])
        pub = PUBS[m["publication"]]
        if short:
            parts.append(short_cite(m["dataset_url"], "DfE data", f'DfE, {pub["title"]}: {m["title"]}', ("dfe", k)))
            continue
        parts.append(
            f'DfE, <a class="cite" href="{escape(pub["url"])}" rel="noopener">{escape(pub["title"])}</a>: '
            f'<a class="cite" href="{escape(m["dataset_url"])}" rel="noopener">{escape(m["title"])}</a>'
            f' (downloaded {escape(m["fetched"])})'
        )
    return parts


def cite_dfe(keys, short=False):
    if short:
        return Markup("<br>".join(dfe_parts(keys, short=True)))
    return Markup("Source: " + "; ".join(dfe_parts(keys)))


def table_sources():
    """The documents cited with short=True since the last call, in full: put
    under a table whose cells use short citations."""
    parts = [cite(key) if kind == "local" else Markup(dfe_parts([key])[0]) for kind, key in SHORT_CITED]
    SHORT_CITED.clear()
    return Markup(("Sources: " if len(parts) > 1 else "Source: ") + "; ".join(parts))


def cite_ons():
    m = ONS_MANIFEST
    PAGE_DATES.add(m["fetched"])
    return Markup(f'ONS, <a class="cite" href="{escape(m["url"])}" rel="noopener">{escape(m["title"])}</a>: '
                  f'<a class="cite" href="{escape(m["dataset_url"])}" rel="noopener">{escape(m["dataset"])}</a>'
                  f' (downloaded {escape(m["fetched"])})')


def cite_moj(m):
    PAGE_DATES.add(m["fetched"])
    return Markup(f'{escape(m["publisher"])}, <a class="cite" href="{escape(m["url"])}" rel="noopener">{escape(m["title"])}</a>: '
                  f'<a class="cite" href="{escape(m["dataset_url"])}" rel="noopener">{escape(m["dataset"])}</a>'
                  f' (downloaded {escape(m["fetched"])})')


def fetched(manifest, key="fetched"):
    """A download date from a manifest, counted towards the page's date."""
    PAGE_DATES.add(manifest[key])
    return manifest[key]


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60].rstrip("-") or "section"


HEADING = re.compile(r"<(h[23])(\s[^>]*)?>(.*?)</\1>", re.S)
FIGURE = re.compile(r'<figure\b[^>]*\bid="([^"]+)"[^>]*>\s*<figcaption>\s*<h3', re.S)


def add_anchors(page):
    """Give every h2 and h3 an id, and a link to itself, so any section or chart
    can be linked to. A chart's heading links to its <figure> id."""
    taken = set(re.findall(r'\bid="([^"]+)"', page))
    figure_at = {m.end() - 3: m.group(1) for m in FIGURE.finditer(page)}  # offset of the <h3

    def heading(m):
        tag, attrs, inner = m.group(1), m.group(2) or "", m.group(3)
        if 'class="anchor"' in inner:
            return m.group(0)
        target = figure_at.get(m.start())
        if not target:
            found = re.search(r'\bid="([^"]+)"', attrs)
            if found:
                target = found.group(1)
            else:
                base = target = slug(re.sub(r"<[^>]+>", "", inner))
                n = 2
                while target in taken:
                    target, n = f"{base}-{n}", n + 1
                taken.add(target)
                attrs += f' id="{target}"'
        label = escape("Link to " + re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", inner)).strip(), quote=True)
        return f'<{tag}{attrs}>{inner}<a class="anchor" href="#{target}" aria-label="{label}"></a></{tag}>'

    return HEADING.sub(heading, page)


def add_contents(name, page, at_least=4):
    """Put an "On this page" list of the page's h2 sections before the first
    one, on pages long enough to need it. Runs after add_anchors(), so every
    h2 has an id."""
    main = re.search(r'<main id="main"[^>]*>', page)
    sections = [(id_, text_of(re.sub(r'<a class="anchor".*?</a>', "", inner)))
                for id_, inner in re.findall(r'<h2\b[^>]*\bid="([^"]+)"[^>]*>(.*?)</h2>', page[main.end():], re.S)]
    if name in ("index.html", "news.html") or name in NEWS_PAGES or len(sections) < at_least:
        return page
    items = "".join(f'<li><a href="#{id_}">{escape(text)}</a></li>' for id_, text in sections)
    box = (f'<nav class="contents" aria-labelledby="contents-title"><p id="contents-title">{icon("contents")}On this page</p>'
           f"<ol>{items}</ol></nav>\n")
    first = main.end() + re.search(r"<h2\b", page[main.end():]).start()
    return page[:first] + box + page[first:]


def figure(m, ranked=False, note=None, y_max=None, areas=AREAS, also=None, start=None, ranges=(), range_source=None):
    """A chart (or ranked bars) with legend, data table and source line.
    ranges: low-high figures from another source, added after the last period
    (see charts.line_chart); range_source is their citation.
    also: a second metric on the same measure (for example pupils on SEN
    support), shown as a table under the chart rather than a chart of its own.
    start: the first period to show."""
    periods = m["periods"][m["periods"].index(start):] if start else list(m["periods"])
    periods += [r["period"] for r in ranges if r["period"] not in periods]
    series = {a: m["series"].get(a, {}) for a in areas if m["series"].get(a)}
    parts = [f'<figure class="metric" id="{escape(m["id"])}">',
             f'<figcaption><h3>{escape(m["title"])}</h3><p class="explain">{escape(m["explain"])}</p></figcaption>']
    if len(periods) > 1:
        parts.append(charts.legend(series.keys(), ranges))
        parts.append(charts.line_chart(series, periods, unit=m["unit"], title=m["title"], y_max=y_max, ranges=ranges))
    if ranked and m["boroughs"]:
        latest = m["latest_period"]
        parts.append(f'<h4 class="sub">London boroughs, {escape(latest)}</h4>')
        refs = {a: m["series"].get(a, {}).get(latest) for a in ("London", "England")}
        parts.append(charts.ranked_bars(m["boroughs"], unit=m["unit"],
                                        higher_is_better=m.get("higher_is_better", True), refs=refs))
    if ranked and m.get("sn_rank"):
        latest = m["latest_period"]
        parts.append(f'<details><summary>Compare with similar areas, {escape(latest)}</summary>'
                     f'<p class="note">Waltham Forest is {escape(sn_rank_text(m))}. '
                     f'<a href="sources.html#similar-areas">How similar areas are chosen</a>.</p>'
                     + charts.ranked_bars(m["neighbours"], unit=m["unit"], higher_is_better=m.get("higher_is_better", True),
                                          refs={M.SN: m["latest"].get(M.SN)})
                     + "</details>")
    parts.append("<details><summary>Show the numbers</summary>"
                 + charts.table(series, periods, unit=m["unit"], ranges=ranges) + "</details>")
    if also:
        a_periods = [p for p in also["periods"] if p in periods] or also["periods"]
        a_series = {a: also["series"].get(a, {}) for a in areas if also["series"].get(a)}
        parts.append(f'<h4 class="sub">{escape(also["title"])}</h4>'
                     + charts.table(a_series, a_periods, unit=also["unit"]))
    if note:
        parts.append(f'<p class="note">{note}</p>')
    ons = f"; {cite_ons()}" if m.get("population") else ""
    src = Markup("Source: ") + cite_moj(m["manifest"]) if m.get("manifest") else cite_dfe(m["sources"])
    extra = f"<br>{range_source}" if range_source else ""
    parts.append(f'<p class="source">{src}{ons}{extra}</p></figure>')
    return Markup("\n".join(parts))


def rank_text(m):
    r = m.get("rank")
    if not r:
        return ""
    best = m.get("rank_label") or ("best" if m.get("higher_is_better", True) else "lowest")
    joint = "joint " if r.get("joint") else ""
    return f"{joint}{ordinal(r['pos'])} of {r['of']} London boroughs ({ordinal(1)} = {best})"


def sn_rank_text(m):
    r = m.get("sn_rank")
    if not r:
        return ""
    best = m.get("rank_label") or ("best" if m.get("higher_is_better", True) else "lowest")
    joint = "joint " if r.get("joint") else ""
    return f"{joint}{ordinal(r['pos'])} of {r['of']} with its similar areas ({ordinal(1)} = {best})"


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def one_in(v):
    """A share in words: 25.7 -> 'about 1 in 4', 70.4 -> 'about 7 in 10'."""
    if v >= 90:
        return "more than 9 in 10"
    if v >= 30:
        return f"about {round(v / 10)} in 10"
    return f"about 1 in {round(100 / v)}"


def long_month(p):
    """'Mar 2026' -> 'March 2026'."""
    return dt.datetime.strptime(p, "%b %Y").strftime("%B %Y")


def months(days):
    return f"about {round(days / 30.44)} months"


def wait_answers(d, local):
    """The plain-language answers at the top of each guide for families. They are
    also used for the meta description, the FAQ structured data and llms.txt, so
    search engines and AI tools quote the same words people read."""
    pc = lambda v: f"{v:.0f}%"
    b = d["timeliness_bands"]
    y = b["latest_period"]
    wf, ldn, eng = (b["values"][y][a] for a in (M.WF, "London", "England"))
    lt = local["measures"]["timeliness_20_weeks"]["observations"][-1]
    ehcp = [
        ("How long does an EHC plan take in Waltham Forest?",
         f"Of the new EHC plans Waltham Forest issued in {y}, {pc(wf['within20'])} ({one_in(wf['within20'])}) were issued "
         f"within the 20-week legal limit. {pc(wf['20to52'])} took between 20 weeks and a year, and {pc(wf['over52'])} "
         f"({one_in(wf['over52'])}) took more than a year. In London {pc(ldn['within20'])} were on time, and in England "
         f"{pc(eng['within20'])}. The council's own latest figure ({lt['period']}) is {lt['value']}% within 20 weeks."),
        ("What is the legal time limit for an EHC plan?",
         "The council must tell you within 6 weeks of the request whether it will carry out an EHC needs assessment. "
         "If it assesses and decides to issue a plan, the final plan must be issued within 20 weeks of the request. "
         "A few exceptions apply, such as school holidays of 4 weeks or more."),
        ("Does my child need a diagnosis to get an EHC needs assessment?",
         "No. The council must assess if your child has or may have special educational needs and may need "
         "support through an EHC plan. A diagnosis is not part of the legal test, and parents can ask for an "
         "assessment themselves."),
    ]
    au = d["autism"]
    p = long_month(au["latest"])
    med = {a: au["median"]["series"][a][au["latest"]] for a in au["median"]["series"]}
    over13 = au["over13"]["series"]["NELFT"][au["latest"]]
    autism = [
        ("How long is the wait for an autism assessment in Waltham Forest?",
         f"Children seen by NELFT, the NHS trust that assesses children in Waltham Forest, who had their first "
         f"autism assessment appointment in the 3 months to {p}, had waited a median of {med['NELFT']:,.0f} days "
         f"({months(med['NELFT'])}) since referral. Half waited longer. NICE says an assessment should start within "
         f"3 months. Across North East London the median was {med['North East London']:,.0f} days, in London "
         f"{med['London']:,.0f} days and in England {med['England']:,.0f} days."),
        ("How many children are waiting more than 3 months for an autism assessment?",
         f"In {p}, {pc(over13)} ({one_in(over13)}) of children with an open autism referral at NELFT had been "
         f"waiting 13 weeks or more."),
        ("Can I ask to be referred somewhere else for an autism or ADHD assessment?",
         "In England, if your GP refers you to a mental health service, you can usually choose which NHS-funded "
         "provider you are referred to for your first appointment. Ask your GP. This is sometimes called "
         "\"right to choose\"."),
    ]
    ad = d["adhd"]
    p = ad["latest"]
    o52, o104 = ad["over52"]["series"], ad["over104"]["series"]
    teasers = {
        "ehcp-waiting-time.html": f"In {y}, {pc(wf['within20'])} of new plans were issued within the legal 20 weeks.",
        "autism-assessment-waiting-time.html": f"A median of {months(med['NELFT'])} from referral to a first appointment at NELFT, in the 3 months to {long_month(au['latest'])}.",
        "adhd-assessment-waiting-time.html": f"{pc(o52['North East London'][p])} of children waiting in North East London had waited a year or more.",
        "ehcp-assessment-request.html": f"Who can ask and how. In {d['six_weeks']['latest_period']}, {pc(d['six_weeks']['latest'][M.WF])} of requests were decided within the legal 6 weeks.",
        "ehcp-annual-review.html": f"What should happen, and the deadlines. In {d['ar']['period']}, {pc(d['ar']['decision']['latest'][M.WF])} of decisions after a review were made within the legal 4 weeks.",
        "ehcp-refused.html": f"You can appeal. Across England, {d['tribunal_outcomes']['latest_year']['in_favour_pct']:.1f}% of appeals decided went at least partly the family's way.",
    }
    adhd = [
        ("How long is the wait for an ADHD assessment in Waltham Forest?",
         f"The NHS does not publish how long children wait from referral to an ADHD assessment. It does publish how "
         f"long children still on the waiting list have waited so far. In North East London in {long_month(p)}, "
         f"{pc(o52['North East London'][p])} ({one_in(o52['North East London'][p])}) of children aged 5 to 17 "
         f"with an open referral had been waiting a year or more, and {pc(o104['North East London'][p])} two "
         f"years or more. In London the figures were {pc(o52['London'][p])} and {pc(o104['London'][p])}, and in "
         f"England {pc(o52['England'][p])} and {pc(o104['England'][p])}."
         + (f" The share waiting a year or more has fallen since {long_month(ad['shift']['from'])} because more "
            f"children have joined the list, not because fewer have waited a long time: about "
            f"{ad['shift']['long_to']:,.0f} children were waiting a year or more in {long_month(p)}, much the same as "
            f"the {ad['shift']['long_from']:,.0f} in {long_month(ad['shift']['from'])}." if ad["shift"] else "")),
        autism[2],
    ]
    to, ap = d["tribunal_outcomes"]["latest_year"], d["appeal_rate"]
    ref, und = d["refused"], d["undecided"]
    ry = ref["latest_period"]
    capita = {r["label"]: r["value"] for r in local["assessments_2025_capita"]["rows"]}
    refusal = [
        ("What can I do if Waltham Forest refuses an EHC needs assessment or an EHC plan?",
         f"You can appeal to the SEND Tribunal. First you must contact a mediation adviser, who gives you a "
         f"certificate whether or not you go on to mediation. Your appeal must reach the Tribunal within 2 months "
         f"of the decision letter, or 1 month after the certificate if that is later. Across England, "
         f"{to['in_favour_pct']:.1f}% of the appeals the Tribunal decided in {to['academic_year']} went at least "
         f"partly in the family's favour. In {ap['latest_period']}, {ap['appeals'][M.WF][ap['latest_period']]:,.0f} "
         f"appeals were made about Waltham Forest decisions."),
        ("How often does Waltham Forest refuse an EHC needs assessment?",
         ("The council reported refusing no requests to assess" if ref["latest"][M.WF] == 0 else
          f"The council reported refusing {pc(ref['latest'][M.WF])} of requests to assess")
         + f" in {ry}, against {pc(ref['latest']['London'])} in London and {pc(ref['latest']['England'])} in "
         f"England. But it recorded no decision for {pc(und['latest'][M.WF])} of requests (England "
         f"{pc(und['latest']['England'])}), and its own records show no decision for {capita['Assessments with no decision recorded']} "
         f"of assessments in 2025. So the published figures may leave out some refusals."),
        ("Do I have to go to mediation before I appeal?",
         "No. You must contact a mediation adviser and get a certificate, but you can tell the adviser you don't "
         "want mediation. You don't need a certificate at all if your appeal is only about the school or type of "
         "school named in the plan, or that no school is named."),
    ]
    rq, rr, sw = d["requests"], d["requests_rate"], d["six_weeks"]
    request = [
        ("How do I ask for an EHC needs assessment in Waltham Forest?",
         f"Write to the council's SEND service, using its request form or your own letter or email, and say why "
         f"you think your child needs an assessment. A parent, a young person aged 16 or over, or the child's "
         f"school can ask. A school needs your consent. The council must tell you within 6 weeks whether it will "
         f"assess. In {sw['latest_period']} it made {pc(sw['latest'][M.WF])} of these decisions within 6 weeks "
         f"(England {pc(sw['latest']['England'])})."),
        ("Does my child need a diagnosis, or the school's support, to get an EHC needs assessment?",
         "No. The council must assess if your child has or may have special educational needs and may need "
         "support through an EHC plan. A diagnosis is not part of the legal test, and you can ask yourself "
         "even if the school doesn't agree."),
        ("How many families ask for an EHC needs assessment in Waltham Forest?",
         f"The council received {rq['latest'][M.WF]:,.0f} requests in {rq['latest_period']}. That is "
         f"{rr['latest'][M.WF]:.1f} for every 1,000 children aged 2 to 18 living in the borough, against "
         f"{rr['latest']['London']:.1f} in London and {rr['latest']['England']:.1f} in England."),
    ]
    arc, ard = d["ar"]["completed"], d["ar"]["decision"]
    review = [
        ("What should happen at an EHC plan annual review in Waltham Forest?",
         f"The council must review your child's EHC plan at least every 12 months. You should get at least 2 weeks' "
         f"notice of the review meeting, and the reports at least 2 weeks before it. After the meeting the council "
         f"has 4 weeks to tell you whether it will keep, change or end the plan. In {d['ar']['period']}, Waltham "
         f"Forest completed {pc(arc['latest'][M.WF])} of the reviews due (England {pc(arc['latest']['England'])}), "
         f"and made its decision within 4 weeks after {pc(ard['latest'][M.WF])} of them (England "
         f"{pc(ard['latest']['England'])})."),
        ("When must an EHC plan be updated before my child changes school?",
         "If your child is moving to a new phase of education, such as from nursery to primary school or from "
         "primary to secondary school, the plan must be reviewed and, if needed, changed to name the new school by "
         "15 February in the year of the move. For a move from secondary school to a college or other post-16 "
         "setting, the date is 31 March."),
        ("What can I do if an annual review is late, or I disagree with the outcome?",
         "If the review doesn't happen or the council's decision is late, you can complain to the council and then "
         "to the Local Government and Social Care Ombudsman. If the council decides not to change the plan, or to "
         "end it, you can appeal to the SEND Tribunal. If it changes the plan, you can appeal against the new plan "
         "once it is final."),
    ]
    ss, fc = d["special_schools"], d["specialist_forecasts"]
    places, pupils = ss["wf_totals"][ss["latest_period"]][:2]
    may = "May " + ss["latest_period"][:2] + ss["latest_period"][-2:]
    special = next(r for r in d["placements"]["rows"] if r["label"] == "Special school")
    school = [
        ("Can my child get a special school place in Waltham Forest?",
         f"In {d['placements']['period'].replace('Jan ', 'January ')}, {pc(special[M.WF])} of children and young people with an EHC plan in "
         f"Waltham Forest were at a special school, against {pc(special['England'])} in England. In {may}, the "
         f"borough's {len(ss['schools'])} special schools had {pupils:,.0f} pupils for {places:,.0f} places, and "
         f"the council forecasts {pc(fc['latest'][M.WF] - 100)} more children needing a specialist place by "
         f"{fc['periods'][-1]}. You can ask for a particular school when you get your child's draft EHC plan. "
         f"The council must name it unless it is unsuitable for your child, or would be incompatible with other "
         f"children's education or the efficient use of resources."),
        ("How do I ask for a particular school in an EHC plan?",
         "When the council sends you the draft plan, you have at least 15 days to ask for a particular school or "
         "college to be named. The council must consult the school. If it names a different school, or no school, "
         "you can appeal to the SEND Tribunal without going to mediation first."),
        ("Does a child with an EHC plan have to go to a mainstream school?",
         "No. If you ask for a special school, the council must consider it in the same way as any other school. "
         "If you don't ask for a particular school, or the council can't name the one you asked for, the plan must "
         "name a mainstream school unless that goes against your wishes or the efficient education of other "
         "children."),
    ]
    teasers["special-school-places.html"] = (f"How places are decided. In {may}, the borough's special schools "
                                             f"had {pupils:,.0f} pupils for {places:,.0f} places.")
    out = {}
    for page, faq in (("ehcp-waiting-time.html", ehcp), ("autism-assessment-waiting-time.html", autism),
                      ("adhd-assessment-waiting-time.html", adhd), ("ehcp-refused.html", refusal),
                      ("ehcp-assessment-request.html", request),
                      ("ehcp-annual-review.html", review),
                      ("special-school-places.html", school)):
        out[page] = {"faq": faq, "description": faq[0][1], "teaser": teasers[page]}
    return out


def page_url(name):
    return SITE_URL + ("" if name == "index.html" else name)


def text_of(fragment):
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", "", fragment))).strip()


def unique(items):
    return list(dict.fromkeys(items))


def page_info(name, html):
    """The title, description, key points and main content of a rendered page."""
    box = re.search(r'<div class="answer keypoints">(.*?)</div>', html, re.S)
    return {"title": text_of(re.search(r"<title>(.*?)(?: \| Waltham Forest SEND data)?</title>", html).group(1)),
            "description": text_of(re.search(r'<meta name="description" content="([^"]*)"', html).group(1)),
            # each written to make sense when quoted on its own, without its "See the figures" link
            "key_points": [text_of(re.sub(r'<a class="see"[^>]*>.*?</a>|<sup class="ref">.*?</sup>', "", li))
                           for li in re.findall(r"<li>(.*?)</li>", box.group(1), re.S)] if box else [],
            "main": re.search(r'<main id="main"[^>]*>(.*)</main>', html, re.S).group(1)}


def structured_data(name, info, updated, waits):
    """schema.org data for search engines and AI tools: who publishes the site,
    and what each page holds. Data pages are described as a Dataset, listing the
    charts as the variables measured, the sources cited and the files to download,
    so they can be found in Google Dataset Search."""
    url, main = page_url(name), info["main"]
    org = {"@type": "Organization", "@id": ORG_ID, "name": "Waltham Forest SEND data", "url": SITE_URL,
           "email": CONTACT_EMAIL, "logo": SITE_URL + "icon-512.png",
           "description": "An independent site showing how special educational needs and disability (SEND) services "
                          "in Waltham Forest are performing, from public sources. It is not run by or affiliated with "
                          "the London Borough of Waltham Forest.",
           "publishingPrinciples": SITE_URL + "about.html"}
    graph = [org]
    if name == "index.html":
        graph.append({"@type": "WebSite", "@id": SITE_URL + "#website", "name": "Waltham Forest SEND data",
                      "url": SITE_URL, "inLanguage": "en-GB", "description": org["description"],
                      "publisher": {"@id": ORG_ID},
                      "about": {"@type": "Thing", "name": "Special educational needs and disability (SEND) "
                                                          "services in Waltham Forest, London"}})
    base = {"name": info["title"], "description": info["description"], "url": url, "inLanguage": "en-GB",
            "publisher": {"@id": ORG_ID}, "dateModified": updated, "abstract": " ".join(info["key_points"])}
    if name in NEWS_PAGES:
        e = NEWS_PAGES[name]
        graph.append({"@type": "NewsArticle", **base, "headline": e["title"], "datePublished": e["date"],
                      "author": {"@id": ORG_ID}, "image": SITE_URL + "share.png", "mainEntityOfPage": url,
                      "isBasedOn": unique(unescape(u) for u in re.findall(r'<a class="cite" href="([^"]+)"', main)),
                      "about": [{"@type": "WebPage", "url": page_url(p)} for p in e["pages"]]})
    elif name == "news.html":
        graph.append({"@type": "CollectionPage", **base, "hasPart": [
            {"@type": "NewsArticle", "headline": e["title"], "url": page_url(news_page(e)), "datePublished": e["date"]}
            for e in NEWS]})
    elif name in waits:
        graph.append({"@type": "FAQPage", **base, "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
            for q, a in waits[name]["faq"]]})
    elif name in DATASETS:
        files = unique(re.findall(r'href="(data/[^"#]+)"', main) + (["data/headlines.csv"] if name == "index.html" else []))
        kind = {".csv": "text/csv", ".zip": "application/zip", ".yaml": "application/yaml"}
        graph.append({"@type": "Dataset", "@id": url + "#dataset", **base, "creator": {"@id": ORG_ID},
                      "isAccessibleForFree": True, "license": LICENCE_URL,
                      "spatialCoverage": {"@type": "Place", "name": "London Borough of Waltham Forest, England"},
                      "variableMeasured": unique(text_of(h) for pair in re.findall(  # headline tiles and charts
                          r'<p class="label">(.*?)</p>|<figure\b[^>]*>\s*<figcaption>\s*<h3[^>]*>(.*?)</h3>', main, re.S)
                          for h in pair if h),
                      "isBasedOn": unique(unescape(u) for u in re.findall(r'<a class="cite" href="([^"]+)"', main)),
                      "distribution": [{"@type": "DataDownload", "contentUrl": SITE_URL + f,
                                        "encodingFormat": kind[Path(f).suffix]} for f in files]})
    else:
        graph.append({"@type": "AboutPage" if name == "about.html" else "WebPage", **base,
                      **({"about": {"@id": ORG_ID}} if name == "about.html" else {})})
    graph = [{k: v for k, v in g.items() if v} for g in graph]
    ld = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False).replace("</", "<\\/")
    return f'<script type="application/ld+json">{ld}</script>'


class PlainText(HTMLParser):
    """Turns a page's main content into Markdown for llms-full.txt: headings,
    paragraphs, lists, links and the "Show the numbers" tables. Charts are left
    out because every chart's numbers are in its table."""
    SKIP = {"svg", "script", "style", "summary", "form", "button", "nav"}  # nav: tabs and contents lists
    BLOCKS = {"p", "h1", "h2", "h3", "h4", "li", "blockquote", "figcaption", "dt", "dd", "div", "ul", "ol", "table", "details"}

    def __init__(self, url):
        super().__init__(convert_charrefs=True)
        self.url, self.out, self.buf, self.skip, self.links, self.prefix = url, [], [], [], [], ""
        self.rows = self.row = None
        self.spans, self.in_list = [], False

    def flush(self):
        text = re.sub(r"\s+", " ", "".join(self.buf)).strip()
        self.buf = []
        if self.row is not None:
            if self.row:
                self.row[-1] += text
        elif text:
            if self.prefix == "- " and self.in_list:  # list items on consecutive lines
                self.out[-1] += "\n- " + text
            else:
                self.out.append(self.prefix + text)
            self.in_list = self.prefix == "- "
        self.prefix = ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if self.skip or tag in self.SKIP or "anchor" in (a.get("class") or "").split() or a.get("aria-hidden") == "true":
            if tag not in ("br", "input", "img", "meta", "hr"):
                self.skip.append(tag)
            return
        if tag in self.BLOCKS or tag in ("tr", "th", "td"):
            self.flush()
        if tag in ("h1", "h2", "h3", "h4"):
            self.prefix = "#" * int(tag[1]) + " "
        elif tag == "li":
            self.prefix = "- "
        elif tag == "blockquote":
            self.prefix = "> "
        elif tag == "table":
            self.rows = []
        elif tag == "tr" and self.rows is not None:
            self.row = []
            self.rows.append(self.row)
        elif tag in ("th", "td") and self.row is not None:
            self.row.append("")
        elif tag == "a":
            href = a.get("href") or ""
            if href.startswith("#"):
                href = self.url + href
            elif href and not re.match(r"[a-z]+:", href):
                href = SITE_URL + href
            self.links.append((len(self.buf), href))
        elif tag == "br":
            self.buf.append(" ")
        elif tag == "span":  # ranked bars: "1. Sutton: 87.5%"
            cls = a.get("class") or ""
            self.spans.append(". " if cls == "rn" else "")
            if cls == "val":
                self.buf.append(": ")

    def handle_endtag(self, tag):
        if self.skip:
            if tag == self.skip[-1]:
                self.skip.pop()
            return
        if tag == "a" and self.links:
            start, href = self.links.pop()
            text = "".join(self.buf[start:]).strip()
            if text and href:
                self.buf[start:] = [f"[{text}]({href})"]
        elif tag == "span" and self.spans:
            self.buf.append(self.spans.pop())
        elif tag in ("th", "td"):
            self.flush()
        elif tag == "tr":
            self.row = None
        elif tag == "table" and self.rows is not None:
            rows, self.rows = [r for r in self.rows if any(r)], None
            if rows:
                width = max(len(r) for r in rows)
                rows = [[c.replace("|", "\\|") for c in r] + [""] * (width - len(r)) for r in rows]
                lines = ["| " + " | ".join(r) + " |" for r in rows]
                lines.insert(1, "|" + " --- |" * width)
                self.out.append("\n".join(lines))
        elif tag in self.BLOCKS:
            self.flush()

    def handle_data(self, data):
        if not self.skip:
            self.buf.append(data)

    def text(self):
        self.flush()
        return "\n\n".join(self.out) + "\n"


def plain_text(name, main):
    parser = PlainText(page_url(name))
    parser.feed(inline_references(main))
    return parser.text()


def long_date(iso):
    return dt.date.fromisoformat(iso).strftime("%-d %B %Y")


def feed_html(name, main):
    """A news entry's text for the RSS feed: its body and the pages it updated,
    with the footnotes put back in brackets and every link made absolute, since
    feed readers show it away from the site."""
    main = inline_references(main[main.index('<div class="news-body">'):])
    main = re.sub(r'<a class="anchor"[^>]*></a>|<svg\b.*?</svg>|<span class="vh">.*?</span>', "", main, flags=re.S)
    main = re.sub(r'\s(?:data-tip|data-ref|id)="[^"]*"', "", main)
    main = re.sub(r'href="#', f'href="{page_url(name)}#', main)
    return re.sub(r'href="(?![a-z]+:)([^"]*)"', lambda m: f'href="{SITE_URL}{m.group(1)}"', main).strip()


def rss_feed(info):
    """news.xml: every news entry, newest first, as RSS 2.0 with the full text."""
    def when(iso):  # midday, so the day doesn't change in any time zone a reader is likely to be in
        return email.utils.format_datetime(dt.datetime.fromisoformat(iso + "T12:00:00+00:00"))
    x = lambda v: escape(v, quote=False)
    items = "".join(
        f"<item>\n<title>{x(e['title'])}</title>\n<link>{page_url(news_page(e))}</link>\n"
        f'<guid isPermaLink="true">{page_url(news_page(e))}</guid>\n<pubDate>{when(e["date"])}</pubDate>\n'
        f"<description>{x(e['summary'])}</description>\n"
        f"<content:encoded>{x(feed_html(news_page(e), info[news_page(e)]['main']))}</content:encoded>\n</item>\n"
        for e in NEWS)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:content="http://purl.org/rss/1.0/modules/content/">\n'
            "<channel>\n<title>Waltham Forest SEND data: news</title>\n"
            f"<link>{SITE_URL}news.html</link>\n"
            f'<atom:link href="{SITE_URL}news.xml" rel="self" type="application/rss+xml"/>\n'
            "<description>What changed in the figures on SEND services in Waltham Forest, and what it means. "
            "A new entry each time the site's figures change.</description>\n<language>en-gb</language>\n"
            + (f"<lastBuildDate>{when(NEWS[0]['date'])}</lastBuildDate>\n" if NEWS else "")
            + items + "</channel>\n</rss>\n")


def check_news(rendered):
    """Warn when a page's figures are newer than the newest news entry, so a
    change to the data isn't published without saying what changed."""
    newest = NEWS[0]["date"] if NEWS else ""
    later = sorted((updated, name) for name, (_, updated) in rendered.items()
                   if name not in NEWS_PAGES and name != "news.html" and updated and updated > newest)
    if later:
        prefix = "::warning::" if os.environ.get("GITHUB_ACTIONS") else "Warning: "
        pages = ", ".join(f"{name} ({updated})" for updated, name in later)
        print(f"{prefix}figures changed after the newest news entry ({newest or 'none'}): {pages}. "
              "Add an entry to site/news.yaml saying what changed and what it means.")


def compute():
    req_out = M.request_outcomes()
    ar = M.annual_reviews()
    return {
        "timeliness": M.timeliness(),
        "timeliness_bands": M.timeliness_bands(),
        "plans_issued": M.plans_issued(),
        "requests": M.requests(),
        "requests_rate": M.requests_rate(),
        "refused": req_out["refused"],
        "undecided": req_out["undecided"],
        "six_weeks": req_out["six_weeks"],
        "not_issued": M.assessments_not_issued(),
        "caseload": M.caseload(),
        "growth": M.caseload_growth(),
        "placements": M.placements(),
        "placement_counts": M.placement_counts(),
        "foi_weekly": M.foi_weekly(),
        "primary_need": M.primary_need(),
        "special_schools": M.special_schools(),
        "specialist_units": M.specialist_units(),
        "specialist_settings": M.specialist_settings(),
        "ofsted_schools": M.ofsted_schools(),
        "school_sen": M.school_sen(),
        "specialist_forecasts": M.specialist_forecasts(),
        "home_education": M.home_education(),
        "missing_education": M.missing_education(),
        "ehcp_home_educated": M.ehcp_home_educated(),
        "ehcp_school_age_neet": M.ehcp_school_age_neet(),
        "prevalence": M.sen_prevalence(),
        "care_sen": M.care_sen(),
        "ar": ar,
        "appeal_rate": M.appeal_rate(),
        "tribunal_outcomes": M.tribunal_outcomes(),
        "ks2": M.ks2(),
        "ks4": M.ks4(),
        "exclusions": M.exclusions(),
        "exclusion_counts": M.exclusion_counts(),
        "ombudsman": M.ombudsman(),
        "spending": M.spending(),
        "supplier_payments": M.supplier_payments(),
        "contracts": M.contracts(),
        "absence": M.absence(),
        "eyfs": M.eyfs(),
        "ks4_destinations": M.ks4_destinations(),
        "neet": M.neet(),
        "attainment_19": M.attainment_19(),
        "community_waits": M.community_waits(),
        "autism": M.autism(),
        "nelft_nd": M.nelft_nd_waiters(),
        "adhd": M.adhd(),
        "cyp_mental_health": M.cyp_mental_health(),
        "family_survey": M.family_survey(),
    }


def source_ref(source, page):
    """A source for the CSV: the document's URL, or who wrote a letter we were sent."""
    s = SOURCES[source]
    where = s["url"] if "url" in s else f"{s['publisher']}, {s['title']}, {s['date']}"
    return where + f" (p. {page})"


def headline_rows(d, local):
    """Every headline number on the home page, for the downloadable CSV."""
    t, ar = d["timeliness"], d["ar"]
    rows = []

    def add(label, period, value, unit, source):
        rows.append({"measure": label, "period": period, "waltham_forest": value, "unit": unit, "source": source})
    for m in (t, d["six_weeks"], ar["completed"], ar["decision"], d["appeal_rate"]):
        add(m["title"], m["latest_period"], round(m["latest"][M.WF], 1) if m["latest"][M.WF] is not None else "", m["unit"],
            "; ".join(MANIFEST[k]["dataset_url"] for k in m["sources"]))
    add(d["caseload"]["title"], d["caseload"]["latest_period"], d["caseload"]["latest"][M.WF], "count",
        MANIFEST["ehcp_caseload"]["dataset_url"])
    for key, meas in local["measures"].items():
        o = meas["observations"][-1]
        add(meas["title"], o["period"], o["value"], meas["unit"], source_ref(o["source"], o["page"]))
    lgo = d["ombudsman"]["stats"][-1]
    add("Ombudsman: complaints about the council upheld (all services)", lgo["reporting_year"],
        int(lgo["upheld"]), "count", LGO_MANIFEST["statistics_url"])
    for y in d["ombudsman"]["by_year"]:
        add("Ombudsman: published SEND decisions upheld", y["year"], y["upheld"], "count", LGO_MANIFEST["decisions_url"])
    for f in local["finance"]:
        add(f["label"], "", f["value"], "", source_ref(f["source"], f["page"]))
    return rows


def write_csv(path, rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    path.write_text(buf.getvalue(), encoding="utf-8")


# The menu. Each item is a section of the site, listed with its pages: the
# item links to the first page, and a section with more than one page shows
# them as tabs at the top of each. Sections are grouped by what a family goes
# through, so the menu stays short as pages are added.
MENU = [
    ("Home", [("index.html", "Overview")]),
    ("SEND Reform Plan", [("reform-plan.html", "SEND Reform Plan")]),
    ("Help for families", [("resources.html", "Help and advice"), ("deadlines.html", "Deadlines calculator")]),
    ("EHC plans", [("assessments.html", "Assessments"), ("plans.html", "EHC plans"), ("reviews.html", "Annual reviews")]),
    ("Schools", [("places.html", "School places"), ("schools.html", "SEND in each school"), ("outcomes.html", "Outcomes")]),
    ("Health", [("health.html", "Health")]),
    ("Complaints & inspection", [("disputes.html", "Complaints & appeals"), ("targets.html", "Inspection & targets")]),
    ("Money", [("money.html", "Money"), ("spending.html", "Where the money goes")]),
    ("News", [("news.html", "News")]),
]
# Line icons, drawn on a 24px grid as SVG path data. They are decoration:
# each sits next to text that says the same thing, and is hidden from screen
# readers. base.html puts them in the page once, as a sprite.
ICONS = {
    "home": "M3 11l9-7 9 7M5 9.5V20h14V9.5M10 20v-6h4v6",
    "reform": "M12 2v20M9 22h6M5 4.5h11l3 2.75-3 2.75H5zM19 12.5H8l-3 2.75 3 2.75h11z",
    "help": "M12 3a9 9 0 1 0 0 18 9 9 0 1 0 0-18zM12 8a4 4 0 1 0 0 8 4 4 0 1 0 0-8zM5.6 5.6l3.6 3.6M14.8 14.8l3.6 3.6M18.4 5.6l-3.6 3.6M9.2 14.8l-3.6 3.6",
    "plans": "M6 3h8l4 4v14H6zM14 3v4h4M9 11h6M9 14.5h6M9 18h4",
    "schools": "M3 21h18M5 21V10l7-5 7 5v11M10 21v-5h4v5M12 5V2l3 1-3 1M12 9.5h.01",
    "health": "M12 20s-7.5-4.6-7.5-10.2A4.2 4.2 0 0 1 12 7.3a4.2 4.2 0 0 1 7.5 2.5C19.5 15.4 12 20 12 20zM7.5 12.5h2.5l1.2-2.3 2 4.3 1.3-2h2",
    "complaints": "M12 3v17M7.5 20h9M5 6.5h14M5 6.5L2.5 12.5a2.5 2.5 0 0 0 5 0zM19 6.5l-2.5 6a2.5 2.5 0 0 0 5 0z",
    "money": "M12 3a9 9 0 1 0 0 18 9 9 0 1 0 0-18zM14.5 8.6a2.4 2.4 0 0 0-4.4-.9c-.5.8-.5 1.7-.5 2.6V16M8 16h7.5M8.2 12.4h4.8",
    "sources": "M2.5 5H8a4 4 0 0 1 4 4v11.5a3 3 0 0 0-3-3H2.5zM21.5 5H16a4 4 0 0 0-4 4v11.5a3 3 0 0 1 3-3h6.5z",
    "keypoints": "M10 6h10.5M10 12h10.5M10 18h10.5M3.5 6l1.25 1.25L7.25 4.75M3.5 12l1.25 1.25 2.5-2.5M3.5 18l1.25 1.25 2.5-2.5",
    "alert": "M12 3a9 9 0 1 0 0 18 9 9 0 1 0 0-18zM12 7.5v6M12 16.75h.01",
    "contents": "M8.5 6H21M8.5 12H21M8.5 18H21M3.5 6h.01M3.5 12h.01M3.5 18h.01",
    "news": "M4 4.5h13V19a1.5 1.5 0 0 0 1.5 1.5H5.5A1.5 1.5 0 0 1 4 19zM17 8.5h3V19a1.5 1.5 0 0 1-1.5 1.5M7 8h7M7 11.5h7M7 15h4.5",
}
SECTION_ICON = {"Home": "home", "SEND Reform Plan": "reform", "Help for families": "help", "EHC plans": "plans",
                "Schools": "schools", "Health": "health", "Complaints & inspection": "complaints", "Money": "money",
                "News": "news", "Sources": "sources"}

# Sections linked from the footer rather than the menu
SECTIONS = MENU + [("Sources", [("sources.html", "Sources and method"), ("about.html", "About this site")])]
PAGES = [page for _, pages in SECTIONS for page in pages]

# Old addresses, sent on to where their content now lives
REDIRECTS = {
    "inspection.html": "targets.html#inspection",
}

# Plain-language answers to the questions families ask. Linked from the home
# page and Resources rather than the menu.
GUIDES = [
    ("ehcp-assessment-request.html", "How do I ask for an EHC needs assessment?"),
    ("ehcp-waiting-time.html", "How long does an EHC plan take?"),
    ("ehcp-refused.html", "What if the council refuses an assessment or a plan?"),
    ("ehcp-annual-review.html", "What should happen at an annual review?"),
    ("special-school-places.html", "Can my child get a special school place?"),
    ("autism-assessment-waiting-time.html", "How long is the wait for an autism assessment?"),
    ("adhd-assessment-waiting-time.html", "How long is the wait for an ADHD assessment?"),
]

# News: what changed on the site and what it means, newest first. Each entry
# is a page of its own (news-<id>.html), linked from news.html, the home page
# and the RSS feed (news.xml) rather than the menu.
NEWS = yaml.safe_load((SITE / "news.yaml").read_text())["entries"]
for e in NEWS:
    e["date"] = e["date"].isoformat()
NEWS.sort(key=lambda e: e["date"], reverse=True)  # stable: same-day entries keep the file's order


def news_page(entry):
    return f"news-{entry['id']}.html"


NEWS_PAGES = {news_page(e): e for e in NEWS}
if len(NEWS_PAGES) != len(NEWS):
    sys.exit("site/news.yaml: two entries share an id")

# The menu item each page sits under, guides and news included
SECTION_OF = ({name: label for label, pages in SECTIONS for name, _ in pages} | {name: "Help for families" for name, _ in GUIDES}
              | {name: "News" for name in NEWS_PAGES})
# Each page's name, for links to it
PAGE_TITLES = dict(PAGES) | dict(GUIDES)

# The icon beside each page's title and on cards that link to it: its
# section's, except that a guide shows its topic
PAGE_ICON = {name: SECTION_ICON[label] for name, label in SECTION_OF.items()} | {
    "ehcp-assessment-request.html": "plans", "ehcp-waiting-time.html": "plans", "ehcp-refused.html": "complaints",
    "ehcp-annual-review.html": "plans", "special-school-places.html": "schools",
    "autism-assessment-waiting-time.html": "health", "adhd-assessment-waiting-time.html": "health"}


def icon(name, cls="icon"):
    """A decorative icon from the sprite in base.html."""
    return Markup(f'<svg class="{cls}" aria-hidden="true" focusable="false"><use href="#i-{name}"></use></svg>')


def add_page_icon(name, page):
    """Put the page's icon beside its h1, as a badge."""
    if name not in PAGE_ICON or name == "index.html":
        return page
    page = re.sub(r"<h1\b", f'<div class="pagehead">{icon(PAGE_ICON[name], "icon badge")}<h1', page, count=1)
    return re.sub(r"</h1>", "</h1></div>", page, count=1)


# Pages described to search engines as a Dataset
DATASETS = {name for name, _ in PAGES} - {"resources.html", "deadlines.html", "sources.html", "reform-plan.html", "about.html", "news.html"}


def asset(path):
    """URL for a file in site/static/, versioned by its content so browsers
    fetch the new copy as soon as it changes rather than when their cache expires."""
    digest = hashlib.sha256((SITE / "static" / path).read_bytes()).hexdigest()[:10]
    return f"static/{path}?v={digest}"


def main():
    d = compute()
    local = read_yaml("council_reported.yaml")
    foi = read_yaml("foi.yaml")["responses"]
    inspection = read_yaml("inspection.yaml")
    releases = read_yaml("release_calendar.yaml")
    family = read_yaml("family_experience.yaml")

    env = Environment(loader=FileSystemLoader(SITE / "templates"), undefined=StrictUndefined,
                      autoescape=True, trim_blocks=True, lstrip_blocks=True)
    env.filters["month"] = long_month
    env.globals.update(figure=figure, cite=cite, cite_dfe=cite_dfe, table_sources=table_sources, ref=ref, icon=icon, icons=ICONS, page_icon=PAGE_ICON, cite_moj=cite_moj, cite_ons=cite_ons, fmt=fmt, rank_text=rank_text, sn_rank_text=sn_rank_text,
                       ordinal=ordinal, months=months, charts=charts, Markup=Markup, WF=M.WF, AREAS=AREAS, menu=MENU, sections=dict(SECTIONS), section_of=SECTION_OF,
                       guides=GUIDES, asset=asset, contact_email=CONTACT_EMAIL, domain=DOMAIN, fetched=fetched,
                       JSONLD=JSONLD, UPDATED=UPDATED, root="", nhs_ref=nhs_ref, dfe_ref=dfe_ref,
                       news=NEWS, news_page=news_page, page_titles=PAGE_TITLES, long_date=long_date,
                       SN=M.SN, SN_MIN=M.SN_MIN, NEIGHBOURS=M.NEIGHBOURS)

    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "data").mkdir(parents=True)
    shutil.copytree(SITE / "static", OUT / "static")
    # browsers and iOS look for these at the site root, whatever the page links to
    for f in (SITE / "icons").iterdir():
        shutil.copy(f, OUT / f.name)
    (OUT / "site.webmanifest").write_text(json.dumps({
        "name": "Waltham Forest SEND data", "short_name": "WF SEND data", "start_url": "./",
        "display": "browser", "background_color": "#f7f6f1", "theme_color": "#24543a",
        "icons": [{"src": "icon-192.png", "sizes": "192x192", "type": "image/png"},
                  {"src": "icon-512.png", "sizes": "512x512", "type": "image/png"},
                  {"src": "icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}],
    }, indent=2) + "\n", encoding="utf-8")

    built = dt.date.today().isoformat()
    waits = wait_answers(d, local)
    ctx = dict(d=d, waits=waits, local=local, foi=foi, inspection=inspection, releases=releases, family=family, built=built, SOURCES=SOURCES,
               MANIFEST=MANIFEST, LGO_MANIFEST=LGO_MANIFEST, ONS_MANIFEST=ONS_MANIFEST, PUBS=PUBS, USED=USED, SN_CFG=SN_CFG)
    # a news entry's body is a Jinja template, so it can cite with ref()
    env.globals["news_body"] = lambda e: Markup(env.from_string(e["body"]).render(**ctx))
    # sources.html last, so it can list every citation the other pages used
    rendered = {}
    names = [n for n, _ in PAGES] + [n for n, _ in GUIDES] + list(NEWS_PAGES)
    for e in NEWS:
        if missing := [p for p in e["pages"] if p.split("#")[0] not in PAGE_TITLES]:
            sys.exit(f"site/news.yaml, {e['id']}: no such page {missing}")
    for name in sorted(names, key=lambda n: n == "sources.html"):
        PAGE_DATES.clear()
        SHORT_CITED.clear()
        PAGE_REFS.clear()
        entry = NEWS_PAGES.get(name)
        if entry:  # a news entry dates from when it was published
            PAGE_DATES.add(entry["date"])
        elif name == "news.html" and NEWS:
            PAGE_DATES.add(NEWS[0]["date"])
        html = env.get_template("news-entry.html" if entry else name).render(page=name, **ctx, **({"entry": entry} if entry else {}))
        html = add_page_icon(name, add_contents(name, add_anchors(fold_sources(name, add_references(html)))))
        if SHORT_CITED:  # a short citation's document must be named in full somewhere on the page
            sys.exit(f"{name}: short citations with no table_sources() after them: {SHORT_CITED}")
        rendered[name] = (html, max(PAGE_DATES, default=None))
    info = {}
    for name, (html, updated) in rendered.items():
        info[name] = page_info(name, html)
        html = html.replace(JSONLD, structured_data(name, info[name], updated, waits))
        html = html.replace(UPDATED, f"Figures last updated {long_date(updated)}. " if updated else "")
        (OUT / name).write_text(html, encoding="utf-8")
    for name, target in REDIRECTS.items():
        (OUT / name).write_text(
            f'<!doctype html>\n<html lang="en-GB">\n<head>\n<meta charset="utf-8">\n<title>Moved | Waltham Forest SEND data</title>\n'
            f'<meta name="robots" content="noindex">\n<link rel="canonical" href="{SITE_URL}{target.split("#")[0]}">\n'
            f'<meta http-equiv="refresh" content="0; url={target}">\n</head>\n'
            f'<body>\n<p>This page has moved to <a href="{target}">{SITE_URL}{target}</a>.</p>\n</body>\n</html>\n',
            encoding="utf-8")
    # GitHub Pages serves this for any missing address, so its links start from the site root
    html = env.get_template("404.html").render(page="404.html", **{**ctx, "root": "/"})
    (OUT / "404.html").write_text(add_anchors(html).replace(JSONLD, "").replace(UPDATED, ""), encoding="utf-8")

    # downloadable data
    for f in (ROOT / "data" / "dfe").glob("*"):
        shutil.copy(f, OUT / "data" / f.name)
    shutil.copy(ROOT / "data" / "ons" / "population.csv", OUT / "data" / "ons_population.csv")
    for f in (ROOT / "data" / "lgo").glob("*.csv"):
        shutil.copy(f, OUT / "data" / f"ombudsman_{f.name}")
    shutil.copy(ROOT / "data" / "gias" / "specialist_settings.csv", OUT / "data" / "gias_specialist_settings.csv")
    shutil.copy(ROOT / "data" / "ofsted" / "school_inspections.csv", OUT / "data" / "ofsted_school_inspections.csv")
    for f in (ROOT / "data" / "spend").glob("*.csv"):
        shutil.copy(f, OUT / "data" / f"spend_{f.name}")
    shutil.copy(ROOT / "data" / "contracts" / "notices.csv", OUT / "data" / "contract_notices.csv")
    shutil.copy(ROOT / "data" / "moj" / "send_tribunal.csv", OUT / "data" / "moj_send_tribunal.csv")
    for f in [*(ROOT / "data" / "local").glob("*.yaml"), *(ROOT / "data" / "local").glob("*.csv")]:
        shutil.copy(f, OUT / "data" / f.name)
    write_csv(OUT / "data" / "headlines.csv", headline_rows(d, local))
    # NHS extracts are folders of CSVs, so publish each dataset as one zip
    for ds in ("community_waits", "autism", "adhd", "mhsds"):
        src = ROOT / "data" / "nhs" / ds
        if src.is_dir() and any(src.iterdir()):
            shutil.make_archive(str(OUT / "data" / f"nhs_{ds}"), "zip", src)
    (OUT / ".nojekyll").write_text("")
    (OUT / "CNAME").write_text(DOMAIN + "\n")  # custom domain for GitHub Pages
    # for search engines; submit https://DOMAIN/sitemap.xml in Search Console
    urls = "".join(f"  <url><loc>{page_url(name)}</loc>"
                   + (f"<lastmod>{rendered[name][1]}</lastmod>" if rendered[name][1] else "") + "</url>\n"
                   for name in names)
    (OUT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + urls + "</urlset>\n",
        encoding="utf-8")
    # Content-Signal (https://contentsignals.org): the figures are public and meant to be reused,
    # so search, AI answers and AI training are all allowed. /cdn-cgi/ is Cloudflare's, not the site's
    (OUT / "news.xml").write_text(rss_feed(info), encoding="utf-8")
    check_news(rendered)
    (OUT / "robots.txt").write_text("User-agent: *\nContent-Signal: search=yes, ai-input=yes, ai-train=yes\n"
                                    f"Allow: /\nDisallow: /cdn-cgi/\n\nSitemap: https://{DOMAIN}/sitemap.xml\n")
    # a plain-text map of the site for AI tools (https://llmstxt.org)
    # links go to each page's Markdown copy, written below
    lines = ["# Waltham Forest SEND data", "",
             "> Independent site showing how special educational needs and disability (SEND) services in Waltham "
             "Forest, London, are performing. Every figure links to a public source (DfE, NHS England, Ofsted, "
             "council papers). Not run by Waltham Forest Council.", "", "## Guides for families", ""]
    for name, title in GUIDES:
        lines.append(f"- [{title}]({SITE_URL}{name}.md): {waits[name]['description']}")
    lines += ["", "## Data pages", ""]
    for name, label in PAGES:
        lines.append(f"- [{label}]({SITE_URL}{name}.md): {info[name]['description']}")
        lines += [f"  - {point}" for point in info[name]["key_points"]]
    lines += ["", "## News", "", f"What changed on the site and what it means, newest first. RSS feed: {SITE_URL}news.xml", ""]
    for e in NEWS:
        lines.append(f"- [{e['title']}]({SITE_URL}{news_page(e)}.md) ({long_date(e['date'])}): {e['summary']}")
    lines += ["", "## Data", "",
              f"- [Every page as plain text]({SITE_URL}llms-full.txt): all the figures, tables and sources in one file",
              f"- [Headline figures (CSV)]({SITE_URL}data/headlines.csv)", ""]
    (OUT / "llms.txt").write_text("\n".join(lines), encoding="utf-8")
    full = [f"# Waltham Forest SEND data: every page\n\n> {lines[2][2:]}\n\n"
            "Each page below is converted from the website. Charts are left out: their figures are in the tables. "
            f"Links in brackets are the public sources. Built {built}.\n"]
    for name in names:
        updated = rendered[name][1]
        page = (f"Page: {page_url(name)}\n" + (f"Figures last updated: {updated}\n" if updated else "")
                + "\n" + plain_text(name, info[name]["main"]))
        full.append("---\n\n" + page)
        # each page as Markdown at its address plus .md (https://llmstxt.org), linked from the page's <head>
        (OUT / f"{name}.md").write_text(page, encoding="utf-8")
    (OUT / "llms-full.txt").write_text("\n".join(full), encoding="utf-8")
    print(f"Built {len(names)} pages into {OUT.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()
