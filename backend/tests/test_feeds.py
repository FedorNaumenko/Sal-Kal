"""
Unit tests for app/feeds.py — the module that decides what the deployed site contains.

These run against small inline XML fixtures rather than the real dumps, so they fail if a
chain's shape stops being handled, instead of quietly producing a smaller data.json.
`test_static_build.py` checks the output; this checks the parsing.

Run: cd backend && python tests/test_feeds.py     (or python -m pytest tests/ -q)
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import feeds

# ── fixtures: the two chains' real shapes, trimmed ────────────────────────────

SHUFERSAL_PRICES = """<?xml version="1.0" encoding="utf-8"?>
<root>
  <ChainId>7290027600007</ChainId>
  <StoreId>104</StoreId>
  <Items>
    <Item>
      <ItemCode>18000701223</ItemCode>
      <ItemName>תערובת לעוגת שוקולד425גר</ItemName>
      <ManufacturerName>ג'נרל מילס</ManufacturerName>
      <UnitQty>גרמים</UnitQty>
      <Quantity>425.00</Quantity>
      <UnitOfMeasure>100 גרם</UnitOfMeasure>
      <ItemPrice>22.90</ItemPrice>
    </Item>
    <Item>
      <ItemCode>11210000094</ItemCode>
      <ItemName>רוטב טבסקו 60 מ"ל</ItemName>
      <ItemPrice>0.00</ItemPrice>
    </Item>
    <Item>
      <ItemCode>99999999999</ItemCode>
      <ItemName>no price at all</ItemName>
    </Item>
  </Items>
</root>
"""

# Note StoreID and ManufactureName — different case and spelling from Shufersal.
OSHER_AD_PRICES = """<?xml version="1.0" encoding="utf-8"?>
<Root>
  <ChainID>7290103152017</ChainID>
  <StoreID>010</StoreID>
  <Items>
    <Item>
      <ItemCode>7290009001808</ItemCode>
      <ItemName>מוצר לדוגמה</ItemName>
      <ManufactureName>יצרן</ManufactureName>
      <Quantity>1000.00</Quantity>
      <UnitQty>גרמים</UnitQty>
      <ItemPrice>4.90</ItemPrice>
    </Item>
  </Items>
</Root>
"""

# Shufersal wraps its store list in SAP's abap namespace, so tags arrive as
# '{http://www.sap.com/abapxml}STORE' unless namespaces are stripped.
SHUFERSAL_STORES = """<?xml version="1.0" encoding="utf-8"?>
<asx:abap xmlns:asx="http://www.sap.com/abapxml" version="1.0">
  <asx:values>
    <STORES>
      <STORE>
        <STOREID>15</STOREID>
        <STORENAME>יש פ"ת- רוטשילד</STORENAME>
        <ADDRESS>רוטשילד 79</ADDRESS>
        <CITY>פתח-תקוה</CITY>
      </STORE>
      <STORE>
        <STOREID>104</STOREID>
        <STORENAME>שלי פ"ת- גד מכנס</STORENAME>
        <CITY>פתח תקווה</CITY>
      </STORE>
    </STORES>
  </asx:values>
</asx:abap>
"""

# City is a numeric code here; the city name lives in StoreName.
OSHER_AD_STORES = """<?xml version="1.0" encoding="utf-8"?>
<Root>
  <SubChains><SubChain><Stores>
    <Store>
      <StoreID>010</StoreID>
      <StoreName>פתח תקווה - סגולה</StoreName>
      <Address>בן ציון גליס 30</Address>
      <City>7900</City>
    </Store>
  </Stores></SubChain></SubChains>
</Root>
"""

# As of 2026-08-01 Shufersal replaced the SAP-namespaced STORES/STORE format above with
# this one — nested under SubChains, numeric <City> codes, and the city only present in
# <StoreName>, usually abbreviated to פ"ת. That change silently cut Petah Tikva coverage
# from 18 stores to 3 before it was caught.
SHUFERSAL_STORES_2026_08 = """<?xml version="1.0" encoding="utf-8"?>
<Chain>
  <ChainID>7290027600007</ChainID>
  <ChainName>שופרסל</ChainName>
  <SubChains>
    <SubChain>
      <SubChainID>002</SubChainID>
      <Stores>
        <Store>
          <StoreID>104</StoreID>
          <StoreName>שלי פ"ת- גד מכנס</StoreName>
          <Address>רוטשילד 180</Address>
          <City>7600</City>
        </Store>
        <Store>
          <StoreID>999</StoreID>
          <StoreName>שלי חיפה- אורן</StoreName>
          <City>4000</City>
        </Store>
      </Stores>
    </SubChain>
    <SubChain>
      <SubChainID>007</SubChainID>
      <Stores>
        <Store>
          <StoreID>178</StoreID>
          <StoreName>BE סגולה פתח תקווה</StoreName>
          <City>7600</City>
        </Store>
      </Stores>
    </SubChain>
  </SubChains>
</Chain>
"""

SHUFERSAL_PROMO = """<?xml version="1.0" encoding="utf-8"?>
<root>
  <StoreId>080</StoreId>
  <Promotions>
    <Promotion>
      <PromotionId>4441171</PromotionId>
      <PromotionDescription>3ב20 אורז פרסי 1 ק"ג</PromotionDescription>
      <PromotionStartDate>2026-04-05</PromotionStartDate>
      <PromotionEndDate>2026-04-08</PromotionEndDate>
      <MinQty>3.000</MinQty>
      <DiscountedPrice>20.00</DiscountedPrice>
      <PromotionItems>
        <Item><ItemCode>7290115200881</ItemCode></Item>
        <Item><ItemCode>7290118420477</ItemCode></Item>
      </PromotionItems>
    </Promotion>
  </Promotions>
</root>
"""

# Discount is per item, two levels deeper, with NO_BODY standing in for null.
OSHER_AD_PROMO = """<?xml version="1.0" encoding="utf-8"?>
<Root>
  <StoreID>001</StoreID>
  <Promotions>
    <Promotion>
      <PromotionId>0001108256</PromotionId>
      <PromotionDescription>טחינה 1 קג 2 ב 32</PromotionDescription>
      <PromotionStartDateTime>2026-04-05T00:00:00.000</PromotionStartDateTime>
      <PromotionEndDateTime>2026-04-08T23:59:00.000</PromotionEndDateTime>
      <Groups><Group>
        <GroupId>1</GroupId>
        <DiscountType>NO_BODY</DiscountType>
        <PromotionItems>
          <PromotionItem>
            <ItemCode>7290000572819</ItemCode>
            <MinQty>2</MinQty>
            <DiscountRate>NO_BODY</DiscountRate>
            <DiscountedPrice>32.00</DiscountedPrice>
          </PromotionItem>
        </PromotionItems>
      </Group></Groups>
    </Promotion>
  </Promotions>
</Root>
"""


def _write(name: str, body: str) -> Path:
    path = Path(tempfile.mkdtemp()) / name
    path.write_text(body, encoding="utf-8")
    return path


# ── prices ────────────────────────────────────────────────────────────────────

def test_shufersal_prices():
    store_id, items = feeds.read_prices(_write("PriceFull-a.xml", SHUFERSAL_PRICES))
    assert store_id == "104"

    # The zero-price and no-price items are dropped; only the real one survives.
    assert len(items) == 1, [i["barcode"] for i in items]
    item = items[0]
    assert item["barcode"] == "18000701223"
    assert item["price"] == 22.90
    assert item["manufacturer"] == "ג'נרל מילס"
    # Quantity is the amount, UnitQty its unit — crossing them renders "0 ק\"ג".
    assert item["quantity"] == 425.0
    assert item["unit"] == "גרמים"


def test_osher_ad_prices_despite_different_tag_spelling():
    """StoreID vs StoreId, ManufactureName vs ManufacturerName."""
    store_id, items = feeds.read_prices(_write("PriceFull-b.xml", OSHER_AD_PRICES))
    assert store_id == "010"
    assert len(items) == 1
    assert items[0]["manufacturer"] == "יצרן", "ManufactureName (no 'r') must still map"
    assert items[0]["price"] == 4.90


def test_unreadable_file_is_skipped_not_fatal():
    store_id, items = feeds.read_prices(_write("PriceFull-c.xml", "<root><unclosed>"))
    assert (store_id, items) == (None, [])


# ── stores ────────────────────────────────────────────────────────────────────

def test_shufersal_stores_through_the_sap_namespace():
    stores = feeds.read_stores(_write("Stores-a.xml", SHUFERSAL_STORES))
    assert len(stores) == 2, "namespaced <STORE> elements must be found"
    by_id = {s["store_id"]: s for s in stores}
    assert by_id["15"]["city"] == "פתח-תקוה"
    assert by_id["15"]["address"] == "רוטשילד 79"
    assert by_id["104"]["name"] == 'שלי פ"ת- גד מכנס'
    assert by_id["104"]["address"] is None, "a missing element must be None, not ''"


def test_shufersal_2026_08_subchain_nested_stores():
    """
    The format Shufersal switched to: stores nested under SubChains, numeric City, city
    only in StoreName. Regression guard — this shape cut coverage 18 -> 3 stores.
    """
    stores = feeds.read_stores(_write("Stores-c.xml", SHUFERSAL_STORES_2026_08))
    assert len(stores) == 3, "stores nested two levels under SubChains must be found"

    by_id = {s["store_id"]: s for s in stores}
    assert by_id["104"]["name"] == 'שלי פ"ת- גד מכנס'
    assert by_id["104"]["city"] == "7600", "numeric code is passed through as-is"

    # The abbreviated branch and the spelled-out one must both resolve to the city;
    # the Haifa store must not.
    from app.cities import city_contains, store_city_text
    resolved = {
        sid: city_contains(store_city_text(s["city"], s["name"]), "פתח תקווה")
        for sid, s in by_id.items()
    }
    assert resolved == {"104": True, "178": True, "999": False}, resolved


def test_osher_ad_stores_keep_the_numeric_city():
    """
    feeds.py returns the raw City; build_static substitutes the store name when it's a
    numeric code. Assert the raw value so that fallback stays testable.
    """
    stores = feeds.read_stores(_write("Stores-b.xml", OSHER_AD_STORES))
    assert len(stores) == 1
    assert stores[0]["city"] == "7900" and stores[0]["city"].isdigit()
    assert stores[0]["name"] == "פתח תקווה - סגולה"


# ── promotions ────────────────────────────────────────────────────────────────

def test_shufersal_promo_uses_the_promotion_level_discount():
    store_id, items = feeds.read_promotions(_write("Promo-a.xml", SHUFERSAL_PROMO))
    assert store_id == "080"
    assert [i["barcode"] for i in items] == ["7290115200881", "7290118420477"]
    for item in items:
        assert item["promo_price"] == 20.00, "must inherit the promotion's DiscountedPrice"
        assert item["min_qty"] == 3
        assert item["start_date"] == "2026-04-05"
        assert item["end_date"] == "2026-04-08"


def test_osher_ad_promo_uses_the_item_level_discount():
    store_id, items = feeds.read_promotions(_write("Promo-b.xml", OSHER_AD_PROMO))
    assert store_id == "001"
    assert len(items) == 1
    item = items[0]
    assert item["barcode"] == "7290000572819"
    assert item["promo_price"] == 32.00
    assert item["min_qty"] == 2
    # Datetimes must be truncated to a plain date.
    assert item["start_date"] == "2026-04-05"
    assert item["end_date"] == "2026-04-08"


def test_no_body_is_not_mistaken_for_a_number():
    assert feeds._number("NO_BODY") is None
    assert feeds._number(None) is None
    assert feeds._number("12,50") == 12.5


# ── file discovery ────────────────────────────────────────────────────────────

def test_feed_files_are_chronological_and_prefix_scoped():
    """
    Sorted order is what makes newest-snapshot-wins work, and 'pricefull' must not pick
    up the incremental 'Price' files.
    """
    directory = Path(tempfile.mkdtemp())
    for name in ("PriceFull-x-20260405-140501.xml", "PriceFull-x-20260405-080001.xml",
                 "PriceFull-x-20260405-110501.xml", "Price-x-20260405-090000.xml",
                 "Stores-x.xml", "notes.txt"):
        (directory / name).write_text("<root/>", encoding="utf-8")

    prices = [p.name for p in feeds.feed_files(directory, "pricefull")]
    assert prices == [
        "PriceFull-x-20260405-080001.xml",
        "PriceFull-x-20260405-110501.xml",
        "PriceFull-x-20260405-140501.xml",
    ], prices
    assert [p.name for p in feeds.feed_files(directory, "stores")] == ["Stores-x.xml"]


def test_chain_dirs_maps_underscored_keys_to_folder_names():
    """The scraper names folders after its classes, so OSHER_AD lands in Osherad/."""
    root = Path(tempfile.mkdtemp())
    (root / "Shufersal").mkdir()
    (root / "Osherad").mkdir()
    found = feeds.chain_dirs(root, ["SHUFERSAL", "OSHER_AD", "KESHET"])
    assert [key for key, _ in found] == ["SHUFERSAL", "OSHER_AD"], "KESHET has no folder"
    assert dict(found)["OSHER_AD"].name == "Osherad"


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"ok  {name}")
    print("\nall checks passed")
