"""
Generate the single data file the deployed site runs on.

Sal-Kal deploys to GitHub Pages, which serves static files only — there is no API and no
database in the deployed system. This script replaces them: it turns the downloaded XML
feeds into one `data.json` that the frontend fetches once and then searches client-side.

It reads the XML straight from `dumps/` via `app.feeds` rather than going through
`il-supermarket-parsers`, because that library silently drops about a quarter of all
prices. See `app/feeds.py` for the evidence.

Usage:
    python -m scripts.build_static                  # download, then generate
    python -m scripts.build_static --skip-scrape    # generate from dumps/ already on disk

Output shape (short keys — this file ships over the wire):

    {
      "generated_at": "2026-08-01T12:00:00Z",
      "city": "פתח תקווה",
      "stores": [ {"chain_name": ..., "name": ..., "city": ..., "address": ...}, ... ],
      "products": [
        {
          "b": barcode, "n": name, "m": manufacturer, "q": quantity, "u": unit,
          "p": [ [storeIndex, price], [storeIndex, price, promoPrice, promoDesc], ... ]
        }
      ]
    }

A store is referenced by its index into `stores`. A price entry is 2 elements normally and
4 when the product is on promotion, keeping the common case small; null product fields are
omitted rather than written as null, for the same reason. Prices are sorted
cheapest-effective-price first, so the frontend can label `p[0]` "הכי זול" truthfully.
"""

import argparse
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

# Allow running as `python -m scripts.build_static` from backend/
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import feeds
from app.cities import canonical_city, city_contains, normalize_store_id, store_city_text
from scripts.fetch_and_load import CHAINS, DUMPS_DIR, ensure_dirs, scrape

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

DEFAULT_OUT = Path(__file__).resolve().parent.parent.parent / "frontend" / "public" / "data.json"

# The incremental PRICE_FILE / PROMO_FILE feeds are deltas against a full file we don't
# track, so only the FULL variants are useful. Skipping them also keeps the nightly
# download down.
# ponytail: whole-chain download, ~1.5 GB and 20-40 min in CI. The scraper engines accept
# a single `store_id` (regex-matched against the filename), so this could be narrowed to
# just the city's stores if CI time ever actually hurts. Not worth 17 sequential
# authenticated calls and their partial-failure modes today.
FILE_TYPES = ["STORE_FILE", "PRICE_FULL_FILE", "PROMO_FULL_FILE"]


def collect_stores(chains: list[tuple[str, Path]], city_filter: str) -> tuple[list[dict], dict]:
    """
    Build the stores list and a {(chain_key, store_id): index} lookup.

    The index into `stores` is a store's identity in the output — a static build has no
    database ids. Cities are stored canonically so the frontend never has to know that
    'פתח תקווה' and 'פתח-תקוה' are the same place.
    """
    stores: list[dict] = []
    index: dict[tuple[str, str], int] = {}

    for chain_key, directory in chains:
        files = feeds.feed_files(directory, "stores")
        for path in files:
            for row in feeds.read_stores(path):
                if not city_contains(store_city_text(row["city"], row["name"]), city_filter):
                    continue
                store_id = normalize_store_id(row["store_id"])
                if not store_id or (chain_key, store_id) in index:
                    continue
                index[(chain_key, store_id)] = len(stores)
                stores.append({
                    "chain_name": CHAINS.get(chain_key, chain_key),
                    "name": row["name"],
                    # Every store in scope gets the same canonical city. Deriving it from
                    # the store name instead would store things like 'שלי פ"ת גד מכנס'
                    # as a city; the branch is already in `name`.
                    "city": canonical_city(city_filter),
                    "address": row["address"],
                })
        log.info("%s: %d store file(s)", chain_key, len(files))

    log.info("Stores in '%s': %d", city_filter, len(stores))
    return stores, index


def collect_prices(chains: list[tuple[str, Path]], index: dict) -> dict[str, dict]:
    """{barcode: {n, m, q, u, prices: {storeIndex: price}}} for stores in scope."""
    products: dict[str, dict] = {}
    scanned = used = 0

    for chain_key, directory in chains:
        for path in feeds.feed_files(directory, "pricefull"):
            scanned += 1
            store_id, items = feeds.read_prices(path)
            store_index = index.get((chain_key, normalize_store_id(store_id)))
            if store_index is None:
                continue  # not a store in our city
            used += 1
            for item in items:
                product = products.setdefault(item["barcode"], {"prices": {}})
                # Don't let a later file blank a field an earlier one supplied.
                for key, source in (("n", "name"), ("m", "manufacturer"),
                                    ("q", "quantity"), ("u", "unit")):
                    if product.get(key) is None:
                        product[key] = item[source]
                # Files are name-sorted, so a later write is a newer snapshot.
                product["prices"][store_index] = item["price"]

    log.info("Price files: %d scanned, %d in scope", scanned, used)
    log.info("Products with at least one price: %d", len(products))
    return products


def collect_promos(chains: list[tuple[str, Path]], index: dict) -> dict[tuple[str, int], tuple]:
    """{(barcode, storeIndex): (promo_price, description)} — cheapest promo per pair."""
    promos: dict[tuple[str, int], tuple] = {}
    scanned = used = 0

    for chain_key, directory in chains:
        for path in feeds.feed_files(directory, "promo"):
            scanned += 1
            store_id, items = feeds.read_promotions(path)
            store_index = index.get((chain_key, normalize_store_id(store_id)))
            if store_index is None:
                continue
            used += 1
            for item in items:
                if item["promo_price"] is None or item["promo_price"] <= 0:
                    continue
                key = (item["barcode"], store_index)
                existing = promos.get(key)
                if existing is None or item["promo_price"] < existing[0]:
                    promos[key] = (item["promo_price"], item["description"])

    log.info("Promo files: %d scanned, %d in scope -> %d promotions", scanned, used, len(promos))
    return promos


def build(dumps_dir: Path, scraper_keys: list[str], city_filter: str) -> dict:
    chains = feeds.chain_dirs(dumps_dir, scraper_keys)
    if not chains:
        raise SystemExit(f"No chain dumps found under {dumps_dir} — run a scrape first.")

    stores, index = collect_stores(chains, city_filter)
    if not stores:
        raise SystemExit(f"No stores matched city '{city_filter}' — nothing to build.")

    raw_products = collect_prices(chains, index)
    if not raw_products:
        raise SystemExit("No prices found for any store in scope — refusing to write an empty file.")
    promos = collect_promos(chains, index)

    # A branch that published no prices today contributes nothing to a comparison — it
    # would read "nothing here" against every basket — and keeping it would also fail the
    # build's own no-empty-store check, so one chain skipping one file would block the
    # whole deploy. Drop those branches and renumber the rest.
    used = {i for data in raw_products.values() for i in data["prices"]}
    dropped = [s["name"] for i, s in enumerate(stores) if i not in used]
    if dropped:
        log.info("Dropped %d branch(es) with no prices today: %s", len(dropped), ", ".join(map(str, dropped)))
    remap = {old: new for new, old in enumerate(i for i in range(len(stores)) if i in used)}
    stores = [s for i, s in enumerate(stores) if i in used]

    products = []
    for barcode, data in raw_products.items():
        entries = []
        for store_index, price in data["prices"].items():
            promo = promos.get((barcode, store_index))
            new_index = remap[store_index]
            if promo and promo[0] < price:
                entries.append([new_index, price, promo[0], promo[1]])
            else:
                entries.append([new_index, price])
        # Cheapest effective price first, so the UI's "הכי זול" on p[0] is honest.
        entries.sort(key=lambda e: e[2] if len(e) > 2 else e[1])

        product = {"b": barcode, "p": entries}
        for key in ("n", "m", "q", "u"):
            if data.get(key) is not None:
                product[key] = data[key]
        products.append(product)

    products.sort(key=lambda p: p["b"])
    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "city": city_filter,
        "stores": stores,
        "products": products,
    }


def main():
    parser = argparse.ArgumentParser(description="Build the static data.json for GitHub Pages")
    parser.add_argument("--scrapers", nargs="+", default=["SHUFERSAL", "OSHER_AD", "KESHET"])
    parser.add_argument("--city", default="פתח תקווה")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--limit", type=int, default=None,
                        help="Cap files downloaded per chain (testing only)")
    parser.add_argument("--skip-scrape", action="store_true",
                        help="Generate from the XML already in dumps/")
    args = parser.parse_args()

    ensure_dirs()
    if not args.skip_scrape:
        scrape(args.scrapers, file_types=FILE_TYPES, limit=args.limit)

    data = build(DUMPS_DIR, args.scrapers, args.city)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    # Default json.dump pads every delimiter with a space — a few hundred KB of nothing
    # on a file this shape.
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    args.out.write_text(text, encoding="utf-8")

    prices = sum(len(p["p"]) for p in data["products"])
    log.info(
        "Wrote %s - %d stores, %d products, %d prices, %.1f MB",
        args.out, len(data["stores"]), len(data["products"]), prices,
        len(text.encode()) / 1e6,
    )


if __name__ == "__main__":
    main()
