---
name: wf-send-watch
description: Check Waltham Forest Council SEND publications (news, Local Offer, committee and Schools Forum papers, SEND Reform Plan) and this project's WFSend GitHub repo for items published in the last 7 days, then write a dated digest. Use when asked what is new on SEND in Waltham Forest, or on a weekly schedule.
---

# Waltham Forest SEND watch

Produce a short, dated digest of what the council, and the sources around it, published about SEND since the last run. Council sources come first. Only report items whose date you can confirm.

## Window

- If `state/last_run.txt` exists, start the window on the date in it. Otherwise start 7 days before today (Europe/London).
- End the window today.
- Use the date shown on the page itself: publication date, "last updated" date, or meeting date. Do not use the date a search snippet shows, and do not take dates from third-party sites.
- If you cannot confirm a date, list the item under "Undated or unconfirmed" and do not count it as new.

## Sources, in order

1. Council news: https://www.walthamforest.gov.uk/news (look for SEND, schools, education, families).
2. Local Offer SEND pages: https://www.walthamforest.gov.uk/schools-education-and-learning/local-offer-special-educational-needs-and-disability-send (check each page's "Last updated" date).
3. Committee and Cabinet papers: Children and Families Scrutiny Committee, Cabinet, Full Council, and Schools Forum. Search the council's democracy and civico.net pages for SEND, "SEND Reform Plan", "Experts at Hand", "High Needs" and "Schools Forum".
4. This project's GitHub repo, https://github.com/vrih/WFSend: check recent commits and pull requests. Report what changed and when, labelled as the WFSend tracker.
5. Local press: walthamforestecho.co.uk and walthamforestmatters.org.uk. Label these as press, not council.
6. Background only, labelled as such: Leigh Day and the Whitefield School claims; gov.uk pages on SEND Reform and Experts at Hand (national).

Do not use wfsenddata.org.uk. It is this project's own site and is to be left out.

## Steps

1. Read `state/last_run.txt` and `state/seen.json` if they exist. Create the `state/` folder if it does not.
2. For each source, fetch the page with WebFetch and run WebSearch with "Waltham Forest", "SEND" and "2026".
3. Keep only items dated inside the window. For each, record: title, date, type (council publication, meeting paper, press, GitHub change, or national), URL, and a one-line summary in your own words.
4. Skip any URL already listed in `state/seen.json`, unless the page has changed since.
5. Write `digests/YYYY-MM-DD.md` in the format below.
6. Add the new URLs to `state/seen.json`, and write today's date to `state/last_run.txt`.
7. Commit `digests/` and `state/` together, with the subject "Add WF SEND digest for YYYY-MM-DD", and push to the current branch. Commit nothing else.

## Digest format

# WF SEND digest, YYYY-MM-DD

Window: FROM to TO

## Council publications
- DATE, Title. One-line summary. URL

## Meetings and papers
- Same format

## Press
- Same format

## WFSend GitHub
- Same format

## Undated or unconfirmed, check
- Title, URL, and why the date is unclear

## Nothing found
Name each source group that returned no new items.

## Rules

- Quote dates exactly as the source gives them.
- Say whether each item is council-published, meeting paper, press, GitHub, or national.
- Report what was published. Do not judge the council's conduct.
- Keep the digest under 400 words. Put detail in the linked sources.
- Do not contact anyone, post anything, or change any file outside `digests/` and `state/`.
- If a source fails to load, say so in the digest under "Nothing found" and carry on.
