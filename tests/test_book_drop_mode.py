"""Kitap kategorileri, çok kategorili liste taraması ve fiyat düşüşü modu testleri."""
import json

import pandas as pd
import requests
from bs4 import BeautifulSoup

import main
import notifier
import processor
import reporter
import scraper


def test_drop_alert_without_target_price():
    products = [
        {"name": "Suç ve Ceza", "category": "Edebiyat", "url": "https://www.kitapyurdu.com/kitap/suc-ve-ceza/1.html"},
        {"name": "1984", "url": "https://www.kitapyurdu.com/kitap/1984/2.html"},
    ]

    h1 = processor.clean_records([
        {"timestamp": "2026-12-27 10:00:00", "name": "Suç ve Ceza", "url": products[0]["url"], "price_raw": "200,00TL", "in_stock": True, "category": "Edebiyat"},
        {"timestamp": "2026-12-27 10:00:00", "name": "1984", "url": products[1]["url"], "price_raw": "50,00TL", "in_stock": True},
    ])
    a1 = processor.analyze(h1, products)
    assert not processor.alert_mask(a1).any()
    assert a1.loc[0, "category"] == "Edebiyat"
    assert a1.loc[1, "category"] == "Genel"

    h2 = pd.concat([h1, processor.clean_records([
        {"timestamp": "2026-12-27 12:00:00", "name": "Suç ve Ceza", "url": products[0]["url"], "price_raw": "175,00TL", "in_stock": True, "category": "Edebiyat"},
        {"timestamp": "2026-12-27 12:00:00", "name": "1984", "url": products[1]["url"], "price_raw": "55,00TL", "in_stock": True},
    ])], ignore_index=True)
    a2 = processor.analyze(h2, products)
    assert bool(processor.alert_mask(a2).loc[0]) is True
    assert bool(processor.alert_mask(a2).loc[1]) is False

    h3 = pd.concat([h2, processor.clean_records([
        {"timestamp": "2026-12-27 14:00:00", "name": "Suç ve Ceza", "url": products[0]["url"], "price_raw": "175,00TL", "in_stock": True, "category": "Edebiyat"},
    ])], ignore_index=True)
    a3 = processor.analyze(h3, products)
    assert bool(processor.alert_mask(a3).loc[0]) is False


def test_report_and_notification_for_price_drop(tmp_path):
    products = [
        {"name": "Kürk Mantolu Madonna", "category": "Edebiyat", "url": "https://www.kitapyurdu.com/kitap/madonna/3.html"},
    ]
    history = processor.clean_records([
        {"timestamp": "2026-12-27 10:00:00", "name": "Kürk Mantolu Madonna", "url": products[0]["url"], "price_raw": "60,00TL", "in_stock": True, "category": "Edebiyat"},
        {"timestamp": "2026-12-27 12:00:00", "name": "Kürk Mantolu Madonna", "url": products[0]["url"], "price_raw": "45,00TL", "in_stock": True, "category": "Edebiyat"},
    ])
    analysis = processor.analyze(history, products)

    report_path = reporter.generate_report(analysis, history, out_dir=tmp_path)
    assert report_path is not None and report_path.exists()
    html = report_path.read_text(encoding="utf-8")
    assert "Edebiyat" in html
    assert "Fiyat Düştü!" in html

    msg = notifier.build_message(analysis[processor.alert_mask(analysis)])
    assert "[Edebiyat] Kürk Mantolu Madonna" in msg
    assert "15,00 TL indirim" in msg
    assert "hedef" not in msg.lower()


def test_multi_category_listing_and_canonical_url(tmp_path):
    html_card = """
    <div class="ky-product">
      <a class="ky-product-title" href="https://www.kitapyurdu.com/kitap/python-101/999.html?path=1_31">Python 101</a>
      <span class="ky-product-sell-price">276,23TL</span>
    </div>
    """
    spec = {
        "type": "listing",
        "category": "Bilgisayar",
        "url": "https://www.kitapyurdu.com/kategori/kitap-bilgisayar/31.html?limit=100&page={page}",
        "price_selector": "span.ky-product-sell-price",
        "link_selector": "a.ky-product-title",
        "name_selector": "a.ky-product-title",
    }
    item = BeautifulSoup(html_card, "html.parser").select_one("div.ky-product")
    rec = scraper._parse_item(item, spec, spec["url"], "2026-12-27 10:00:00")
    assert rec["url"] == "https://www.kitapyurdu.com/kitap/python-101/999.html"
    assert rec["category"] == "Bilgisayar"

    cfg = tmp_path / "urls.json"
    cfg.write_text(json.dumps([spec]), encoding="utf-8")
    loaded_specs = main.load_products(cfg)

    history = processor.clean_records([rec])
    tracked = processor.tracked_products(history, loaded_specs)
    assert len(tracked) == 1
    assert tracked[0]["category"] == "Bilgisayar"
    assert tracked[0]["target_price"] is None


def test_get_stops_immediately_on_403():
    calls = []

    class FakeResp403:
        status_code = 403

        def raise_for_status(self):
            err = requests.HTTPError("403 Forbidden")
            err.response = self
            raise err

    class FakeSession:
        def get(self, url, timeout=15):
            calls.append(url)
            return FakeResp403()

    assert scraper._get("https://example.com", FakeSession(), timeout=5, retries=3) is None
    assert len(calls) == 1
