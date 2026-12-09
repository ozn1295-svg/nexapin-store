# NexaPin — Otomatik Dijital Ürün, EPIN & Lisans Satış Scripti

Modern, hızlı ve ticari kullanıma hazır **dijital ürün, oyun EPIN, yapay zeka hesabı ve yazılım lisansı** otomatik satış yazılımı.

## Öne Çıkan Özellikler

- **7/24 Otomatik Stoktan Teslimat:** Sipariş anında stoktaki (`product_keys`) dijital kod veya hesap bilgisi müşteriye anında teslim edilir ve stoktan düşülür.
- **Cüzdan & Bakiye Sistemi:** Anında kredi kartı simülasyonu + yönetici onaylı Havale/EFT ödeme bildirimi + tam işlem geçmişi.
- **Kupon & İndirim Sistemi:** Yüzdelik indirim kuponları ve kullanım limiti kontrolü (`NEXA15`, `VIP25`).
- **Müşteri Destek (Ticket) Sistemi:** Öncelik seçimi, gerçek zamanlı yanıtlaşma ve talep kapatma.
- **Gelişmiş Yönetici Kontrol Paneli (`/admin`):**
  - Canlı ciro, sipariş, üye ve stok KPI kartları + Chart.js satış grafiği + düşük stok uyarıları.
  - Ürün ve toplu key/hesap ekleme (satır bazlı).
  - Havale/EFT onaylama ve reddetme.
  - Kullanıcı bakiye düzenleme ve yasaklama.
  - Site adı, duyuru bandı, IBAN ve destek ayarlarını canlı düzenleme.

## Kurulum ve Çalıştırma

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Sunucu başladığında:
- **Mağaza:** `http://127.0.0.1:8000`
- **Admin Paneli:** `http://127.0.0.1:8000/admin`

## Hazır Demo Hesapları

- **Yönetici:** `admin` / `Admin123!`
- **Müşteri:** `demo` / `Demo123!`
