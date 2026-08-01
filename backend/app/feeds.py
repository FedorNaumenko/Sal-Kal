"""
Read the chains' published XML feeds directly.

**Why not `il-supermarket-parsers`:** it silently drops fields. Verified against the
source XML on 2026-08-01:

- Shufersal store 104's `PriceFull` holds 3,743 `<Item>` elements, every one carrying an
  `<ItemPrice>`. The parsed CSV has a usable price for only 2,755 of them — 26% gone. The
  dropped rows keep `ItemCode` and `ItemName`, so nothing looks wrong downstream.
- The same chain's `Stores` file lists 17 Petah Tikva stores; the CSV yields 16.

A price-comparison app cannot lose a quarter of its prices or a store it never hears
about. The feed format is mandated by Israeli law, stable, and simple enough to read with
the standard library — so that's what this does.

Tag names differ between chains in case and spelling (`StoreId`/`StoreID`,
`ManufacturerName`/`ManufactureName`), and promo items sit at different nesting depths.
Everything here is therefore looked up case-insensitively, and promo items are found by
descendant search rather than a fixed path.

`scripts/fetch_and_load.py` (the local Postgres tool) still goes through the CSV parser
and so still inherits its losses. Only the static build — the deployed path — uses this.
"""

import logging
import xml.etree.ElementTree as ET
from pathlib import Path

log = logging.getLogger(__name__)


def _strip(tag: str) -> str:
    """Drop any XML namespace — Shufersal's Stores file is wrapped in SAP's abap ns."""
    return tag.rsplit("}", 1)[-1].lower()


def _child(elem, *names: str) -> str | None:
    """Text of the first direct child matching any of `names`, case-insensitively."""
    wanted = {n.lower() for n in names}
    for kid in elem:
        if _strip(kid.tag) in wanted:
            text = (kid.text or "").strip()
            return text or None
    return None


def _descendants(elem, *names: str):
    """Every descendant whose tag matches any of `names`, at any depth."""
    wanted = {n.lower() for n in names}
    for kid in elem.iter():
        if _strip(kid.tag) in wanted:
            yield kid


def _container(root, item_names: tuple[str, ...]):
    """The repeating elements of interest, wherever the chain chose to nest them."""
    return list(_descendants(root, *item_names))


def _number(val: str | None) -> float | None:
    if not val:
        return None
    try:
        return float(val.replace(",", "."))
    except ValueError:
        return None


def _parse(path: Path):
    """Parse one feed file, or return None (logged) if it's unreadable."""
    try:
        return ET.parse(path).getroot()
    except (ET.ParseError, OSError) as e:
        log.warning("Skipping unreadable feed %s: %s", path.name, e)
        return None


# ── file discovery ────────────────────────────────────────────────────────────

def chain_dirs(dumps_dir: Path, scraper_keys: list[str]) -> list[tuple[str, Path]]:
    """
    [(scraper_key, directory)] — the scraper names dump folders after its class, so
    OSHER_AD lands in `Osherad/`. Match by squashing underscores and case.
    """
    found = []
    for key in scraper_keys:
        target = key.replace("_", "").lower()
        for path in sorted(dumps_dir.iterdir()):
            if path.is_dir() and path.name.lower() == target:
                found.append((key, path))
                break
        else:
            log.warning("No dump directory for %s in %s", key, dumps_dir)
    return found


def feed_files(directory: Path, prefix: str) -> list[Path]:
    """
    Matching files, sorted by name.

    The name carries the snapshot timestamp, so sorted order is chronological per store —
    which is what lets callers overwrite as they go and end up with the newest price.
    Osher Ad publishes three snapshots a day and ~1k prices genuinely move between them.
    """
    return sorted(
        (p for p in directory.iterdir()
         if p.is_file() and p.suffix.lower() == ".xml" and p.name.lower().startswith(prefix)),
        key=lambda p: p.name,
    )


# ── readers ───────────────────────────────────────────────────────────────────

def read_stores(path: Path) -> list[dict]:
    root = _parse(path)
    if root is None:
        return []
    stores = []
    for elem in _container(root, ("store",)):
        store_id = _child(elem, "StoreId", "StoreID")
        if not store_id:
            continue
        stores.append({
            "store_id": store_id,
            "name": _child(elem, "StoreName"),
            "city": _child(elem, "City", "CityName"),
            "address": _child(elem, "Address", "StreetName"),
        })
    return stores


def read_prices(path: Path) -> tuple[str | None, list[dict]]:
    """(store_id, items). Items with no positive price are dropped — see build_static."""
    root = _parse(path)
    if root is None:
        return None, []
    store_id = _child(root, "StoreId", "StoreID")
    items = []
    for elem in _container(root, ("item",)):
        barcode = _child(elem, "ItemCode")
        price = _number(_child(elem, "ItemPrice"))
        if not barcode or price is None or price <= 0:
            continue
        items.append({
            "barcode": barcode,
            "name": _child(elem, "ItemName", "ManufacturerItemDescription", "ManufactureItemDescription"),
            "manufacturer": _child(elem, "ManufacturerName", "ManufactureName"),
            # Quantity is the amount (425.00); UnitQty is its unit ("גרמים"). The CSV
            # column mapping had these crossed, which is why quantities read as "0 ק\"ג".
            "quantity": _number(_child(elem, "Quantity")),
            "unit": _child(elem, "UnitQty") or _child(elem, "UnitOfMeasure"),
            "price": price,
        })
    return store_id, items


def read_promotions(path: Path) -> tuple[str | None, list[dict]]:
    """
    (store_id, promo items).

    Shufersal puts the discount on the promotion and lists bare `<Item>` children;
    Osher Ad nests `<PromotionItem>` under `Groups/Group/PromotionItems` and puts the
    discount on each item. Item-level values win, promotion-level fills the gaps.
    """
    root = _parse(path)
    if root is None:
        return None, []
    store_id = _child(root, "StoreId", "StoreID")

    out = []
    for promo in _container(root, ("promotion",)):
        description = _child(promo, "PromotionDescription")
        promo_price = _number(_child(promo, "DiscountedPrice"))
        min_qty = _number(_child(promo, "MinQty"))
        start = _child(promo, "PromotionStartDate", "PromotionStartDateTime")
        end = _child(promo, "PromotionEndDate", "PromotionEndDateTime")

        for item in _descendants(promo, "item", "promotionitem"):
            barcode = _child(item, "ItemCode")
            if not barcode:
                continue
            price = _number(_child(item, "DiscountedPrice"))
            qty = _number(_child(item, "MinQty"))
            out.append({
                "barcode": barcode,
                "promo_price": price if price is not None else promo_price,
                "min_qty": int(qty if qty is not None else min_qty or 0) or None,
                "description": description,
                "start_date": (start or "")[:10] or None,
                "end_date": (end or "")[:10] or None,
            })
    return store_id, out
