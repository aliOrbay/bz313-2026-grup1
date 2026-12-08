# Nova Beauty — Web Sitesi ve Akıllı Online Randevu Sistemi

Bu proje, **Nova Beauty Güzellik & Estetik Merkezi** için kurumsal tanıtım işlevini **üyelik tabanlı bir online randevu ve müşteri yönetim sistemi** ile birleştiren modern bir web platformu geliştirmek amacıyla yürütülmektedir. Ziyaretçiler hizmetleri, uzman kadroyu ve işlem detaylarını görüntüleyebilir; randevu alma yalnızca kayıtlı ve oturum açmış üyelere açıktır. Üyeler interaktif takvim üzerinden gerçek zamanlı doluluk görür, çifte rezervasyon engellenir, geçmiş ve yaklaşan randevularını profillerinden yönetebilir. Yöneticiler panel üzerinden hizmet, fiyat ve takvimi yönetip üye-işlem analizine dayalı kampanyalar planlayabilir.

Projenin amaçları, paydaşları, kapsam ayrıntıları ve başarı ölçütleri için `docs/reports/odev-2-gereksinim-risk.pdf` dosyasına bakın.

## 📁 Dizin Yapısı
- `docs/`: Proje dokümantasyonu (raporlar, görüşme tutanakları, ADR'ler, diyagramlar, prototip, güvenlik, kullanıcı testleri).
- `src/`: Kaynak kodları.
- `tests/`: Test dosyaları ve test kontrol listeleri.

## 🚀 Kurulum
1. Repoyu klonlayın: `git clone <repo-url>`
2. `.env.example` dosyasını `.env` olarak kopyalayın ve gerekli değişkenleri (veritabanı, e-posta/SMS servis sağlayıcı, harita/WhatsApp/Instagram bağlantıları) doldurun.
3. Bağımlılıkları yükleyin ve geliştirme sunucusunu başlatın. Teknoloji yığını ve çalıştırma adımları için `docs/reports/odev-3-tasarim.pdf` esas alınmalıdır.

## 📝 Dokümantasyon

### Raporlar
- `docs/reports/odev-1-fizibilite.pdf` — Fizibilite raporu.
- `docs/reports/odev-2-gereksinim-risk.pdf` — Gereksinim analizi (FR-01 – FR-25) ve risk değerlendirmesi.
- `docs/reports/odev-3-tasarim.pdf` — Sistem tasarımı ve mimari kararlar.
- `docs/reports/odev-4-final.pdf` — Nihai proje raporu.

### Görüşme Tutanakları
- `docs/gorusmeler/` — Müşteri görüşmeleri ve toplantı tutanakları.

### Mimari Karar Kayıtları (ADR)
- `docs/adr/ADR-001.md`, `ADR-002.md`, `ADR-003.md`

### Diyagramlar (`docs/diagrams/`)
- Use Case (`use-case/`), C4 (`c4/`), ERD (`erd/`), Durum (`state/`), Sınıf (`class/`), Sekans (`sequence/`)

### Diğer
- `docs/prototype/` — Arayüz prototipleri
- `docs/security/` — Güvenlik analizleri (KVKK, TLS 1.3)
- `docs/user-tests/` — Kullanıcı testleri

## 👥 Ekip

**Grup 1** — Ali Tayyip Orbay, Ecem Hüsrevoğlu, Elif Sinem Hameş, Emine Nur Uyanık, Emre Gültekin, Mehmet Emin Gülseren, Ömer Faruk Haskul

**Müşteri:** Talha Çalışkan, Nova Beauty