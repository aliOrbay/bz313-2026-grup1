# ADR-002: PostgreSQL İlişkisel Veritabanının Seçilmesi

**Durum:** Kabul Edildi (Accepted)

## Bağlam (Context)
Kullanıcı, uzman, hizmet, vardiya, izin ve randevu verileri arasında güçlü ilişkiler vardır. Aynı uzman ve zaman aralığına eşzamanlı rezervasyon gelebilir; tarihsel fiyatların korunması gerekir.

## Karar (Decision)
PostgreSQL kullanılacaktır. İlişkiler foreign key, benzersizlik ve kontrol kısıtlarıyla; randevu oluşturma ise transaction ve uygun kilitleme/çakışma kısıtlarıyla korunacaktır.

## Sonuçlar (Consequences)
**Olumlu Sonuçlar:**
*   ACID işlemler.
*   Güçlü ilişkisel bütünlük.
*   Karmaşık sorgular ve raporlama yeteneği.
*   Eşzamanlılık yönetimi.

**Olumsuz Sonuçlar / Riskler:**
*   Şema değişiklikleri migration gerektirir.
*   Yedekleme ve izleme yapılandırması yapılmalıdır.

## Değerlendirilen Alternatifler
*   **MongoDB:** İlişkisel bütünlük ve çoklu tablo işlemleri açısından daha fazla uygulama yükü doğurabilir.
*   **SQLite:** Eşzamanlı yazma ve üretim ölçeği gereksinimleri için tercih edilmemiştir.