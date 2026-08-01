"""
City-name canonicalization.

Israeli chains spell the same city several ways in their published feeds. Petah
Tikva alone appears as פתח תקווה, פתח תקוה, פתח-תקווה and פתח-תקוה across the
Shufersal store file. Left alone, a store loaded under one spelling can never be
found by a query using another.

The rule: canonicalize once at ingest, store the canonical form, and canonicalize
the query too. Both sides must call `canonical_city` — nothing compares raw city
strings.
"""


#: Abbreviations the chains actually use where a city name is expected.
#:
#: Both Shufersal and Osher Ad now publish a numeric code in <City> and leave the real
#: city only in the store name — where it is usually abbreviated. As of 2026-08-01, 12 of
#: Shufersal's 14 Petah Tikva branches are named 'פ"ת' (`שלי פ"ת- גד מכנס`) and only 2
#: spell it out. Keyed by canonical city; add an entry per city as scope widens.
CITY_ALIASES: dict[str, tuple[str, ...]] = {
    "פתח תקוה": ('פ"ת', "פ'ת"),
}


def canonical_city(city: str | None) -> str | None:
    """
    Collapse spelling variants of a Hebrew city name to one comparable form.

    Hyphens become spaces, whitespace collapses, doubled vav (וו) collapses to a single ו
    — that last one is the real variation in the feeds (תקווה/תקוה) — and Hebrew
    geresh/gershayim are folded to ASCII quotes so abbreviations compare equal however
    they were typed.

    >>> {canonical_city(c) for c in ("פתח תקווה", "פתח תקוה", "פתח-תקווה", "פתח-תקוה")}
    {'פתח תקוה'}
    """
    if not city:
        return None
    s = str(city).replace("-", " ").replace("״", '"').replace("׳", "'")
    s = " ".join(s.split())
    while "וו" in s:
        s = s.replace("וו", "ו")
    return s or None


def city_contains(store_city: str | None, city_filter: str | None) -> bool:
    """
    True if a store belongs to the filtered city, comparing canonical forms.

    Substring rather than equality because the chains publish numeric city codes and
    keep the real city in the store name, so callers pass things like
    'פתח תקווה - סגולה' or 'שלי פ"ת- גד מכנס' — the city plus a branch name.

    >>> city_contains('שלי פ"ת- גד מכנס', "פתח תקווה")
    True
    """
    a, b = canonical_city(store_city), canonical_city(city_filter)
    if not a or not b:
        return False
    if b in a:
        return True
    return any(alias in a for alias in CITY_ALIASES.get(b, ()))


def store_city_text(city: str | None, store_name: str | None) -> str | None:
    """
    The text that identifies a store's city.

    Prefers the feed's city field, but both chains now publish a numeric code there and
    put the real city in the store name instead.
    """
    if city and not str(city).strip().isdigit():
        return city
    return store_name


def normalize_store_id(store_id: str | None) -> str | None:
    """
    One comparable form for a chain's store number.

    Store files emit it unpadded ('15'), price files zero-pad to three ('015').
    Compared raw, every 1- and 2-digit store silently loses all of its prices.
    Strip leading zeros so both sides meet.

    >>> normalize_store_id("015") == normalize_store_id("15") == "15"
    True
    """
    if store_id is None:
        return None
    s = str(store_id).strip()
    if not s or s.lower() == "nan":
        return None
    return s.lstrip("0") or "0"
