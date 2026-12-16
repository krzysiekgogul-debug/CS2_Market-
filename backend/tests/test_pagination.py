import os

import pytest
import pytest_asyncio
from dotenv import find_dotenv, load_dotenv
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from database import Base, get_db
from main import app
from models import Item

load_dotenv(find_dotenv())

TEST_DB_URL = os.getenv("TEST_DB_URL")
if not TEST_DB_URL:
    raise RuntimeError("Brak zmiennej środowiskowej TEST_DB_URL")


@pytest_asyncio.fixture
async def client_with_db():
    engine = create_async_engine(TEST_DB_URL)
    test_session_local = async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False
    )

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async def override_get_db():
        async with test_session_local() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    # Wrzucamy 5 dostępnych skinów, żeby przetestować strony po 2 sztuki (2 + 2 + 1)
    async with test_session_local() as session:
        session.add_all(
            [
                Item(
                    market_hash_name="AK-47 | Slate (Field-Tested)",
                    min_price=15.0,
                    max_price=20.0,
                    quantity=10,
                ),
                Item(
                    market_hash_name="AK-47 | Redline (Field-Tested)",
                    min_price=60.0,
                    max_price=80.0,
                    quantity=5,
                ),
                Item(
                    market_hash_name="AWP | Atheris (Minimal Wear)",
                    min_price=25.0,
                    max_price=35.0,
                    quantity=8,
                ),
                Item(
                    market_hash_name="M4A1-S | Printstream (Field-Tested)",
                    min_price=450.0,
                    max_price=550.0,
                    quantity=2,
                ),
                Item(
                    market_hash_name="USP-S | Cortex (Factory New)",
                    min_price=40.0,
                    max_price=55.0,
                    quantity=4,
                ),
            ]
        )
        await session.commit()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client

    app.dependency_overrides.clear()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.mark.asyncio
async def test_pagination_with_seed_and_has_more(client_with_db: AsyncClient):
    # 1. Strona 1 (limit=2, offset=0) -> backend losuje seed i zwraca has_more=True
    res_p1 = await client_with_db.get(
        "/skins_from_db_with_filters", params={"limit": 2, "offset": 0}
    )
    assert res_p1.status_code == 200
    data_p1 = res_p1.json()

    seed = data_p1["seed"]
    assert isinstance(seed, int)
    assert len(data_p1["result"]) == 2
    assert data_p1["has_more"] is True

    # 2. Strona 2 z tym samym seedem (offset=2) -> kolejne 2 inne skiny, has_more=True
    res_p2 = await client_with_db.get(
        "/skins_from_db_with_filters", params={"seed": seed, "limit": 2, "offset": 2}
    )
    data_p2 = res_p2.json()
    assert len(data_p2["result"]) == 2
    assert data_p2["has_more"] is True

    # 3. Strona 3 (ostatni 5. skin, offset=4) -> 1 skin oraz has_more=False
    res_p3 = await client_with_db.get(
        "/skins_from_db_with_filters", params={"seed": seed, "limit": 2, "offset": 4}
    )
    data_p3 = res_p3.json()
    assert len(data_p3["result"]) == 1
    assert data_p3["has_more"] is False

    # 4. Żaden skin nie powtórzył się między stronami 1, 2 i 3
    data_page = (data_p1["result"], data_p2["result"], data_p3["result"])
    all_ids = [item["id"] for page in data_page for item in page]
    assert len(all_ids) == 5
    assert len(set(all_ids)) == 5


@pytest.mark.asyncio
async def test_active_filter_sorts_by_min_price_instead_of_seed(
    client_with_db: AsyncClient,
):
    response = await client_with_db.get(
        "/skins_from_db_with_filters", params={"search": "ak-47"}
    )
    assert response.status_code == 200
    items = response.json()["result"]

    assert len(items) == 2
    assert items[0]["min_price"] == 15.0
    assert items[1]["min_price"] == 60.0
