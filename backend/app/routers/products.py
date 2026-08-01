"""
Product search and price comparison endpoints.
"""

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.cities import canonical_city
from app.database import get_db
from app.models import Chain, Price, Product, Promotion, Store

router = APIRouter()


# ── response schemas ──────────────────────────────────────────────────────────

class PriceEntry(BaseModel):
    store_id: int
    store_name: str | None
    chain_name: str
    city: str | None
    price: float
    promo_price: float | None
    promo_description: str | None

    model_config = {"from_attributes": True}


class ProductSearchResult(BaseModel):
    id: int
    barcode: str
    name: str | None
    manufacturer: str | None
    unit_qty: float | None
    unit_measure: str | None
    prices: list[PriceEntry]


class BasketItem(BaseModel):
    barcode: str
    quantity: int = 1


class BasketStoreTotal(BaseModel):
    store_id: int
    store_name: str | None
    chain_name: str
    city: str | None
    total: float
    items_found: int
    items_missing: list[str]


# ── endpoints ─────────────────────────────────────────────────────────────────

@router.get("/search", response_model=list[ProductSearchResult])
def search_products(
    q: str = Query(..., min_length=2, description="Product name or barcode"),
    city: str = Query("פתח תקווה", description="Filter by city"),
    db: Session = Depends(get_db),
):
    """Search products by name or barcode and return prices across all stores in the city."""
    # Find matching products
    stmt = select(Product).where(
        Product.name.ilike(f"%{q}%") | (Product.barcode == q)
    ).limit(20)
    products = db.scalars(stmt).all()

    results = []
    for product in products:
        prices = _get_product_prices(db, product.id, city)
        results.append(
            ProductSearchResult(
                id=product.id,
                barcode=product.barcode,
                name=product.name,
                manufacturer=product.manufacturer,
                unit_qty=float(product.unit_qty) if product.unit_qty else None,
                unit_measure=product.unit_measure,
                prices=prices,
            )
        )
    return results


@router.get("/{barcode}", response_model=ProductSearchResult)
def get_product(
    barcode: str,
    city: str = Query("פתח תקווה"),
    db: Session = Depends(get_db),
):
    """Get a single product with all store prices."""
    product = db.scalars(select(Product).where(Product.barcode == barcode)).first()
    if not product:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Product not found")

    prices = _get_product_prices(db, product.id, city)
    return ProductSearchResult(
        id=product.id,
        barcode=product.barcode,
        name=product.name,
        manufacturer=product.manufacturer,
        unit_qty=float(product.unit_qty) if product.unit_qty else None,
        unit_measure=product.unit_measure,
        prices=prices,
    )


@router.post("/basket", response_model=list[BasketStoreTotal])
def compare_basket(
    items: list[BasketItem],
    city: str = Query("פתח תקווה"),
    db: Session = Depends(get_db),
):
    """
    Compare total basket cost across all stores in the city.
    Returns one row per store, sorted by total ascending.
    Missing products are noted but don't disqualify a store.
    """
    barcodes = [item.barcode for item in items]
    qty_map = {item.barcode: item.quantity for item in items}

    # All stores in city
    stores = (
        db.scalars(
            select(Store)
            .join(Chain)
            .where(Store.city.ilike(f"%{canonical_city(city)}%"), Store.is_active == True)
        )
        .all()
    )

    store_totals = []
    for store in stores:
        total = 0.0
        missing = []
        for barcode in barcodes:
            product = db.scalars(select(Product).where(Product.barcode == barcode)).first()
            if not product:
                missing.append(barcode)
                continue

            # Use promo price if available and cheaper
            price_row = db.scalars(
                select(Price).where(
                    Price.product_id == product.id,
                    Price.store_id == store.id,
                )
            ).first()

            promo_row = db.scalars(
                select(Promotion).where(
                    Promotion.product_id == product.id,
                    Promotion.store_id == store.id,
                )
            ).first()

            if price_row is None:
                missing.append(barcode)
                continue

            effective_price = float(price_row.price)
            if promo_row and promo_row.promo_price:
                effective_price = min(effective_price, float(promo_row.promo_price))

            total += effective_price * qty_map[barcode]

        store_totals.append(
            BasketStoreTotal(
                store_id=store.id,
                store_name=store.name,
                chain_name=store.chain.name,
                city=store.city,
                total=round(total, 2),
                items_found=len(barcodes) - len(missing),
                items_missing=missing,
            )
        )

    store_totals.sort(key=lambda s: s.total)
    return store_totals


# ── internal helpers ──────────────────────────────────────────────────────────

def _get_product_prices(db: Session, product_id: int, city: str) -> list[PriceEntry]:
    rows = (
        db.execute(
            select(Price, Store, Chain)
            .join(Store, Price.store_id == Store.id)
            .join(Chain, Store.chain_id == Chain.id)
            .where(
                Price.product_id == product_id,
                # Store.city is canonical on disk; canonicalize the query to match.
                Store.city.ilike(f"%{canonical_city(city)}%"),
                Store.is_active == True,
            )
            .order_by(Price.price)
        )
        .all()
    )

    entries = []
    for price_row, store, chain in rows:
        promo = db.scalars(
            select(Promotion).where(
                Promotion.product_id == product_id,
                Promotion.store_id == store.id,
            )
        ).first()

        entries.append(
            PriceEntry(
                store_id=store.id,
                store_name=store.name,
                chain_name=chain.name,
                city=store.city,
                price=float(price_row.price),
                promo_price=float(promo.promo_price) if promo and promo.promo_price else None,
                promo_description=promo.description if promo else None,
            )
        )
    return entries
