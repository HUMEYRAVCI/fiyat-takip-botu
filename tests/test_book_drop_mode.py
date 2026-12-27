"""Kitap kategorileri ve 'fiyati mevcut fiyatindan dusunce uyar' modu testleri."""
import json

import pandas as pd

import main
import notifier
import processor
import reporter
import scraper


def test_drop_alert_without_target_price():
    products = [
        {"name": "Suç ve Ceza", "category": "Dünya Klasikleri", "url": "https://kitapyurdu.com/1"},
        {"name": "1984", "url": "https://kitapyurdu.com/2"},
    ]

    # 1. tarama: ilk kayit, henuz dusus yok -> bildirim olmamali
    h1 = processor.clean_records([
        {"timestamp": "2026-12-27 10:00:00", "name": "Suç ve Ceza", "url": "https://kitapyurdu.com/1", "price_raw": "200,00 TL", "in_stock": True},
        {"timestamp": "2026-12-27 10:00:00", "name": "1984", "url": "https://kitapyurdu.com/2", "price_raw": "50,00 TL", "in_stock": True},
    ])
    a1 = processor.analyze(h1, products)
    assert not a1["should_alert"].any()
    assert a1.loc[0, "category"] == "Dünya Klasikleri"
    assert a1.loc[1, "category"] == "Genel"  # kategori yoksa hata vermeden Genel atanir

    # 2. tarama: ilk kitap 200 -> 175 TL dustu, ikinci kitap artti
    h2 = pd.concat([h1, processor.clean_records([
        {"timestamp": "2026-12-27 12:00:00", "name": "Suç ve Ceza", "url": "https://kitapyurdu.com/1", "price_raw": "175,00 TL", "in_stock": True},
        {"timestamp": "2026-12-27 12:00:00", "name": "1984", "url": "https://kitapyurdu.com/2", "price_raw": "55,00 TL", "in_stock": True},
    ])], ignore_index=True)
    a2 = processor.analyze(h2, products)
    assert bool(a2.loc[0, "should_alert"]) is True
    assert bool(a2.loc[0, "dropped"]) is True
    assert bool(a2.loc[1, "should_alert"]) is False

    # 3. tarama: fiyat 175 TL olarak sabit kaldi -> ayni indirim icin tekrar bildirim cikmamali
    h3 = pd.concat([h2, processor.clean_records([
        {"timestamp": "2026-12-27 14:00:00", "name": "Suç ve Ceza", "url": "https://kitapyurdu.com/1", "price_raw": "175,00 TL", "in_stock": True},
    ])], ignore_index=True)
    a3 = processor.analyze(h3, products)
    assert bool(a3.loc[0, "should_alert"]) is False


def test_report_and_notification_for_price_drop(tmp_path):
    products = [
        {"name": "Kürk Mantolu Madonna", "category": "Türk Edebiyatı", "url": "https://kitapyurdu.com/3"},
    ]
    history = processor.clean_records([
        {"timestamp": "2026-12-27 10:00:00", "name": "Kürk Mantolu Madonna", "url": "https://kitapyurdu.com/3", "price_raw": "60,00 TL", "in_stock": True},
        {"timestamp": "2026-12-27 12:00:00", "name": "Kürk Mantolu Madonna", "url": "https://kitapyurdu.com/3", "price_raw": "45,00 TL", "in_stock": True},
    ])
    analysis = processor.analyze(history, products)

    report_path = reporter.generate_report(analysis, history, out_dir=tmp_path)
    assert report_path is not None and report_path.exists()
    html = report_path.read_text(encoding="utf-8")
    assert "Türk Edebiyatı" in html
    assert "Fiyat Düştü!" in html

    msg = notifier.build_message(analysis[analysis["should_alert"]])
    assert "[Türk Edebiyatı] Kürk Mantolu Madonna" in msg
    assert "15,00 TL indirim" in msg
    assert "hedef" not in msg.lower()


def test_load_products_and_mock_scrape_without_target_price(tmp_path):
    cfg = tmp_path / "urls.json"
    cfg.write_text(json.dumps([
        {"name": "Simyacı", "category": "Modern Klasikler", "url": "https://kitapyurdu.com/simyaci"},
    ]), encoding="utf-8")

    loaded = main.load_products(cfg)
    assert loaded[0]["target_price"] is None
    assert loaded[0]["category"] == "Modern Klasikler"

    records = scraper.mock_scrape(loaded)
    assert len(records) == 1
    assert "TL" in records[0]["price_raw"]
