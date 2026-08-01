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


def canonical_city(city: str | None) -> str | None:
    """
    Collapse spelling variants of a Hebrew city name to one comparable form.

    Hyphens become spaces, whitespace collapses, and doubled vav (וו) collapses to
    a single ו — that last one is the actual variation in the feeds (תקווה/תקוה).

    >>> {canonical_city(c) for c in ("פתח תקווה", "פתח תקוה", "פתח-תקווה", "פתח-תקוה")}
    {'פתח תקוה'}
    """
    if not city:
        return None
    s = str(city).replace("-", " ")
    s = " ".join(s.split())
    while "וו" in s:
        s = s.replace("וו", "ו")
    return s or None


def city_contains(store_city: str | None, city_filter: str | None) -> bool:
    """
    True if a store belongs to the filtered city, comparing canonical forms.

    Substring rather than equality because Osher Ad's `city` column holds numeric
    codes, so the loader falls back to `storename` — giving values like
    'פתח תקווה - סגולה' that contain the city plus a branch name.
    """
    a, b = canonical_city(store_city), canonical_city(city_filter)
    if not a or not b:
        return False
    return b in a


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
