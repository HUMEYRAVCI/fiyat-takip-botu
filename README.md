# Fiyat Takip Botu (YMS 301)

Kitapyurdu.com odakli kitap fiyati, stok durumu ve fiyat dususu/hedef alarmi takip botu.

## Son Durum
- Son commit: 499070e (main dali guncel).
- Kazima (scraper.py): curl_cffi (chrome124 TLS parmak izi), requests ve BeautifulSoup ile calisir; SSL_ERROR_SYSCALL ve baglanti kopmalarina karsi oturum yenileme/fallback mantigi icerir.
- Bildirim (notifier.py): Telegram ve e-posta bildirim modulleri bulunur; yapilandirma yerel .env dosyasindan okunur.
- Testler: python -m pytest -v ile 45/45 test gecer.
- Guvenlik: .env, .venv, .pytest_cache ve data/prices.csv .gitignore ile repodan haric tutulur; repoda yalnizca .env.example sablonu bulunur.

## Calisma Sekli ve Bilinen Sinirlar
- Arka planda surekli calisan bir daemon degildir; python main.py (veya istege bagli cron / launchd / scheduler.py) ile tetiklenir.
- Canli kategori taramalarinda (limit=100) zaman zaman hedef tarafta WAF/TLS kaynakli SSL_ERROR_SYSCALL veya baglanti zaman asimi (curl: (28)) gorulebilir.

## Kurulum
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

Yerel .env dosyasina kendi ortam degiskenlerini tanimla (gercek token/sifreleri repoya veya README.md'ye ekleme).

## Calistirma ve Dogrulama
python -m pytest -v
python main.py

## Kapanis / Sonraki Adimlar
- Uygun bir zamanda tek seferlik python main.py ile canli cekim ve bildirim akisini dogrula.
- Istege bagli olarak periyodik kontrol icin launchd veya cron ekle.
- GitHub Actions varsa son push'un yesil gectigini kontrol et.
