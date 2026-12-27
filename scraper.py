"""Web kazıma modülü: gerçek tekil ürün sayfaları ve çok kategorili liste sayfalarını çeker.

processor.py ile arasındaki SÖZLEŞME: her kayıt şu anahtarları içerir:
    {
        "timestamp": "2026-12-27 18:30:00",
        "name":      "Kitap adı",
        "url":       "https://...",
        "price_raw": "276,23TL",
        "in_stock":  True,
        "category":  "Edebiyat",
    }
"""
import json
import time
from datetime import datetime
from urllib.parse import urljoin, urlparse, urlunparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

try:
    from curl_cffi import requests as _cffi_requests
except ImportError:
    _cffi_requests = None

IMPERSONATE_PROFILE = "chrome124"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
}
_BROWSER_LANG_HEADERS = {
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
}
_ROBOTS_CACHE = {}

_HTTP_ERRORS = (requests.HTTPError,)
_REQ_ERRORS = (requests.RequestException,)
if _cffi_requests is not None:
    _cffi_http = getattr(_cffi_requests, "HTTPError", None)
    _cffi_req = getattr(_cffi_requests, "RequestsError", None)
    if _cffi_http:
        _HTTP_ERRORS = _HTTP_ERRORS + (_cffi_http,)
    if _cffi_req:
        _REQ_ERRORS = _REQ_ERRORS + (_cffi_req,)


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _new_session():
    """Kuruluysa Chrome TLS parmak izli curl_cffi oturumu, yoksa standart requests oturumu açar."""
    if _cffi_requests is not None:
        session = _cffi_requests.Session(impersonate=IMPERSONATE_PROFILE)
        session.headers.update(_BROWSER_LANG_HEADERS)
        return session
    session = requests.Session()
    session.headers.update(HEADERS)
    return session


def _prepare_session(session):
    """Dışarıdan oturum verilmezse yenisini oluşturur; verilen oturuma dil başlığı ekler."""
    if session is None:
        return _new_session()
    if isinstance(session, requests.Session):
        session.headers.update(HEADERS)
    elif hasattr(session, "headers"):
        session.headers.setdefault("Accept-Language", _BROWSER_LANG_HEADERS["Accept-Language"])
    return session


def _canonical_url(url):
    """Kitapyurdu gibi sitelerdeki ?path=1_128 takip parametrelerini temizler."""
    parts = urlparse(url)
    if "kitapyurdu.com" in parts.netloc and "/kitap/" in parts.path:
        return urlunparse((parts.scheme, parts.netloc, parts.path, "", "", ""))
    return url


def allowed_by_robots(url, session=None):
    """Sitenin robots.txt dosyası bu sayfanın çekilmesine izin veriyor mu?"""
    parts = urlparse(url)
    base = f"{parts.scheme}://{parts.netloc}"
    if base not in _ROBOTS_CACHE:
        parser = RobotFileParser()
        try:
            client = _prepare_session(session)
            response = client.get(f"{base}/robots.txt", timeout=10)
            if response.status_code == 200:
                parser.parse(response.text.splitlines())
            else:
                parser = None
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
    """Sayfaya gömülü JSON-LD veya meta fiyat bilgisini çıkarır."""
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


def _is_cffi_session(session):
    return _cffi_requests is not None and isinstance(session, _cffi_requests.Session)


def _stateless_cffi_get(url, timeout, attempt):
    """Kopmuş oturum sonrası taze TLS el sıkışması ile tekil istek atar."""
    kwargs = {
        "impersonate": IMPERSONATE_PROFILE,
        "headers": _BROWSER_LANG_HEADERS,
        "timeout": timeout,
    }
    if attempt >= 3:
        kwargs["http_version"] = "v1"
    response = _cffi_requests.get(url, **kwargs)
    response.raise_for_status()
    return response


def _get(url, session, timeout, retries):
    """Hata olursa birkaç kez dener. 403/404'te boşuna beklemez; SSL kopmasında taze oturum dener."""
    for attempt in range(1, retries + 1):
        try:
            if attempt == 1 or not _is_cffi_session(session):
                response = session.get(url, timeout=timeout)
                response.raise_for_status()
            else:
                response = _stateless_cffi_get(url, timeout, attempt)
            return response
        except _HTTP_ERRORS as err:
            resp = getattr(err, "response", None)
            status = getattr(resp, "status_code", None)
            print(f"[HATA] {url} -> HTTP {status}")
            if status in (403, 404):
                return None
        except _REQ_ERRORS as err:
            resp = getattr(err, "response", None)
            status = getattr(resp, "status_code", None)
            if status in (403, 404):
                print(f"[HATA] {url} -> HTTP {status}")
                return None
            err_text = str(err)
            print(f"[UYARI] {url} deneme {attempt}/{retries}: {err_text}")
            if _is_cffi_session(session) and ("SSL_connect" in err_text or "curl: (35)" in err_text):
                try:
                    session.close()
                except Exception:
                    pass
        if attempt < retries:
            time.sleep(2 * attempt)
    return None


def scrape_product(product, session=None, timeout=25, retries=4):
    """Tek bir ürün sayfasını çeker. Başarısız olursa None döndürür."""
    session = _prepare_session(session)

    response = _get(product["url"], session, timeout, retries)
    if response is None:
        return None

    soup = BeautifulSoup(response.content, "html.parser")
    selector = product.get("price_selector", "")
    out_selector = product.get("out_of_stock_selector")

    if selector in ("auto", "jsonld"):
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
        "url": _canonical_url(product["url"]),
        "price_raw": price_raw,
        "in_stock": in_stock,
        "category": str(product.get("category") or "Genel").strip() or "Genel",
    }


def scrape_all(products, delay=5):
    """Tekil ürün listesini sırayla çeker."""
    session = _new_session()
    records = []
    for product in products:
        if not allowed_by_robots(product["url"], session=session):
            print(f"[ATLANDI] robots.txt izin vermiyor: {product['url']}")
            continue
        record = scrape_product(product, session=session)
        if record:
            records.append(record)
        time.sleep(delay)
    return records


def _parse_item(item, spec, page_url, stamp):
    """Kategori/liste sayfasındaki tek bir kitap kartından kayıt çıkarır."""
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
        "url": _canonical_url(urljoin(page_url, link_el["href"])),
        "price_raw": price_el.get_text(strip=True),
        "in_stock": not (out_selector and item.select_one(out_selector)),
        "category": str(spec.get("category") or "Genel").strip() or "Genel",
    }


def scrape_listing(spec, session=None, delay=1.5, timeout=25, retries=4):
    """Bir kategori/liste sayfasını (ve sayfalarını) gezip içindeki tüm kitapları çeker."""
    session = _prepare_session(session)

    template = spec["url"]
    start = int(spec.get("start_page", 1))
    max_pages = int(spec.get("max_pages", 1)) if "{page}" in template else 1
    stamp = _now()
    records = []
    cat_label = spec.get("category") or spec["url"]

    for page in range(start, start + max_pages):
        page_url = template.replace("{page}", str(page))
        if not allowed_by_robots(page_url, session=session):
            print(f"[ATLANDI] robots.txt izin vermiyor: {page_url}")
            break
        response = _get(page_url, session, timeout, retries)
        if response is None:
            break
        items = BeautifulSoup(response.content, "html.parser").select(spec["item_selector"])
        if not items:
            print(f"[UYARI] Kitap kartı bulunamadı (item_selector kontrol edin): {page_url}")
            break
        found = [r for r in (_parse_item(i, spec, page_url, stamp) for i in items) if r]
        print(f"  [{cat_label}] sayfa {page}: {len(found)} kitap")
        records.extend(found)
        time.sleep(delay)
    return records


def scrape_all_sources(specs, delay=2.5):
    """urls.json'daki hem tekil kitapları hem de kategori sayfalarını tarar.
    Aynı taramada birden fazla kategoride çıkan kitapları URL'ye göre tekilleştirir.
    """
    session = _new_session()
    records = []
    seen_urls = set()

    for spec in specs:
        if spec.get("type") == "listing":
            batch = scrape_listing(spec, session=session, delay=delay)
        else:
            if not allowed_by_robots(spec["url"], session=session):
                print(f"[ATLANDI] robots.txt izin vermiyor: {spec['url']}")
                continue
            rec = scrape_product(spec, session=session)
            batch = [rec] if rec else []
            time.sleep(delay)

        for rec in batch:
            if rec["url"] not in seen_urls:
                seen_urls.add(rec["url"])
                records.append(rec)
    return records
