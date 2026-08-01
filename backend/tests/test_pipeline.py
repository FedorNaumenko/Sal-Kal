"""
Checks for the pipeline's three silent-data-loss bugs. No DB needed.

Run: cd backend && python -m pytest tests/ -q      (or just: python tests/test_pipeline.py)
"""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.cities import canonical_city, city_contains, normalize_store_id
from scripts.fetch_and_load import _prepare_rows, _promo_items, _to_date


def test_store_id_padding_matches():
    """Store files emit '15', price files '015'. Compared raw, store 15 loses every price."""
    assert normalize_store_id("015") == normalize_store_id("15") == "15"
    assert normalize_store_id("001") == normalize_store_id("1") == "1"
    assert normalize_store_id("104") == "104"
    assert normalize_store_id("000") == "0"
    assert normalize_store_id(None) is None
    assert normalize_store_id("nan") is None
    assert normalize_store_id("  ") is None


def test_petah_tikva_spellings_collapse_to_one_city():
    """All four spellings in the real Shufersal store file are the same city."""
    spellings = ["פתח תקווה", "פתח תקוה", "פתח-תקווה", "פתח-תקוה", "פתח  תקווה"]
    assert len({canonical_city(s) for s in spellings}) == 1

    # ...and each is findable by a query using any of the others.
    for stored in spellings:
        for queried in spellings:
            assert city_contains(stored, queried), f"{stored!r} not found by {queried!r}"


def test_osher_ad_store_name_still_matches_city():
    """Both chains publish numeric city codes, so matching falls back to the store name."""
    assert city_contains("פתח תקווה - סגולה", "פתח תקווה")
    assert city_contains("פתח תקוה סגולה", "פתח-תקווה")
    assert not city_contains("תל אביב", "פתח תקווה")
    assert not city_contains(None, "פתח תקווה")


def test_abbreviated_city_in_store_name_matches():
    """
    12 of Shufersal's 14 Petah Tikva branches abbreviate it in the store name. Missing
    these dropped coverage to 3 stores.
    """
    for name in ('שלי פ"ת- גד מכנס', 'יש פ"ת- רוטשילד', 'אקספרס פ"ת- קק"ל',
                 'BE  מדיקל-בלינסון פ"ת', 'שלי פ״ת -העצמאות'):  # last uses gershayim
        assert city_contains(name, "פתח תקווה"), name

    # Other cities' branches must not be swept in.
    for name in ("שלי חיפה- אורן", "שלי באר יעקב", 'אקספרס ת"א- דיזנגוף'):
        assert not city_contains(name, "פתח תקווה"), name


def test_store_city_text_prefers_a_real_city_over_the_store_name():
    from app.cities import store_city_text
    assert store_city_text("פתח תקווה", "שלי משהו") == "פתח תקווה"
    assert store_city_text("7600", 'שלי פ"ת- גד מכנס') == 'שלי פ"ת- גד מכנס'
    assert store_city_text(None, "שם") == "שם"


def test_dedup_keeps_newest_snapshot():
    """
    Osher Ad publishes 3 snapshots/store/day and ~1k prices change between them; the
    parser also appends whole duplicate copies. Real case: barcode 7290009001808 at
    store 028 went 6.90 -> 6.90 -> 4.90 across one day.
    """
    snaps = ["...-20260405-070005.xml", "...-20260405-110501.xml", "...-20260405-140501.xml"]
    prices = ["6.90", "6.90", "4.90"]
    rows = [
        {"file_name": f, "storeid": "028", "itemcode": "7290009001808", "itemprice": p}
        for f, p in zip(snaps, prices)
    ] * 3  # x3 = the parser's append-duplication

    # Shuffled, so passing can't depend on input order.
    df = pd.DataFrame(rows[::-1])
    out = _prepare_rows(df, {}, ["storeid", "itemcode"])

    assert len(out) == 1
    assert out.iloc[0]["itemprice"] == "4.90"


def test_block_headers_fill_down():
    """The parser writes storeid/file_name only on a block's first row."""
    df = pd.DataFrame([
        {"file_name": "f-20260405-080000.xml", "storeid": "010", "itemcode": "A", "itemprice": "1"},
        {"file_name": None, "storeid": None, "itemcode": "B", "itemprice": "2"},
        {"file_name": None, "storeid": None, "itemcode": "C", "itemprice": "3"},
    ])
    out = _prepare_rows(df, {}, ["storeid", "itemcode"])
    assert len(out) == 3
    assert set(out["storeid"]) == {"010"}


def test_promo_items_shufersal_shape():
    """Discount lives on the promo row; items are a bare list under 'item'."""
    row = {
        "discountedprice": "27.00",
        "minqty": "3.000",
        "promotionitems": "{'item': [{'itemcode': '7290115200881'}, {'itemcode': '7290118420477'}]}",
    }
    items = _promo_items(row)
    assert [i["barcode"] for i in items] == ["7290115200881", "7290118420477"]
    assert all(i["promo_price"] == 27.0 and i["min_qty"] == 3 for i in items)


def test_promo_items_single_item_is_not_a_list():
    """XML-to-dict collapses one child to a dict — the classic way to lose a row."""
    row = {"discountedprice": "20.00", "promotionitems": "{'item': {'itemcode': '7290013625403'}}"}
    items = _promo_items(row)
    assert len(items) == 1 and items[0]["barcode"] == "7290013625403"


def test_promo_items_osher_ad_nested_shape():
    """Discount is per item, nested two levels deeper, with NO_BODY as the null."""
    row = {
        "groups": (
            "{'group': {'groupid': '1', 'discounttype': 'NO_BODY', 'promotionitems': "
            "{'promotionitem': [{'itemcode': '7290000572819', 'minqty': '2', "
            "'discountrate': 'NO_BODY', 'discountedprice': '32.00'}]}}}"
        ),
    }
    items = _promo_items(row)
    assert len(items) == 1
    assert items[0] == {"barcode": "7290000572819", "promo_price": 32.0, "min_qty": 2}


def test_promo_items_tolerates_junk():
    assert _promo_items({"promotionitems": "NO_BODY"}) == []
    assert _promo_items({"promotionitems": "not a dict at all"}) == []
    assert _promo_items({}) == []


def test_dates_parse_in_both_chain_formats():
    assert str(_to_date("2026-04-05")) == "2026-04-05"
    assert str(_to_date("2026-04-08T23:59:00.000")) == "2026-04-08"
    assert _to_date("NO_BODY") is None
    assert _to_date(None) is None


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"ok  {name}")
    print("\nall checks passed")
