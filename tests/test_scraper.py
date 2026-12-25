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


JSONLD_HTML = """
<html><head>
<script type="application/ld+json">
{"@context":"https://schema.org","@graph":[{"@type":"Product","name":"Serum 30 ml",
 "offers":{"@type":"Offer","price":"349.90","priceCurrency":"TRY","availability":"https://schema.org/InStock"}}]}
</script></head><body><h1>Serum</h1></body></html>
""".encode("utf-8")


class JsonLdSession:
    def __init__(self, html):
        self.html = html

    def get(self, url, timeout=None):
        outer = self

        class R:
            content = outer.html

            def raise_for_status(self):
                pass

        return R()


def test_auto_selector_reads_jsonld():
    record = scraper.scrape_product({"url": "https://x.test/1", "price_selector": "auto"}, session=JsonLdSession(JSONLD_HTML))
    assert record["price_raw"] == "349.90 TRY"
    assert record["name"] == "Serum 30 ml"
    assert record["in_stock"] is True


def test_jsonld_out_of_stock():
    html = JSONLD_HTML.replace(b"InStock", b"OutOfStock")
    record = scraper.scrape_product({"url": "https://x.test/1", "price_selector": "auto"}, session=JsonLdSession(html))
    assert record["in_stock"] is False


def test_meta_price_fallback():
    html = b'<html><head><meta property="product:price:amount" content="99.50"><meta property="product:price:currency" content="TRY"></head></html>'
    record = scraper.scrape_product({"url": "https://x.test/1", "price_selector": "auto", "name": "X"}, session=JsonLdSession(html))
    assert record["price_raw"] == "99.50 TRY"


def test_auto_selector_without_structured_data_returns_none():
    html = b"<html><body><p>fiyat 100 TL</p></body></html>"
    assert scraper.scrape_product({"url": "https://x.test/1", "price_selector": "auto"}, session=JsonLdSession(html)) is None
