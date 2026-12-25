import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import site_kontrol

HTML = """
<html><body>
<div class="urun"><span class="fiyat indirimli">1.299,90 TL</span></div>
<script>var p = "1.299,90";</script>
</body></html>
"""


def test_price_hint_finds_selector_and_ignores_scripts():
    info = site_kontrol.inspect_html(HTML, "1.299,90")
    assert info["price_hits"][0]["selector"] == "span.fiyat.indirimli"
    assert len(info["price_hits"]) == 1  # script içindeki eşleşme sayılmaz


def test_detects_block_page_and_shopify():
    info = site_kontrol.inspect_html("<html>Just a moment... cdn.shopify.com</html>")
    assert "just a moment" in info["block_markers"] and info["shopify"]


def test_no_hint_means_no_hits():
    info = site_kontrol.inspect_html(HTML)
    assert info["price_hits"] == [] and info["structured"] is None
