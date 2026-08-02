"""
Assertions on the generated data.json — the file the deployed site actually runs on.

This is Phase 2(B) from PLAN.md. It needs `frontend/public/data.json` to exist, and skips
cleanly if it doesn't, so a fresh checkout isn't a failure:

    cd backend
    python -m scripts.build_static --skip-scrape
    python -m pytest tests/ -q          (or: python tests/test_static_build.py)
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import feeds
from app.cities import canonical_city

BACKEND = Path(__file__).resolve().parent.parent
DATA = BACKEND.parent / "frontend" / "public" / "data.json"
DUMPS = BACKEND / "dumps"

CITY = "פתח תקווה"


def _data():
    if not DATA.exists():
        print(f"skip: {DATA} not generated")
        return None
    return json.loads(DATA.read_text(encoding="utf-8"))


def test_every_store_has_prices():
    """
    A store in the file with no prices is the signature of the two bugs Phase 1 fixed:
    the store-id padding mismatch and the city-spelling split.
    """
    d = _data()
    if d is None:
        return
    counts = {i: 0 for i in range(len(d["stores"]))}
    for product in d["products"]:
        for entry in product["p"]:
            counts[entry[0]] += 1

    empty = [d["stores"][i]["name"] for i, n in counts.items() if n == 0]
    assert not empty, f"stores with zero prices: {empty}"

    # A floor, not an expected count — branches open and close (Shufersal went 17 -> 14
    # between April and August 2026). This catches a collapse, which is what a feed-format
    # change looks like: a City field that turned into numeric codes took it to 3.
    assert len(d["stores"]) >= 10, (
        f"only {len(d['stores'])} stores in scope — expected ~15. A chain probably changed "
        f"its store feed; check how the city is being resolved."
    )


def test_rothschild_store_is_present_and_priced():
    """
    'יש פ"ת- רוטשילד' is store 15 — a 1-2 digit id, so it was the store the zero-pad
    mismatch silently emptied. It must be here with real prices.
    """
    d = _data()
    if d is None:
        return
    matches = [i for i, s in enumerate(d["stores"]) if s["name"] and "רוטשילד" in s["name"]]
    assert matches, "the Rothschild store is missing entirely"

    # The invariant is "this 2-digit store has real prices". A low bound rather than a
    # tight one, so branch-size changes don't fail it.
    priced = sum(1 for p in d["products"] for e in p["p"] if e[0] in matches)
    assert priced > 100, f"Rothschild store has only {priced} prices"


def test_all_cities_are_canonical_and_one_place():
    """
    Every stored city must already be canonical — the frontend does a plain string
    compare and can't be expected to know 'פתח תקוה' == 'פתח-תקווה'.
    """
    d = _data()
    if d is None:
        return
    needle = canonical_city(CITY)
    for store in d["stores"]:
        city = store["city"]
        assert city == canonical_city(city), f"{city!r} is not canonical"
        assert needle in city, f"{city!r} is not in {CITY}"


def test_newest_snapshot_price_wins():
    """
    Osher Ad publishes three snapshots per store per day and prices genuinely move
    between them. Find a barcode that changed and assert the file carries the last value,
    not the morning one. Derived from the dumps rather than hardcoded so it can't rot.
    """
    d = _data()
    if d is None:
        return
    chains = feeds.chain_dirs(DUMPS, ["OSHER_AD"])
    if not chains:
        print("skip: no Osher Ad dumps")
        return

    # Snapshots of one in-scope store, oldest first.
    by_store: dict[str, list] = {}
    for path in feeds.feed_files(chains[0][1], "pricefull"):
        store_id, items = feeds.read_prices(path)
        by_store.setdefault(store_id, []).append({i["barcode"]: i["price"] for i in items})

    store_names = {s["name"] for s in d["stores"]}
    changed = None
    for snapshots in by_store.values():
        if len(snapshots) < 2:
            continue
        first, last = snapshots[0], snapshots[-1]
        for barcode, price in last.items():
            if barcode in first and first[barcode] != price:
                changed = (barcode, first[barcode], price)
                break
        if changed:
            break

    if not changed:
        print("skip: no price changed between snapshots in this dump")
        return

    barcode, old, new = changed
    product = next((p for p in d["products"] if p["b"] == barcode), None)
    if product is None:
        print(f"skip: {barcode} is not in a store in scope ({len(store_names)} stores)")
        return

    prices = {e[1] for e in product["p"]}
    assert new in prices or old not in prices, (
        f"{barcode}: file has {prices}, expected the newest snapshot {new}, not {old}"
    )


def test_shape_is_what_the_frontend_expects():
    d = _data()
    if d is None:
        return
    assert set(d) >= {"generated_at", "city", "stores", "products"}
    for store in d["stores"]:
        assert set(store) == {"chain_name", "name", "city", "address"}
        assert store["chain_name"]

    for product in d["products"][:2000]:
        assert product["b"] and product["p"], product
        for entry in product["p"]:
            assert len(entry) in (2, 4), entry
            assert 0 <= entry[0] < len(d["stores"])
            assert isinstance(entry[1], (int, float)) and entry[1] > 0
            if len(entry) == 4:
                assert entry[2] < entry[1], f"promo not cheaper: {entry}"
        # cheapest effective price first — the UI labels p[0] "הכי זול"
        effective = [e[2] if len(e) > 2 else e[1] for e in product["p"]]
        assert effective == sorted(effective), product


def test_branch_with_no_prices_is_dropped_and_indices_stay_correct():
    """
    A branch that published no prices today is pruned from the output, and the survivors
    are renumbered. The renumbering is the risky part: get it wrong and prices are silently
    attributed to the wrong shop. Two branches, only one with a price file, distinct prices.
    """
    import tempfile
    from scripts.build_static import build

    root = Path(tempfile.mkdtemp())
    chain = root / "Shufersal"
    chain.mkdir()

    (chain / "Stores7290-000-20260801.xml").write_text(
        """<Root><SubChains><SubChain><Stores>
             <Store><StoreID>001</StoreID><StoreName>פתח תקווה ראשון</StoreName><City>0</City></Store>
             <Store><StoreID>002</StoreID><StoreName>פתח תקווה שני</StoreName><City>0</City></Store>
           </Stores></SubChain></SubChains></Root>""",
        encoding="utf-8",
    )
    # Only branch 002 publishes prices.
    (chain / "PriceFull7290-002-202608010300.xml").write_text(
        """<Root><StoreId>002</StoreId><Items>
             <Item><ItemCode>111</ItemCode><ItemName>מוצר</ItemName><ItemPrice>7.50</ItemPrice></Item>
           </Items></Root>""",
        encoding="utf-8",
    )

    data = build(root, ["SHUFERSAL"], "פתח תקווה")

    assert len(data["stores"]) == 1, [s["name"] for s in data["stores"]]
    assert data["stores"][0]["name"] == "פתח תקווה שני", "the priced branch must be the survivor"
    entries = data["products"][0]["p"]
    assert entries == [[0, 7.5]], entries  # renumbered to 0, price intact


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"ok  {name}")
    print("\nall checks passed")
