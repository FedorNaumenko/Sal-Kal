from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cities import canonical_city
from app.database import get_db
from app.models import Chain, Store

router = APIRouter()


class StoreOut(BaseModel):
    id: int
    chain_name: str
    name: str | None
    city: str | None
    address: str | None

    model_config = {"from_attributes": True}


@router.get("/", response_model=list[StoreOut])
def list_stores(
    city: str = Query("פתח תקווה"),
    db: Session = Depends(get_db),
):
    # Store.city is already canonical (written by the loader), so canonicalize the
    # query too — comparing raw strings hides every store spelled differently.
    rows = db.execute(
        select(Store, Chain)
        .join(Chain, Store.chain_id == Chain.id)
        .where(Store.city.ilike(f"%{canonical_city(city)}%"), Store.is_active == True)
        .order_by(Chain.name, Store.name)
    ).all()

    return [
        StoreOut(
            id=store.id,
            chain_name=chain.name,
            name=store.name,
            city=store.city,
            address=store.address,
        )
        for store, chain in rows
    ]
