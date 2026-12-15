import asyncio
import logging as log
from datetime import UTC, datetime

import httpx
from sqlalchemy.dialects.postgresql import insert

from database import AsyncSessionLocal, Base, engine
from models import Item, PriceHistory

log.basicConfig(level=log.INFO)

logger = log.getLogger(__name__)

URL = "https://api.skinport.com/v1/items"
PARAMS = {"app_id": 730, "currency": "PLN", "tradable": True}
HEADERS = {"Accept-Encoding": "br"}
# REFRESH_INTERVAL_SECONDS = 300
# RAW_INTERVAL = int(os.getenv("SYNC_INTERVAL_SECONDS", "300"))
# SYNC_INTERVAL_SECONDS = max(300, RAW_INTERVAL)


async def fetch_items() -> list[dict]:
    async with httpx.AsyncClient(headers=HEADERS, timeout=30.0) as client:
        response = await client.get(URL, params=PARAMS)

        response.raise_for_status()

        print("status:", response.status_code)
        print("url:", response.url)
        print("content-encoding:", response.headers.get("content-encoding"))
        print("czas:", response.elapsed)

        return response.json()


async def save_items_to_db(raw_items: list[dict]) -> None:
    if not raw_items:
        return

    unique_items: dict[tuple[str, str | None], dict] = {}

    for skin in raw_items:
        hash_name = skin.get("market_hash_name")
        if not hash_name:
            continue

        version = skin.get("version")

        raw_min = skin.get("min_price")
        raw_max = skin.get("max_price")
        min_price = (
            raw_min
            if raw_min is not None
            else (raw_max if raw_max is not None else 0.0)
        )
        max_price = (
            raw_max
            if raw_max is not None
            else (raw_min if raw_min is not None else 0.0)
        )

        # Konwersja Unix timestamp ze Skinportu na obiekt datetime
        created_ts = skin.get("created_at")
        updated_ts = skin.get("updated_at")

        unique_items[(hash_name, version)] = {
            "market_hash_name": hash_name,
            "version": version,
            "currency": skin.get("currency", "PLN"),
            "suggested_price": skin.get("suggested_price"),
            "min_price": min_price,
            "max_price": max_price,
            "mean_price": skin.get("mean_price"),
            "median_price": skin.get("median_price"),
            "quantity": skin.get("quantity", 0),
            "item_page": skin.get("item_page"),
            "market_page": skin.get("market_page"),
            "image_url": f"https://api.steamapis.com/image/item/730/{hash_name}",
            "source_created_at": datetime.fromtimestamp(created_ts, tz=UTC)
            if created_ts
            else None,
            "source_updated_at": datetime.fromtimestamp(updated_ts, tz=UTC)
            if updated_ts
            else None,
        }

    rows = list(unique_items.values())

    async with AsyncSessionLocal() as session:
        chunk_size = 1000
        for i in range(0, len(rows), chunk_size):
            chunk = rows[i : i + chunk_size]

            # 1. Aktualizujemy główny katalog items i odbieramy zaktualizowane wiersze
            stmt = insert(Item).values(chunk)
            stmt = stmt.on_conflict_do_update(
                constraint="uq_item_name_version",
                set_={
                    "currency": stmt.excluded.currency,
                    "suggested_price": stmt.excluded.suggested_price,
                    "min_price": stmt.excluded.min_price,
                    "max_price": stmt.excluded.max_price,
                    "mean_price": stmt.excluded.mean_price,
                    "median_price": stmt.excluded.median_price,
                    "quantity": stmt.excluded.quantity,
                    "item_page": stmt.excluded.item_page,
                    "market_page": stmt.excluded.market_page,
                    "source_updated_at": stmt.excluded.source_updated_at,
                },
            ).returning(
                Item.id,
                Item.min_price,
                Item.max_price,
                Item.suggested_price,
                Item.mean_price,
                Item.quantity,
            )

            result = await session.execute(stmt)
            upserted_rows = result.all()

            # 2. Budujemy paczkę wpisów do historii cen (tylko dla dostępnych skinów)
            history_rows = [
                {
                    "item_id": row.id,
                    "min_price": row.min_price,
                    "max_price": row.max_price,
                    "suggested_price": row.suggested_price,
                    "mean_price": row.mean_price,
                }
                for row in upserted_rows
                if row.quantity > 0
            ]

            if history_rows:
                await session.execute(insert(PriceHistory).values(history_rows))

        # 3. Zatwierdzamy całą transakcję (zarówno items, jak i price_history)
        await session.commit()


async def sync_loop() -> None:
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        print("[Sync] Rozpoczynam pobieranie danych ze Skinport...")
        items = await fetch_items()
        print(f"[Sync] Sukces! Pobrano {len(items)} przedmiotów.")

        await save_items_to_db(items)
        print("[Sync] Zapis do bazy zakończony sukcesem!")

    except httpx.HTTPStatusError as e:
        print(f"[Sync] Błąd HTTP ze Skinport: {e.response.status_code}")
    except Exception as e:
        logger.exception(f"[Sync] Nieoczekiwany błąd podczas synchronizacji: {e}")  # noqa TRY401
    finally:
        # 3. Czysto zamyka pulę połączeń z bazą po zakończeniu skryptu
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(sync_loop())


# @asynccontextmanager
# async def lifespan(app):
#     # tworzenie tabeli jeśli jeszcze nie istnieje
#     async with engine.begin() as conn:
#         await conn.run_sync(Base.metadata.create_all)
#
#     sync_task = asyncio.create_task(sync_loop())
#     print("[Lifespan] Zadanie synchronizacji w tle zostało uruchomione.")
#
#     yield
#
#     sync_task.cancel()
#     print("[Lifespan] Zatrzymano zadanie synchronizacji w tle.")
