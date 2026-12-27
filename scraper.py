"""Web kazıma modülü .

processor.py ile arasındaki SÖZLEŞME: scrape_all() her ürün için şu anahtarlara
sahip bir sözlük listesi döndürür:

    {
        "timestamp": "2026-12-08 18:30:00",   # çekildiği an
        "name":      "Ürün adı",
        "url":       "https://...",
        "price_raw": "1.299,90 TL",           # HAM metin, temizleme processor.py'de
        "in_stock":  True,
    }

Fiyatı temizlemeye çalışmayın, olduğu gibi metin olarak verin.

urls.json'da her ürün için şu alanlar kullanılır:
    url, target_price, price_selector (zorunlu; CSS seçici ya da "auto"),
    name, name_selector, out_of_stock_selector, site, group (isteğe bağlı)

"price_selector": "auto" yazılırsa fiyat sayfadaki JSON-LD/meta verisinden okunur.
"""
import json
import random
import time
from datetime import datetime
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8",
}
_ROBOTS_CACHE = {}


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def allowed_by_robots(url):
    """Sitenin robots.txt dosyası bu sayfanın çekilmesine izin veriyor mu?"""
    parts = urlparse(url)
    base = f"{parts.scheme}://{parts.netloc}"
    if base not in _ROBOTS_CACHE:
        parser = RobotFileParser()
        try:
            response = requests.get(f"{base}/robots.txt", headers=HEADERS, timeout=10)
            if response.status_code == 200:
                parser.parse(response.text.splitlines())
            else:
                parser = None  # robots.txt okunamadı: izin var kabul et
        except Exception:
            parser = None
        _ROBOTS_CACHE[base] = parser
    parser = _ROBOTS_CACHE[base]
    return True if parser is None else parser.can_fetch("*", url)


def _iter_jsonld(soup):
    """Sayfadaki tüm JSON-LD (schema.org) nesnelerini gezer."""
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or tag.get_text())
        except (ValueError, TypeError):
            continue
        stack = [data]
        while stack:
            item = stack.pop()
            if isinstance(item, list):
                stack.extend(item)
            elif isinstance(item, dict):
                yield item
                if "@graph" in item:
                    stack.append(item["@graph"])


def extract_structured(soup):
    """Birçok e-ticaret sitesi fiyatı HTML içine JSON-LD / meta etiketi olarak da gömer.
    Bu veri JavaScript gerektirmez ve CSS seçicisinden daha dayanıklıdır.
    Bulursa {price, currency, name, in_stock} sözlüğü, bulamazsa None döndürür."""
    for item in _iter_jsonld(soup):
        types = item.get("@type")
        if "Product" not in (types if isinstance(types, list) else [types]):
            continue
        offers = item.get("offers")
        if isinstance(offers, list):
            offers = offers[0] if offers else None
        if not isinstance(offers, dict):
            continue
        price = offers.get("price", offers.get("lowPrice"))
        if price in (None, ""):
            continue
        availability = str(offers.get("availability", ""))
        return {
            "price": str(price),
            "currency": offers.get("priceCurrency"),
            "name": item.get("name"),
            "in_stock": "OutOfStock" not in availability and "SoldOut" not in availability,
        }

    meta = soup.find("meta", property="product:price:amount") or soup.find("meta", property="og:price:amount")
    if meta and meta.get("content"):
        cur = soup.find("meta", property="product:price:currency") or soup.find("meta", property="og:price:currency")
        return {"price": meta["content"], "currency": cur.get("content") if cur else None, "name": None, "in_stock": True}
    return None


def _get(url, session, timeout, retries):
    """Hata olursa birkaç kez dener. 403/404'te boşuna denemez."""
    for attempt in range(1, retries + 1):
        try:
            response = session.get(url, timeout=timeout)
            response.raise_for_status()
            return response
        except requests.HTTPError as err:
            status = err.response.status_code if err.response is not None else None
            print(f"[HATA] {url} -> HTTP {status}")
            if status in (403, 404):
                return None  # bot engeli ya da sayfa yok: tekrar denemenin anlamı yok
        except requests.RequestException as err:
            print(f"[UYARI] {url} deneme {attempt}/{retries}: {err}")
        if attempt < retries:
            time.sleep(2 * attempt)
    return None


def scrape_product(product, session=None, timeout=15, retries=3):
    """Tek bir ürün sayfasını çeker. Başarısız olursa None döndürür."""
    session = session or requests.Session()
    if hasattr(session, "headers"):
        session.headers.update(HEADERS)

    response = _get(product["url"], session, timeout, retries)
    if response is None:
        return None

    soup = BeautifulSoup(response.content, "html.parser")
    selector = product.get("price_selector", "")
    out_selector = product.get("out_of_stock_selector")

    if selector in ("auto", "jsonld"):
        # CSS seçicisi yerine sayfaya gömülü yapılandırılmış veriyi kullan
        data = extract_structured(soup)
        if data is None:
            print(f"[UYARI] Sayfada JSON-LD/meta fiyat verisi yok: {product['url']}")
            return None
        price_raw = f"{data['price']} {data['currency']}".strip() if data["currency"] else data["price"]
        name_el = soup.select_one(product["name_selector"]) if product.get("name_selector") else None
        name = name_el.get_text(strip=True) if name_el else (data["name"] or product.get("name", ""))
        in_stock = data["in_stock"]
    else:
        price_el = soup.select_one(selector) if selector else None
        if price_el is None:
            print(f"[UYARI] Fiyat bulunamadı (seçiciyi kontrol edin): {product['url']}")
            return None
        price_raw = price_el.get_text(strip=True)
        name_el = soup.select_one(product["name_selector"]) if product.get("name_selector") else None
        name = name_el.get_text(strip=True) if name_el else product.get("name", "")
        in_stock = True

    if out_selector and soup.select_one(out_selector):
        in_stock = False

    return {
        "timestamp": _now(),
        "name": name,
        "url": product["url"],
        "price_raw": price_raw,
        "in_stock": in_stock,
    }


def scrape_all(products, delay=2):
    """Tüm ürünleri sırayla çeker; siteyi yormamak için araya bekleme koyar."""
    session = requests.Session()
    records = []
    for product in products:
        if not allowed_by_robots(product["url"]):
            print(f"[ATLANDI] robots.txt izin vermiyor: {product['url']}")
            continue
        record = scrape_product(product, session=session)
        if record:
            records.append(record)
        time.sleep(delay)
    return records


def mock_scrape(products):
    """Gerçek siteye gitmeden SAHTE veri üretir (geliştirme ve test için)."""
    records = []
    for product in products:
        raw_target = product.get("target_price")
        base = float(raw_target) if raw_target is not None else random.Random(product["url"]).uniform(55.0, 260.0)
        price = base * random.uniform(0.85, 1.25)
        text = f"{price:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        records.append(
            {
                "timestamp": _now(),
                "name": product["name"],
                "url": product["url"],
                "price_raw": f"{text} TL",
                "in_stock": random.random() > 0.1,
            }
        )
    return records


def _parse_item(item, spec, page_url, stamp):
    """Liste sayfasındaki tek bir ürün kutusundan kayıt çıkarır."""
    price_el = item.select_one(spec["price_selector"])
    link_el = item.select_one(spec.get("link_selector", "a"))
    if price_el is None or link_el is None or not link_el.get("href"):
        return None
    name_el = item.select_one(spec["name_selector"]) if spec.get("name_selector") else link_el
    name_el = name_el or link_el
    attr = spec.get("name_attr")
    name = (name_el.get(attr) if attr else name_el.get_text(strip=True)) or link_el.get_text(strip=True)
    out_selector = spec.get("out_of_stock_selector")
    return {
        "timestamp": stamp,
        "name": " ".join(str(name).split()),
        "url": urljoin(page_url, link_el["href"]),
        "price_raw": price_el.get_text(strip=True),
        "in_stock": not (out_selector and item.select_one(out_selector)),
    }


def scrape_listing(spec, session=None, delay=2, timeout=15, retries=3):
    """Bir kategori/liste sayfasını (ve sayfalarını) gezip içindeki TÜM ürünleri çeker.

    spec alanları (urls.json'da "type": "listing"):
        url            sayfa adresi; çok sayfalıysa {page} içermeli (ör. .../page-{page}.html)
        start_page     ilk sayfa numarası (varsayılan 1)
        max_pages      en fazla kaç sayfa gezilsin (varsayılan 1)
        item_selector  her ürün kutusunun CSS seçicisi
        price_selector ürün kutusu İÇİNDEKİ fiyat seçicisi
        link_selector  ürün kutusu içindeki bağlantı (varsayılan "a")
        name_selector, name_attr, out_of_stock_selector  isteğe bağlı
    """
    session = session or requests.Session()
    if hasattr(session, "headers"):
        session.headers.update(HEADERS)

    template = spec["url"]
    start = int(spec.get("start_page", 1))
    max_pages = int(spec.get("max_pages", 1)) if "{page}" in template else 1
    stamp = _now()
    records = []

    for page in range(start, start + max_pages):
        page_url = template.replace("{page}", str(page))
        if not allowed_by_robots(page_url):
            print(f"[ATLANDI] robots.txt izin vermiyor: {page_url}")
            break
        response = _get(page_url, session, timeout, retries)
        if response is None:
            break  # sayfa yok (son sayfayı geçtik) ya da engellendik
        items = BeautifulSoup(response.content, "html.parser").select(spec["item_selector"])
        if not items:
            print(f"[UYARI] Üründe kutusu bulunamadı (item_selector'ı kontrol edin): {page_url}")
            break
        found = [r for r in (_parse_item(i, spec, page_url, stamp) for i in items) if r]
        print(f"  sayfa {page}: {len(found)} ürün")
        records.extend(found)
        time.sleep(delay)
    return records


def mock_listing(spec):
    """Liste sayfası için SAHTE çok ürünlü veri üretir (demo ve test için).
    Ürünlerin temel fiyatı sabittir, her çalıştırmada etrafında dalgalanır."""
    site = urlparse(spec["url"]).netloc or "mock.test"
    stamp = _now()
    records = []
    for i in range(1, int(spec.get("mock_count", 40)) + 1):
        base = 40 + random.Random(i).random() * 460
        price = base * random.uniform(0.80, 1.15)
        text = f"{price:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        records.append(
            {
                "timestamp": stamp,
                "name": f"Örnek Ürün {i:03d}",
                "url": f"https://{site}/mock/urun-{i:03d}",
                "price_raw": f"{text} TL",
                "in_stock": random.random() > 0.1,
            }
        )
    return records