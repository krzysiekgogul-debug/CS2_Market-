from sqlalchemy import (
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.sql import func

from database import Base


class Item(Base):
    __tablename__ = "items"

    id = Column(Integer, primary_key=True, index=True)

    # Identyfikacja skina
    market_hash_name = Column(String, index=True, nullable=False)
    version = Column(String, nullable=True)  # np. "Ruby", "Phase 2" lub None
    currency = Column(String, nullable=False, default="PLN")

    # Komplet cen ze Skinportu
    suggested_price = Column(Float, nullable=True)
    min_price = Column(Float, nullable=False, default=0.0)
    max_price = Column(Float, nullable=False, default=0.0)
    mean_price = Column(Float, nullable=True)
    median_price = Column(Float, nullable=True)

    # Dostępność i linki
    quantity = Column(Integer, nullable=False, default=0)
    item_page = Column(String, nullable=True)
    market_page = Column(String, nullable=True)
    image_url = Column(String, nullable=True)

    # Daty ze Skinportu (kiedy Skinport utworzył i zaktualizował rekord)
    source_created_at = Column(DateTime(timezone=True), nullable=True)
    source_updated_at = Column(DateTime(timezone=True), nullable=True)

    # Daty techniczne w Twojej bazie danych
    db_created_at = Column(DateTime(timezone=True), server_default=func.now())
    db_updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint(
            "market_hash_name",
            "version",
            name="uq_item_name_version",
            postgresql_nulls_not_distinct=True,
        ),
    )


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    steam_id = Column(String, unique=True, index=True, nullable=False)
    username = Column(String, nullable=True)
    avatar = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class PriceHistory(Base):
    __tablename__ = "price_history"

    id = Column(Integer, primary_key=True, index=True)
    item_id = Column(
        Integer, ForeignKey("items.id", ondelete="CASCADE"), nullable=False
    )

    min_price = Column(Float, nullable=True)
    max_price = Column(Float, nullable=True)
    suggested_price = Column(Float, nullable=True)
    mean_price = Column(Float, nullable=True)

    recorded_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        Index("ix_price_history_item_recorded", "item_id", "recorded_at"),
    )
