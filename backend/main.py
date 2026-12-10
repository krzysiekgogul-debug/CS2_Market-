from typing import Annotated
from urllib.parse import urlencode

import httpx
from fastapi import Depends, FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.expression import func
from starlette.middleware.sessions import SessionMiddleware
from starlette.responses import RedirectResponse

import filters
import models
from database import get_db
from search_skins import lifespan

app = FastAPI(title="CS2 Market API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(SessionMiddleware, secret_key="tajny-klucz-do-sesji")


@app.get("/filter")
async def filter(
    db: Annotated[AsyncSession, Depends(get_db)],
    search: str | None = Query(None),
    category: str | None = Query(None),
    condition: str | None = Query(None),
    min_price: float | None = Query(None, ge=0),
    max_price: float | None = Query(None, ge=0),
    only_stattrak: bool | None = Query(None),
    version: str | None = Query(None),
    only_available: bool = Query(True),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    query = select(models.Item)

    query = filters.filter_in_stock(query, only_available)
    query = filters.filter_by_search(query, search)
    query = filters.filter_price_range(
        query, models.Item.min_price, min_price, max_price
    )
    query = filters.filter_by_category(query, category)
    query = filters.filter_by_condition(query, condition)
    query = filters.filter_stattrak(query, only_stattrak)
    query = filters.filter_doppler_phase(query, version)

    query = query.order_by(models.Item.min_price.asc()).offset(offset).limit(limit)
    result = await db.execute(query)
    return result.scalars().all()


@app.get("/skins_from_db")
async def get_skins_from_db(
    db: Annotated[AsyncSession, Depends(get_db)],
    search: str | None = Query(None, description="Fragment nazwy skina"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    query = select(models.Item).where(models.Item.quantity > 0)

    if search:
        query = query.where(models.Item.market_hash_name.ilike(f"%{search}%"))

    # Dzieki temu przedmioty beda z randomowymi cenami, a nie tylko najtansze
    query = query.order_by(func.random()).offset(offset).limit(limit)

    # Sortowanie po cenie minimalnej rosnąco
    # query = query.order_by(models.Item.min_price.asc()).offset(offset).limit(limit)

    result = await db.execute(query)
    return result.scalars().all()


# Endpoint do wyszukiwania skina po nazwie lub jej fragmencie
@app.get("/items/search")
async def search_item(
    db: Annotated[AsyncSession, Depends(get_db)],
    name: str = Query(..., description="Nazwa skina lub jej fragment"),
):
    query = (
        select(models.Item)
        .where(models.Item.market_hash_name.ilike(f"%{name}%"))
        .limit(1)
    )

    result = await db.execute(query)
    item = result.scalar_one_or_none()

    if not item:
        return {"error": "Nie znaleziono skina"}

    return item


@app.get("/items/suggestions")
async def get_suggestions(
    db: Annotated[AsyncSession, Depends(get_db)],
    q: str = Query(..., min_length=2),
):
    query = (
        select(models.Item.market_hash_name)
        .where(models.Item.market_hash_name.ilike(f"%{q}%"))
        .limit(10)
    )

    result = await db.execute(query)
    names = result.scalars().all()
    return names


@app.get("/items/by-name")
async def get_item_by_name(
    name: str = Query(...),
    db: Annotated[AsyncSession, Depends(get_db)] = None,
):
    query = select(models.Item).where(models.Item.market_hash_name == name).limit(1)

    result = await db.execute(query)
    item = result.scalar_one_or_none()

    if not item:
        return {"found": False}

    return {
        "found": True,
        "min_price": item.min_price,
        "currency": item.currency,
        "version": item.version,
        "suggested_price": item.suggested_price,
        "max_price": item.max_price,
        "mean_price": item.mean_price,
        "median_price": item.median_price,
        "quantity": item.quantity,
        "item_page": item.item_page,
        "market_page": item.market_page,
    }


# Endpoint do pobierania pojedynczego skina po jego ID
@app.get("/items/{item_id}")
async def get_item(item_id: int, db: Annotated[AsyncSession, Depends(get_db)]):
    result = await db.execute(select(models.Item).where(models.Item.id == item_id))
    item = result.scalar_one_or_none()
    if not item:
        return {"error": "Nie znaleziono skina"}
    return item


# Endpoint do logowania przez Steam OpenID
@app.get("/login")
async def login():
    params = {
        "openid.ns": "http://specs.openid.net/auth/2.0",
        "openid.mode": "checkid_setup",
        "openid.return_to": "http://127.0.0.1:8000/auth",
        "openid.realm": "http://127.0.0.1:8000",
        "openid.identity": "http://specs.openid.net/auth/2.0/identifier_select",
        "openid.claimed_id": "http://specs.openid.net/auth/2.0/identifier_select",
    }
    url = "https://steamcommunity.com/openid/login?" + urlencode(params)
    return RedirectResponse(url)


# Endpoint do obsługi odpowiedzi z Steam OpenID
@app.get("/auth")
async def auth(request: Request):
    params = dict(request.query_params)
    claimed_id = params.get("openid.claimed_id", "")
    steam_id = claimed_id.split("/")[-1] if claimed_id else None

    if not steam_id:
        return {"error": "Nie udało się pobrać Steam ID"}

    request.session["steam_id"] = steam_id

    return RedirectResponse(url="http://127.0.0.1:5500/inventory.html")


# Endpoint do sprawdzania, czy użytkownik jest zalogowany i pobierania jego Steam ID
@app.get("/me")
async def get_current_user(request: Request):
    steam_id = request.session.get("steam_id")
    if not steam_id:
        return {"logged_in": False}
    return {"logged_in": True, "steam_id": steam_id}


# Endpoint do pobierania ekwipunku użytkownika po jego Steam ID
@app.get("/inventory/{steam_id}")
async def get_inventory(steam_id: str):
    url = f"https://steamcommunity.com/inventory/{steam_id}/730/2?l=english&count=100"

    async with httpx.AsyncClient() as client:
        response = await client.get(url)
        if response.status_code != 200:
            return {
                "error": "Nie udało się pobrać ekwipunku",
                "status": response.status_code,
            }
        return response.json()


# Endpoint do wylogowania użytkownika
@app.get("/logout")
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse(url="http://127.0.0.1:5500/index.html")


# http://localhost:8000/skins_from_db?search=AK-47

# Endpoint z bazy danych
# @app.get("/items")
# def get_items(db: Session = Depends(get_db)):
#     items = db.query(models.Item).all()
#     return items
# Endpoint do synchronizacji ze Skinport → baza(synchroniczna nie będzie działać aktualnie)
# @app.post("/sync-skinport")
# def sync_skinport(db: Session = Depends(get_db)):
#     try:
#         data = fetch_items()
#
#         added = 0
#         for skin in data[:100]:  # ograniczamy do 100 dla testów
#             market_hash_name = skin.get("market_hash_name")
#             if not market_hash_name:
#                 continue
#
#             # Sprawdź, czy już istnieje
#             existing = (
#                 db.query(models.Item)
#                 .filter(models.Item.market_hash_name == market_hash_name)
#                 .first()
#             )
#
#             if existing:
#                 continue
#
#             new_item = models.Item(
#                 name=market_hash_name,
#                 market_hash_name=market_hash_name,
#                 price=skin.get("suggested_price") or skin.get("min_price") or 0.0,
#                 min_price=skin.get("min_price"),
#                 max_price=skin.get("max_price"),
#                 suggested_price=skin.get("suggested_price"),
#                 quantity=skin.get("quantity", 0),
#                 currency=skin.get("currency", "PLN"),
#                 item_page=skin.get("item_page"),
#             )
#             db.add(new_item)
#             added += 1
#
#         db.commit()
#         return {"message": f"Dodano {added} nowych skinów ze Skinport"}
#
#     except Exception as e:
#         return {"error": str(e)}
