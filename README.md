# Waltham Forest SEND data

A static website showing how special educational needs and disability (SEND)
services in Waltham Forest are performing, and what targets exist. Every figure
links back to a public source. The one exception is letters and emails that
named council or NHS officers send to the site's author: these are attributed
to the officer by name and role, but not published. The public sources are:

- **Department for Education statistics**, downloaded automatically from
  [Explore Education Statistics](https://explore-education-statistics.service.gov.uk/):
  EHC plan numbers, requests, 20-week timeliness, annual reviews, placements,
  SEND Tribunal appeal rates, results at key stages 2 and 4 and level 2 and 3
  qualifications by age 19,
  pupils' main type of need, EHC plans and SEN support among children in need
  and children in care, pupils with SEND in each mainstream school, exclusions, special school places and forecast
  demand, elective home education and children missing education. Each figure is shown for Waltham
  Forest, London, England and the average of Waltham Forest's 10 statistical
  neighbours ("similar areas"), with rankings against the London boroughs and
  against the neighbours.
- **Local Government and Social Care Ombudsman**, downloaded automatically:
  every published decision about the council (SEND decisions are picked out
  by the Ombudsman's own category) and its yearly complaint statistics.
- **Get Information About Schools**, downloaded automatically: the DfE's
  register of schools, for Waltham Forest's special schools, resourced
  provision and SEN units, with the ages and types of need each one takes.
- **Ofsted school inspections**, downloaded automatically from Ofsted's
  [monthly management information](https://www.gov.uk/government/statistical-data-sets/monthly-management-information-ofsteds-school-inspections-outcomes):
  the latest inspection of each special school and school with resourced
  provision or an SEN unit on the GIAS list.
- **ONS population estimates**, downloaded automatically from
  [Nomis](https://www.nomisweb.co.uk/datasets/pestsyoala): the number of
  children aged 2 to 18 in each area, used to show requests for an assessment per
  1,000 children so areas of different sizes can be compared.
- **Council spending over £500**, downloaded automatically from the council's
  monthly transparency reports: payments coded to its SEND services, by
  service and supplier.
- **Contracts Finder and Find a Tender**, downloaded automatically: the
  council's procurement notices, with SEND contracts awarded and planned.
- **Ministry of Justice tribunal statistics**, downloaded automatically: SEND
  Tribunal appeals registered in England and their outcomes, from the yearly
  SEND tables in Tribunals statistics quarterly. These are not published for
  each council, so the site shows them as England-wide context.
- **NHS England waiting times**: children's community health services
  waiting lists, autism and ADHD assessment waits, and waits for children's
  mental health services, for NELFT, North East London, London and England. NHS England blocks automated downloads, so these are
  downloaded by hand and cut down with `scripts/extract_nhs.py`.
- **Council, NHS and Ofsted documents**: committee papers, the SEND Local Area
  Improvement Plan and its highlight reports, budget reports, the 2025 area
  SEND inspection and the inspections of the council's children's services
  (ILACS). These are entered by hand with page numbers.
- **What families say**: the Waltham Forest Parent Forum's surveys of parent
  carers (January 2025 and May 2021), and figures for Waltham Forest SENDIASS
  from the impact reports of Centre 404, the charity that runs it. Entered by
  hand in `data/local/family_experience.yaml`. Healthwatch Waltham Forest has
  published no report on SEND.

## How it works

```
data/dfe_sources.yaml     which DfE data sets to download
scripts/fetch_dfe.py      downloads them, keeps England, London and neighbour rows -> data/dfe/*.csv
scripts/fetch_lgo.py      downloads Ombudsman decisions and statistics -> data/lgo/*.csv
scripts/fetch_gias.py     downloads the GIAS register, keeps Waltham Forest's specialist settings -> data/gias/
scripts/fetch_ofsted.py   downloads Ofsted's latest school inspections, keeps the GIAS settings -> data/ofsted/
scripts/fetch_ons.py      downloads ONS population estimates (ages 2 to 18) -> data/ons/population.csv
scripts/fetch_spend.py    downloads the council's spending over £500 reports, keeps SEND payments -> data/spend/
scripts/fetch_contracts.py downloads the council's notices from Contracts Finder and Find a Tender -> data/contracts/
scripts/fetch_moj.py      downloads the MoJ SEND Tribunal tables (England only) -> data/moj/send_tribunal.csv
scripts/extract_nhs.py    cuts hand-downloaded NHS files down to NEL rows -> data/nhs/ (see data/nhs/README.md)
data/local/*.yaml         figures copied from council/NHS/Ofsted documents, with page refs
scripts/metrics.py        calculates the metrics shown on the site
scripts/build.py          renders site/templates/*.html -> _site/
site/news.yaml            news entries: what changed and what it means -> news.html, news-<id>.html, news.xml
scripts/make_icons.py     draws the favicon, home screen icons and share image -> site/icons/ (needs Pillow)
```

Plain-language guides answer the questions families ask when they start
out: how to ask for an EHC needs assessment, how long an EHC plan, an autism
assessment and an ADHD assessment take, what to do if the council refuses an
assessment or a plan, what should happen at an annual review, and how to get a
special school place (`GUIDES` in `build.py`).
Their short answers are written in `wait_answers()` in `scripts/build.py` from
the latest figures, and reused for the page description, FAQ structured data
and `llms.txt`, so they update with each data refresh. Check the wording still
makes sense after a refresh, especially if a figure moves a lot.

For search engines and AI tools, the build also writes:

- a "Figures last updated" date on each page, also used for the sitemap's
  `lastmod` and the structured data. It is the latest date among the data and
  documents the page cites (see `PAGE_DATES` in `build.py`), not the build
  date. In templates, show a manifest's download date with `fetched(manifest)`
  rather than `manifest.fetched`, so it counts.
- schema.org structured data on every page: the site as an `Organization` and
  `WebSite` (with the About page as its `publishingPrinciples`), data pages as a `Dataset` (charts, sources cited and download
  links, read from the rendered page), and the waiting-time guides as an
  `FAQPage`.
- `llms.txt`, listing every page with its description, and `llms-full.txt`,
  every page converted to Markdown with its tables and source links.
- a Markdown copy of each page at its address plus `.md` (`plans.html.md`),
  linked from the page's `<head>` and from `llms.txt`.
- `robots.txt`, allowing all crawlers, with a `Content-Signal` line saying the
  content may be used for search, AI answers and AI training.
- `404.html`, which GitHub Pages serves for any missing address.

The site is plain HTML and CSS. Charts are inline SVG, so no JavaScript
libraries or external services are needed. A small script adds hover
tooltips. Every chart has a "Show the numbers" table. The Resources page
links to advice services and complaint routes. The About page, under Sources,
says who the site is for, that it is independent, how figures are chosen and
kept up to date, and how to reuse them or report a mistake. The deadlines
calculator works out statutory deadlines in the browser
(`site/static/deadlines.js`).

The menu has one item for each section of the site (`MENU` in `build.py`),
grouped by what a family goes through: help for families, EHC plans, schools,
health, complaints and inspection, and money, then News. The SEND Reform Plan has its own
item after Home, because it sets the council's targets for the next few years. Sources sits in the footer. A
section with more than one page shows its pages as tabs at the top of each one,
and the guides for families sit under "Help for families". On phones the menu
folds behind a "Menu" button; without JavaScript it is always shown. Pages with
4 or more sections get an "On this page" list, built from their `h2` headings
(`add_contents()` in `build.py`). Each section has a line icon (`ICONS` and
`SECTION_ICON` in `build.py`), shown as a badge beside each page's title and
on the cards that link to it; guides show their topic's icon (`PAGE_ICON`).
Icons are decoration, hidden from screen readers, and always sit next to text
that says the same thing. Use `icon(name)` in a template. When a page moves,
add its old address to `REDIRECTS` in `build.py` so links to it still work.

### News and the RSS feed

Each time the figures change, `site/news.yaml` gets an entry saying what
changed, what it means and what the figures can't show. The build turns
each entry into a page of its own (`news-<id>.html`, described to search
engines as a `NewsArticle`), lists them on `news.html` with the newest three
on the home page, and writes `news.xml`, an RSS 2.0 feed with each entry's
full text. Pages link to the feed from their `<head>` and footer, and
`llms.txt` lists the entries.

An entry's `body` is HTML rendered with Jinja, so it can cite like a
template: `ref(source, page)` for a document in `sources.yaml`,
`nhs_ref(dataset, folder)` for an NHS England file in `data/nhs/`, and
`dfe_ref(key)` for a DfE data set. Write the figures out in full rather than
reading them from `metrics.py`, so an entry keeps saying what the figures
were when it was written. The comment at the top of the file lists the
fields. Never change an entry's `id` once it is published: it is the page's
address and the feed item's id.

The build warns ("figures changed after the newest news entry") when any
page's "Figures last updated" date is later than the newest entry, listing
the pages. In GitHub Actions the warning shows on the workflow run. The
monthly refresh can't write the analysis, so its pull request asks for an
entry before merging.

Each data page opens with a "Key points" box (`key_points` in
`_macros.html`), written from the latest figures on that page. Each point
should make sense quoted on its own, because search engines and AI tools lift
single sentences: name Waltham Forest, give the period and the comparison, spell
out abbreviations, and don't refer back to another point. End each one with
`ui.see(id)`, linking to the chart or section it summarises. The points are also
listed under each page in `llms.txt` and used as the page's `abstract` in its
structured data. Check the
wording still makes sense after a refresh, as for the waiting-time answers.

### Build locally

```sh
pip install -r requirements.txt
python scripts/build.py          # uses the committed data, no network needed
python -m http.server -d _site   # then open http://localhost:8000
```

### Refresh the DfE statistics

```sh
python scripts/fetch_dfe.py                  # everything (about 2 minutes)
python scripts/fetch_dfe.py ehcp_timeliness  # or one data set
```

Refresh the Ombudsman data the same way with `python scripts/fetch_lgo.py`,
the list of specialist settings with `python scripts/fetch_gias.py`, their
Ofsted inspections with `python scripts/fetch_ofsted.py` (after `fetch_gias.py`,
because it keeps the schools on that list), and the
ONS population estimates with `python scripts/fetch_ons.py`, and the council's
spending over £500 with `python scripts/fetch_spend.py`. The GIAS file is
about 65 MB, but only Waltham Forest's specialist settings are kept. The ONS
publishes new mid-year estimates each summer.

The spending reports only use the council's current finance codes from
September 2023, so earlier payments aren't kept. From April 2026 the reports
list far fewer payments for every service. `SPEND_LAST_COMPLETE` in
`scripts/metrics.py` keeps 2026/27 off the site. Review it when the council
explains the change or republishes those months, and check `SEND_SERVICES` in
`scripts/fetch_spend.py` if the council restructures its services.

In November 2026 the council took the monthly reports off its transparency
page and added a notice saying the published reports "may not always reflect
the correct service attribution for some transactions". The data in
`data/spend/` is the last copy, downloaded on 3 November 2026 (reports to
September 2026). `fetch_spend.py` now leaves it unchanged, with a workflow
warning, when the page links no reports. `spending.html` carries a note
(`#payments-withdrawn`). When the council republishes, check the link labels
the script matches in `reports()`, re-run it, and remove the note if the
reports and their service codes can be relied on again.

Contract notices come from `python scripts/fetch_contracts.py`. Find a Tender
has no search API, so the script reads its national feed from where the last
run stopped (`fts_read_to` in `data/contracts/manifest.json`) and keeps the
council's notices. Which notices count as SEND is decided by `SEND_NOTICE` in
`scripts/metrics.py`. Check new matches after a refresh.

The SEND Tribunal outcomes come from `python scripts/fetch_moj.py`. The
Ministry of Justice publishes its SEND tables once a year, with the July to
September release of Tribunals statistics quarterly in December. The script
finds the latest file through the GOV.UK content API, so it needs no updating,
but it stops if the table headings change.

Ofsted publishes its management information for schools in the middle of
each month, covering inspections published by the end of the month before.
The script finds the newest file through the GOV.UK content API. Ofsted
inspects 16 to 19 academies as further education providers, so they aren't in
it: their results are copied by hand into `further_education` in
`data/local/inspection.yaml`.

The `Refresh DfE and Ombudsman data` workflow runs all eight on the 3rd of each
month and opens a pull request if anything changed. Add a news entry to that
pull request before merging, saying what the new figures show. Upcoming release dates
are kept by hand in `data/local/release_calendar.yaml`.

Data sets with an `api_id` follow new DfE releases automatically. Data sets
with a `file_id` are not in the DfE API yet, so their id changes when a new
release comes out. Check them each year:

| Data set | Usually published |
|---|---|
| Education, health and care plans (annual reviews, assessments, appeal rates) | June |
| Special educational needs in England | June |
| Key stage 2 attainment | September (provisional), December (revised) |
| Suspensions and permanent exclusions | July |
| LA and school expenditure (section 251 outturn) | Usually winter |
| Pupil absence (autumn and spring terms) | Summer, with the full year in spring |
| Early years foundation stage profile | Autumn |
| Key stage 4 destination measures | Autumn |
| NEET age 16 to 17 by local authority | Summer |
| Level 2 and 3 attainment age 16 to 25 | Spring |
| Outcomes for children in need, including children looked after | Spring |
| School capacity (special school places, specialist places in mainstream schools, forecasts) | Spring |

The statistical neighbours are listed in `data/dfe_sources.yaml` under
`statistical_neighbours`, copied from the DfE's Children's services
statistical neighbour benchmarking tool (on the
[LAIT page](https://www.gov.uk/government/publications/local-authority-interactive-tool-lait)).
If the DfE rebuilds the model, update the list and re-run `fetch_dfe.py` so
the extracts include any new neighbour outside London.

To find a new `file_id`, open the release on Explore Education Statistics,
go to "Explore data", open the data set and copy the id from the data
catalogue URL (`/data-catalogue/data-set/<id>`). The tribunal appeal rate is
a supporting file, not a data set. Its `download_url` points at a specific
release and needs updating by hand too.

### Add or update a council figure

1. Add the document to `data/local/sources.yaml`, using the publisher's own
   URL (for example `democracy.walthamforest.gov.uk` or `civico.net`). For
   an FOI response, use the `whatdotheyknow.com` request page. It blocks
   automated downloads, so save the response by hand.
   For a letter or email a named council or NHS officer sent to the site's
   author, add `kind: correspondence` and leave out `url`. The site
   attributes it to the person and their role, and does not publish it.
   For a slide pack, add `page_label: slide` so citations say "slide 6", not
   "p. 6".
2. Add the figure to `data/local/council_reported.yaml` (or
   `data/local/foi.yaml` for an FOI response, or
   `data/local/family_experience.yaml` for a parent survey or SENDIASS),
   with the source id and page
   number. Copy values as printed. If a label is unclear, keep it and
   explain in `note`.
3. Run `python scripts/build.py` and check the page.

In running text, cite with `{{ ref(source, page) }}`, straight after the
word it supports with no space, not with `({{ cite(source, page) }})`. It
shows a small number. Hovering over or focusing on it pops up the full
citation with its link, and the number links to "Sources for this page",
a numbered list the build adds at the end of the page. The same document
and page share a number. The Markdown copies put the full citation back in
brackets, so AI tools still see it.

Source lines under charts and tables (`<p class="source">`) are folded by
the build (`fold_sources()` in `build.py`) into a box labelled with the
publishers, such as "Source: DfE", that opens to show the full citation.
Links to download data stay outside the box. Write them as usual, ending
the citation with a full stop before the download link.

In a table with a Source column, use `cite(source, page, short=True)` (and
`cite_dfe(keys, short=True)`). The cell shows only the page, such as
"Slide 4", and the document's name pops over on hover or keyboard focus.
Screen readers and the Markdown copies get the full citation. Put
`<p class="source">{{ table_sources() }}</p>` under the table: it lists
each document cited in short form in full, for touch screens and print.
Keep long explanations out of table cells. Put them in a note under the
table and link to it from the cell.

## Hosting

**GitHub Pages:** in the repository settings, go to Pages and set the source
to "GitHub Actions". The `Build and deploy site` workflow publishes `_site/`
on every push to `main`. The build writes a `CNAME` file for
`wfsenddata.org.uk`. In Pages settings, set the custom domain to
`wfsenddata.org.uk` and tick "Enforce HTTPS". At your DNS provider add `A`
records for the apex domain pointing at GitHub's Pages addresses
(185.199.108.153, 185.199.109.153, 185.199.110.153, 185.199.111.153) and a
`CNAME` record for `www` pointing at `vrih.github.io`.

**Cloudflare Pages:** set the build command to
`pip install -r requirements.txt && python scripts/build.py` and the output
directory to `_site`.

## Contact

info@wfsenddata.org.uk

## Licence and attribution

The code is under the MIT licence, and the site's text and data under the
Open Government Licence v3.0 (see [LICENSE](LICENSE)). To report a mistake or
help, see [CONTRIBUTING.md](CONTRIBUTING.md).

DfE statistics are Crown copyright, reused under the
[Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).
Council and Ofsted documents are quoted for comment and linked at source.
The site's own data downloads are declared to search engines under the same
licence (`LICENCE_URL` in `scripts/build.py`).
