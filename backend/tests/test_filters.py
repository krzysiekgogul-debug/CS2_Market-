import os

import pytest
import pytest_asyncio
from dotenv import find_dotenv, load_dotenv
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import filters
from database import Base
from models import Item

load_dotenv(find_dotenv())


TEST_DB_URL = os.getenv(
    "TEST_DB_URL",
    "postgresql+asyncpg://cs2user:cs2password@localhost:15432/cs2market_test",
)


@pytest_asyncio.fixture
async def db_session():
    engine = create_async_engine(TEST_DB_URL)
    test_session_local = async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False
    )

    # 1. Tworzymy tabele i wrzucamy kontrolowany zestaw 6 skinów
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with test_session_local() as session:
        session.add_all(
            [
                Item(
                    market_hash_name="AK-47 | Redline (Field-Tested)",
                    min_price=50.0,
                    max_price=100.0,
                    quantity=5,
                ),
                Item(
                    market_hash_name="StatTrak™ AK-47 | Asiimov (Factory New)",
                    min_price=400.0,
                    max_price=600.0,
                    quantity=2,
                ),
                Item(
                    market_hash_name="★ Karambit | Doppler (Factory New)",
                    version="Ruby",
                    min_price=15000.0,
                    max_price=18000.0,
                    quantity=1,
                ),
                Item(
                    market_hash_name="★ Hand Wraps | Cobalt Skulls (Minimal Wear)",
                    min_price=1200.0,
                    max_price=1500.0,
                    quantity=3,
                ),
                Item(
                    market_hash_name="Sticker | MOUZ | Budapest 2025",
                    min_price=5.0,
                    max_price=10.0,
                    quantity=50,
                ),
                Item(
                    market_hash_name="StatTrak™ AWP | Dragon Lore (Battle-Scarred)",
                    min_price=10000.0,
                    max_price=12000.0,
                    quantity=0,
                ),
            ]
        )
        await session.commit()
        yield session

    # 2. Sprzątamy tabelę po teście (jak w Twoim teście zapisu!)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.mark.asyncio
async def test_filter_in_stock(db_session: AsyncSession):
    # 1. Domyślnie (only_available=True) -> odrzuca Dragon Lore z quantity=0
    q_available = filters.filter_in_stock(select(Item), only_available=True)
    res_available = (await db_session.execute(q_available)).scalars().all()

    assert len(res_available) == 5
    assert all(item.quantity > 0 for item in res_available)

    # 2. only_available=False -> zwraca wszystkie 6 przedmiotów (w tym wyprzedane)
    q_all = filters.filter_in_stock(select(Item), only_available=False)
    res_all = (await db_session.execute(q_all)).scalars().all()

    assert len(res_all) == 6


@pytest.mark.asyncio
async def test_filter_stattrak(db_session: AsyncSession):
    # 1. only_stattrak=True -> tylko StatTrak™ AK-47 | Asiimov
    q_st = filters.filter_stattrak(select(Item), only_stattrak=True)
    res_st = (await db_session.execute(q_st)).scalars().all()

    assert len(res_st) == 2
    assert all("StatTrak™" in item.market_hash_name for item in res_st)

    # 2. only_stattrak=False -> pozostałe 5 przedmiotów BEZ StatTrak™
    q_no_st = filters.filter_stattrak(select(Item), only_stattrak=False)
    res_no_st = (await db_session.execute(q_no_st)).scalars().all()

    assert len(res_no_st) == 4
    assert all("StatTrak™" not in item.market_hash_name for item in res_no_st)

    # 3. only_stattrak=None -> filtr wyłączony (wszystkie 6)
    q_none = filters.filter_stattrak(select(Item), only_stattrak=None)
    res_none = (await db_session.execute(q_none)).scalars().all()

    assert len(res_none) == 6


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("condition", "expected_count"),
    [
        ("Factory New", 2),
        ("Minimal Wear", 1),
        ("Field-Tested", 1),
        ("Well-Worn", 0),  # brak takiego skina w bazie -> testujemy pusty wynik!
        ("Battle-Scarred", 1),
    ],
)
async def test_filter_by_condition(
    db_session: AsyncSession, condition: str, expected_count: int
):
    query = filters.filter_by_condition(select(Item), condition=condition)
    results = (await db_session.execute(query)).scalars().all()

    assert len(results) == expected_count
    # Pętla sprawdzająca, czy każdy zwrócony rekord faktycznie kończy się tym stanem
    assert all(item.market_hash_name.endswith(f"({condition})") for item in results)

    query = filters.filter_by_condition(select(Item), condition=None)
    results = (await db_session.execute(query)).scalars().all()
    # Gdy condition=None, filtr nie powinien odrzucić nawet naklejki bez nawiasu
    assert len(results) == 6


@pytest.mark.asyncio
async def test_filter_by_search(db_session: AsyncSession):
    # 1. Alias "ak47" -> powinien zamienić na "ak-47" i znaleźć 2 karabiny (Redline + Asiimov)
    q_ak = filters.filter_by_search(select(Item), search="ak47")
    res_ak = (await db_session.execute(q_ak)).scalars().all()
    assert len(res_ak) == 2
    assert all("AK-47" in item.market_hash_name for item in res_ak)

    # 2. Wielowyrazowe wyszukiwanie w dowolnej kolejności ("redline ak") -> tylko 1 wynik
    q_multi = filters.filter_by_search(select(Item), search="redline ak")
    res_multi = (await db_session.execute(q_multi)).scalars().all()
    assert len(res_multi) == 1
    assert res_multi[0].market_hash_name == "AK-47 | Redline (Field-Tested)"

    # 3. Pusta fraza lub same spacje -> brak filtrowania (wszystkie 6)
    q_empty = filters.filter_by_search(select(Item), search="   ")
    res_empty = (await db_session.execute(q_empty)).scalars().all()
    assert len(res_empty) == 6


# --- TEST 5: filter_price_range ---
@pytest.mark.asyncio
async def test_filter_price_range(db_session: AsyncSession):
    # 1. Przedział 5.00 - 600.00 -> Sticker (5.0), AK Redline (50.0), AK Asiimov (400.0) = 3 szt.
    q_low = filters.filter_price_range(
        select(Item), Item.min_price, min_price=5.0, max_price=600.0
    )
    res_low = (await db_session.execute(q_low)).scalars().all()
    assert len(res_low) == 3
    assert all(5.0 <= item.min_price <= 600.0 for item in res_low)

    # 2. Przedział 1200.00 - 18000.00 -> Hand Wraps (1200.0), Dragon Lore (10000.0), Karambit (15000.0) = 3 szt.
    q_high = filters.filter_price_range(
        select(Item), Item.min_price, min_price=1200.0, max_price=18000.0
    )
    res_high = (await db_session.execute(q_high)).scalars().all()
    assert len(res_high) == 3
    assert all(1200.0 <= item.min_price <= 18000.0 for item in res_high)

    # 3. Tylko górny limit (max_price=50.0, min_price=None) -> Sticker (5.0) i AK Redline (50.0) = 2 szt.
    q_only_max = filters.filter_price_range(
        select(Item), Item.min_price, max_price=50.0
    )
    res_only_max = (await db_session.execute(q_only_max)).scalars().all()
    assert len(res_only_max) == 2

    # 4. Inna kolumna (Item.max_price <= 100.0) -> Sticker (10.0) i AK Redline (100.0) = 2 szt.
    q_max_col = filters.filter_price_range(
        select(Item), Item.max_price, max_price=100.0
    )
    res_max_col = (await db_session.execute(q_max_col)).scalars().all()
    assert len(res_max_col) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("category", "expected_count"),
    [
        ("weapon", 3),
        ("knife", 1),
        ("gloves", 1),
        ("sticker", 1),
        ("graffiti", 0),
        ("music_kit", 0),
        ("capsule", 0),
    ],
)
async def test_filter_by_category(
    db_session: AsyncSession, category: str, expected_count: int
):
    query = filters.filter_by_category(select(Item), category=category)
    results = (await db_session.execute(query)).scalars().all()

    assert len(results) == expected_count

    # Gdy category=None, filtr przepuszcza wszystkie 6 przedmiotów
    q_none = filters.filter_by_category(select(Item), category=None)
    res_none = (await db_session.execute(q_none)).scalars().all()

    assert len(res_none) == 6


@pytest.mark.asyncio
async def test_filter_doppler_phase(db_session: AsyncSession):
    # 1. Konkretna faza ("ruby") -> tylko Karambit Doppler Ruby (1 szt.)
    q_ruby = filters.filter_doppler_phase(select(Item), version="ruby")
    res_ruby = (await db_session.execute(q_ruby)).scalars().all()
    assert len(res_ruby) == 1
    assert res_ruby[0].version == "Ruby"

    # 2. Faza, której nie ma w bazie ("Sapphire") -> 0 szt.
    q_sapphire = filters.filter_doppler_phase(select(Item), version="Sapphire")
    res_sapphire = (await db_session.execute(q_sapphire)).scalars().all()
    assert len(res_sapphire) == 0

    # 3. Wszystkie Dopplery ("all") -> wszystkie rekordy gdzie version IS NOT NULL (1 szt.)
    q_all_phases = filters.filter_doppler_phase(select(Item), version="all")
    res_all_phases = (await db_session.execute(q_all_phases)).scalars().all()
    assert len(res_all_phases) == 1
