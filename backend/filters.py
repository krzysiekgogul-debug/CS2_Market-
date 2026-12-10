from sqlalchemy import Select, and_, not_, or_
from sqlalchemy.sql.elements import ColumnElement

import models


def filter_in_stock(query: Select, only_available: bool = True) -> Select:
    """
    Filtruje przedmioty pod kątem dostępności na rynku.
    Domyślnie (only_available=True) zwraca tylko skiny z quantity > 0.
    """
    if only_available:
        return query.where(models.Item.quantity > 0)

    return query


def filter_price_range(
    query: Select,
    price_column: ColumnElement[float],
    min_price: float | None = None,
    max_price: float | None = None,
) -> Select:
    """
    Filtruje zapytanie po przedziale cenowym dla wskazanej kolumny
    (np. Item.min_price, Item.max_price, Item.suggested_price).
    """
    if min_price is not None:
        query = query.where(price_column >= min_price)

    if max_price is not None:
        query = query.where(price_column <= max_price)

    return query


def filter_by_category(query: Select, category: str | None = None) -> Select:
    """
    Filtruje przedmioty po kategorii na podstawie wzorca w market_hash_name.
    Obsługiwane wartości: 'weapon', 'knife', 'gloves', 'sticker', 'capsule', 'graffiti', 'music_kit'.
    """
    if not category:
        return query

    cat = category.lower().strip()
    name_col = models.Item.market_hash_name
    is_glove = or_(name_col.ilike("%Gloves%"), name_col.ilike("%Wraps%"))

    if cat == "sticker":
        return query.where(name_col.ilike("Sticker |%"))
    elif cat == "graffiti":
        return query.where(name_col.ilike("Sealed Graffiti |%"))
    elif cat == "music_kit":
        return query.where(name_col.ilike("Music Kit |%"))
    elif cat == "capsule":
        return query.where(name_col.ilike("%Capsule%"))
    elif cat == "gloves":
        return query.where(and_(name_col.like("★ %"), is_glove))
    elif cat == "knife":
        return query.where(and_(name_col.like("★ %"), not_(is_glove)))
    elif cat == "weapon":
        return query.where(and_(not_(name_col.like("★ %")), name_col.ilike("%(%)")))

    return query


def filter_stattrak(query: Select, only_stattrak: bool | None = None) -> Select:
    """
    Filtruje przedmioty StatTrak™.
    - True: tylko przedmioty zawierające 'StatTrak™' w nazwie.
    - False: tylko przedmioty BEZ 'StatTrak™' w nazwie.
    - None: brak filtrowania (zwraca wszystko).
    """
    if only_stattrak is True:
        return query.where(models.Item.market_hash_name.ilike("%StatTrak™%"))

    if only_stattrak is False:
        return query.where(not_(models.Item.market_hash_name.ilike("%StatTrak™%")))

    return query


def filter_by_condition(query: Select, condition: str | None = None) -> Select:
    """
    Filtruje skiny po stanie zużycia znajdującym się w nawiasie na końcu nazwy
    (np. 'Factory New', 'Minimal Wear', 'Field-Tested', 'Well-Worn', 'Battle-Scarred').
    """
    if not condition:
        return query

    clean_condition = condition.strip()
    return query.where(models.Item.market_hash_name.ilike(f"%({clean_condition})"))


def filter_by_search(query: Select, search: str | None = None) -> Select:
    """
    Dzieli wyszukiwaną frazę na pojedyncze słowa i sprawdza,
    czy wszystkie z nich występują w nazwie skina (niezależnie od kolejności).
    """
    if not search or not search.strip():
        return query

    search = search.lower().replace("ak47", "ak-47").replace("m4a1s", "m4a1-s")
    words = search.strip().split()
    conditions = [models.Item.market_hash_name.ilike(f"%{word}%") for word in words]

    return query.where(and_(*conditions))


def filter_doppler_phase(query: Select, version: str | None = None) -> Select:
    """
    Filtruje noże Doppler / Gamma Doppler po fazie zapisanej w kolumnie `version`
    (np. 'Ruby', 'Sapphire', 'Black Pearl', 'Emerald', 'Phase 1'..'Phase 4').
    """
    if not version or not version.strip():
        return query

    clean_version = version.strip()

    # Gdy ktoś chce zobaczyć wszystkie specjalne fazy Dopplerów naraz
    if clean_version.lower() == "all":
        return query.where(models.Item.version.is_not(None))

    # Gdy szuka konkretnej fazy (np. "Ruby", "Phase 2")
    return query.where(models.Item.version.ilike(clean_version))
