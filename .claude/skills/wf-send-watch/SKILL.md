---
name: wf-send-watch
description: Check Waltham Forest Council SEND publications (news, Local Offer, committee, Cabinet and Schools Forum papers, consultations, SEND Reform Plan), NHS North East London papers, the parent carer forum, the Ombudsman and local press for items published since the last run (default 7 days), then write a dated digest. Use when asked what is new on SEND in Waltham Forest, or on a weekly schedule.
---

# Waltham Forest SEND watch

Produce a short, dated digest of what the council, and the sources around it, published about SEND since the last run. Council sources come first. Only report items whose date you can confirm.

## Window

- If `state/last_run.txt` exists, start the window on the date in it. Otherwise start 7 days before today (Europe/London).
- End the window today.
- Use the date shown on the page itself: publication date, "last updated" date, or meeting date. Do not use the date a search snippet shows, and do not take dates from third-party sites.
- If you cannot confirm a date, list the item under "Undated or unconfirmed" and do not count it as new.

## Excluded

Never use these, even if a search returns them. They are this project's own work, not sources:

- wfsenddata.org.uk
- the WFSend GitHub repo (github.com/vrih/WFSend), its commits, issues and pull requests

Also skip third-party mirrors of council papers (opencouncil.network, opengovernment.network and similar). Find the same paper on the council's own site instead.

## Sources, in order

### Council

1. Council news: https://www.walthamforest.gov.uk/news (look for SEND, schools, education, families).
2. Local Offer SEND pages: https://www.walthamforest.gov.uk/schools-education-and-learning/local-offer-special-educational-needs-and-disability-send (check each page's "Last updated" date). Include the Local Area Strategic Board page under it.
3. Council democracy site (modern.gov), https://democracy.walthamforest.gov.uk:
   - What's new: `mgWhatsNew.aspx` lists documents published recently. Start here.
   - Meeting calendar: `mgCalendarMonthView.aspx` for meetings in the window and agendas published for the next 2 weeks.
   - Committees to check: Children and Families Scrutiny Committee, Cabinet, Full Council, Budget Performance and Coordinating Committee, Health and Wellbeing Board, and the Planning Committee when a SEND school is on the agenda.
   - Forward plan of key decisions (`mgListPlans.aspx`) and delegated decisions (`mgDelegatedDecisions.aspx`): look for SEND, high needs, special schools and school places.
   - Search terms: SEND, "SEND Reform Plan", "SEND Improvement Plan", "Experts at Hand", "High Needs", "EHC", "special school", "Schools Forum".
4. Meeting webcasts: https://www.civico.net/walthamforest (recordings and documents for the meetings above).
5. Schools Forum and SEND commissioning: https://thehub-beta.walthamforest.gov.uk (Schools Forum reports, the SEND Board page, and blog posts on SEND, high needs and sufficiency).
6. Consultations: https://talk.walthamforest.gov.uk (SEND strategy, SEND provision and new school consultations).
7. Safeguarding partnership publications on walthamforest.gov.uk (annual reports and practice reviews that concern SEND schools or children with SEND).

### Health

8. NHS North East London, Waltham Forest Partnership Board papers: https://northeastlondon.icb.nhs.uk/your-area/waltham-forest/partnership-board-meetings-and-papers/ (look for SEND, therapies, autism and ADHD waits). Label as NHS.

### Families and advice

9. Waltham Forest Parent Forum (the parent carer forum): https://www.walthamforestparentforum.com (news, meeting notes, survey results). Label as parent carer forum.
10. Waltham Forest SENDIASS, run by Centre 404: https://centre404.org.uk (service changes and events). Label as SENDIASS.

### Oversight

11. Local Government and Social Care Ombudsman decisions about Waltham Forest on SEND: https://www.lgo.org.uk/decisions (filter by council and "Special educational needs"). Use the decision date. Label as Ombudsman.
12. Ofsted reports: https://reports.ofsted.gov.uk and https://files.ofsted.gov.uk (local area SEND inspections and monitoring visits for Waltham Forest, and special schools in the borough). Label as Ofsted.

### Press

13. Local press: walthamforestecho.co.uk (it carries Local Democracy Reporting Service stories on the council), walthamforestmatters.org.uk, and the Waltham Forest Guardian (guardian-series.co.uk). Label these as press, not council.

### Background

14. Background only, labelled as such: Leigh Day and the Whitefield School claims; gov.uk pages on SEND Reform and Experts at Hand (national).

## Steps

1. Read `state/last_run.txt` and `state/seen.json` if they exist. Create the `state/` folder if it does not.
2. For each source, fetch the page with WebFetch.
3. Run general web searches restricted to the window. WebSearch has no date filter, so put the window's month and year in each query (for example "December 2026"; use both months if the window crosses a month end), and run each query in `standard` mode:
   - "Waltham Forest" SEND MONTH YEAR
   - "Waltham Forest" "special educational needs" MONTH YEAR
   - "Waltham Forest" "EHC plan" MONTH YEAR
   - "Waltham Forest" "special school" MONTH YEAR
   - "Waltham Forest" "high needs" MONTH YEAR
   - "Waltham Forest" "SEND Reform Plan" OR "Experts at Hand"
   Open each result and confirm its date on the page. Drop anything dated outside the window, and anything from an excluded site.
4. Keep only items dated inside the window. For each, record: title, date, type (council publication, meeting paper, consultation, NHS, parent carer forum, SENDIASS, Ombudsman, Ofsted, press, or national), URL, and a one-line summary in your own words.
5. Skip any URL already listed in `state/seen.json`, unless the page has changed since.
6. Write `digests/YYYY-MM-DD.md` in the format below.
7. Add the new URLs to `state/seen.json`, and write today's date to `state/last_run.txt`.
8. Commit `digests/` and `state/` together, with the subject "Add WF SEND digest for YYYY-MM-DD", and push to the current branch. Commit nothing else.

## Digest format

# WF SEND digest, YYYY-MM-DD

Window: FROM to TO

## Council publications
- DATE, Title. One-line summary. URL

## Meetings and papers
- Same format

## Consultations
- Same format

## NHS
- Same format

## Families and advice
- Same format (parent carer forum, SENDIASS)

## Ombudsman and Ofsted
- Same format

## Press
- Same format

## Found by general search
- Same format, for items that fit none of the groups above

## Undated or unconfirmed, check
- Title, URL, and why the date is unclear

## Nothing found
Name each source group that returned no new items.

## Rules

- Quote dates exactly as the source gives them.
- Say what type each item is, using the types in step 4.
- Report what was published. Do not judge the council's conduct.
- Keep the digest under 400 words. Put detail in the linked sources.
- Do not contact anyone, post anything, or change any file outside `digests/` and `state/`.
- If a source fails to load, say so in the digest under "Nothing found" and carry on.
