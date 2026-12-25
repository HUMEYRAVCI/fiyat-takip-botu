"""Ana çalıştırma dosyası: kazı -> temizle -> kaydet -> analiz et -> raporla.

Kullanım:
    python main.py          # gerçek siteleri tarar
    python main.py --demo   # sahte veriyle çalışır (geliştirme/test için)
"""
import argparse
import json
from pathlib import Path

import notifier
import processor
import reporter
import scraper

BASE_DIR = Path(__file__).resolve().parent
URLS_PATH = BASE_DIR / "urls.json"
DEMO_HISTORY = BASE_DIR / "data" / "demo_prices.csv"  # sahte veri gerçek geçmişi bozmasın


def load_products(path=URLS_PATH):
    """urls.json dosyasını okur ve temel hataları baştan yakalar."""
    products = json.loads(Path(path).read_text(encoding="utf-8"))
    for i, p in enumerate(products, start=1):
        for key in ("url", "target_price"):
            if key not in p:
                raise ValueError(f"urls.json: {i}. üründe '{key}' alanı eksik")
        try:
            p["target_price"] = float(p["target_price"])
        except (TypeError, ValueError):
            raise ValueError(f"urls.json: {i}. üründe 'target_price' sayı olmalı")
        p.setdefault("name", p["url"])
    return products


def run(demo=False):
    products = load_products()

    records = scraper.mock_scrape(products) if demo else scraper.scrape_all(products)
    print(f"{len(records)}/{len(products)} ürün verisi çekildi.")

    history_path = DEMO_HISTORY if demo else processor.HISTORY_PATH
    clean = processor.clean_records(records)
    history = processor.append_history(clean, history_path)
    analysis = processor.analyze(history, products)

    if analysis.empty:
        print("Analiz edilecek veri yok.")
        return None

    for _, r in analysis.iterrows():
        mark = "🎯" if r["newly_below"] else ("📉" if r["dropped"] else "  ")
        print(f"{mark} {r['name']}: {r['current_price']:.2f} (hedef {r['target_price']:.2f})")

    report = reporter.generate_report(analysis, history)
    if report:
        print(f"Rapor oluşturuldu: {report}")
        sent = notifier.notify(analysis, report, dry_run=demo)
        if sent and sent != ["dry-run"]:
            print("Bildirim gönderildi: " + ", ".join(sent))
    else:
        print("Hedefe yeni ulaşan ürün yok, rapor üretilmedi.")
    return analysis


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Akıllı Fiyat Takip Botu")
    parser.add_argument("--demo", action="store_true", help="sahte veriyle çalıştır")
    run(demo=parser.parse_args().demo)
