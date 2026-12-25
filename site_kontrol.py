"""Aday bir sitenin bu projeye uygun olup olmadığını 10 saniyede kontrol eder.

Kullanım:
    python site_kontrol.py https://site.com/urun/123
    python site_kontrol.py https://site.com/urun/123 --price "1.299,90"
    python site_kontrol.py https://site.com/kategori --items "article.product_pod"   # liste sayfası
    python site_kontrol.py https://site.com/kategori --discover                      # seçicileri OTOMATİK bul

--price: Tarayıcıda o sayfada GÖRDÜĞÜNÜZ fiyatı yazarsanız, araç o fiyatın HTML'de
hangi elemanda durduğunu bulup size CSS seçici önerir.
"""
import argparse
import json
import re
from statistics import median

import requests
from bs4 import BeautifulSoup

import scraper

BLOCK_MARKERS = [
    "just a moment", "cf-chl", "cf-browser-verification", "captcha", "access denied",
    "attention required", "pardon our interruption", "unusual traffic", "bot detected",
]


def _selector_for(el):
    """Bir HTML elemanı için basit bir CSS seçici önerisi üretir."""
    if el.get("id"):
        return f"{el.name}#{el['id']}"
    classes = el.get("class") or []
    return el.name + "".join(f".{c}" for c in classes[:2])


def _price_variants(hint):
    plain = hint.replace(" ", "")
    nodot = plain.replace(".", "")
    return {plain, nodot, nodot.replace(",", "."), plain.replace(",", ".")} - {""}


PRICE_RE = re.compile(r"₺\s?\d|\d[\d.,]*\s?(?:TL|₺)", re.IGNORECASE)


def _price_nodes(soup):
    return [
        n for n in soup.find_all(string=lambda s: s and PRICE_RE.search(s))
        if n.parent is not None and n.parent.name not in ("script", "style", "noscript")
    ]


def discover_listing(html, min_items=5):
    """Liste sayfasında tekrar eden ÜRÜN KUTUSUNU ve içindeki fiyat/ad/bağlantı seçicilerini bulur.

    Mantık: sayfadaki her fiyat metninden yukarı doğru çıkılır. En az `min_items` kez tekrar eden,
    içinde bağlantı (a href) bulunan ve çok fazla fiyat içermeyen en küçük kutu, ürün kutusudur.
    Bulamazsa None döndürür."""
    text = html.decode("utf-8", errors="ignore") if isinstance(html, bytes) else html
    soup = BeautifulSoup(text, "html.parser")
    nodes = _price_nodes(soup)
    if len(nodes) < min_items:
        return None

    sigs = {}  # seçici -> {"els": {id: eleman}, "levels": [..]}
    for node in nodes:
        el, level = node.parent, 0
        while el is not None and el.name not in ("body", "html", "[document]") and level < 8:
            info = sigs.setdefault(_selector_for(el), {"els": {}, "levels": []})
            info["els"][id(el)] = el
            info["levels"].append(level)
            el, level = el.parent, level + 1

    candidates = []
    for sig, info in sigs.items():
        els = list(info["els"].values())
        if len(els) < min_items or not all(e.find("a", href=True) for e in els):
            continue
        price_counts = [len(_price_nodes(e)) for e in els]
        if median(price_counts) > 4 or min(price_counts) < 1:
            continue
        candidates.append((sum(info["levels"]) / len(info["levels"]), -len(els), sig, els))
    if not candidates:
        return None

    _, _, item_sel, els = sorted(candidates, key=lambda c: (c[0], c[1]))[0]
    first = els[0]

    prices, seen = [], set()
    for el in els[:3]:
        for node in _price_nodes(el):
            selector = _selector_for(node.parent)
            if selector not in seen:  # aynı seçiciyi bir kez, ilk ürünün örnek metniyle göster
                seen.add(selector)
                prices.append({"selector": selector, "text": node.strip()[:40]})

    link = first.find("a", href=True)
    titled = first.find("a", attrs={"title": True})
    heading = first.find(["h2", "h3", "h4", "h5"])
    return {
        "item_selector": item_sel,
        "count": len(soup.select(item_sel)),
        "price_candidates": prices[:6],
        "link_selector": _selector_for(link),
        "name_selector": _selector_for(titled) if titled else (_selector_for(heading) if heading else _selector_for(link)),
        "name_attr": "title" if titled else None,
        "sample_name": (titled["title"] if titled else (heading or link).get_text(strip=True))[:60],
    }


def inspect_html(html, price_hint=None, item_selector=None):
    """HTML'i inceler, bulguları sözlük olarak döndürür (ağ erişimi gerektirmez)."""
    text = html.decode("utf-8", errors="ignore") if isinstance(html, bytes) else html
    soup = BeautifulSoup(text, "html.parser")
    lower = text.lower()

    hits = []
    if price_hint:
        variants = _price_variants(price_hint)
        for node in soup.find_all(string=lambda s: s and any(v in s for v in variants)):
            parent = node.parent
            if parent is None or parent.name in ("script", "style"):
                continue
            hits.append({"selector": _selector_for(parent), "text": node.strip()[:60]})
            if len(hits) >= 5:
                break

    return {
        "structured": scraper.extract_structured(soup),
        "shopify": "cdn.shopify.com" in lower,
        "block_markers": [m for m in BLOCK_MARKERS if m in lower],
        "embedded_json": any(k in text for k in ("__NEXT_DATA__", "__INITIAL_STATE__", "__NUXT__")),
        "price_hits": hits,
        "has_price_hint": bool(price_hint),
        "item_count": len(soup.select(item_selector)) if item_selector else None,
    }


def check_url(url, price_hint=None, item_selector=None, discover=False):
    print(f"\n🔎 Kontrol ediliyor: {url}\n")
    score = 0

    allowed = scraper.allowed_by_robots(url)
    print(("✅" if allowed else "❌") + f" robots.txt: bu sayfanın çekilmesine {'izin veriyor' if allowed else 'İZİN VERMİYOR'}")
    score += 1 if allowed else -5

    try:
        response = requests.get(url, headers=scraper.HEADERS, timeout=15)
    except requests.RequestException as err:
        print(f"❌ Sayfaya ulaşılamadı: {err}")
        return
    ok = response.status_code == 200
    print(("✅" if ok else "❌") + f" HTTP durumu: {response.status_code}" + ("" if ok else "  (403/429 = büyük olasılıkla bot engeli)"))
    if not ok:
        print("\nSONUÇ: ❌ Bu site `requests` ile çekilemiyor. Başka bir site deneyin.")
        return
    score += 1

    info = inspect_html(response.content, price_hint, item_selector)
    if info["block_markers"]:
        print(f"⚠️  Bot koruması izleri var: {', '.join(info['block_markers'])}")
        score -= 2

    if info["structured"]:
        s = info["structured"]
        print(f"✅ Gömülü fiyat verisi (JSON-LD/meta) bulundu: {s['price']} {s['currency'] or ''}  | ürün: {s['name']}")
        print('   → urls.json\'da "price_selector": "auto" yazmanız yeterli.')
        score += 3
    else:
        print("➖ JSON-LD/meta fiyat verisi yok.")

    if info["shopify"]:
        print("ℹ️  Shopify sitesi: ürün adresinin sonuna .js ekleyince (örn. /products/x.js) fiyat JSON olarak da gelir.")

    if info["has_price_hint"]:
        if info["price_hits"]:
            print("✅ Girdiğiniz fiyat HTML'de bulundu. CSS seçici adayları:")
            for h in info["price_hits"]:
                print(f"     {h['selector']:<35} → \"{h['text']}\"")
            print("   → Bunlardan birini urls.json'da \"price_selector\" olarak deneyin.")
            score += 2
        else:
            print("❌ Girdiğiniz fiyat ham HTML'de YOK: sayfa fiyatı JavaScript ile yüklüyor olabilir.")
            if info["embedded_json"]:
                print("   (Sayfada gömülü JSON verisi var, fiyat orada olabilir ama bu proje için zor.)")
            score -= 2

    if item_selector:
        n = info["item_count"]
        if n:
            print(f"✅ Liste sayfası: '{item_selector}' ile {n} ürün kutusu bulundu → urls.json'da \"type\": \"listing\" kullanabilirsiniz.")
            score += 2
        else:
            print(f"❌ '{item_selector}' ile hiç ürün kutusu bulunamadı, seçiciyi kontrol edin.")
            score -= 1

    if discover:
        found = discover_listing(response.content)
        if not found:
            print("❌ Otomatik keşif: tekrar eden ürün kutusu bulunamadı (fiyat JavaScript ile yükleniyor ya da liste sayfası değil).")
            score -= 1
        else:
            print(f"✅ Ürün kutusu bulundu: {found['item_selector']}  ({found['count']} adet), örnek ürün: \"{found['sample_name']}\"")
            print("   Kutu içindeki fiyat adayları (HANGİSİ güncel/indirimli fiyat? sayfadakiyle karşılaştırın):")
            for c in found["price_candidates"]:
                print(f"     {c['selector']:<30} → \"{c['text']}\"")
            spec = {
                "type": "listing",
                "url": url,
                "max_pages": 1,
                "item_selector": found["item_selector"],
                "link_selector": found["link_selector"],
                "name_selector": found["name_selector"],
                **({"name_attr": found["name_attr"]} if found["name_attr"] else {}),
                "price_selector": found["price_candidates"][-1]["selector"] if found["price_candidates"] else "<fiyat seçicisi>",
                "drop_pct": 10,
            }
            print("\n   urls.json için başlangıç kaydı (price_selector'ı yukarıdaki adaylardan doğru olanla değiştirin;")
            print("   çok sayfalıysa adreste sayfa numarası yerine {page} yazın):\n")
            print(json.dumps(spec, ensure_ascii=False, indent=2))
            score += 2

    verdict = "✅ UYGUN, bu siteyle devam edebilirsiniz" if score >= 4 else \
              "⚠️  SINIRDA, seçici bulunamıyorsa başka bir ürün/site deneyin" if score >= 2 else \
              "❌ UYGUN DEĞİL, başka bir site seçin"
    print(f"\nSONUÇ: {verdict}\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Aday site uygunluk kontrolü")
    parser.add_argument("url")
    parser.add_argument("--price", help="sayfada gördüğünüz fiyat, örn. \"1.299,90\"")
    parser.add_argument("--items", help="liste sayfası için ürün kutusu seçicisi, örn. \"article.product_pod\"")
    parser.add_argument("--discover", action="store_true", help="liste sayfasındaki ürün kutusunu ve seçicileri otomatik bul")
    args = parser.parse_args()
    check_url(args.url, args.price, args.items, args.discover)