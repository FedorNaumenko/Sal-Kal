<p align="center">
  <img src=".github/banner.png" alt="סל־קל — Sal-Kal: supermarket price comparison in Petah Tikva" width="840">
</p>

<p align="center">
  <img src=".github/demo.gif" alt="Searching for milk, seeing the price at every Petah Tikva branch, then comparing a whole basket" width="640">
</p>

<p align="center">
  <em>Search a product, see every branch's price, build a basket, find where it's cheapest.<br>
  Recorded at 2× speed.</em>
</p>

<p align="center">
  <a href="https://fedornaumenko.github.io/Sal-Kal/"><strong>fedornaumenko.github.io/Sal-Kal</strong></a>
</p>

# סל־קל / Sal-Kal

Hebrew price-comparison web app for Israeli supermarkets, scoped to Petah Tikva
(פתח תקווה). Compare a single product or a whole basket across nearby stores.

Data comes from the chains' legally-mandated public price feeds, downloaded with
[`il-supermarket-scarper`](https://github.com/erlichsefi/israeli-supermarket-scarpers).

Chains in scope: **Shufersal** (שופרסל), **Osher Ad** (אושר עד),
**Keshet Teamim** (קשת טעמים).

Roughly **20 branches, 33,000 products and 86,000 prices** at the time of writing — a
4.7 MB `data.json`. The exact figures move with every nightly build; the site's masthead
shows the current ones.

Keshet runs on the Cerberus portal rather than the other two chains' feeds, but
`app/feeds.py` reads all three without a special case.

See [PLAN.md](PLAN.md) for current state, known bugs, and the roadmap.

## How it works

It's a static site. There is **no backend and no database in the deployed system**.

```
GitHub Action (nightly)
  scrape feeds  ->  build_static.py  ->  data.json
                    next build (output: 'export')
                    upload-pages-artifact -> deploy-pages
                              |
                     GitHub Pages: site + data.json
                              |
             browser fetches data.json once, then
             search and basket comparison run client-side
```

`data.json` is never committed — it's rebuilt and republished on every deploy.

`backend/` is a local development tool. It holds the pipeline that produces the data
plus a FastAPI app that's handy for poking at it through a real database. Neither is
deployed.

## Run it locally

Generate the data once, then run the frontend (the common case):

```bash
cd backend && python -m scripts.build_static --skip-scrape   # writes frontend/public/data.json
cd ../frontend && npm install && npm run dev                 # http://localhost:3000
```

`--skip-scrape` reuses the XML already in `backend/dumps/`. Drop it to download fresh
feeds first — that's ~1.5 GB and 20–40 minutes.

To preview exactly what GitHub Pages serves, build with the base path set:

```bash
cd frontend
NEXT_PUBLIC_BASE_PATH=/Sal-Kal npm run build   # -> out/
```

(On Windows use PowerShell — Git Bash rewrites `/Sal-Kal` into a Windows path.)

### Optional: the database path

Only needed if you want to work on the FastAPI app.

```bash
docker compose up -d db

cd backend
pip install -r requirements.txt
cp .env.example .env

# If you created the database before 2026-08-01, drop the volume first —
# `promotions` gained a unique constraint and create_all() won't alter an
# existing table, so the promo upsert would fail:
#   docker compose down -v && docker compose up -d db

python -m scripts.fetch_and_load --skip-scrape
uvicorn app.main:app --reload    # http://localhost:8000/docs
```

Useful flags: `--scrapers SHUFERSAL OSHER_AD KESHET`, `--city "פתח תקווה"`, `--limit 20`.

**Caveat:** `fetch_and_load.py` still goes through `il-supermarket-parsers` and so
inherits the data loss described below. The static build does not.

## Tests

They self-check, so no test framework is required:

```bash
cd backend
python tests/test_feeds.py          # XML parsing per chain, inline fixtures
python tests/test_pipeline.py       # normalizers, dedup, promo parsing — no DB, no data
python tests/test_static_build.py   # assertions on a generated data.json
```

`pytest tests/ -q` also works if you have it.

## Layout

```
backend/
  app/
    feeds.py       reads the chains' XML directly — the reliable path
    cities.py      city-name and store-id normalization (shared by loader and API)
    models.py      Chain, Store, Product, Price, Promotion
    routers/       products (search, basket), stores
  scripts/
    build_static.py     scrape -> data.json          (the deployed path)
    fetch_and_load.py   scrape -> parse -> Postgres   (local tool)
  dumps/           downloaded XML (gitignored, ~1.5 GB)
frontend/
  app/page.tsx     search + basket tabs, Hebrew RTL
  lib/api.ts       loads data.json, client-side search and basket comparison
.github/workflows/deploy.yml
```

## Legal and data

**Not affiliated with any retailer.** Shufersal, Osher Ad and Keshet Teamim are
trademarks of their owners. Their names appear here only to identify whose prices are
being shown — this project is independent, and nothing in it implies endorsement.

**Where the prices come from.** Israeli law requires food retailers above a certain size
to publish their prices and promotions in a public, machine-readable feed. This project
reads those feeds. Prices are facts about the world, not creative work, and are reproduced
here as published.

**They can be wrong.** Feeds are read once a day and a shelf can change before the next
read. Do not rely on a price here for a purchase decision without checking it. No warranty
of accuracy, completeness or fitness for any purpose is offered.

**Scope.** Petah Tikva branches of three chains. Promotions appear only where the chain
publishes an explicit promotional price; club-card and till discounts are not included, so
a real basket can come out cheaper than what is shown here.

**Privacy.** The deployed site is static. There is no backend, no database, no analytics,
no cookies, no local storage and no logging of anything you type — verified by grep, not
just by intent. Your searches and basket never leave your browser.

**Licence.** The code is MIT — see [LICENSE](LICENSE). That covers the code only, not the
price data (which belongs to the retailers who publish it) and not the cart icon below.

> **Icon provenance unconfirmed.** `app/icon.svg` was supplied as an Illustrator export
> with no author or licence metadata. Free icon sites commonly require attribution, so
> until its source is confirmed this is the one asset in the repo whose redistribution
> rights aren't established. Swapping it for a known-licensed mark is a two-minute change.

### Third-party licences

| | |
|---|---|
| Next.js, React, FastAPI, SQLAlchemy, `il-supermarket-scarper`, `il-supermarket-parsers` | MIT |
| pandas | BSD 3-Clause |
| psycopg2-binary | LGPL with exceptions — local backend tool only, never shipped to the site |
| Suez One, Alef, Azeret Mono | SIL Open Font License 1.1, self-hosted at build by `next/font` |

## Data notes

Worth knowing before you touch the pipeline. Each of these loses data *silently* —
no exception, just missing rows.

- **`il-supermarket-parsers` drops fields.** Shufersal store 104's `PriceFull` holds
  3,743 items all carrying `<ItemPrice>`, but the parsed CSV has a price for only 2,755
  of them — 26% gone, with `ItemCode` and `ItemName` intact so nothing looks wrong. Its
  `Stores` file lists 17 Petah Tikva stores; the CSV yields 16. `app/feeds.py` reads the
  XML directly instead. The feed format is fixed by regulation and simple.
- **Store IDs are padded inconsistently.** Store files emit `15`, price files `015`.
  Compared raw, every 1–2 digit store loses all its prices.
- **City names have spelling variants.** `פתח תקווה` / `פתח תקוה` / `פתח-תקווה` are one
  city. `cities.canonical_city` collapses them — canonicalize at ingest, never compare
  raw strings.
- **Osher Ad's `City` element holds a numeric code**, not a name. The city is in
  `StoreName` instead (`פתח תקווה - סגולה`), so matching is substring, not equality.
- **Osher Ad publishes 3 price snapshots per store per day** and ~1,000 prices genuinely
  change between them. Files are name-sorted so the newest wins.
- **Tag names differ between chains** in case and spelling (`StoreId`/`StoreID`,
  `ManufacturerName`/`ManufactureName`); `feeds.py` matches case-insensitively.
- **`Quantity` is the amount, `UnitQty` is its unit.** Crossing them renders as
  `0 ק"ג` instead of `425 גרמים`.
- **`NO_BODY` is Osher Ad's null sentinel** in promo data, not a value.
- **Every chain now publishes a placeholder in `City`** — Shufersal numeric codes, Osher Ad
  numeric codes, Keshet a literal `0`. The city only exists in the store name, so
  `cities.store_city_text` is the rule, not the exception.
- **A branch can publish no prices on a given day.** `build_static.py` drops those from the
  output and renumbers, so one missing file doesn't block a deploy.
