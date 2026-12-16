import os

import pytest
import pytest_asyncio
from dotenv import find_dotenv, load_dotenv
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import search_skins
from database import Base
from models import Item, PriceHistory

load_dotenv(find_dotenv())

TEST_DB_URL = os.getenv("TEST_DB_URL")
if not TEST_DB_URL:
    raise RuntimeError("Brak zmiennej środowiskowej TEST_DB_URL")
# docker compose exec db psql -U cs2user -d cs2market -c "CREATE DATABASE cs2market_test;"
# pip install -r requirements-dev.txt


@pytest_asyncio.fixture
async def db_session():
    engine = create_async_engine(TEST_DB_URL)
    TestSessionLocal = async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False
    )

    # 1. Tworzymy tabele przed testem
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # Podmieniamy sesję w search_skins na testową (żeby nie ruszać prawdziwej bazy!)
    original_session = search_skins.AsyncSessionLocal
    search_skins.AsyncSessionLocal = TestSessionLocal

    async with TestSessionLocal() as session:
        yield session

    # 2. Sprzątamy po teście i przywracamy oryginalną sesję
    search_skins.AsyncSessionLocal = original_session
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.mark.asyncio
async def test_save_items_price_fallback_and_doppler_versions(db_session: AsyncSession):
    # ARRANGE: Surowe dane ze Skinportu
    raw_items = [
        {
            "market_hash_name": "★ Karambit | Doppler (Factory New)",
            "version": "Ruby",
            "min_price": 15000.0,
            "max_price": None,  # Brak max_price -> powinien skopiować 15000.0
            "quantity": 1,
        },
        {
            "market_hash_name": "★ Karambit | Doppler (Factory New)",
            "version": "Sapphire",
            "min_price": None,  # Brak obu cen -> powinien wstawić 0.0
            "max_price": None,
            "quantity": 0,
        },
    ]

    # ACT: Zapisujemy do bazy testowej
    await search_skins.save_items_to_db(raw_items)

    # ASSERT: Sprawdzamy zawartość tabeli
    result = await db_session.execute(select(Item).order_by(Item.version.asc()))
    items = result.scalars().all()

    assert len(items) == 2
    assert items[0].version == "Ruby"
    assert items[0].min_price == 15000.0
    assert items[0].max_price == 15000.0

    assert items[1].version == "Sapphire"
    assert items[1].min_price == 0.0
    assert items[1].max_price == 0.0


@pytest.mark.asyncio
async def test_save_items_upsert_updates_existing_record(db_session: AsyncSession):
    # ARRANGE & ACT 1: Pierwszy zapis skina
    await search_skins.save_items_to_db(
        [
            {
                "market_hash_name": "AK-47 | Redline (Field-Tested)",
                "min_price": 50.0,
                "max_price": 80.0,
                "quantity": 5,
            }
        ]
    )

    # ACT 2: Kolejna synchronizacja ze Skinportu ze zmienioną ceną i ilością
    await search_skins.save_items_to_db(
        [
            {
                "market_hash_name": "AK-47 | Redline (Field-Tested)",
                "min_price": 65.0,
                "max_price": 90.0,
                "quantity": 8,
            }
        ]
    )

    # ASSERT: W bazie dalej ma być TYLKO 1 rekord, ale ze zaktualizowanymi danymi!
    result = await db_session.execute(select(Item))
    items = result.scalars().all()

    assert len(items) == 1
    assert items[0].min_price == 65.0
    assert items[0].max_price == 90.0
    assert items[0].quantity == 8


@pytest.mark.asyncio
async def test_save_items_records_price_history_only_for_in_stock(
    db_session: AsyncSession,
):
    # ARRANGE & ACT 1: Pierwsza synchronizacja (jeden skin dostępny, drugi wyprzedany)
    await search_skins.save_items_to_db(
        [
            {
                "market_hash_name": "AK-47 | Redline (Field-Tested)",
                "min_price": 50.0,
                "max_price": 80.0,
                "suggested_price": 60.0,
                "mean_price": 62.0,
                "quantity": 5,
            },
            {
                "market_hash_name": "★ Karambit | Doppler (Factory New)",
                "min_price": 1000,  # Brak obu cen -> powinien wstawić 0.0
                "max_price": 9000,
                "suggested_price": 6000.0,
                "mean_price": 6200.0,
                "quantity": 0,  # wyprzedany -> nie powinien trafić do price_history
            },
        ]
    )

    # ACT 2: Druga synchronizacja ze zmienioną ceną dla dostępnego AK-47
    await search_skins.save_items_to_db(
        [
            {
                "market_hash_name": "AK-47 | Redline (Field-Tested)",
                "min_price": 55.0,
                "max_price": 85.0,
                "suggested_price": 65.0,
                "mean_price": 67.0,
                "quantity": 4,
            },
            {
                "market_hash_name": "AWP | Dragon Lore (Factory New)",
                "min_price": 45000.0,
                "max_price": 50000.0,
                "quantity": 8,
            },
        ]
    )

    item_res = await db_session.execute(select(Item).where(Item.quantity > 0))
    available_items = item_res.scalars().all()

    # Tworzymy słownik {nazwa_skina: id_w_bazie}, żeby łatwo przypisać konkretne ID
    ids_by_name = {item.market_hash_name: item.id for item in available_items}
    ak_id = ids_by_name["AK-47 | Redline (Field-Tested)"]
    dlore_id = ids_by_name["AWP | Dragon Lore (Factory New)"]

    # 2. Pobieramy całą historię cen posortowaną chronologicznie
    history_res = await db_session.execute(
        select(PriceHistory).order_by(PriceHistory.id.asc())
    )
    history_records = history_res.scalars().all()

    # 3. Sprawdzamy: dokładnie 3 wpisy (2 dla AK-47, 1 dla Dragon Lore, 0 dla Karambita z quantity=0)
    assert len(history_records) == 3
    assert all(record.item_id in {ak_id, dlore_id} for record in history_records)

    # Pierwszy zrzut (AK-47)
    assert history_records[0].item_id == ak_id
    assert history_records[0].min_price == 50.0
    assert history_records[0].mean_price == 62.0

    # Drugi zrzut (AK-47)
    assert history_records[1].item_id == ak_id
    assert history_records[1].min_price == 55.0
    assert history_records[1].mean_price == 67.0

    # Drugi zrzut (AWP | Dragon Lore)
    assert history_records[2].item_id == dlore_id
    assert history_records[2].min_price == 45000.0
    assert history_records[2].mean_price is None
