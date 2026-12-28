# Akıllı Fiyat Takip Botu (YMS 301)

BKM Kitap (`bkmkitap.com`) üzerinden kitap fiyatlarını düzenli olarak çeken, verileri `pandas` ile temizleyip geçmiş kayıtlarla karşılaştıran, fiyat düşüşü tespit edildiğinde otomatik rapor üreten ve Telegram üzerinden bildirim gönderen Python tabanlı otomasyon aracı.

Proje, GitHub Actions üzerinde zamanlanmış iş akışı ile yerel bilgisayar kapalıyken de her 3 saatte bir otomatik çalışacak şekilde yapılandırılmıştır.

## Proje Amacı
E-ticaret sitelerindeki fiyat dalgalanmalarını manuel takip etmek yerine süreci otomatikleştirmek; fiyat düşüşlerini geçmiş verilerle karşılaştırarak kullanıcıya düzenli raporlar ve anlık Telegram bildirimleri sunmak.

## Sistem Mimarisi ve Çalışma Akışı

1. **Veri Çekimi (`scraper.py`, `urls.json`):**
   - `requests.Session()` ve `BeautifulSoup4` kullanılarak BKM Kitap üzerindeki 4 kategoriden (*Edebiyat, Çocuk Kitapları, Kişisel Gelişim, Psikoloji*) 3'er sayfa taranır.
   - URL bazlı tekilleştirme yapılarak her taramada **119 tekil kitabın** adı, fiyatı, kategorisi ve bağlantısı çekilir.
   - İstekler öncesinde `robots.txt` kuralları kontrol edilir.

2. **Veri İşleme ve Fiyat Düşüşü Analizi (`processor.py`):**
   - Çekilen ham fiyat metinleri sayısal formata dönüştürülür ve geçersiz kayıtlar ayıklanır.
   - Yeni kayıtlar `data/prices.csv` dosyasındaki önceki tarama verileriyle karşılaştırılır; fiyatı önceki kayda göre düşen veya hedef fiyatın altına inen ürünler tespit edilir.

3. **Raporlama (`reporter.py`):**
   - Fiyat düşüşü tespit edildiğinde ilgili ürünün fiyat geçmişi grafiği (`matplotlib`) ve özet raporu `reports/` klasörüne oluşturulur.

4. **Bildirim Sistemi (`notifier.py`):**
   - Tespit edilen fiyat düşüşleri, `.env` dosyasından veya ortam değişkenlerinden okunan `TELEGRAM_BOT_TOKEN` ve `TELEGRAM_CHAT_ID` bilgileriyle Telegram Bot API üzerinden yalnızca tanımlı kullanıcıya gönderilir. İsteğe bağlı olarak e-posta bildirimi de desteklenir.

5. **Otomasyon ve Güvenlik (`.github/workflows/`):**
   - `otomatik_takip.yml`: Her 3 saatte bir (`0 */3 * * *`) GitHub sunucularında `python main.py` komutunu çalıştırır. `data/prices.csv` geçmişi taramalar arasında GitHub Cache üzerinde saklanır.
   - `fiyat_takip.yml`: `main` dalına yapılan her `push` ve `pull_request` işleminde `urls.json` doğrulamasını ve 45 birim testini otomatik çalıştırır.
   - Telegram API anahtarları kaynak kodda yer almaz; yerelde `.gitignore` ile korunan `.env` dosyasında, bulutta ise şifreli **GitHub Secrets** üzerinde tutulur.

## Kullanılan Teknolojiler
- **Python 3.12**
- **Requests & BeautifulSoup4:** Web sayfalarından HTML verisi çekme ve ayrıştırma
- **Pandas:** Veri temizleme, filtreleme ve tarihsel fiyat takibi (CSV)
- **Matplotlib:** Fiyat geçmişi grafiklerinin üretilmesi
- **Streamlit:** Yerel web arayüzü (`app.py`)
- **Pytest:** Otomatik birim testleri (45 test)
- **GitHub Actions & Secrets:** 7/24 bulut otomasyonu, CI doğrulaması ve güvenli anahtar yönetimi

## Proje Klasör Yapısı
```text
fiyat-takip-botu/
├── .github/workflows/
│   ├── fiyat_takip.yml        # Push/PR anında çalışan 45 testlik CI hattı
│   └── otomatik_takip.yml     # 3 saatte bir çalışan otomatik tarama ve bildirim akışı
├── data/                      # Tarihsel fiyat kayıtları (CSV)
├── reports/                   # Otomatik oluşturulan indirim raporları ve grafikler
├── tests/                     # 45 adet pytest birim testi
├── urls.json                  # Takip edilecek kategori URL'leri ve CSS seçicileri
├── scraper.py                 # Web kazıma ve robots.txt kontrol modülü
├── processor.py               # Veri temizleme ve fiyat karşılaştırma modülü
├── reporter.py                # Grafik ve otomatik raporlama modülü
├── notifier.py                # Telegram ve e-posta bildirim modülü
├── scheduler.py               # Yerel zamanlayıcı modülü
├── app.py                     # Streamlit arayüzü
├── site_kontrol.py            # Site ve CSS seçici doğrulama aracı
├── main.py                    # Ana çalıştırma dosyası
├── requirements.txt           # Proje bağımlılıkları
└── .env.example               # Ortam değişkenleri şablonu
```

## Ekip ve Görev Dağılımı
- **Betül Altay:** Veri temizleme ve fiyat ayrıştırma (`processor.py`), raporlama altyapısı (`reporter.py`), JSON-LD ve otomatik seçici desteği (`scraper.py`), bildirim ve site uygunluk kontrol modülleri (`notifier.py`, `site_kontrol.py`), yerel zamanlayıcı (`scheduler.py`), Streamlit arayüzü (`.env.example`, `app.py`) ve modül birim testleri (`tests/`).
- **Hümeyra Avcı:** Canlı veri taraması, kategori yapısı ve BKM Kitap entegrasyonu (`scraper.py`, `urls.json`), mevcut fiyattan düşüşte otomatik bildirim ve kategorili HTML rapor/filtre geliştirme (`main.py`, `processor.py`, `reporter.py`, `app.py`), düşüş modu testleri (`test_book_drop_mode.py`), Telegram canlı kurulumu ve GitHub Actions CI/CD ile 3 saatlik otomatik bulut takibi (`.github/workflows/`).


## Yol Haritası
- [x] **1. Hafta:** GitHub deposunun kurulumu, görev dağılımı, hedef sitelerin belirlenmesi ve proje dokümantasyonu.
- [x] **2. Hafta:** Temel `requests` + `BeautifulSoup` kazıyıcısının yazılması ve `pandas` ile fiyat verisi temizleme modülü.
- [x] **3. Hafta:** Çoklu ürün/kategori desteği (4 kategori, 119 tekil kitap), geçmiş fiyat veritabanı (CSV) ve fiyat düşüşü tespit algoritması.
- [x] **4. Hafta:** Modüllerin `main.py` altında birleştirilmesi, otomatik rapor çıktısının üretilmesi ve Telegram bildirim entegrasyonu.
- [x] **5. Hafta:** GitHub Actions 3 saatlik bulut otomasyonu, 45 birim testi (`pytest`), CI doğrulaması ve final sunumu hazırlığı.

## Kurulum ve Çalıştırma

### Yerel Ortam
```bash
git clone [https://github.com/HUMEYRAVCI/fiyat-takip-botu.git](https://github.com/HUMEYRAVCI/fiyat-takip-botu.git)
cd fiyat-takip-botu
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

`.env.example` dosyasını `.env` olarak kopyalayıp Telegram bilgilerini girin:
```env
TELEGRAM_BOT_TOKEN=bot_tokeniniz
TELEGRAM_CHAT_ID=chat_id_numaraniz
```

Tek seferlik tarama ve analiz için:
```bash
python main.py
```

Web arayüzünü başlatmak için:
```bash
streamlit run app.py
```

### Bulut Otomasyonu (GitHub Actions)
GitHub deposunda **Settings > Secrets and variables > Actions** altında `TELEGRAM_BOT_TOKEN` ve `TELEGRAM_CHAT_ID` tanımlandığında, `.github/workflows/otomatik_takip.yml` iş akışı her 3 saatte bir otomatik olarak çalışır. İstenildiğinde **Actions > Otomatik Fiyat Takibi > Run workflow** üzerinden manuel olarak da tetiklenebilir.

## Testler
Projedeki tüm modüller (`scraper`, `processor`, `reporter`, `notifier`, `scheduler`, `site_kontrol`) toplam **45 birim testi** ile doğrulanmaktadır:

```bash
python -m pytest -v
```
