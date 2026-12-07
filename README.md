# Akıllı Fiyat Takip Botu

Belirlenen e-ticaret sitelerinden ürün fiyatlarını düzenli olarak çeken, verileri `pandas` ile temizleyip analiz eden ve hedef fiyat yakalandığında otomatik rapor oluşturan Python tabanlı otomasyon aracı.

## Proje Amacı
E-ticaret sitelerindeki fiyat dalgalanmalarını manuel takip etmek yerine süreci otomatikleştirmek; fiyat düşüşlerini geçmiş verilerle karşılaştırarak kullanıcıya düzenli raporlar sunmak.

## Kullanılan Teknolojiler
- **Python 3.x**
- **Requests & BeautifulSoup4:** Web sayfalarından HTML verisi çekme ve ayrıştırma
- **Pandas:** Veri temizleme, filtreleme ve tarihsel fiyat takibi (CSV/Excel)

## Proje Klasör Yapısı
```text
fiyat-takip-botu/
├── data/               # Tarihsel fiyat kayıtları (CSV)
├── reports/            # Otomatik oluşturulan indirim raporları
├── urls.json           # Takip edilecek ürün URL'leri ve hedef fiyatlar
├── scraper.py          # Web kazıma modülü
├── processor.py        # Veri temizleme ve fiyat karşılaştırma modülü
├── reporter.py         # Otomatik raporlama modülü
├── main.py             # Ana çalıştırma dosyası
└── requirements.txt    # Proje bağımlılıkları
```

## Ekip ve Görev Dağılımı
- **Hümeyra:** Web kazıma (`scraper.py`), hedef ürün yapılandırması (`urls.json`), hata yönetimi ve periyodik çalıştırma (`main.py`).
- **Betül:** Veri temizleme ve CSV geçmiş yönetimi (`processor.py`), fiyat düşüşü analizi ve otomatik raporlama (`reporter.py`).

## Yol Haritası
- [x] **1. Hafta:** GitHub deposunun kurulumu, görev dağılımı, hedef sitelerin belirlenmesi ve proje dokümantasyonu.
- [ ] **2. Hafta:** Temel `requests` + `BeautifulSoup` kazıyıcısının yazılması ve `pandas` ile fiyat verisi temizleme modülü.
- [ ] **3. Hafta:** Çoklu ürün/URL desteği, geçmiş fiyat veritabanı (CSV) ve fiyat düşüşü tespit algoritması.
- [ ] **4. Hafta:** Modüllerin `main.py` altında birleştirilmesi ve otomatik rapor çıktısının üretilmesi.
- [ ] **5. Hafta:** Zamanlayıcı otomasyonu, testler, hata kontrolleri ve final sunumu hazırlığı.

## Kurulum ve Çalıştırma
```bash
git clone [https://github.com/HUMEYRAVCI/fiyat-takip-botu.git](https://github.com/HUMEYRAVCI/fiyat-takip-botu.git)
cd fiyat-takip-botu
pip install -r requirements.txt
python main.py
```
