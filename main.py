"""Ana çalıştırma dosyası: kazı -> temizle -> kaydet -> analiz et -> raporla.

Kullanım:
    python main.py          # gerçek siteleri tarar
    python main.py --demo   # sahte veriyle çalışır (geliştirme/test için)
"""
import argparse
import json
from pathlib import Path

import pandas as pd

import notifier
import processor
import reporter
import scraper

BASE_DIR = Path(__file__).resolve().parent
URLS_PATH = BASE_DIR / "urls.json"
DEMO_HISTORY = BASE_DIR / "data" / "demo_prices.csv"  # sahte veri gerçek geçmişi bozmasın


def load_products(path=URLS_PATH):
    """urls.json dosyasını okur ve temel hataları baştan yakalar.
    target_price isteğe bağlıdır: verilmezse kitap önceki fiyatından düştüğünde bildirim üretir.
    """
    products = json.loads(Path(path).read_text(encoding="utf-8"))
    for i, p in enumerate(products, start=1):
        if "url" not in p or not str(p["url"]).strip():
            raise ValueError(f"urls.json: {i}. kitapta 'url' alanı eksik")
        raw_target = p.get("target_price")
        if raw_target in (None, ""):
            p["target_price"] = None
        else:
            try:
                p["target_price"] = float(raw_target)
            except (TypeError, ValueError):
                raise ValueError(f"urls.json: {i}. kitapta 'target_price' sayı olmalı")
        p["category"] = str(p.get("category") or "Genel").strip() or "Genel"
        p.setdefault("name", p["url"])
    return products


def run(demo=False):
    products = load_products()

    records = scraper.mock_scrape(products) if demo else scraper.scrape_all(products)
    print(f"{len(records)}/{len(products)} kitap verisi çekildi.")

    history_path = DEMO_HISTORY if demo else processor.HISTORY_PATH
    clean = processor.clean_records(records)
    history = processor.append_history(clean, history_path)
    analysis = processor.analyze(history, products)

    if analysis.empty:
        print("Analiz edilecek veri yok.")
        return None

    alerts = processor.alert_mask(analysis)
    for idx, r in analysis.iterrows():
        alert = bool(alerts.loc[idx])
        mark = "📉" if alert else ("↘️" if r["dropped"] else "  ")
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
        sent = notifier.notify(analysis, report, dry_run=demo)
        if sent and sent != ["dry-run"]:
            print("Bildirim gönderildi: " + ", ".join(sent))
    else:
        print("Fiyatı düşen yeni kitap yok, rapor üretilmedi.")
    return analysis


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Akıllı Kitap Fiyat Takip Botu")
    parser.add_argument("--demo", action="store_true", help="sahte veriyle çalıştır")
    run(demo=parser.parse_args().demo)
