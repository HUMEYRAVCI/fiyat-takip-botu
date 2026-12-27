# Fiyat Takip Botu (YMS 301)

Kitapyurdu kitap fiyatlarını ve stok durumunu takip eden Python botu.

## Mimari ve Çalışma Şekli
- Kazıma (`curl_cffi`): Bulut IP engelleri nedeniyle yerel makineden (Türkiye IP) çalıştırılır.
- Bildirimler (Telegram): `TELEGRAM_BOT_TOKEN` ve `TELEGRAM_CHAT_ID` değerleri yerel `.env` dosyasında tutulur; `.env`, `.gitignore` ile repodan hariç tutulur.
- GitHub Actions (CI): Her push/PR'da birim testleri ve `urls.json` şema doğrulamasını çalıştırır.

## Kurulum
1. Sanal ortamı aç ve bağımlılıkları kur: `python -m venv .venv`, `source .venv/bin/activate`, `pip install -r requirements.txt`
2. `.env.example` dosyasını `.env` olarak kopyala: `cp .env.example .env`
3. `.env` içine `TELEGRAM_BOT_TOKEN` ve `TELEGRAM_CHAT_ID` değerlerini yaz.

## Kullanım
- Tek seferlik tarama: `python main.py`
- Testler: `python -m pytest -v`
