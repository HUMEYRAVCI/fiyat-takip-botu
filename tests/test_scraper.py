import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import scraper

HTML = """
<html><body>
  <h1>Örnek   Ürün</h1>
  <p class="price_color">£51.77</p>
</body></html>
""".encode("utf-8")


class FakeResponse:
    content = HTML

    def raise_for_status(self):
        pass


class FakeSession:
    def get(self, url, timeout=None):
        return FakeResponse()


def test_scrape_product_reads_price_and_name():
    product = {"url": "https://x.test/1", "price_selector": "p.price_color", "name_selector": "h1"}
    record = scraper.scrape_product(product, session=FakeSession())
    assert record["price_raw"] == "£51.77"
    assert record["name"] == "Örnek   Ürün"
    assert record["in_stock"] is True


def test_scrape_product_wrong_selector_returns_none():
    product = {"url": "https://x.test/1", "price_selector": "span.yok"}
    assert scraper.scrape_product(product, session=FakeSession()) is None
