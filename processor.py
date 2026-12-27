"""Veri temizleme, geçmiş yönetimi ve fiyat analizi modülü."""
import re
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
HISTORY_PATH = BASE_DIR / "data" / "prices.csv"
HISTORY_COLUMNS = ["timestamp", "name", "url", "price", "in_stock", "category"]
ANALYSIS_COLUMNS = [
    "name", "category", "site", "group", "url", "current_price", "previous_price", "change_pct",
    "lowest_price", "target_price", "below_target", "newly_below", "dropped", "should_alert", "in_stock",
]


def parse_price(text):
    """'1.299,90 TL', '₺1299,90', '1,299.90', '276,23TL' gibi metinleri float'a çevirir."""
    if text is None or (isinstance(text, float) and pd.isna(text)):
        return None
    if isinstance(text, (int, float)):
        return float(text)

    match = re.search(r"\d{1,3}(?:[\s\u00a0]\d{3})+(?:[.,]\d{1,2})?(?!\d)|\d[\d.,]*", str(text))
    if not match:
        return None
    s = re.sub(r"[\s\u00a0]", "", match.group(0)).rstrip(".,")
    if not s:
        return None

    if "." in s and "," in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        head, _, tail = s.rpartition(",")
        if s.count(",") > 1 or len(tail) == 3:
            s = s.replace(",", "")
        else:
            s = head.replace(",", "") + "." + tail
    elif "." in s:
        head, _, tail = s.rpartition(".")
        if s.count(".") > 1 or len(tail) == 3:
            s = s.replace(".", "")

    try:
        return float(s)
    except ValueError:
        return None


def _normalize_category(series):
    return series.fillna("Genel").astype(str).str.strip().replace("", "Genel")


def clean_records(records):
    """Scraper'dan gelen ham kayıtları temiz bir DataFrame'e çevirir."""
    if not records:
        return pd.DataFrame(columns=HISTORY_COLUMNS)

    df = pd.DataFrame(records)
    if "in_stock" not in df:
        df["in_stock"] = True
    if "category" not in df:
        df["category"] = "Genel"

    df["price"] = df["price_raw"].apply(parse_price)
    df["name"] = df["name"].astype(str).str.split().str.join(" ")
    df["in_stock"] = df["in_stock"].fillna(True).astype(bool)
    df["category"] = _normalize_category(df["category"])
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")

    df = df.dropna(subset=["price", "timestamp", "url"])
    df = df[df["price"] > 0]
    return df[HISTORY_COLUMNS].reset_index(drop=True)


def append_history(df, path=HISTORY_PATH):
    """Temiz veriyi geçmiş CSV'ye ekler, tekrar eden kayıtları atar."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    if path.exists():
        old = pd.read_csv(path, parse_dates=["timestamp"])
        if "category" not in old.columns:
            old["category"] = "Genel"
        df = pd.concat([old, df], ignore_index=True)

    if "category" not in df.columns:
        df["category"] = "Genel"
    df["category"] = _normalize_category(df["category"])

    df = (
        df.drop_duplicates(subset=["timestamp", "url"])
        .sort_values(["url", "timestamp"])
        .reset_index(drop=True)
    )
    df[HISTORY_COLUMNS].to_csv(path, index=False, encoding="utf-8-sig")
    return df[HISTORY_COLUMNS]


def load_history(path=HISTORY_PATH):
    path = Path(path)
    if not path.exists():
        return pd.DataFrame(columns=HISTORY_COLUMNS)
    df = pd.read_csv(path, parse_dates=["timestamp"])
    if "category" not in df.columns:
        df["category"] = "Genel"
    df["category"] = _normalize_category(df["category"])
    return df[HISTORY_COLUMNS]


def filter_history(history, name_contains=None, max_price=None, only_in_stock=False):
    """Geçmiş veriyi isme, fiyata ve stok durumuna göre filtreler."""
    df = history
    if name_contains:
        df = df[df["name"].str.contains(name_contains, case=False, na=False)]
    if max_price is not None:
        df = df[df["price"] <= max_price]
    if only_in_stock:
        df = df[df["in_stock"]]
    return df


def analyze(history, products):
    """Her kitap için güncel fiyatı geçmişle ve varsa hedef fiyatla karşılaştırır."""
    rows = []
    if history.empty:
        return pd.DataFrame(columns=ANALYSIS_COLUMNS)

    has_cat = "category" in history.columns
    groups = {u: g.sort_values("timestamp") for u, g in history.groupby("url", sort=False)}
    for product in products:
        h = groups.get(product["url"])
        if h is None or h.empty:
            continue

        latest = h.iloc[-1]
        previous = h.iloc[-2]["price"] if len(h) > 1 else None
        raw_target = product.get("target_price")
        target = float(raw_target) if raw_target is not None and not pd.isna(raw_target) else None
        change = (latest["price"] - previous) / previous * 100 if previous else None

        dropped = bool(previous is not None and latest["price"] < previous)
        below = bool(target is not None and latest["price"] <= target)
        newly_below = bool(below and (previous is None or previous > target))
        should_alert = newly_below if target is not None else dropped

        raw_cat = product.get("category")
        if (not raw_cat or str(raw_cat).strip() in ("", "Genel")) and has_cat:
            hist_cats = [str(c).strip() for c in h["category"].dropna() if str(c).strip() not in ("", "Genel")]
            raw_cat = hist_cats[-1] if hist_cats else "Genel"
        category = str(raw_cat or "Genel").strip() or "Genel"

        rows.append(
            {
                "name": product.get("name", latest["name"]),
                "category": category,
                "site": product.get("site") or urlparse(product["url"]).netloc.removeprefix("www.") or "-",
                "group": product.get("group"),
                "url": product["url"],
                "current_price": latest["price"],
                "previous_price": previous,
                "change_pct": change,
                "lowest_price": h["price"].min(),
                "target_price": target,
                "below_target": below,
                "newly_below": newly_below,
                "dropped": dropped,
                "should_alert": should_alert,
                "in_stock": bool(latest["in_stock"]),
            }
        )
    return pd.DataFrame(rows, columns=ANALYSIS_COLUMNS)


def alert_mask(analysis):
    """Rapor ve bildirim üretilecek satırları seçer (tek doğruluk kaynağı).
    Hedef fiyat tanımlıysa hedefe yeni ulaşmayı, tanımlı değilse önceki fiyattan düşüşü esas alır.
    """
    if analysis.empty:
        return pd.Series(dtype=bool, index=analysis.index)
    has_target = (
        analysis["target_price"].notna()
        if "target_price" in analysis.columns
        else pd.Series(True, index=analysis.index)
    )
    newly = analysis["newly_below"].fillna(False).astype(bool)
    dropped = (
        analysis["dropped"].fillna(False).astype(bool)
        if "dropped" in analysis.columns
        else pd.Series(False, index=analysis.index)
    )
    return (has_target & newly) | (~has_target & dropped)


def compare_sites(analysis):
    """Aynı `group` etiketine sahip ürünleri farklı siteler arasında karşılaştırır."""
    columns = ["group", "cheapest_site", "cheapest_price", "priciest_site", "priciest_price", "saving", "saving_pct"]
    grouped = analysis.dropna(subset=["group"])
    rows = []
    for group, part in grouped.groupby("group"):
        if part["site"].nunique() < 2:
            continue
        candidates = part[part["in_stock"]] if part["in_stock"].any() else part
        cheapest = candidates.loc[candidates["current_price"].idxmin()]
        priciest = part.loc[part["current_price"].idxmax()]
        saving = priciest["current_price"] - cheapest["current_price"]
        rows.append(
            {
                "group": group,
                "cheapest_site": cheapest["site"],
                "cheapest_price": cheapest["current_price"],
                "priciest_site": priciest["site"],
                "priciest_price": priciest["current_price"],
                "saving": saving,
                "saving_pct": saving / priciest["current_price"] * 100,
            }
        )
    return pd.DataFrame(rows, columns=columns)


def auto_products(history, urls, spec):
    """Liste sayfasından bulunan kitaplar için takip kaydı üretir.
    drop_pct verilmemişse target_price=None olur ve mevcut fiyatından her düşüşte uyarır."""
    drop = spec.get("drop_pct")
    site = spec.get("site") or urlparse(spec["url"]).netloc.removeprefix("www.")
    default_cat = str(spec.get("category") or "Genel").strip() or "Genel"
    has_cat = "category" in history.columns
    groups = {u: g.sort_values("timestamp") for u, g in history.groupby("url", sort=False)}
    products = []
    for url in urls:
        h = groups.get(url)
        if h is None or h.empty:
            continue
        cat = default_cat
        if has_cat:
            cats = [str(c).strip() for c in h["category"].dropna() if str(c).strip() not in ("", "Genel")]
            if cats:
                cat = cats[-1]
        target = round(float(h["price"].iloc[0]) * (1 - float(drop) / 100), 2) if drop is not None else None
        products.append(
            {
                "name": h["name"].iloc[-1],
                "category": cat,
                "url": url,
                "site": site,
                "group": None,
                "target_price": target,
            }
        )
    return products


def tracked_products(history, specs):
    """urls.json'daki tekil kitaplar + kategori sayfalarından keşfedilen tüm gerçek kitapları döndürür."""
    manual = [p for p in specs if p.get("type") != "listing"]
    tracked = list(manual)
    seen = {p["url"] for p in manual}

    listing_specs = [s for s in specs if s.get("type") == "listing"]
    if not listing_specs or history.empty:
        return tracked

    has_cat = "category" in history.columns
    listing_domains = {urlparse(s["url"]).netloc for s in listing_specs}
    drop_by_cat = {
        (str(s.get("category") or "Genel").strip() or "Genel"): s.get("drop_pct")
        for s in listing_specs
    }
    drop_by_domain = {urlparse(s["url"]).netloc: s.get("drop_pct") for s in listing_specs}

    for url, g in history.groupby("url", sort=False):
        if url in seen:
            continue
        netloc = urlparse(url).netloc
        if netloc not in listing_domains:
            continue
        g = g.sort_values("timestamp")
        cat = "Genel"
        if has_cat:
            cats = [str(c).strip() for c in g["category"].dropna() if str(c).strip() not in ("", "Genel")]
            if cats:
                cat = cats[-1]
        drop_pct = drop_by_cat.get(cat, drop_by_domain.get(netloc))
        target = round(float(g["price"].iloc[0]) * (1 - float(drop_pct) / 100), 2) if drop_pct is not None else None
        tracked.append(
            {
                "name": g["name"].iloc[-1],
                "category": cat,
                "url": url,
                "site": netloc.removeprefix("www.") or "-",
                "group": None,
                "target_price": target,
            }
        )
        seen.add(url)
    return tracked
