import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import pytest

import processor


@pytest.mark.parametrize(
    "text, expected",
    [
        ("1.299,90 TL", 1299.90),
        ("₺1299,90", 1299.90),
        ("1,299.90", 1299.90),
        ("1.299", 1299.0),
        ("899 TL", 899.0),
        ("12,5", 12.5),
        ("abc", None),
        ("", None),
        (None, None),
    ],
)
def test_parse_price(text, expected):
    assert processor.parse_price(text) == expected


def test_clean_records_drops_invalid_rows():
    records = [
        {"timestamp": "2026-12-08 10:00:00", "name": "  Ürün   A ", "url": "u1", "price_raw": "1.000,00 TL", "in_stock": True},
        {"timestamp": "2026-12-08 10:00:00", "name": "Ürün B", "url": "u2", "price_raw": "fiyat yok", "in_stock": True},
        {"timestamp": "2026-12-08 10:00:00", "name": "Ürün C", "url": "u3", "price_raw": "0 TL", "in_stock": True},
    ]
    df = processor.clean_records(records)
    assert len(df) == 1
    assert df.iloc[0]["name"] == "Ürün A"
    assert df.iloc[0]["price"] == 1000.0


def test_analyze_detects_drop_and_target():
    history = pd.DataFrame(
        {
            "timestamp": pd.to_datetime(["2026-12-01", "2026-12-02"]),
            "name": ["A", "A"],
            "url": ["u1", "u1"],
            "price": [1200.0, 1000.0],
            "in_stock": [True, True],
        }
    )
    result = processor.analyze(history, [{"name": "A", "url": "u1", "target_price": 1100}])
    row = result.iloc[0]
    assert row["dropped"] and row["below_target"] and row["newly_below"]
    assert row["lowest_price"] == 1000.0


def test_not_newly_below_when_already_below_target():
    history = pd.DataFrame(
        {
            "timestamp": pd.to_datetime(["2026-12-01", "2026-12-02"]),
            "name": ["A", "A"],
            "url": ["u1", "u1"],
            "price": [1000.0, 950.0],
            "in_stock": [True, True],
        }
    )
    row = processor.analyze(history, [{"name": "A", "url": "u1", "target_price": 1100}]).iloc[0]
    assert row["below_target"] and not row["newly_below"]


def _two_site_analysis(price_a, price_b, stock_b=True):
    history = pd.DataFrame(
        {
            "timestamp": pd.to_datetime(["2026-12-02", "2026-12-02"]),
            "name": ["A", "A"],
            "url": ["https://site-a.test/p", "https://site-b.test/p"],
            "price": [price_a, price_b],
            "in_stock": [True, stock_b],
        }
    )
    products = [
        {"name": "A", "url": "https://site-a.test/p", "target_price": 100, "group": "Ürün X"},
        {"name": "A", "url": "https://site-b.test/p", "target_price": 100, "group": "Ürün X"},
    ]
    return processor.analyze(history, products)


def test_site_is_taken_from_domain():
    analysis = _two_site_analysis(120.0, 100.0)
    assert set(analysis["site"]) == {"site-a.test", "site-b.test"}


def test_compare_sites_finds_cheapest():
    result = processor.compare_sites(_two_site_analysis(120.0, 100.0))
    row = result.iloc[0]
    assert row["cheapest_site"] == "site-b.test" and row["saving"] == 20.0
    assert round(row["saving_pct"], 2) == 16.67


def test_compare_sites_prefers_in_stock():
    result = processor.compare_sites(_two_site_analysis(120.0, 100.0, stock_b=False))
    assert result.iloc[0]["cheapest_site"] == "site-a.test"


def test_compare_sites_ignores_single_site_groups():
    analysis = _two_site_analysis(120.0, 100.0)
    analysis["site"] = "ayni-site"
    assert processor.compare_sites(analysis).empty
