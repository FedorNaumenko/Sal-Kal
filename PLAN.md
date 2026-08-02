# Sal-Kal — state of the project & plan

Assessed 2026-08-01 against commit `15165e7` (the only commit).

> **Decided 2026-08-01: Option B — fully static.** GitHub Pages serves the site plus a
> generated `data.json`; no backend is deployed. `backend/` stays as a local tool.
> Work order: Phase 0 → Phase 1 → Phase 2(B) → Phase 3(B).
>
> **Phases 0–3 are done** (except the promo re-scrape). The site builds, deploys, and
> was verified in a real browser at the deployed URL shape. Petah Tikva coverage went
> **10 of 17 stores → 18 of 18**, and prices went **42,262 → 60,500** after Phase 3
> found that the CSV parser drops a quarter of them. Details in §6 and §7.

---

## 1. Where it actually stands

State at assessment time. §3 records what was wrong; §6 records what Phase 0+1 fixed.

| Layer | State |
|---|---|
| Frontend (Next.js 16.2.2) | **Builds clean.** All routes prerender as static (`○`). Fully client-side. |
| Backend (FastAPI) | **Imports fine, never been run.** No DB has ever existed — Docker isn't running. |
| Data scrape | **Has run.** 1.5 GB dumps, 503 XML files (Shufersal 428, Osher Ad 75). |
| Data parse | **Has run.** 838 MB of CSVs in `backend/outputs/`. |
| Data load → DB | **Never run.** No Postgres instance. |
| Promotions | ~~No loader exists.~~ → loader written in Phase 1; no PT promo data downloaded yet. |
| Tests | ~~None.~~ → 3 self-checking files under `backend/tests/`, 25 checks, no DB needed. |
| CI | ~~None.~~ → `.github/workflows/deploy.yml` (nightly + push + manual). |
| Deployment | ~~None.~~ → static GitHub Pages; needs Pages Source set once (§7). |

**Verified by running things:** the frontend build, the parsed CSV contents, the
store/price join logic (replicated the loader's matching code against the real CSVs).

**Not verified — no DB:** that any API endpoint returns correct data. Every bug in §3
was found by reading code and probing the CSVs it consumes, and all three P0s were then
confirmed against the real CSVs by replaying the fixed loader — see §6. What remains
unverified is the API layer itself, which under Option B never gets deployed.

---

## 2. What works

> **Superseded in part by §7.** The two bullets below were written before I compared the
> parsed CSVs against the source XML. The *parse* half of the pipeline is not correct: it
> drops 26% of prices and a whole store. The scrape half is fine. The row/store counts
> later in this section are also pre-§7 — see §7 for the real figures.

- **Scrape + parse pipeline.** `il-supermarket-scarper` / `-parsers` integration is
  correct. `_unwrap()` handles the parsers library's awkward stringified-dict return
  properly. — *scrape yes, parse no; see §7.*
- **Column auto-detection.** `_detect_price_columns` / `_detect_store_columns` correctly
  map both chains' divergent schemas (Shufersal uses `manufacturername`, Osher Ad
  `manufacturename` — both matched). — *the mapping is right; the CSV it reads is not.*
- **Snapshot ordering happens to be correct.** Osher Ad publishes 3 `PriceFull`
  snapshots/store/day and **999 `(store, barcode)` pairs genuinely change price during
  the day** (e.g. barcode `7290009001808` at store 028: ₪6.90 morning → ₪4.90 afternoon).
  `load_prices` upserts row-by-row, so last-wins picks the price — and the parser does
  emit snapshots in chronological order, so the newest wins. Correct today, but only by
  accident: it rests on the parsers library's undocumented file glob order, and ~1k real
  prices depend on it. Needs an explicit sort, not trust.
- **Frontend.** Hebrew RTL layout, search + basket tabs, promo badges, expandable
  price breakdown. Clean, no dependency bloat (only next/react/react-dom).
- **Data volume is small.** Petah Tikva is **57,390 price rows** across 17 stores
  (49,697 Shufersal + 7,693 Osher Ad), measured after dedup. This matters a lot for §4.

---

## 3. What's broken

Headings marked ✅ were fixed in Phase 1 — kept as the record of what was wrong
and how it was measured. Unmarked ones are still open.

### P0 ✅ FIXED — City filter drops 41% of Petah Tikva stores

The loader matches cities *fuzzily* (`_city_matches`, tolerates `פתח תקוה` /
`פתח-תקווה`); the API matches with a plain `ilike('%פתח תקווה%')`. Anything the loader
accepted under a spelling variant is invisible to the API.

Measured against the real store CSVs:

| Chain | Loader accepts | API can see |
|---|---|---|
| Shufersal | 16 | **9** |
| Osher Ad | 1 | 1 |

Seven Shufersal PT stores load into the DB and can never be returned:
`105, 15, 278, 296, 382, 643` (`פתח תקוה`) and `290` (`פתח-תקווה`).

**Shipped:** `app/cities.py:canonical_city` collapses hyphens, whitespace and doubled
vav (`תקווה` → `תקוה`). The loader stores that canonical form; the API keeps its `ilike`
but wraps the *query* in `canonical_city` too, so both sides are canonical. The `ilike`
stayed rather than becoming `==` because Osher Ad's city has to be read out of the branch
name (`פתח תקוה סגולה`), which contains the city plus extra. 17/17 stores now visible.

### P0 ✅ FIXED — Store-ID zero-pad mismatch loses 11,361 rows

Store CSV emits `storeid` unpadded (`'1'`, `'15'`, `'104'`); price CSV emits it
zero-padded to 3 (`'001'`, `'015'`). `load_prices` does an exact string lookup
(`store_lookup.get((chain_id, chain_store_id))`), so 1–2 digit stores match nothing.

Measured on `price_full_file_shufersal.csv`:
- exact match: **135,531** rows
- after zero-pad normalization: **146,892** rows

Store `15` (`יש פ"ת- רוטשילד`) gets zero prices. Osher Ad is unaffected — it pads on
both sides.

**Shipped:** `app/cities.py:normalize_store_id` strips leading zeros (rather than padding
to a fixed width, which would break if any chain ever exceeds 3 digits). Applied on both
sides — when writing `chain_store_id` in `load_stores` and when reading it in
`_store_lookup` / `load_prices`. Store `15` now loads 3,787 prices.

### P0 ✅ FIXED (code) — Promotions are never loaded

`main()` calls `load_stores` and `load_prices` only. There is no `load_promotions`.
So `Promotion` is always empty → `promo_price` is always `null` → the מבצע badge and
the "use promo price if cheaper" logic in `compare_basket` are dead code.

Non-trivial because the chains diverge: Shufersal's promo CSV has `discountedprice`
and `minqty`; Osher Ad's has neither, and item barcodes live in a `groups` column.
Currently only 248 + 105 promo rows are parsed — the scrape pulled `Promo`, not
`PromoFull`.

**Shipped:** `load_promotions` + `_promo_items`, handling both nesting shapes, the
single-child-collapses-to-a-dict trap, `NO_BODY` nulls, and both date formats.
`Promotion` gained a unique constraint on `(product_id, store_id)` with the cheapest
promo winning, so the API's promo rule is deterministic.

**Still not observable in the app:** zero promos land in Petah Tikva, because no PT promo
file has been downloaded. Needs the deferred `PROMO_FULL_FILE` re-scrape.

### P1 ✅ FIXED — Every parse run appends to the same CSVs

`ConvertingTask` appends rather than overwrites, and `parse()` never clears
`OUTPUTS_DIR`. `parser-status.json` records **three** parse runs on 2026-04-05
(21:08 / 21:26 / 21:37), each re-appending all 424 Shufersal + 69 Osher Ad files.

Result, measured on the whole CSVs:

| Chain | Rows | Distinct `(store, barcode)` | Rows/pair |
|---|---|---|---|
| Shufersal | 4,067,682 | 1,355,894 | **3.0** |
| Osher Ad | 1,487,451 | 165,334 | **9.0** (3 snapshots × 3 runs) |

So `backend/outputs/` is 838 MB where ~280 MB is real data, and every load does 3× the
work. Shufersal shows **0 pairs with divergent prices**, so it costs correctness nothing
today — it's pure waste that grows every run.

**Shipped:** `parse()` clears `OUTPUTS_DIR` first, and `_prepare_rows` dedups on
`(store, barcode)` at load regardless — sorted by `file_name` so newest-snapshot-wins is
deliberate. The Option B generator must dedup too; it can't assume clean input.

### P1 — Prices are never deleted

Nothing removes `Price` rows. A discontinued product keeps its price forever, so basket
totals can be computed against phantom prices. Needs a "delete rows not seen this run"
step — or free, if §4 option B is chosen.

### P1 — `compare_basket` is O(stores × items) queries

`products.py:139-158` runs 2 queries per (store, item) inside a nested loop, plus a
product lookup. 17 stores × 20 items ≈ 680 round-trips. `_get_product_prices` has the
same N+1 on promos. Fine at PT scale, falls over if the city scope widens.

### P1 — CORS hardcoded to `localhost:3000`

`main.py:10`. Breaks any deployment that keeps the backend.

### P2 — smaller items

- `backend/logging.log`, `logging.log`, `.claude/settings.local.json` are **tracked in git**. Should be ignored.
- No root `README.md`. No `.env.example` (`.env` is correctly gitignored).
- `alembic` is in `requirements.txt` but there are no migrations — schema comes from `create_all`.
- `KESHET` is in the `CHAINS` dict but never scraped (not in `--scrapers` default, no dumps).
- `barcode` is in the `ffill` list (`fetch_and_load.py:276`). Latent data corruption — a
  missing `itemcode` would inherit the previous row's barcode. Harmless today (0 nulls
  measured in 5.5M rows), but wrong; only `storeid` needs ffill.
- `_to_decimal` returns `float`, not `Decimal` — float arithmetic on money.
- Basket tab requires hand-typing raw barcodes. No "add to basket" from search results.
- Search is capped at 20 results, no pagination. `Product.name ilike '%q%'` is a full
  scan (fine at 41k products, not beyond).

---

## 4. GitHub Pages — the constraint, and the fork

**GitHub Pages serves static files only. FastAPI cannot run on it.** So there are
exactly two shapes:

### Option A — GH Pages hosts the frontend, backend lives elsewhere

Keep everything; deploy FastAPI to Render + Postgres to Neon/Supabase (the plan already
in `memory/project_deployment.md`).

- Frontend change is tiny: every route already prerenders, so `output: 'export'` plus
  `basePath: '/Sal-Kal'` and `assetPrefix` is nearly all of it.
- Permanent costs: Render free-tier cold starts (~30s first request), CORS to configure,
  two deploy pipelines, a free-tier DB that idles out, and the P1 stale-price cleanup
  still has to be written.

### Option B — fully static, no backend at all ← **recommended**

A GitHub Action runs the scraper on a cron, generates one compact JSON of PT data,
and publishes it with the site. The frontend loads it once and searches client-side.

Why this fits: **the data is small.** 57,390 PT price rows, and at most ~41k products
(that's Shufersal's *national* distinct-barcode count — an upper bound; the PT subset is
smaller). A few MB raw, well under 2 MB gzipped. GH Pages allows 100 MB/file and a 1 GB
site, so this is comfortable even at the upper bound.

What it buys: no CORS, no cold starts, no database, no Render, one pipeline, and the
stale-price problem (P1) disappears — every run regenerates from scratch.

What it costs — more than it looks:
- `searchProducts` is a straight fetch swap, trivial.
- **`compareBasket` is a real port.** `products.py:111-183` holds actual business logic:
  per-store totals, the "promo price if cheaper" rule, missing-item accounting, and the
  ascending sort. All of that moves to TypeScript. This is the bulk of B's work, not the
  fetch. Both functions keep their signatures, so `page.tsx` is untouched.
- Write a generator script. It **cannot reuse `load_prices`** — that function is
  hard-coupled to `sqlalchemy.dialects.postgresql.insert` / `on_conflict_do_update`.
  It needs its own dedup in pandas, with an explicit newest-snapshot-wins rule (see the
  999 diverging Osher Ad pairs in §3).
- The Action must run `ScarpingTask` in CI. This is the fragile part: scope it to
  `STORE_FILE PRICE_FULL_FILE PROMO_FULL_FILE` and use the scraper's `limit`, or the
  job will be slow and flaky.

**Keep `backend/` either way** — don't delete it. Under B it stops being deployed and
stays a local tool, and its parse logic is what the generator is built on.

Two hard requirements for B:
1. **Do not commit the generated JSON.** ~7 MB/day is ~2.5 GB of git history a year.
   Use `actions/upload-pages-artifact` + `actions/deploy-pages` with Pages source set
   to "GitHub Actions" — no branch commit at all.
2. If you deploy from a branch instead, you need `.nojekyll` or Jekyll silently drops
   `_next/`. The artifact path avoids this entirely.

---

## 5. TODO

### Phase 0 — repo hygiene ✅ done
- [x] Untracked `backend/logging.log`, `logging.log`, `.claude/settings.local.json`; added to `.gitignore`
- [x] Root `README.md` — what it is, how to run it, and the data gotchas
- [x] `backend/.env.example`
- [x] Silenced the Next build warning via `turbopack.root` in `next.config.ts`

### Phase 1 — fix the data pipeline ✅ done (one item deferred)
- [x] Normalize `storeid` on both sides of the store lookup (`app/cities.py:normalize_store_id`)
- [x] Canonicalize city **once at ingest**, store canonical form; API canonicalizes the
      query too (`app/cities.py:canonical_city`) — no more fuzzy-vs-exact split
- [x] `load_promotions` — handles both nested shapes, `NO_BODY` nulls, and both date formats
- [x] `Promotion` unique on `(product_id, store_id)`, cheapest promo wins — makes the
      API's promo rule deterministic
- [x] Clear `OUTPUTS_DIR` before parsing — stops the 3× append growth
- [x] Dedup on `(store, barcode)`, newest snapshot wins, explicitly sorted by `file_name`
- [x] Dropped `barcode` from the `ffill` list
- [x] `backend/tests/test_pipeline.py` — 10 checks, no DB needed
- [ ] **Deferred: re-scrape with `PROMO_FULL_FILE`.** The loader is written and tested,
      but the promo files currently in `dumps/` cover Shufersal stores 080/081/082 and
      Osher Ad 001/005 — **none in Petah Tikva**. So promos stay empty for PT until a
      re-scrape. This is a data-coverage gap, not a code gap.

### Phase 2 — verify (split by fork)

**If B — no DB needed.** Assert on the generated `data.json`:
- [ ] 17 PT stores present (all 16 Shufersal + 1 Osher Ad)
- [ ] Store `15` (`יש פ"ת- רוטשילד`) has non-zero prices
- [ ] The 7 variant-spelling cities collapse to one key
- [ ] Barcode `7290009001808` @ store 028 is ₪4.90 (newest), not ₪6.90

**If A — needs Postgres:**
- [ ] `docker compose up -d db`
- [ ] `python -m scripts.fetch_and_load --skip-scrape` (reuse the 1.5 GB already downloaded)
- [ ] Confirm 17 PT stores present and all 17 returned by `GET /api/stores/`
- [ ] Hit `/api/products/search` and `/api/products/basket` — first real evidence the API works

### Phase 3 — deploy (pick A or B first)

**B — done, except the one manual step:**
- [x] `backend/app/feeds.py` — reads the chains' XML directly; the CSV parser loses 26% of prices (§7)
- [x] `backend/scripts/build_static.py` — feeds → one compact `data.json` (city only, deduped, promos merged)
- [x] `frontend/lib/api.ts` — loads `data.json`, client-side search
- [x] Ported `compare_basket` (totals, promo-min, missing items, round-once, sort) to TypeScript — output verified equal to an independent recomputation
- [x] `next.config.ts`: `output: 'export'`, `basePath`/`assetPrefix` from `NEXT_PUBLIC_BASE_PATH`
- [x] `.github/workflows/deploy.yml`: cron + push + dispatch → scrape → build_static → self-checks → `npm run build` → `upload-pages-artifact` → `deploy-pages`
- [x] Verified Hebrew search, barcode search, price breakdown and basket comparison in a headless browser against the real export served under `/Sal-Kal/`
- [ ] **Manual, needs repo admin: Settings → Pages → Source = "GitHub Actions".**
      Nothing publishes until this is set.

**If A:**
- [ ] Make CORS origins env-driven
- [ ] Provision Neon/Supabase; set `DATABASE_URL` on Render
- [ ] Add stale-price cleanup (delete rows not seen this run)
- [ ] Deploy backend to Render; add a `render.yaml`
- [ ] `next.config.ts`: `output: 'export'` + `basePath` + `assetPrefix`; set `NEXT_PUBLIC_API_URL` at build time
- [ ] `.github/workflows/deploy.yml` for the frontend only
- [ ] Separate cron (Render job or Action) to refresh prices

### Phase 4 — product improvements (after it's live)
- [ ] "Add to basket" button on search results — kills the hand-typed-barcode UX
- [ ] Store/chain picker instead of comparing all stores
- [ ] Batch `compare_basket` into one query (or drop it entirely under B)
- [ ] Add KESHET
- [ ] City selector beyond Petah Tikva

---

## 6. Phase 0+1 results (2026-08-01)

Measured by replaying the fixed loader over the real 838 MB of parsed CSVs — no DB.

### Petah Tikva store visibility

| | Before | After |
|---|---|---|
| Stores loaded | 17 | 17 |
| **Stores the API can return** | **10** | **17** |
| Stores with zero prices | 1 (store `15`) | **0** |

Store `15` (`יש פ"ת- רוטשילד`) now loads **3,787 prices**, up from none. Every PT store
is stored under one of two canonical cities — `פתח תקוה`, and `פתח תקוה סגולה` for the
Osher Ad branch whose city has to come from its name.

### Dedup

| Chain | Rows before | After | PT rows |
|---|---|---|---|
| Shufersal | 4,067,682 | 1,355,894 | 49,697 |
| Osher Ad | 1,487,451 | 165,334 | 7,693 |
| Shufersal promos | 248 | 31 | 0 |
| Osher Ad promos | 105 | 15 | 0 |

The promo collapse is real, not over-eager: the CSVs contain only 31 and 15 distinct
`promotionid`s, each repeated 7–8×. Item extraction yields 64 and 76 items.

### Promotions

The loader parses both chains' nested shapes correctly (64 + 76 items, 28 + 76 carrying a
usable discounted price, dates parsed from both formats). But **0 land in PT stores** —
no PT promo file has been downloaded yet. Needs the deferred re-scrape.

### Still unverified

No API endpoint has been exercised against a database. Under Option B that stays true and
stops mattering: the deploy path has no API. Phase 2(B) validates `data.json` instead.

---

## 7. Phase 3 results (2026-08-01)

### The parser loses a quarter of all prices

Building the generator surfaced a defect bigger than any in §3. `il-supermarket-parsers`
silently drops fields. Verified against the source XML:

| | XML | Parsed CSV |
|---|---|---|
| Shufersal store 104, items with a price | 3,743 | **2,755** (26% lost) |
| Shufersal Petah Tikva stores | **17** | 16 |

The dropped rows keep `ItemCode` and `ItemName`, so nothing downstream looks wrong — the
products are simply priceless. Confirmed it isn't a dedup artifact: all three
append-copies of the row carry `NaN`, while the XML plainly has
`<ItemPrice>22.90</ItemPrice>`.

**Fix:** `backend/app/feeds.py` reads the chains' XML directly with the standard library.
The feed format is fixed by regulation and simple — a `<Store>`/`<Item>` list with
case-varying tag names. The static build no longer touches the CSV parser at all, which
also removes `ConvertingTask`, `outputs/`, the append bug and `parser-status.json` from
the deployed path.

`scripts/fetch_and_load.py` (the local Postgres tool) still uses the CSV parser and still
inherits the loss. It isn't deployed, so this is recorded rather than fixed — see §8.

### What the static build produces

| | Via CSV parser | Via XML feeds |
|---|---|---|
| Stores | 17 | **18** |
| Products | 16,240 | **19,675** |
| Price entries | 42,262 | **60,500** (+43%) |

3.03 MB of JSON, **0.51 MB gzipped**. Every store has prices; none is empty. Store `15`
(`יש פ"ת- רוטשילד`) carries 3,787, and store 104 now yields exactly the 3,743 its XML
contains.

Also fixed along the way: `Quantity` and `UnitQty` were crossed, so quantities rendered
as `0 ק"ג`. They now read `425 גרמים`.

### Verified in a browser

Served the real export under `/Sal-Kal/` and drove headless Chromium:

- Hebrew search (`חלב`) → 20 results with per-store price breakdowns
- Exact-barcode search → the single matching product
- Basket of 3 real barcodes (one at quantity 3) plus a deliberate bad barcode → all 18
  stores ranked ascending, cheapest badged `הכי זול`, `3/4 פריטים נמצאו`, the bad barcode
  listed as missing
- No console errors, no failed requests
- Basket totals matched an **independent recomputation** from `data.json`
  (₪20.10 / ₪24.50 / ₪25.10 / ₪25.10) — the TypeScript port is behaviourally equal to the
  endpoint it replaced

### One manual step remains

**Settings → Pages → Source = "GitHub Actions".** Until that's set, the workflow runs and
uploads but nothing is published.

---

## 8. Known-remaining

- **`fetch_and_load.py` still loses 26% of prices** — it goes through the CSV parser.
  Either port it onto `app/feeds.py` or drop it; the static build has superseded it.
  Nothing deployed depends on it.
- ~~**Promotions land zero rows for Petah Tikva.**~~ **Resolved.** The first CI run
  downloaded `PROMO_FULL_FILE` and found **9,042 promotions** — the badge will populate on
  the next successful deploy. (Local dumps are still from April and have none, so
  `--skip-scrape` builds show zero.)
- ~~**Add KESHET.**~~ **Done.** 2 Petah Tikva branches (ids 20 and 120), ~25,750 prices
  between them. It runs on the Cerberus portal, a different platform, but `app/feeds.py`
  read both its store and price XML with no code change — the only new wrinkle was a `City`
  field of literal `0`, which the existing store-name fallback already covers.
- **The cart icon's licence is unconfirmed.** Supplied as a bare Illustrator export with
  no author or licence metadata. Prices are facts and carry no copyright, but an icon is
  creative work — this is the only asset in a public repo whose redistribution rights
  aren't established. Confirm the source or swap it.
- **The nightly job downloads ~1.5 GB.** Marked with a `ponytail:` comment in
  `build_static.py`. The scraper engines accept a single `store_id`, so this could be
  narrowed to the city's stores if CI time hurts.
- **`compare_basket` in the FastAPI app is still O(stores × items) queries.** Moot for
  the deployed site.
- **The frontend now ranks baskets differently from the endpoint, on purpose.** The
  endpoint sorted purely by total, which puts a branch first for *not stocking* your
  dearest item — with three items it ranked five incomplete baskets above the cheapest
  complete one, and badged an incomplete basket "הזול ביותר". `lib/api.ts` now ranks
  complete baskets first, each group cheapest-first, and the UI greys the partial ones.
  Don't "fix" this back to match the endpoint; two baskets with different contents aren't
  comparable.
- ~~**Search returns the first 20 matches by barcode order.**~~ **Done.** Scored on
  match quality (whole word > word start > mid-word), with the first word of the name
  weighted heaviest — Hebrew grocery names lead with the category — then by branch count
  and brevity. `חלב` now returns milk rather than protein bars.
- ~~**Basket still takes hand-typed barcodes.**~~ **Done.** The basket is now built by
  adding products from search results; the free-text barcode field is gone. It was the
  actual bug behind "comparison doesn't work" — typing a product name into a barcode field
  matched nothing and reported ₪0.00 at every branch, confidently and wrongly.

---

## 9. First deploy: Shufersal changed its store feed (2026-08-01)

The first CI run failed — correctly. `test_static_build.py` caught it:

```
Stores in 'פתח תקווה': 3          (expected ~18)
Price files: 490 scanned, 4 in scope
AssertionError: expected the full Petah Tikva set, got 3
```

Everything before that step passed, including the full scrape, so this was real data, not
infrastructure.

**Cause: Shufersal replaced its store feed format between April and August 2026.**

| | April 2026 | August 2026 |
|---|---|---|
| Root | SAP-namespaced `abap` → `STORES`/`STORE` | `Chain`/`SubChains`/`SubChain`/`Stores`/`Store` |
| City | real names (`פתח תקוה`) | **numeric codes** (`7600`) — 110 distinct, all digits |
| City actually available in | `CITY` | `StoreName` only, usually **abbreviated to `פ"ת`** |
| Price filenames | `PriceFull{chain}-{store}-{datetime}` | `PriceFull{chain}-{subchain}-{store}-{date}-{time}` |

`feeds.py` survived the structural change — it looks tags up case-insensitively and reads
`<StoreId>` from the XML body rather than the filename, so all 420 stores still parsed.
What broke was city resolution: the numeric-code fallback used the store name, and 12 of
the 14 Petah Tikva branches write `פ"ת` rather than `פתח תקווה`. Only the 2 that spell it
out, plus Osher Ad's one branch, matched — exactly the 3 reported.

**Fixed:**
- `cities.CITY_ALIASES` maps a canonical city to the abbreviations the feeds actually use;
  `city_contains` checks them. `canonical_city` also folds Hebrew geresh/gershayim (`״`,
  `׳`) to ASCII quotes so `פ״ת` and `פ"ת` compare equal.
- `cities.store_city_text` centralizes "use the city field unless it's a numeric code" —
  both chains now need it, so it stopped being an Osher Ad quirk.
- Stores in scope now record the **canonical city** rather than a string derived from the
  branch name, which was putting values like `שלי פ"ת גד מכנס` in a `city` field.
- Verified against the real August feed: **14 of 14** Shufersal Petah Tikva stores resolve,
  no false positives, and April's format still works (backwards compatible).
- `test_feeds.py` pins the new shape as a fixture, and `test_pipeline.py` pins the
  abbreviations — including the negative cases (`שלי חיפה`, `אקספרס ת"א`).

**Also corrected:** the "≥ 17 stores" assertion was wrong in kind. Branch counts churn —
Shufersal genuinely went 17 → 14 as stores closed. It's now a floor of 10, which catches a
collapse without failing on normal change.

**Worth internalizing:** two independent silent-data-loss bugs in this project have now
come from a feed changing shape without notice. The lesson isn't "add more assertions on
counts", it's that every join key should come from the document body, never a filename,
and every derived field needs a canonicalization step with a test pinning the real-world
inputs.

---

## 10. Design audit and fixes (2026-08-01)

Ran a design audit against the anti-slop checklist. Structural fingerprint passed — no
gradient hero, no purple, no Inter-everywhere, no 3-up feature grid, no eyebrows, no italic
headers, no emoji icons, no invented metrics, no re-drawn chrome. 2 critical · 4 major ·
4 minor found, all fixed:

| Finding | Fix |
|---|---|
| Side-stripe surfaces (`border-s-[3px]` ×3) | Hairline border + a 8px accent square |
| `--color-card: #ffffff` | `#fbfbf9`, tinted toward the paper |
| 7 one-off `text-[…]` literals, no ramp | `--text-2xs…--text-display-l` in `@theme` |
| No motion tokens | `--ease-out`, `--dur-short`, `--dur-mid` |
| Tabs announced as navigation | `<div>` + `aria-pressed`, no `<nav>`/`aria-current` |
| No footer, no attribution | Colophon: feed provenance, daily cadence, staleness caveat, scope |
| Results/basket had no headings | `h2` on both; `sr-only` where a visible one would be redundant |
| Focus ring colour eased in | `.tx` transitions colour + opacity, never `outline-color` |
| No `overflow-x` guard | `clip` on html and body |
| `×`, `✓`, `+` as pseudo-icons | Words (`הסרה`, `בסל · להסרה`, `הוספה לסל`) |
| Per-card entrance stagger | One entrance on the results group |

**Spacing deliberately not tokenized further** — Tailwind v4's numeric utilities already
*are* a 4pt scale (`--spacing: 0.25rem`). A parallel `--space-*` set would be a second
scale saying the same thing.

Verified after the fixes: 0 contrast failures across both views (search and basket),
0 side-stripes, `aria-pressed` correct, no horizontal scroll and no wrapped clickable
labels at 320/375/414/768, all card entrance delays 0s, no console errors.

**Also:** the masthead line changed from a slogan to a provenance statement — a tool that
republishes someone else's prices is better served explaining where they come from than
having a tagline.
