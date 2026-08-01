from datetime import datetime
from decimal import Decimal
from sqlalchemy import (
    BigInteger, Boolean, Date, DateTime, ForeignKey,
    Integer, Numeric, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class Chain(Base):
    __tablename__ = "chains"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    scraper_key: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)

    stores: Mapped[list["Store"]] = relationship("Store", back_populates="chain")


class Store(Base):
    __tablename__ = "stores"
    __table_args__ = (UniqueConstraint("chain_id", "chain_store_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    chain_id: Mapped[int] = mapped_column(ForeignKey("chains.id"), nullable=False)
    chain_store_id: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str | None] = mapped_column(String(200))
    city: Mapped[str | None] = mapped_column(String(100))
    address: Mapped[str | None] = mapped_column(String(300))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    chain: Mapped["Chain"] = relationship("Chain", back_populates="stores")
    prices: Mapped[list["Price"]] = relationship("Price", back_populates="store")
    promotions: Mapped[list["Promotion"]] = relationship("Promotion", back_populates="store")


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    barcode: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    name: Mapped[str | None] = mapped_column(String(300))
    manufacturer: Mapped[str | None] = mapped_column(String(200))
    unit_qty: Mapped[Decimal | None] = mapped_column(Numeric(10, 3))
    unit_measure: Mapped[str | None] = mapped_column(String(50))

    prices: Mapped[list["Price"]] = relationship("Price", back_populates="product")
    promotions: Mapped[list["Promotion"]] = relationship("Promotion", back_populates="product")


class Price(Base):
    __tablename__ = "prices"
    __table_args__ = (UniqueConstraint("product_id", "store_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), nullable=False)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id"), nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(10, 4))
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    product: Mapped["Product"] = relationship("Product", back_populates="prices")
    store: Mapped["Store"] = relationship("Store", back_populates="prices")


class Promotion(Base):
    __tablename__ = "promotions"
    # One promo per product per store — the loader keeps the cheapest, so the
    # API's "promo price if cheaper" rule is deterministic instead of picking
    # whichever row came back first.
    __table_args__ = (UniqueConstraint("product_id", "store_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), nullable=False)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id"), nullable=False)
    promo_price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    min_qty: Mapped[int | None] = mapped_column(Integer)
    description: Mapped[str | None] = mapped_column(Text)
    start_date: Mapped[datetime | None] = mapped_column(Date)
    end_date: Mapped[datetime | None] = mapped_column(Date)

    product: Mapped["Product"] = relationship("Product", back_populates="promotions")
    store: Mapped["Store"] = relationship("Store", back_populates="promotions")
