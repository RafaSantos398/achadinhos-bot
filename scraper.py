import re
import httpx
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "pt-BR,pt;q=0.9",
}


def extract_ml_item_id(url: str) -> str | None:
    """
    Extrai o ID do produto do Mercado Livre.
    Ex.: MLB19603205, MLB-19603205, etc.
    """
    match = re.search(r"(MLB-?\d+)", url, re.IGNORECASE)
    return match.group(1).replace("-", "") if match else None


async def scrape_ml_via_api(item_id: str) -> dict:
    """
    Busca dados do produto via API pública do Mercado Livre.
    """
    api_url = f"https://api.mercadolibre.com/items/{item_id}"

    async with httpx.AsyncClient(timeout=15, headers=HEADERS) as client:
        resp = await client.get(api_url)
        data = resp.json()

    if isinstance(data, dict) and data.get("error"):
        raise ValueError(f"API ML: {data.get('message', 'Produto não encontrado')}")

    title = data.get("title", "")
    price = data.get("price", 0)
    original_price = data.get("original_price")
    free_shipping = data.get("shipping", {}).get("free_shipping", False)

    price_str = f"R$ {price:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    original_str = ""
    discount_str = ""

    if original_price and original_price > price:
        original_str = f"R$ {original_price:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        pct = int((1 - price / original_price) * 100)
        discount_str = f"{pct}% OFF"

    pictures = data.get("pictures", [])
    photo_url = ""
    if pictures:
        photo_url = pictures[0].get("url", "")

    if not title:
        raise ValueError("API não retornou título do produto.")

    return {
        "title": title,
        "price": price_str,
        "original_price": original_str,
        "discount": discount_str,
        "photo_url": photo_url,
        "free_shipping": free_shipping,
        "platform": "mercadolivre",
        "product_url": f"https://www.mercadolibre.com.br/{item_id}",
    }


async def scrape_mercadolivre(url: str) -> dict:
    """
    Scrapa produto do Mercado Livre.
    Usa HTML primeiro e, se falhar, cai para a API pública.
    """
    final_url = url
    html = ""

    try:
        async with httpx.AsyncClient(
            follow_redirects=True,
            headers=HEADERS,
            timeout=15
        ) as client:
            resp = await client.get(url)
            final_url = str(resp.url)
            html = resp.text
    except Exception:
        pass

    # 1) Tenta via HTML
    if html:
        try:
            soup = BeautifulSoup(html, "html.parser")

            title = ""
            title_tag = soup.find("h1", class_=re.compile("ui-pdp-title"))
            if title_tag:
                title = title_tag.get_text(strip=True)

            price = ""
            price_tag = soup.find("span", class_=re.compile("andes-money-amount__fraction"))
            if price_tag:
                price = "R$ " + price_tag.get_text(strip=True)

            original_price = ""
            orig_tag = soup.find("s", class_=re.compile("andes-money-amount"))
            if orig_tag:
                frac = orig_tag.find("span", class_=re.compile("fraction"))
                if frac:
                    original_price = "R$ " + frac.get_text(strip=True)

            discount = ""
            disc_tag = soup.find("span", class_=re.compile("ui-pdp-price__discount"))
            if disc_tag:
                discount = disc_tag.get_text(strip=True)

            photo_url = ""
            img_tag = soup.find("img", class_=re.compile("ui-pdp-image"))
            if img_tag:
                photo_url = img_tag.get("data-zoom") or img_tag.get("src", "")

            free_shipping = bool(soup.find(string=re.compile("Frete grátis", re.I)))

            if title and price:
                return {
                    "title": title,
                    "price": price,
                    "original_price": original_price,
                    "discount": discount,
                    "photo_url": photo_url,
                    "free_shipping": free_shipping,
                    "platform": "mercadolivre",
                    "product_url": final_url,
                }
        except Exception:
            pass

    # 2) Fallback: API
    item_id = extract_ml_item_id(final_url) or extract_ml_item_id(url)
    if not item_id:
        raise ValueError("Não consegui identificar o produto. Verifique se o link é válido.")

    return await scrape_ml_via_api(item_id)


async def scrape_shopee(url: str) -> dict:
    """
    Shopee: resolve redirecionamento e consulta a API pública do item.
    """
    async with httpx.AsyncClient(
        follow_redirects=True,
        headers=HEADERS,
        timeout=15
    ) as client:
        resp = await client.get(url)
        final_url = str(resp.url)

    match = re.search(r"i\.(\d+)\.(\d+)", final_url)
    if not match:
        raise ValueError("Não consegui identificar o produto na URL da Shopee.")

    shop_id, item_id = match.group(1), match.group(2)
    api_url = f"https://shopee.com.br/api/v4/item/get?itemid={item_id}&shopid={shop_id}"

    async with httpx.AsyncClient(
        headers={**HEADERS, "referer": "https://shopee.com.br/"},
        timeout=15
    ) as client:
        api_resp = await client.get(api_url)
        data = api_resp.json()

    item = data.get("data", {})
    if not item:
        raise ValueError("API da Shopee não retornou dados. Tente novamente.")

    title = item.get("name", "Produto Shopee")

    raw_price = item.get("price") or item.get("price_min", 0)
    price = f"R$ {raw_price / 100000:.2f}".replace(".", ",")

    raw_orig = item.get("price_before_discount", 0)
    original_price = ""
    if raw_orig and raw_orig != raw_price:
        original_price = f"R$ {raw_orig / 100000:.2f}".replace(".", ",")

    discount = item.get("raw_discount", 0)
    discount_str = f"{discount}% OFF" if discount else ""

    images = item.get("images", [])
    photo_url = ""
    if images:
        photo_url = f"https://cf.shopee.com.br/file/{images[0]}_tn"

    free_shipping = item.get("show_free_shipping", False)

    return {
        "title": title,
        "price": price,
        "original_price": original_price,
        "discount": discount_str,
        "photo_url": photo_url,
        "free_shipping": free_shipping,
        "platform": "shopee",
        "product_url": final_url,
    }