"""Veri temizleme, geçmiş yönetimi ve fiyat analizi modülü."""
import re
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
HISTORY_PATH = BASE_DIR / "data" / "prices.csv"
HISTORY_COLUMNS = ["timestamp", "name", "url", "price", "in_stock"]
ANALYSIS_COLUMNS = [
    "name", "site", "group", "url", "current_price", "previous_price", "change_pct",
    "lowest_price", "target_price", "below_target", "newly_below", "dropped", "in_stock",
]


def parse_price(text):
    """'1.299,90 TL', '₺1299,90', '1,299.90' gibi metinleri float'a çevirir.
    Çevrilemezse None döndürür."""
    if text is None or (isinstance(text, float) and pd.isna(text)):
        return None
    if isinstance(text, (int, float)):
        return float(text)

    s = re.sub(r"[^\d.,]", "", str(text))
    if not s:
        return None

    if "." in s and "," in s:
        # Sonda olan ayraç ondalık ayraçtır
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        head, _, tail = s.rpartition(",")
        if s.count(",") > 1 or len(tail) == 3:
            s = s.replace(",", "")          # binlik ayraç
        else:
            s = head.replace(",", "") + "." + tail  # ondalık virgül
    elif "." in s:
        head, _, tail = s.rpartition(".")
        if s.count(".") > 1 or len(tail) == 3:
            s = s.replace(".", "")          # binlik ayraç (Türkçe: 1.299)

    try:
        return float(s)
    except ValueError:
        return None


def clean_records(records):
    """Scraper'dan gelen ham kayıtları temiz bir DataFrame'e çevirir."""
    if not records:
        return pd.DataFrame(columns=HISTORY_COLUMNS)

    df = pd.DataFrame(records)
    if "in_stock" not in df:
        df["in_stock"] = True

    df["price"] = df["price_raw"].apply(parse_price)
    df["name"] = df["name"].astype(str).str.split().str.join(" ")  # fazla boşlukları sil
    df["in_stock"] = df["in_stock"].fillna(True).astype(bool)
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
        df = pd.concat([old, df], ignore_index=True)

    df = (
        df.drop_duplicates(subset=["timestamp", "url"])
        .sort_values(["url", "timestamp"])
        .reset_index(drop=True)
    )
    df.to_csv(path, index=False, encoding="utf-8-sig")
    return df


def load_history(path=HISTORY_PATH):
    path = Path(path)
    if not path.exists():
        return pd.DataFrame(columns=HISTORY_COLUMNS)
    return pd.read_csv(path, parse_dates=["timestamp"])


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
    """Her ürün için güncel fiyatı geçmişle ve hedef fiyatla karşılaştırır."""
    rows = []
    for product in products:
        h = history[history["url"] == product["url"]].sort_values("timestamp")
        if h.empty:
            continue

        latest = h.iloc[-1]
        previous = h.iloc[-2]["price"] if len(h) > 1 else None
        target = float(product["target_price"])
        change = (latest["price"] - previous) / previous * 100 if previous else None

        below = bool(latest["price"] <= target)
        rows.append(
            {
                "name": product.get("name", latest["name"]),
                "site": product.get("site") or urlparse(product["url"]).netloc.removeprefix("www.") or "-",
                "group": product.get("group"),
                "url": product["url"],
                "current_price": latest["price"],
                "previous_price": previous,
                "change_pct": change,
                "lowest_price": h["price"].min(),
                "target_price": target,
                "below_target": below,
                # Hedefe ŞİMDİ ulaştı mı? (önceki fiyat hedefin üstündeydi ya da ilk kayıt)
                "newly_below": bool(below and (previous is None or previous > target)),
                "dropped": bool(previous is not None and latest["price"] < previous),
                "in_stock": bool(latest["in_stock"]),
            }
        )
    return pd.DataFrame(rows, columns=ANALYSIS_COLUMNS)


def compare_sites(analysis):
    """Aynı `group` etiketine sahip ürünleri farklı siteler arasında karşılaştırır.
    Her grup için en ucuz siteyi ve fiyat farkını döndürür.
    Not: Karşılaştırılan ürünlerin para birimi aynı olmalıdır."""
    columns = ["group", "cheapest_site", "cheapest_price", "priciest_site", "priciest_price", "saving", "saving_pct"]
    grouped = analysis.dropna(subset=["group"])
    rows = []
    for group, part in grouped.groupby("group"):
        if part["site"].nunique() < 2:
            continue
        candidates = part[part["in_stock"]] if part["in_stock"].any() else part  # stoktakileri öncele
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
