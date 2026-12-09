# ADR-003: JWT Tabanlı Erişim Belirteci ve RBAC

**Durum:** Kabul Edildi (Accepted)

## Bağlam (Context)
Üye ve personel web istemcileri REST API kullanır. Gereksinim; güvenli kimlik doğrulama, rol izolasyonu ve 30 dakika hareketsizlikte oturumun sona ermesidir.

## Karar (Decision)
API erişiminde kısa ömürlü JWT access token ve sunucu tarafında izlenen oturum/refresh token mekanizması kullanılacaktır. 30 dakika hareketsizlik kontrolü oturum kaydı ve son etkinlik zamanı üzerinden uygulanacaktır. Parolalar Argon2id veya bcrypt (cost ≥12) ile hashlenir.

## Sonuçlar (Consequences)
**Olumlu Sonuçlar:**
*   REST istemcileriyle uyum.
*   İmzalı token doğrulaması.
*   Rol ve kullanıcı kimliğinin isteklerde taşınması.

**Olumsuz Sonuçlar / Riskler:**
*   Token yenileme, iptal, anahtar rotasyonu ve güvenli saklama tasarımı gerekir.
*   JWT tek başına hareketsizlik süresini takip etmez.

## Değerlendirilen Alternatifler
*   **Sunucu Oturumu (Server-side Session):** Daha merkezi iptal kontrolü sunar ancak API ölçeğinde oturum depolama gerektirir.
*   **OAuth:** Harici kimlik sağlayıcı ihtiyacı olmadığı için bu sürümde zorunlu değildir.