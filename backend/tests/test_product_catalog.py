from app.product_catalog import classify_product, search_catalog


def group(i, name, category):
    return {"id": str(i), "name": name, "category": category, "code": str(i)}


def test_catalog_sorts_and_paginates_first_thirty():
    rows = [group(i, f"Produto {i:02}", "Mercearia") for i in reversed(range(35))]
    first = search_catalog(rows)
    assert len(first["items"]) == 30
    assert first["items"][0]["name"] == "Produto 00"
    assert first["total"] == 35 and first["has_more"]
    last = search_catalog(rows, offset=30)
    assert len(last["items"]) == 5 and not last["has_more"]


def test_catalog_searches_product_category_and_code_without_accents():
    rows = [group(1, "Tomate", "Hortifruti"), group(2, "Azeite", "Mercearia"), group(3, "Café", "Bebidas")]
    assert search_catalog(rows, query="cafe")["items"][0]["name"] == "Café"
    assert search_catalog(rows, query="hortifruti")["items"][0]["name"] == "Tomate"
    assert search_catalog(rows, query="2")["items"][0]["name"] == "Azeite"
    assert search_catalog(rows, category="mercearia")["total"] == 1
    assert search_catalog(rows, query="inexistente")["items"] == []


def test_product_categories():
    assert classify_product("LEITE COCO SOCOCO") == "Mercearia"
    assert classify_product("TOMATE RAMA") == "Hortifruti"
    assert classify_product("QUEIJO MINAS") == "Laticínios e frios"
    assert classify_product("SACOLA RECICLAVEL") == "Limpeza"
    assert classify_product("ITEM DESCONHECIDO") == "Outros"
