import base64
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd

import processor
import reporter


def _history(prices):
    return pd.DataFrame(
        {
            "timestamp": pd.date_range("2026-12-01", periods=len(prices), freq="D"),
            "name": ["A"] * len(prices),
            "url": ["u1"] * len(prices),
            "price": prices,
            "in_stock": [True] * len(prices),
        }
    )


def test_make_price_chart_returns_png():
    b64 = reporter.make_price_chart(_history([1200.0, 1150.0, 1000.0]), "A", 1100.0)
    assert base64.b64decode(b64)[:8] == b"\x89PNG\r\n\x1a\n"


def test_make_price_chart_single_point():
    b64 = reporter.make_price_chart(_history([1000.0]), "A", 1100.0)
    assert len(b64) > 100


def test_generate_report_embeds_chart(tmp_path):
    history = _history([1200.0, 1000.0])
    analysis = processor.analyze(history, [{"name": "A", "url": "u1", "target_price": 1100}])
    path = reporter.generate_report(analysis, history, out_dir=tmp_path)
    assert path is not None and path.exists()
    assert "data:image/png;base64," in path.read_text(encoding="utf-8")


def test_generate_report_none_when_target_not_reached(tmp_path):
    history = _history([1200.0, 1300.0])
    analysis = processor.analyze(history, [{"name": "A", "url": "u1", "target_price": 1100}])
    assert reporter.generate_report(analysis, history, out_dir=tmp_path) is None
