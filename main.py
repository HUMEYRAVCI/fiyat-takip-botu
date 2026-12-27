"""Ana çalıştırma dosyası: gerçek siteleri tara -> temizle -> kaydet -> analiz et -> raporla & bildir.

Kullanım:
    python main.py
"""
import json
from pathlib import Path

import pandas as pd

import notifier
import processor
import reporter
import scraper

BASE_DIR = Path(__file__).resolve().parent
URLS_PATH = BASE_DIR / "urls.json"


def load_products(path=URLS_PATH):
    """urls.json dosyasını okur ve temel hataları baştan yakalar.
    Hem tekil kitapları hem de 'type': 'listing' kategori kaynaklarını destekler.
    """
    specs = json.loads(Path(path).read_text(encoding="utf-8"))
    for i, p in enumerate(specs, start=1):
        if "url" not in p or not str(p["url"]).strip():
            raise ValueError(f"urls.json: {i}. kayıtta 'url' alanı eksik")
        raw_target = p.get("target_price")
        if raw_target in (None, ""):
            p["target_price"] = None
        else:
            try:
                p["target_price"] = float(raw_target)
            except (TypeError, ValueError):
                raise ValueError(f"urls.json: {i}. kayıtta 'target_price' sayı olmalı")
        p["category"] = str(p.get("category") or "Genel").strip() or "Genel"
        p.setdefault("name", p["url"])
    return specs


def run():
    specs = load_products()
    records = scraper.scrape_all_sources(specs, delay=2.5)
    print(f"Toplam {len(records)} gerçek kitap verisi çekildi.")

    if not records:
        print("[HATA] Hiç gerçek kitap verisi çekilemedi (site erişim engeli veya ağ hatası).")
        return None

    clean = processor.clean_records(records)
    history = processor.append_history(clean, processor.HISTORY_PATH)
    tracked = processor.tracked_products(history, specs)
    analysis = processor.analyze(history, tracked)

    if analysis.empty:
        print("Analiz edilecek veri yok.")
        return None

    alerts = processor.alert_mask(analysis)
    hits = analysis[alerts]
    print(f"Takip edilen toplam kitap: {len(analysis)} | Fiyatı düşen / fırsat: {len(hits)}")

    # Çok kitap varsa terminal ekranını doldurmamak için yalnızca fiyatı düşenleri (ilk 25) listele
    to_print = analysis if len(analysis) <= 20 else hits.head(25)
    for idx, r in to_print.iterrows():
        mark = "📉" if bool(alerts.loc[idx]) else ("↘️" if r["dropped"] else "  ")
        cat = r["category"] if "category" in r.index and pd.notna(r["category"]) else "Genel"
        if pd.notna(r["target_price"]):
            extra = f" (hedef {r['target_price']:.2f} TL)"
        elif pd.notna(r["previous_price"]):
            extra = f" (önceki {r['previous_price']:.2f} TL)"
        else:
            extra = " (ilk kayıt)"
        print(f"{mark} [{cat}] {r['name']}: {r['current_price']:.2f} TL{extra}")

    report = reporter.generate_report(analysis, history)
    if report:
        print(f"Rapor oluşturuldu: {report}")
        sent = notifier.notify(analysis, report)
        if sent:
            print("Bildirim gönderildi: " + ", ".join(sent))
    else:
        print("Fiyatı düşen yeni kitap yok, rapor üretilmedi.")
    return analysis


if __name__ == "__main__":
    if run() is None:
        raise SystemExit(1)
