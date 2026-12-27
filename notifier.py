"""Bildirim modülü: kitap fiyatı düştüğünde veya hedefe ulaşıldığında Telegram / e-posta gönderir.

Ayarlar .env dosyasından okunur (GitHub'a YÜKLENMEZ). Örnek için .env.example'a bakın.
Hiçbir ayar yoksa bildirim sessizce atlanır, program çalışmaya devam eder.
"""
import os
import smtplib
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path

import pandas as pd
import requests

from processor import alert_mask
from reporter import _tl

ENV_PATH = Path(__file__).resolve().parent / ".env"
TELEGRAM_LIMIT = 4000  # Telegram mesaj sınırı 4096 karakter


def load_env(path=ENV_PATH):
    """.env dosyasındaki KEY=VALUE satırlarını ortam değişkeni olarak yükler."""
    path = Path(path)
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def build_message(hits):
    """Fiyatı düşen veya hedefe ulaşan kitaplar için okunabilir bir mesaj üretir."""
    has_targets = "target_price" in hits.columns and hits["target_price"].notna().any()
    title = "🎯 Hedef fiyata ulaşan ürünler" if has_targets else "📉 Fiyatı düşen kitaplar"
    lines = [f"{title} ({datetime.now():%d.%m.%Y %H:%M})", ""]
    for _, r in hits.iterrows():
        cat = r["category"] if "category" in r.index and pd.notna(r["category"]) else None
        label = f"[{cat}] {r['name']}" if cat and str(cat).strip() not in ("", "Genel") else f"{r['name']}"
        lines.append(f"• {label}")
        if pd.notna(r["target_price"]):
            lines.append(f"  Güncel: {_tl(r['current_price'])} (hedef {_tl(r['target_price'])})")
        else:
            lines.append(f"  Güncel: {_tl(r['current_price'])}")
        if pd.notna(r["previous_price"]):
            diff = float(r["previous_price"]) - float(r["current_price"])
            if diff > 0 and pd.isna(r["target_price"]):
                lines.append(f"  Önceki: {_tl(r['previous_price'])} ({_tl(diff)} indirim)")
            else:
                lines.append(f"  Önceki: {_tl(r['previous_price'])}")
        if not r["in_stock"]:
            lines.append("  ⚠️ Şu an stokta görünmüyor")
        lines.append(f"  {r['url']}")
        lines.append("")
    return "\n".join(lines).strip()


def telegram_configured():
    load_env()
    return bool((os.getenv("TELEGRAM_BOT_TOKEN") or "").strip() and (os.getenv("TELEGRAM_CHAT_ID") or "").strip())


def email_configured():
    load_env()
    return all(os.getenv(k) for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "MAIL_TO"))


def _get_smtp_port():
    raw = (os.getenv("SMTP_PORT") or "465").strip()
    try:
        return int(raw)
    except ValueError:
        print(f"[UYARI] Geçersiz SMTP_PORT '{raw}', 465 kullanılıyor.")
        return 465


def send_telegram(text):
    load_env()
    token = (os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()
    chat_id = (os.getenv("TELEGRAM_CHAT_ID") or "").strip()
    if not token or not chat_id:
        return False
    try:
        response = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data={"chat_id": chat_id, "text": text[:TELEGRAM_LIMIT], "disable_web_page_preview": True},
            timeout=15,
        )
        response.raise_for_status()
        return True
    except requests.RequestException as err:
        safe_err = str(err).replace(token, "***") if token else str(err)
        print(f"[HATA] Telegram bildirimi gönderilemedi: {safe_err}")
        return False



def send_email(subject, body, attachment_path=None):
    host, user = os.getenv("SMTP_HOST"), os.getenv("SMTP_USER")
    password, to = os.getenv("SMTP_PASSWORD"), os.getenv("MAIL_TO")
    port = _get_smtp_port()

    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, user, to
    msg.set_content(body)
    if attachment_path and Path(attachment_path).exists():
        msg.add_attachment(
            Path(attachment_path).read_bytes(),
            maintype="text", subtype="html", filename=Path(attachment_path).name,
        )
    try:
        if port == 465:
            server = smtplib.SMTP_SSL(host, port, timeout=20)
        else:
            server = smtplib.SMTP(host, port, timeout=20)
            server.starttls()
        with server:
            server.login(user, password)
            server.send_message(msg)
        return True
    except (smtplib.SMTPException, OSError) as err:
        print(f"[HATA] E-posta gönderilemedi: {err}")
        return False


def notify(analysis, report_path=None, dry_run=False):
    """Fiyatı düşen veya hedefe yeni ulaşan kitap varsa ayarlı kanallardan bildirim gönderir.
    Gönderilen kanalların listesini döndürür. dry_run=True ise sadece mesajı ekrana yazar."""
    hits = analysis[alert_mask(analysis)]
    if hits.empty:
        return []

    text = build_message(hits)
    if dry_run:
        print("\n[DENEME MODU] Bildirim gönderilmedi, şu mesaj gidecekti:\n" + text + "\n")
        return ["dry-run"]

    load_env()
    has_targets = "target_price" in hits.columns and hits["target_price"].notna().any()
    subject = "🎯 Fiyat hedefine ulaşıldı" if has_targets else "📉 Kitap fiyatı düştü"
    sent = []
    if telegram_configured() and send_telegram(text):
        sent.append("telegram")
    if email_configured() and send_email(subject, text, report_path):
        sent.append("e-posta")
    if not telegram_configured() and not email_configured():
        print("[BİLGİ] Bildirim ayarı yok (.env dosyası), bildirim gönderilmedi.")
    return sent
