# KVKK Uyumluluk ve Bilgi Güvenliği Notları

Bu doküman, Nova Beauty Online Randevu Sistemi'nin 6698 sayılı Kişisel Verilerin Korunması Kanunu (KVKK) ve ilgili sağlık/estetik mevzuatına uyumunu sağlamak amacıyla geliştirici ekip için hazırlanmıştır.

## 1. Toplanan Kişisel Veriler ve Hukuki Sebepler
Sistemde toplanacak veriler ve bunların işlenme amaçları aşağıdadır. Veritabanı şeması oluşturulurken bu veri tipleri ve saklama koşulları dikkate alınmalıdır.

*   **Kimlik ve İletişim Verileri:** Ad, soyad, telefon numarası, e-posta adresi. (Randevu oluşturma ve bilgilendirme amaçlı).
*   **Müşteri İşlem Verileri:** Alınan hizmetler, randevu geçmişi, tercih edilen uzmanlar. (Hizmet sunumu ve geçmiş takibi).
*   **Özel Nitelikli Kişisel Veriler (Hassas Veri):** Alerji bilgileri, cilt tipi, özel sağlık durumları (Müşteri notu alanı). **Not:** Bu verilerin işlenmesi için açık rıza şarttır.

## 2. KVKK Açık Rıza (Explicit Consent) Yönetimi
*   Sisteme kayıt olan her kullanıcıdan, verilerinin işlenmesine dair **açık rıza metnini onaylaması** zorunludur.
*   **Veritabanı Gereksinimi:** `users` tablosunda `kvkk_onay_tarihi` (timestamp) ve `kvkk_onay_versiyonu` (varchar) alanları tutulmalıdır. Kullanıcı kayıt olduğunda bu alanlar otomatik doldurulmalıdır. Onay metni güncellenirse, kullanıcıdan tekrar onay istenmelidir.
*   Randevu oluşturma aşamasında girilen "özel not" (alerji, cilt durumu vb.) alanı için ayrı bir **açık rıza beyanı** sunulmalıdır.

## 3. Veri Güvenliği ve İletim (TLS 1.3)
*   Tüm web trafiği (kullanıcı ile sunucu arası) ve API istekleri **TLS 1.3** protokolü ile şifrelenmelidir.
*   Veritabanı bağlantıları da (uygulama ile veritabanı arası) SSL/TLS ile korunmalıdır.
*   Kullanıcı şifreleri asla düz metin (plain text) olarak saklanmamalı; **Argon2id** veya **bcrypt (cost ≥ 12)** algoritmaları ile hashlenmelidir. (Bkz. ADR-003)

## 4. Veri Saklama ve İmha Politikası
*   Kişisel veriler, işlenme amacının gerektirdiği süre boyunca saklanır.
*   Randevu ve işlem geçmişi verileri, ticari ve yasal zorunluluklar gereği (genellikle 10 yıl) saklanır.
*   Kullanıcı hesabını silmek istediğinde (Right to be Forgotten), verileri fiziksel olarak silmek yerine **"anonimleştirme"** veya **"mantıksal silme (soft delete)"** yöntemi uygulanmalıdır. Finansal ve tarihsel tutarlılık için randevu kayıtları korunmalı ancak kişisel kimlik bilgileri anonimleştirilmelidir.

## 5. Görsel ve Medya Onayı (Before/After Galeri)
*   Öncesi/Sonrası galerisinde yalnızca **yazılı yayın onayı (Muvafakatname)** bulunan danışanların görselleri yayınlanabilir.
*   **Veritabanı Gereksinimi:** `galeri` tablosunda `yayin_onayi_var_mi` (boolean) alanı bulunmalıdır. Bu onay olmadan görsel hiçbir şekilde listelenemez.

## 6. Ticari Elektronik İleti (İYS) Uyumu
*   Kampanya ve duyuruların SMS veya E-posta ile gönderilebilmesi için kullanıcının **Ticari İleti Onayı** (İYS - İleti Yönetim Sistemi) alınmalıdır.
*   **Veritabanı Gereksinimi:** `users` tablosunda `ticari_ileti_onayi` (boolean) alanı bulunmalıdır. Bu onayı vermeyen kullanıcılara pazarlama mesajı gönderilemez, sadece randevu bilgilendirme (transactional) mesajları gönderilebilir.

## 7. Loglama ve Denetim İzi (Audit Trail)
*   Yönetici (Admin) panelinden yapılan tüm kritik işlemler (fiyat değişikliği, randevu iptali, kullanıcı silme) loglanmalıdır.
*   Bu loglar, "hangi personel, ne zaman, hangi veriyi değiştirdi?" sorusunu yanıtlayacak şekilde tutulmalıdır (Audit Log tablosu).