# updater/CLAUDE.md — the robot (GitHub Actions, every 3 hours)

The root `CLAUDE.md` covers the rules, minerals, business model, brand and checks. This file is robot detail.
- Workflow: `.github/workflows/update.yml`.
- Local build and checks: `tools/build_pages.py` and `tools/consistency_scan.py`.

## `oreorbit_update.py`
- Each feed has its own interval (`INTERVAL_H`):
  - orbits
  - hazards: GDACS, USGS quakes, and **river gauges** from PEGELONLINE (Kaub, Duisburg, Dresden)
  - scenes
  - ships: AISStream, cargo types 70–79 only, fair share per box
  - hotspots (FIRMS)
  - prices
  - traffic (PortWatch)
  - clouds
  - conflict (UCDP)
  - tenders (TED)
  - trade: Eurostat Comext, `TRADE_CODES`
  - so2
  - imagery: Sentinel-2 with cloud < 40, Landsat < 25
  - radar
  - news: RSS + GDELT `NEWS_GROUPS` + **US Federal Register BIS rules**
  - brief: the rule-based weekly brief
  - watch: rebuilds `live-data/watch.json` from the deadlines in `data/reference.json`. This is the dated list the atlas shows beside the news.
  - pages
  - social
- Every run uploads only changed files (md5) and writes `runstatus.json`.
- **Sitemap and IndexNow:** each URL keeps its `lastmod` until the page changes (fingerprint without the build date, kept in `<!--h:...-->` next to the URL). Changed URLs go to IndexNow (Bing, Seznam); a failure is only noted, never red.
- Imagery fallback for pictures over 30 days old: `s2_clear_scene(relaxed=True)`, which takes scenes < 80 % cloud with the box ≥ 75 % clear and stores `nowClearPct` (build 46).
- **Forced run:** the live brief keeps the text it was written with. After a wording change in `feed_brief`, or a deadline change, run Actions → Update with `force`, or wait for Monday. Merge changes that must reach the Monday emails before the first Monday run (00:17 UTC).
- **No relative dates baked into stored text** (audit 14 Nov 2026): the brief stays on the page for a week, so it gives only the date; the atlas counts the days itself. Emails count days with `_in_days()` (today / tomorrow / in N days, dnes / zítra / za N dní), never "in 1 days".
- **News noise:** `NEWS_BLOCK` drops stock-ticker and price-spam domains. Adding a domain also removes the automatic stories from it that are already on the page.
- **One story, one line** (PR with build 73): `clean_title()` undoes GDELT's spaced punctuation ("Africa : Kenya", "US - Led") but keeps a real "Title - Source" dash; `news_dupe()` drops an automatic story when an automatic one within ±2 days shares ≥60 % of the shorter headline's words and at least two of them are not generic (`NEWS_GENERIC`, mineral words). Both also run over the stories already on the page; the first one found stays.

## Email (`send_mail()`)
- **Short on purpose** (December 2026): one main message in the headline and subject, a hidden preheader (`pre`), detail in the attachment and the atlas. About 250 words free, 330 paid, 80–170 per alert. Rule-built text, so every sentence must hold for every data state. The index's year-on-year move is not quoted (it is mostly one mineral).
- **The atlas shows the same two things** at the head of This week (build 98: `.one` in `atlas-v2.js`). The number pick (`_hundred`) and the site list (`MAIL_SITES`, 75 days, clear ≥ 94 %) are copied there: change both together.
- **Site of the week** (`_site_pics`, `_pick_site`, `_picture`): a dated Sentinel-2 picture of one of the reader's sites, from the hand-checked list `MAIL_SITES` only (works visible at phone width; clear and under 75 days old, else no picture). Free and paid editions, plus site alerts. `_inline_pictures` attaches it (CID), because the website prunes old pictures after 7 days. Look: brand line in the header, light headline, rules instead of boxes. Paid edition has "Where you stand": one word per mineral.
- **Free Monday brief** (under a minute): one number (the headline, `_hundred`), one place (the picture), one date (`_date_block`), one story. The book line only in the first brief of a month.
- **Paid personal Monday edition**: headline (deadline within 45 days, else a confirmed shift, else a site, else "nothing to act on"), what to do (max 2), where you stand, the picture, anything unusual, "Pass it on" (`_forward`: sentences ready for a colleague, mailto link), two stories, other minerals, attachment and question in one block. Keep it short: add one thing, remove one.
- **Same-day alerts**: the most important event is the headline, then why it matters and what to check; the rest under "Also new". Triggers:
  - new news
  - deadline reminders at 30, 14, 7 and 1 days
  - river state changes
  - site alerts (`_site_events`)
  - other-mineral news via GDELT, once a day, at most 8 queries per run (`_other_terms`, `_other_news`). Quiet terms show "nothing new".
- **Welcome fallback** (`_welcome`) for anyone the website did not welcome.
- **Delivery log** in `state["log"]`, plus a Monday delivery report to David that lists quiet other-mineral terms (`state.other[term].first/hit`).
- **Mail safety net** (`_mail_step`):
  - The mail step's state goes into `runstatus.json` as source `mail`; `stats.php` shows it as an Emails row.
  - A run counts as a failure when `send_mail()` raises, the SMTP secrets are missing, or none of the emails went out.
  - 2 failures in a row turn the run red, so GitHub emails David. Data feeds turn red after 3.
  - Partial failures stay green and show in the Monday delivery report.

## Czech in the robot
- Plurals: `_cs_pl`, `_cs_days`; days from today: `_in_days`.
- "z"/"ze" before a number: `_cs_z`.
- Months in the locative: `MONTH_CS_LOC`.
- Comext product names: `TRADE_CS`. A new `TRADE_CODES` label needs its Czech there.
- Word order is natural: no "v srpnu 2026 97 %".
- Satellite day counts say "dní s měřením" / "s platným měřením".
- The atlas side of these rules is in `atlas/CLAUDE.md` (build 56).

## `oreorbit_pages.py`
- Builds about 87 library pages (`p/*.html`, EN; CS for services, about and index), plus the sitemap, embeds and social cards.
- Meta descriptions go through `meta_desc()`: whole sentences up to 160 characters, otherwise cut at a word with "…". `og:description` keeps the full text.
- **Dependency Index version 4** (22 Nov 2026, atlas build 79): the index averages all twelve minerals (`INDEX_MINERALS`, `INDEX_MIN_N` = 10); Mg and Mn use the basket codes in `INDEX_BASKET`. The original ten (`INDEX_TEN`) stay as a check series (`ten_value`, CSV `original_ten_pct`). `depindex.json` is version 4; the version 3 vintages were archived once to `live-data/live/depindex3.json`, and `revision()` ignores a file of another version. `extra` only holds a mineral not yet in `INDEX_MINERALS`.
- **Dependency Index version 2** (atlas build 72, Nov 2026): `dependency_series()` adds up the latest `INDEX_WINDOW` = 3 months per mineral (China's value / extra-EU value), then takes the equal-weighted average of the ten; a month needs all three months and at least 8 minerals. Each record also keeps the version 1 single-month figure (`m1`, `per1`), so the monthly snapshot pages show both figures and old citations stay checkable (2025-01 and 2025-02 have no full window and show `m1` only). A mineral under `INDEX_THIN_EUR` (EUR 3 M extra-EU in the window) is flagged as thin on the page. The top 3 suppliers per mineral come from `monthly.by` in `trade.json` (`trade_one()` keeps the biggest `TRADE_TOP_PARTNERS` = 8 extra-EU partners per product); until the robot has stored that, the table falls back to the latest annual Comext year and says so. The index page says plainly that the index measures direct imports by customs origin, not mining or refining. The atlas badge (`headerAndBadge()` in `atlas-v2.js`) computes the same 3-month figure in JS: keep the two in step. The paid Monday edition quotes the same window ("over the last 3 months").
- **Trade figure on a mineral page** (audit 14 Nov 2026): the headline China share is the rolling 12 months (`trade_chart` returns `share12`), with the latest month in brackets, because one month swings too much. The section prose still uses the month.
- Counts are computed, never typed: `counts()`, `w_en()`, `w_cs()`. The price comes from `config.js` (services pages are patched in `build()`).
- **SEO/GEO** (12 Nov 2026, atlas build 58):
  - **FAQ pages:** `p/faq.html` and `p/faq-cs.html`.
    - `faq_qas()` builds twelve answers computed from `reference.json` and live data. The visible text equals the `FAQPage` JSON-LD.
    - The anchors are stable (such as `#dependencies`, `#monitoring` / `#zavislosti`) because `llms.txt` links to them: do not rename them.
  - **Structured data:** `person_full()`, `org_full()` and `knows_ld()` (`KNOWS`: Wikidata and Wikipedia ids) feed the About and FAQ pages.
  - **Copied by hand:** the same `knowsAbout` is copied into `atlas/index.html`, `docs/wordpress/jsonld-sitewide.html` and madali.cz.
  - **The BD root `llms.txt`** lives in `docs/wordpress/llms.txt` and is uploaded by hand via WebFTP.
  - **Readiness review:** scoped and priced in a free 30-minute intro call everywhere, the sales guide PDF included (David, 12 Nov 2026).
  - **No degree or school** in public copy or JSON-LD (no `alumniOf`).

## `config.json`
- `sites`: 43, used for imagery, heat and SO2.
- `shipBoxes`: 23, with `mins` for mineral ports.
- `sats`.
- `fred`.
- `portwatch`.

## Secrets (GitHub)
- Robot: `ATLAS_KEY`, `FIRMS_MAP_KEY`, `FRED_API_KEY`, `AISSTREAM_KEY`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `MAIL_FROM`.
- Atlas deploy: `FTP_HOST`, `FTP_USER`, `FTP_PASS`.
- Never print their values.
