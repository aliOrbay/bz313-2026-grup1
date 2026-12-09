# ADR-001: Modüler Monolit Mimarisinin Seçilmesi

**Durum:** Kabul Edildi (Accepted)

## Bağlam (Context)
Nova Beauty; üyelik, katalog, randevu, yönetim, kampanya ve bildirim modüllerinden oluşur. Gereksinim raporundaki kapsam, tek bir proje ekibi ve sınırlı/orta ölçekli kullanım için tasarlanmıştır.

## Karar (Decision)
Sistem tek bir uygulama kod tabanında, açık modül sınırlarıyla geliştirilecektir. API ve worker ayrı süreçler olarak çalıştırılabilse de mikroservis olarak ayrıştırılmayacaktır.

## Sonuçlar (Consequences)
**Olumlu Sonuçlar:**
*   Basit dağıtım ve hata ayıklama.
*   Daha düşük operasyonel yük.
*   Modüller arası hızlı ve tip güvenli iletişim.

**Olumsuz Sonuçlar / Riskler:**
*   Modül sınırları korunmazsa bağımlılıklar artabilir.
*   Yoğun yükte belirli modülleri bağımsız ölçeklemek zorlaşabilir.

## Değerlendirilen Alternatifler
*   **Mikroservis Mimarisi:** Servis keşfi, dağıtık işlem ve izleme yükü nedeniyle tercih edilmemiştir.
*   **Katı Monolit:** Modül sınırlarını görünür kılmadığı için tercih edilmemiştir.