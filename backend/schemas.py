from pydantic import BaseModel, ConfigDict


class SkinResponse(BaseModel):
    id: int
    market_hash_name: str
    version: str | None = None
    currency: str | None = "PLN"
    suggested_price: float | None = None
    min_price: float | None = None
    max_price: float | None = None
    mean_price: float | None = None
    median_price: float | None = None
    quantity: int | None = 0
    item_page: str | None = None
    market_page: str | None = None

    # Kluczowe ustawienie: pozwala Pydanticowi odczytać pola prosto z obiektów SQLAlchemy (models.Item)
    model_config = ConfigDict(from_attributes=True)


class SkinListResponse(BaseModel):
    seed: int
    result: list[SkinResponse]
    has_more: bool
