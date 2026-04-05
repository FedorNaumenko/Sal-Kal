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
import os
import sys
from pathlib import Path

import pandas as pd
from sqlalchemy.dialects.postgresql import insert as pg_insert

# Allow running as `python -m scripts.fetch_and_load` from backend/
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings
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
    """Return city string. If city is a numeric code (e.g. Osher Ad), fall back to storename."""
    if not city_raw:
        return None
    city = str(city_raw).strip()
    if city.isdigit() and storename_raw:
        # Osher Ad uses numeric city codes — use store name as city proxy
        return str(storename_raw).strip()
    return city


def _city_matches(city: str | None, city_filter: str) -> bool:
    """
    Fuzzy city match to handle Hebrew spelling variants and hyphens.
    e.g. 'פתח תקווה' matches 'פתח תקוה', 'פתח-תקווה', 'פתח-תקוה'
    Strategy: normalize both by collapsing hyphens/spaces and removing trailing ה/ו.
    """
    if not city:
        return False
    def _norm(s: str) -> str:
        s = s.replace("-", " ").strip()
        # collapse whitespace
        s = " ".join(s.split())
        # trim trailing vav/heh variants for spelling tolerance
        return s.rstrip("הו")
    return _norm(city_filter) in _norm(city) or _norm(city) in _norm(city_filter)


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
            if city_filter and not _city_matches(city, city_filter):
                continue

            chain_store_id = str(row.get(col_map.get("store_id", ""), "")).strip()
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


def load_prices(db, results: list[dict], chain_ids: dict[str, int], city_filter: str | None):
    """Load product prices from parsed PriceFull CSVs."""
    from datetime import datetime

    # Build store lookup: (chain_id, chain_store_id) -> store.id
    store_lookup: dict[tuple, int] = {}
    for store in db.query(Store).all():
        if city_filter and not _city_matches(store.city, city_filter):
            continue
        store_lookup[(store.chain_id, store.chain_store_id)] = store.id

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

        # storeid / chainid only appear on the first row of each file block; ffill down
        for fill_col in ("store_id", "barcode"):
            mapped = col_map.get(fill_col)
            if mapped and mapped in df.columns:
                df[mapped] = df[mapped].ffill()

        # Also ffill storeid column directly (it's always 'storeid')
        if "storeid" in df.columns:
            df["storeid"] = df["storeid"].ffill()

        now = datetime.utcnow()

        for _, row in df.iterrows():
            chain_store_id = str(row.get(col_map.get("store_id", ""), "") or "").strip()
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


def _to_decimal(val):
    if val is None or str(val).strip() in ("", "nan", "None"):
        return None
    try:
        return float(str(val).strip().replace(",", "."))
    except ValueError:
        return None


# ── main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Fetch and load Israeli supermarket prices")
    parser.add_argument(
        "--scrapers", nargs="+",
        default=["SHUFERSAL", "OSHER_AD"],
        help="Scraper keys to run (default: SHUFERSAL OSHER_AD)"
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
    finally:
        db.close()

    log.info("Done.")


if __name__ == "__main__":
    main()
