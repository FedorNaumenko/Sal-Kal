"""
Fetch price data from Israeli supermarkets and load into PostgreSQL.

Usage:
    python -m scripts.fetch_and_load [--scrapers SHUFERSAL OSHER_AD] [--city "פתח תקווה"] [--limit 50]

Steps:
    1. Download store list files for each chain (small, fast)
    2. Parse stores, filter by city, persist to DB
    3. Download PriceFull + PromoFull for matching stores
    4. Parse and upsert products / prices / promotions
"""

import argparse
import ast
import logging
import shutil
import sys
from pathlib import Path

import pandas as pd
from sqlalchemy.dialects.postgresql import insert as pg_insert

# Allow running as `python -m scripts.fetch_and_load` from backend/
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.cities import canonical_city, city_contains, normalize_store_id
from app.database import SessionLocal, engine
from app.models import Base, Chain, Price, Product, Promotion, Store

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

DUMPS_DIR = Path(__file__).resolve().parent.parent / "dumps"
OUTPUTS_DIR = Path(__file__).resolve().parent.parent / "outputs"

CHAINS = {
    "SHUFERSAL": "שופרסל",
    "OSHER_AD": "אושר עד",
    "KESHET": "קשת טעמים",
}


# ── helpers ──────────────────────────────────────────────────────────────────

def ensure_dirs():
    DUMPS_DIR.mkdir(exist_ok=True)
    OUTPUTS_DIR.mkdir(exist_ok=True)


def create_tables():
    Base.metadata.create_all(bind=engine)
    log.info("DB tables ready")


def upsert_chains(db, scraper_keys: list[str]) -> dict[str, int]:
    """Ensure chain rows exist; return {scraper_key: chain_id}."""
    chain_ids = {}
    for key in scraper_keys:
        name = CHAINS.get(key, key)
        existing = db.query(Chain).filter_by(scraper_key=key).first()
        if not existing:
            chain = Chain(name=name, scraper_key=key)
            db.add(chain)
            db.flush()
            chain_ids[key] = chain.id
        else:
            chain_ids[key] = existing.id
    db.commit()
    return chain_ids


# ── scraping ─────────────────────────────────────────────────────────────────

def scrape(scraper_keys: list[str], file_types: list[str] | None = None, limit: int | None = None):
    """Download files using il-supermarket-scraper. start() is blocking in 0.6.x."""
    from il_supermarket_scarper import ScarpingTask
    from il_supermarket_scarper.utils import FileTypesFilters

    types = file_types or FileTypesFilters.all_types()
    log.info("Starting scrape: %s  file types: %s", scraper_keys, types)
    task = ScarpingTask(
        enabled_scrapers=scraper_keys,
        dump_folder_name=str(DUMPS_DIR),
        files_types=types,
        multiprocessing=2,
        lookup_in_db=False,
        limit=limit,
    )
    task.start()
    log.info("Scrape complete")


# ── parsing ───────────────────────────────────────────────────────────────────

def parse(scraper_keys: list[str]) -> list[dict]:
    """Parse downloaded files; return list of result dicts from ConvertingTask."""
    from il_supermarket_parsers import ConvertingTask

    # ConvertingTask APPENDS to its output CSVs. Without this, every run stacks
    # another full copy on top of the last — three runs left 838 MB of CSV holding
    # ~280 MB of data, at 3x the rows.
    if OUTPUTS_DIR.exists():
        shutil.rmtree(OUTPUTS_DIR)
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

    log.info("Parsing files for: %s", scraper_keys)
    task = ConvertingTask(
        data_folder=str(DUMPS_DIR),
        enabled_parsers=scraper_keys,
        output_folder=str(OUTPUTS_DIR),
        multiprocessing=2,
    )
    results = task.start()
    log.info("Parsing complete — %d result(s)", len(results))
    return results


# ── loading ───────────────────────────────────────────────────────────────────

def _unwrap(result: dict) -> dict | None:
    """
    ConvertingTask returns dicts where the actual payload is in result['response']
    as a string representation of a dict. Parse and return the inner dict,
    or None if the result is not useful.
    """
    raw = result.get("response")
    if not raw:
        return None
    try:
        inner = ast.literal_eval(str(raw))
    except Exception:
        return None
    if not inner.get("status") or not inner.get("file_created_path"):
        return None
    if not inner.get("processed_files"):
        return None
    # file_created_path may be relative — make it absolute
    path = Path(inner["file_created_path"])
    if not path.is_absolute():
        path = OUTPUTS_DIR / path.name
    inner["file_created_path"] = str(path)
    return inner


def _normalize_city(city_raw: str | None, storename_raw: str | None = None) -> str | None:
    """
    Canonical city for a store row.

    Osher Ad's `city` column holds numeric codes (874, 3000, ...) rather than names,
    so fall back to `storename`, which does carry the city ('פתח תקווה - סגולה').
    """
    if not city_raw or str(city_raw).strip().lower() == "nan":
        return None
    city = str(city_raw).strip()
    if city.isdigit() and storename_raw and str(storename_raw).strip().lower() != "nan":
        city = str(storename_raw).strip()
    return canonical_city(city)


def load_stores(db, results: list[dict], chain_ids: dict[str, int], city_filter: str | None):
    """Load store data from parsed STORE_FILE CSVs."""
    loaded = 0
    for result in results:
        inner = _unwrap(result)
        if not inner:
            continue
        if "STORE" not in str(inner.get("files_types", "")).upper():
            continue

        chain_key = inner["store_name"].upper()
        chain_id = chain_ids.get(chain_key)
        if chain_id is None:
            log.warning("Unknown chain key from parser: %s", chain_key)
            continue

        df = pd.read_csv(inner["file_created_path"], dtype=str)
        log.info("Store file for %s: %d rows, columns: %s", chain_key, len(df), list(df.columns))

        # Column name normalisation (different parsers use different names)
        col_map = _detect_store_columns(df.columns.tolist())

        for _, row in df.iterrows():
            city = _normalize_city(
                row.get(col_map.get("city", "")) or None,
                row.get(col_map.get("name", "")) or None,
            )
            if city_filter and not city_contains(city, city_filter):
                continue

            chain_store_id = normalize_store_id(row.get(col_map.get("store_id", "")))
            if not chain_store_id:
                continue

            stmt = (
                pg_insert(Store)
                .values(
                    chain_id=chain_id,
                    chain_store_id=chain_store_id,
                    name=str(row.get(col_map.get("name", ""), "") or "").strip() or None,
                    city=city,
                    address=str(row.get(col_map.get("address", ""), "") or "").strip() or None,
                    is_active=True,
                )
                .on_conflict_do_update(
                    index_elements=["chain_id", "chain_store_id"],
                    set_=dict(city=city, is_active=True),
                )
            )
            db.execute(stmt)
            loaded += 1

    db.commit()
    log.info("Loaded/updated %d store rows", loaded)


def _detect_store_columns(columns: list[str]) -> dict[str, str]:
    """Map semantic names to actual CSV column names (case-insensitive fuzzy match)."""
    lower = {c.lower(): c for c in columns}
    mapping = {}
    for semantic, candidates in {
        "store_id": ["storeid", "store_id", "מספר סניף", "subchainid"],
        "name": ["storename", "store_name", "שם סניף", "name"],
        "city": ["city", "עיר", "cityname"],
        "address": ["address", "כתובת", "streetname", "street"],
    }.items():
        for c in candidates:
            if c.lower() in lower:
                mapping[semantic] = lower[c.lower()]
                break
    return mapping


def _store_lookup(db, city_filter: str | None) -> dict[tuple, int]:
    """(chain_id, normalized chain_store_id) -> store.id, restricted to the city."""
    lookup: dict[tuple, int] = {}
    for store in db.query(Store).all():
        if city_filter and not city_contains(store.city, city_filter):
            continue
        lookup[(store.chain_id, normalize_store_id(store.chain_store_id))] = store.id
    return lookup


def _prepare_rows(df: pd.DataFrame, col_map: dict[str, str], key_cols: list[str]) -> pd.DataFrame:
    """
    Fill down block headers, order by snapshot, and reduce to one row per key.

    Two things force this. The parsers library emits `storeid` and `file_name` only on
    the first row of each file block, so they need filling down. And its output holds
    several snapshots of the same product — Osher Ad publishes three per store per day
    and ~1k prices genuinely change between them — plus whole duplicate copies if
    `outputs/` was ever parsed into twice.

    Sorting by `file_name` puts snapshots in chronological order (the timestamp is in
    the name), so `keep="last"` is the newest price rather than whichever row pandas
    happened to see last.
    """
    df = df.copy()  # ffill below would otherwise mutate the caller's frame
    for col in ("storeid", "file_name"):
        if col in df.columns:
            df[col] = df[col].ffill()
    mapped_store = col_map.get("store_id")
    if mapped_store and mapped_store in df.columns:
        df[mapped_store] = df[mapped_store].ffill()

    if "file_name" in df.columns:
        df = df.sort_values("file_name", kind="stable")

    present = [c for c in key_cols if c in df.columns]
    if present:
        before = len(df)
        df = df.drop_duplicates(subset=present, keep="last")
        if len(df) < before:
            log.info("  deduped %d -> %d rows (newest snapshot wins)", before, len(df))
    return df


def load_prices(db, results: list[dict], chain_ids: dict[str, int], city_filter: str | None):
    """Load product prices from parsed PriceFull CSVs."""
    from datetime import datetime

    store_lookup = _store_lookup(db, city_filter)
    if not store_lookup:
        log.warning("No stores found for city filter '%s' — run store load first", city_filter)
        return

    loaded_products = 0
    loaded_prices = 0

    for result in results:
        inner = _unwrap(result)
        if not inner:
            continue
        if "PRICE" not in str(inner.get("files_types", "")).upper():
            continue

        chain_key = inner["store_name"].upper()
        chain_id = chain_ids.get(chain_key)
        if chain_id is None:
            continue

        df = pd.read_csv(inner["file_created_path"], dtype=str)
        log.info("Price file for %s: %d rows, columns: %s", chain_key, len(df), list(df.columns))

        col_map = _detect_price_columns(df.columns.tolist())
        df = _prepare_rows(
            df, col_map,
            [col_map.get("store_id", "storeid"), col_map.get("barcode", "itemcode")],
        )

        now = datetime.utcnow()

        for _, row in df.iterrows():
            chain_store_id = normalize_store_id(row.get(col_map.get("store_id", "")))
            store_id = store_lookup.get((chain_id, chain_store_id))
            if store_id is None:
                continue  # not a Petah Tikva store

            barcode = str(row.get(col_map.get("barcode", ""), "") or "").strip()
            if not barcode:
                continue

            price_val = _to_decimal(row.get(col_map.get("price", ""), None))
            if price_val is None:
                continue

            # Upsert product
            stmt = (
                pg_insert(Product)
                .values(
                    barcode=barcode,
                    name=str(row.get(col_map.get("name", ""), "") or "").strip() or None,
                    manufacturer=str(row.get(col_map.get("manufacturer", ""), "") or "").strip() or None,
                    unit_qty=_to_decimal(row.get(col_map.get("unit_qty", ""), None)),
                    unit_measure=str(row.get(col_map.get("unit_measure", ""), "") or "").strip() or None,
                )
                .on_conflict_do_update(
                    index_elements=["barcode"],
                    set_=dict(
                        name=str(row.get(col_map.get("name", ""), "") or "").strip() or None,
                    ),
                )
                .returning(Product.id)
            )
            product_id = db.execute(stmt).scalar_one()
            loaded_products += 1

            # Upsert price
            stmt = (
                pg_insert(Price)
                .values(
                    product_id=product_id,
                    store_id=store_id,
                    price=price_val,
                    unit_price=_to_decimal(row.get(col_map.get("unit_price", ""), None)),
                    updated_at=now,
                )
                .on_conflict_do_update(
                    index_elements=["product_id", "store_id"],
                    set_=dict(price=price_val, updated_at=now),
                )
            )
            db.execute(stmt)
            loaded_prices += 1

        db.commit()

    log.info("Loaded/updated %d products, %d prices", loaded_products, loaded_prices)


def _detect_price_columns(columns: list[str]) -> dict[str, str]:
    lower = {c.lower(): c for c in columns}
    mapping = {}
    for semantic, candidates in {
        "store_id":      ["storeid", "store_id", "מספר סניף"],
        "barcode":       ["itemcode", "barcode", "ean", "מק\"ט", "ברקוד"],
        "name":          ["itemname", "product_name", "שם פריט", "תיאור"],
        "price":         ["itemprice", "price", "מחיר"],
        "unit_price":    ["unitofmeasureprice", "unit_price", "מחיר ליחידת מידה"],
        "unit_qty":      ["quantity", "unitqty", "unit_qty"],
        "unit_measure":  ["unitofmeasure", "unit_measure", "יחידת מידה"],
        "manufacturer":  ["manufacturername", "manufacturer", "יצרן"],
    }.items():
        for c in candidates:
            if c.lower() in lower:
                mapping[semantic] = lower[c.lower()]
                break
    return mapping


# Osher Ad writes this literal where a value is absent.
_NULLS = ("", "nan", "None", "NO_BODY")


def _to_decimal(val):
    if val is None or str(val).strip() in _NULLS:
        return None
    try:
        return float(str(val).strip().replace(",", "."))
    except ValueError:
        return None


def _to_int(val):
    d = _to_decimal(val)
    return int(d) if d is not None else None


def _to_date(val):
    """Parse '2026-04-05' and '2026-04-05T00:00:00.000' alike."""
    if val is None or str(val).strip() in _NULLS:
        return None
    ts = pd.to_datetime(str(val).strip(), errors="coerce")
    return None if pd.isna(ts) else ts.date()


def _as_list(node):
    """XML-to-dict conversions collapse a single child to a dict; always want a list."""
    if node is None:
        return []
    return node if isinstance(node, list) else [node]


def _promo_items(row) -> list[dict]:
    """
    Flatten one promo row's nested item block to [{barcode, promo_price, min_qty}, ...].

    The two chains nest it differently, and the parsers library hands both over as a
    stringified Python dict:

      Shufersal  promotionitems = {'item': {...}}  |  {'item': [{...}, ...]}
                 — the discount is on the promo row itself, not the item
      Osher Ad   groups = {'group': {'promotionitems': {'promotionitem': {...}}}}
                 — the discount is per item, and 'group' may be a list

    Falls back to the row's own discountedprice/minqty when an item carries none, which
    is what makes the Shufersal shape work.
    """
    row_price = _to_decimal(row.get("discountedprice"))
    row_qty = _to_int(row.get("minqty"))

    raw = row.get("promotionitems")
    if raw is None or str(raw).strip() in _NULLS:
        raw = row.get("groups")
    if raw is None or str(raw).strip() in _NULLS:
        return []
    try:
        node = ast.literal_eval(str(raw))
    except (ValueError, SyntaxError):
        return []
    if not isinstance(node, dict):
        return []

    raw_items: list[dict] = []
    for group in _as_list(node.get("group")):
        if isinstance(group, dict):
            inner = group.get("promotionitems")
            if isinstance(inner, dict):
                raw_items += [i for i in _as_list(inner.get("promotionitem")) if isinstance(i, dict)]
    raw_items += [i for i in _as_list(node.get("item")) if isinstance(i, dict)]

    items = []
    for it in raw_items:
        barcode = str(it.get("itemcode", "")).strip()
        if not barcode or barcode in _NULLS:
            continue
        price = _to_decimal(it.get("discountedprice"))
        items.append({
            "barcode": barcode,
            "promo_price": price if price is not None else row_price,
            "min_qty": _to_int(it.get("minqty")) or row_qty,
        })
    return items


def load_promotions(db, results: list[dict], chain_ids: dict[str, int], city_filter: str | None):
    """
    Load promotions from parsed Promo CSVs.

    Only promos that resolve to a real discounted price are stored — the rest are
    percentage/loyalty deals we can't turn into a comparable number. Where a product
    has several promos at one store, the cheapest wins, so the API's "promo price if
    cheaper" rule is deterministic.
    """
    store_lookup = _store_lookup(db, city_filter)
    if not store_lookup:
        log.warning("No stores for city '%s' — skipping promotions", city_filter)
        return

    product_ids = {p.barcode: p.id for p in db.query(Product).all()}
    if not product_ids:
        log.warning("No products loaded — skipping promotions (run price load first)")
        return

    loaded = skipped_no_product = skipped_no_price = 0

    for result in results:
        inner = _unwrap(result)
        if not inner:
            continue
        if "PROMO" not in str(inner.get("files_types", "")).upper():
            continue

        chain_key = inner["store_name"].upper()
        chain_id = chain_ids.get(chain_key)
        if chain_id is None:
            continue

        df = pd.read_csv(inner["file_created_path"], dtype=str)
        log.info("Promo file for %s: %d rows", chain_key, len(df))
        df = _prepare_rows(df, {}, ["storeid", "promotionid"])

        for _, row in df.iterrows():
            store_id = store_lookup.get((chain_id, normalize_store_id(row.get("storeid"))))
            if store_id is None:
                continue

            description = row.get("promotiondescription")
            description = None if description is None or str(description) in _NULLS else str(description).strip()
            start = _to_date(row.get("promotionstartdate") or row.get("promotionstartdatetime"))
            end = _to_date(row.get("promotionenddate") or row.get("promotionenddatetime"))

            for item in _promo_items(row):
                if item["promo_price"] is None:
                    skipped_no_price += 1
                    continue
                product_id = product_ids.get(item["barcode"])
                if product_id is None:
                    skipped_no_product += 1
                    continue

                stmt = pg_insert(Promotion).values(
                    product_id=product_id,
                    store_id=store_id,
                    promo_price=item["promo_price"],
                    min_qty=item["min_qty"],
                    description=description,
                    start_date=start,
                    end_date=end,
                )
                stmt = stmt.on_conflict_do_update(
                    index_elements=["product_id", "store_id"],
                    set_={
                        "promo_price": stmt.excluded.promo_price,
                        "min_qty": stmt.excluded.min_qty,
                        "description": stmt.excluded.description,
                        "start_date": stmt.excluded.start_date,
                        "end_date": stmt.excluded.end_date,
                    },
                    where=Promotion.promo_price > stmt.excluded.promo_price,
                )
                db.execute(stmt)
                loaded += 1

        db.commit()

    log.info(
        "Loaded %d promotion rows (skipped %d: no matching product, %d: no discounted price)",
        loaded, skipped_no_product, skipped_no_price,
    )


# ── main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Fetch and load Israeli supermarket prices")
    parser.add_argument(
        "--scrapers", nargs="+",
        default=["SHUFERSAL", "OSHER_AD", "KESHET"],
        help="Scraper keys to run (default: SHUFERSAL OSHER_AD KESHET)"
    )
    parser.add_argument(
        "--city", default="פתח תקווה",
        help="Filter stores by city name (default: פתח תקווה)"
    )
    parser.add_argument(
        "--file-types", nargs="+", default=None,
        metavar="TYPE",
        help="File types to download: STORE_FILE PRICE_FULL_FILE PROMO_FULL_FILE etc. (default: all)"
    )
    parser.add_argument(
        "--limit", type=int, default=None,
        help="Limit number of files downloaded per scraper (useful for testing)"
    )
    parser.add_argument(
        "--skip-scrape", action="store_true",
        help="Skip download step and use files already in dumps/"
    )
    args = parser.parse_args()

    ensure_dirs()
    create_tables()

    if not args.skip_scrape:
        scrape(args.scrapers, file_types=args.file_types, limit=args.limit)

    results = parse(args.scrapers)

    db = SessionLocal()
    try:
        chain_ids = upsert_chains(db, args.scrapers)
        load_stores(db, results, chain_ids, args.city)
        load_prices(db, results, chain_ids, args.city)
        load_promotions(db, results, chain_ids, args.city)
    finally:
        db.close()

    log.info("Done.")


if __name__ == "__main__":
    main()
