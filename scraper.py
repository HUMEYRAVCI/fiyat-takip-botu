"""Web kazıma modülü (Hümeyra).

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
    url, name, target_price, price_selector (zorunlu),
    name_selector, out_of_stock_selector (isteğe bağlı)
"""
import random
import time
from datetime import datetime
from urllib.parse import urlparse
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

    price_el = soup.select_one(product.get("price_selector", "")) if product.get("price_selector") else None
    if price_el is None:
        print(f"[UYARI] Fiyat bulunamadı (seçiciyi kontrol edin): {product['url']}")
        return None

    name_el = soup.select_one(product["name_selector"]) if product.get("name_selector") else None
    name = name_el.get_text(strip=True) if name_el else product.get("name", "")

    out_selector = product.get("out_of_stock_selector")
    in_stock = not (out_selector and soup.select_one(out_selector))

    return {
        "timestamp": _now(),
        "name": name,
        "url": product["url"],
        "price_raw": price_el.get_text(strip=True),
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
        price = product["target_price"] * random.uniform(0.85, 1.25)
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
