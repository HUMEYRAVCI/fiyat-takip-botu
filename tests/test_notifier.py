import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import pytest

import notifier
import processor


@pytest.fixture
def analysis():
    history = pd.DataFrame(
        {
            "timestamp": pd.to_datetime(["2026-12-01", "2026-12-02"]),
            "name": ["A", "A"],
            "url": ["https://x.test/a", "https://x.test/a"],
            "price": [1200.0, 1000.0],
            "in_stock": [True, True],
        }
    )
    return processor.analyze(history, [{"name": "Ürün A", "url": "https://x.test/a", "target_price": 1100}])


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for key in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "MAIL_TO", "SMTP_PORT"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(notifier, "load_env", lambda *a, **k: None)  # gerçek .env okunmasın


def test_build_message_contains_product_and_prices(analysis):
    text = notifier.build_message(analysis)
    assert "Ürün A" in text and "1.000,00 TL" in text and "1.200,00 TL" in text and "https://x.test/a" in text


def test_notify_dry_run_sends_nothing(analysis, capsys):
    assert notifier.notify(analysis, dry_run=True) == ["dry-run"]
    assert "DENEME MODU" in capsys.readouterr().out


def test_notify_without_config_is_skipped(analysis):
    assert notifier.notify(analysis) == []


def test_notify_no_hits_returns_empty(analysis):
    analysis["newly_below"] = False
    assert notifier.notify(analysis, dry_run=True) == []


def test_telegram_sent(analysis, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    captured = {}

    class Resp:
        def raise_for_status(self):
            pass

    def fake_post(url, data=None, timeout=None):
        captured.update(url=url, data=data)
        return Resp()

    monkeypatch.setattr(notifier.requests, "post", fake_post)
    assert notifier.notify(analysis) == ["telegram"]
    assert "bot123:abc/sendMessage" in captured["url"] and captured["data"]["chat_id"] == "42"


def test_telegram_failure_is_handled(analysis, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "1")

    def boom(*a, **k):
        raise notifier.requests.ConnectionError("ağ yok")

    monkeypatch.setattr(notifier.requests, "post", boom)
    assert notifier.notify(analysis) == []


def test_email_sent_with_attachment(analysis, monkeypatch, tmp_path):
    for k, v in {"SMTP_HOST": "smtp.test", "SMTP_USER": "a@test", "SMTP_PASSWORD": "pw", "MAIL_TO": "b@test"}.items():
        monkeypatch.setenv(k, v)
    report = tmp_path / "rapor.html"
    report.write_text("<html></html>", encoding="utf-8")
    sent = {}

    class FakeSMTP:
        def __init__(self, host, port, timeout=None):
            sent["host"], sent["port"] = host, port

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def login(self, user, pw):
            sent["login"] = (user, pw)

        def send_message(self, msg):
            sent["msg"] = msg

    monkeypatch.setattr(notifier.smtplib, "SMTP_SSL", FakeSMTP)
    assert notifier.notify(analysis, report) == ["e-posta"]
    assert sent["login"] == ("a@test", "pw") and sent["port"] == 465
    assert sent["msg"]["To"] == "b@test"
    assert any(part.get_filename() == "rapor.html" for part in sent["msg"].iter_attachments())


def test_load_env_reads_values(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text('# yorum\nFOO_TEST="değer"\nBOS=\n', encoding="utf-8")
    monkeypatch.delenv("FOO_TEST", raising=False)
    # load_env fixture ile ezilmişti; gerçeğini al
    import importlib
    real = importlib.reload(notifier)
    real.load_env(env)
    import os
    assert os.environ["FOO_TEST"] == "değer"
    monkeypatch.delenv("FOO_TEST", raising=False)
    monkeypatch.delenv("BOS", raising=False)
