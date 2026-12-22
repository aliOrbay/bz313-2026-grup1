"""Kabul testi: Ödev 2 (gereksinim) ve Ödev 3 (tasarım) raporlarına karşı CANLI PostgreSQL kontrolleri.

Mevcut birim/entegrasyon testlerinin (tests/unit, tests/integration) kapsamadığı maddeleri sınar:
API sözleşmesi, PostgreSQL şeması, KVKK/güvenlik tasarımı, performans (NFR-01), yedek/geri yükleme (NFR-04).

Çalıştırma (ayrı, boş bir TEST veritabanı gerekir; içindeki her şey SİLİNİR):
    set NOVA_KABUL_DB=nova_kabul_test
    python tests/acceptance/kabul_kontrolleri.py            # sonuçları ekrana ve JSON dosyasına yazar
Bağlantı bilgileri DB_HOST / DB_PORT / DB_USERNAME / DB_PASSWORD ortam değişkenlerinden (veya src/.env'den) okunur.
Dosya adı bilerek test_*.py değildir: pytest tarafından otomatik toplanmaz.
"""
import json
import os
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from datetime import timedelta

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KOK, "src"))

DB = os.environ.get("NOVA_KABUL_DB")
if not DB:
    sys.exit("NOVA_KABUL_DB ayarlanmadı (örn. nova_kabul_test). Test veritabanı SIFIRLANIR.")
if DB in ("nova_beauty_db", "postgres"):
    sys.exit("NOVA_KABUL_DB gerçek veritabanı olamaz: kontroller tabloları siler.")
_gecici = tempfile.mkdtemp(prefix="nova_kabul_")
os.environ.update(DB_CONNECTION="pgsql", DB_DATABASE=DB, NOVA_ISLER="0", NOVA_HIZ_SINIRI="0", NOVA_SENKRON="1",
                  NOVA_DEV="1", INTERNAL_JOB_TOKEN="kabul-ic-anahtar", NOVA_VERI_DIR=_gecici,
                  NOVA_ON_YUZ=os.path.join(_gecici, "yok"))

from nova import ayarlar, create_app, zaman  # noqa: E402
from nova.db import baglan  # noqa: E402
from nova.guvenlik import jwt_uret, oturum_olustur, parola_hashle  # noqa: E402

PAROLA = "Nova2026!"
H = {"X-Nova": "1"}
SONUC = []


def kaydet(kod, gereksinim, ne, ok, ayrinti=""):
    SONUC.append(dict(kod=kod, gereksinim=gereksinim, ne=ne, durum="GEÇTİ" if ok else "KALDI", ayrinti=str(ayrinti)))
    print(f"[{'GEÇTİ' if ok else 'KALDI'}] {kod:<5} {gereksinim:<14} {ne}" + (f"  -> {ayrinti}" if ayrinti and not ok else ""))


def bilgi(kod, gereksinim, ne, durum, ayrinti):
    """Otomatik doğrulanamayan / kısmen karşılanan maddeler."""
    SONUC.append(dict(kod=kod, gereksinim=gereksinim, ne=ne, durum=durum, ayrinti=ayrinti))
    print(f"[{durum}] {kod:<5} {gereksinim:<14} {ne}  -> {ayrinti}")


def sorgu(sql, *par):
    con = baglan()
    try:
        return con.execute(sql, par).fetchall()
    finally:
        con.close()


def yaz(sql, *par):
    con = baglan()
    try:
        return con.execute(sql, par)
    finally:
        con.close()


def temiz_kur():
    con = baglan()
    con.execute("DROP SCHEMA public CASCADE")
    con.execute("CREATE SCHEMA public")
    con.close()


class Ist:
    def __init__(self, app, token=None):
        self.c, self.token = app.test_client(), token

    def _h(self, k):
        h = dict(H)
        if self.token and k.pop("bearer", True):
            h["Authorization"] = "Bearer " + self.token
        k.pop("bearer", None)
        h.update(k.pop("headers", {}))
        return dict(k, headers=h)

    def get(self, *a, **k): return self.c.get(*a, **self._h(k))
    def post(self, *a, **k): return self.c.post(*a, **self._h(k))
    def patch(self, *a, **k): return self.c.patch(*a, **self._h(k))
    def put(self, *a, **k): return self.c.put(*a, **self._h(k))
    def delete(self, *a, **k): return self.c.delete(*a, **self._h(k))


def giris(app, kimlik):
    c = Ist(app)
    r = c.post("/api/auth/login", json={"kimlik": kimlik, "parola": PAROLA})
    assert r.status_code == 200, r.get_json()
    c.token = r.get_json()["accessToken"]
    return c


def uye(app, ad, tel):
    con = baglan()
    kid = con.execute("INSERT INTO kullanicilar (rol_id, ad_soyad, eposta, telefon, parola_hash, kvkk_onay_tarihi) VALUES (1,?,?,?,?,?)",
                      (ad, f"{tel}@k.test", tel, parola_hashle(PAROLA), zaman.iso(zaman.simdi()))).lastrowid
    oid, _ = oturum_olustur(con, kid)
    con.close()
    return kid, Ist(app, jwt_uret(kid, "uye", oid))


def calisma_gunu(n):
    """Selin'in (uzman 1) çalıştığı (Salı-Pazar) n. gün."""
    d, say = zaman.bugun() + timedelta(days=3), 0
    while True:
        if d.isoweekday() >= 2:
            say += 1
            if say == n:
                return d
        d += timedelta(days=1)


def main():
    temiz_kur()
    app = create_app()
    anon = Ist(app)
    yon = giris(app, "yonetici@novabeauty.test")
    onburo = giris(app, "onburo@novabeauty.test")
    selin = giris(app, "selin.kaya@novabeauty.test")
    ayse = giris(app, "ayse.yilmaz@ornek.com")

    # ===================================================== A. API sözleşmesi (Ödev 3, Bölüm 3)
    tasarim_uclari = [
        ("POST", "/api/auth/register"), ("POST", "/api/auth/login"), ("POST", "/api/auth/refresh"), ("POST", "/api/auth/logout"),
        ("POST", "/api/auth/password-reset"), ("GET", "/api/services"), ("GET", "/api/services/<int:hid>"), ("GET", "/api/categories"),
        ("GET", "/api/experts"), ("GET", "/api/experts/<int:uid>"), ("GET", "/api/experts/<int:uid>/services"), ("GET", "/api/availability"),
        ("POST", "/api/appointments"), ("GET", "/api/appointments/mine"), ("GET", "/api/appointments/<int:rid>"),
        ("PATCH", "/api/appointments/<int:rid>/reschedule"), ("POST", "/api/appointments/<int:rid>/cancel"),
        ("GET", "/api/admin/appointments"), ("POST", "/api/admin/appointments"), ("PATCH", "/api/admin/appointments/<int:rid>/status"),
        ("GET", "/api/admin/experts/<int:uid>/shifts"), ("PUT", "/api/admin/experts/<int:uid>/shifts"),
        ("POST", "/api/admin/experts/<int:uid>/leaves"), ("POST", "/api/admin/services"), ("PATCH", "/api/admin/services/<int:hid>"),
        ("POST", "/api/admin/campaigns"), ("GET", "/api/admin/analytics/services"), ("POST", "/api/internal/jobs/reminders/run"),
        ("GET", "/api/admin/notifications/failed")]
    var = {(m, r.rule) for r in app.url_map.iter_rules() for m in r.methods}
    eksik = [f"{m} {p}" for m, p in tasarim_uclari if (m, p) not in var]
    kaydet("A01", "Ödev3 §3.1", f"Tasarımdaki {len(tasarim_uclari)} API ucunun tamamı mevcut", not eksik, eksik)

    r = anon.post("/api/appointments", json={})
    j = r.get_json()
    kaydet("A02", "Ödev3 §3.2", "Hata gövdesi {error:{code,message,details}} biçiminde",
           r.status_code == 401 and set(j["error"]) == {"code", "message", "details"}, j)
    r = anon.post("/api/auth/password-reset", json={"eposta": "ayse.yilmaz@ornek.com"})
    kaydet("A03", "Ödev3 §3.1", "Şifre sıfırlama talebi 202 döner", r.status_code == 202, f"{r.status_code} {r.get_json()}")
    r = anon.get("/api/services?pageSize=5&page=2")
    j = r.get_json()
    kaydet("A04", "Ödev3 §3.1", "Listeleme uçları sayfalama destekler", r.status_code == 200 and len(j["items"]) == 5 and "total" in j, list(j))

    # ===================================================== B. Katalog ve içerik (FR-01…06, FR-25)
    kat = anon.get("/api/categories").get_json()
    hz = anon.get("/api/services?pageSize=100").get_json()
    kaydet("B01", "FR-01", "6 kategori ve 28 hizmet listelenir", len(kat) == 6 and len(hz["items"]) == 28, (len(kat), len(hz["items"])))
    d = anon.get("/api/services/1").get_json()
    alanlar = ["hizmet_adi", "aciklama", "sure_dk", "fiyat", "onerilen_seans", "cihaz_bilgisi", "islem_oncesi_sonrasi", "sss", "yasal_uyari"]
    kaydet("B02", "FR-02/25", "Hizmet detayı gerekli alanları ve yasal uyarıyı içerir", all(a in d for a in alanlar), [a for a in alanlar if a not in d])
    ocn = [h for h in hz["items"] if h["one_cikan_mi"]]
    kaydet("B03", "FR-03", "Öne çıkan hizmet sayısı 4–6 aralığında", 4 <= len(ocn) <= 6, len(ocn))
    kmp = anon.get("/api/campaigns").get_json()
    bugun = zaman.bugun().isoformat()
    kaydet("B04", "FR-04", "Yalnızca aktif ve tarihi geçerli kampanyalar listelenir",
           bool(kmp) and all(k["aktif_mi"] and k["baslangic_tarihi"] <= bugun <= k["bitis_tarihi"] for k in kmp)
           and "Yaz Fırsatı (süresi doldu)" not in [k["kampanya_adi"] for k in kmp], [k["kampanya_adi"] for k in kmp])
    yaz("INSERT INTO galeri_gorselleri (kategori_id, once_resim, sonra_resim, musteri_yayin_onayi, aktif_mi) VALUES (2,'/x/o.svg','/x/s.svg',FALSE,TRUE)")
    gl = anon.get("/api/gallery").get_json()
    kaydet("B05", "FR-05/21", "Yayın onayı olmayan görsel galeri API'sinde görünmez", all("/x/o.svg" != g["once_resim"] for g in gl) and len(gl) >= 1, len(gl))
    r = yon.post("/api/admin/gallery", json={"kategori_id": 2, "once_resim": "/x/a.svg", "sonra_resim": "/x/b.svg", "musteri_yayin_onayi": False})
    kaydet("B06", "FR-21", "Yayın onayı işaretlenmeden galeriye görsel eklenemez", r.status_code in (400, 422), f"{r.status_code} {r.get_json()}")
    ex = anon.get("/api/experts").get_json()["items"]
    kaydet("B07", "FR-06", "Uzman listesi unvan/deneyim/uzmanlık/sertifika/fotoğraf alanlarını sunar",
           len(ex) == 3 and all(k in ex[0] for k in ("unvan", "deneyim_yili", "uzmanlik_alanlari", "sertifikalar", "fotograf_url")), list(ex[0]))
    dolu = [e for e in ex if e.get("sertifikalar") and e.get("fotograf_url")]
    bilgi("B08", "FR-06", "Uzmanların gerçek fotoğraf ve sertifika verisi", "KISMEN" if not dolu else "GEÇTİ",
          f"{len(dolu)}/{len(ex)} uzmanda fotoğraf+sertifika dolu (alan ve ekran mevcut; içerik girilmemiş)")
    sos = anon.get("/api/social").get_json()
    bilgi("B09", "FR-07/08", "Google yorumları ve Instagram akışı", "KISMEN" if not sos["yorumlar"] and not sos["instagram"] else "GEÇTİ",
          "Uç ve ekran var; dış servis (Google/Instagram) bağlantısı yok, veri boş döner (önbellek + yedek akış tasarımı hazır)")

    # ===================================================== C. PostgreSQL şeması (Ödev 3, Bölüm 4)
    beklenen = {"roller", "kullanicilar", "uzmanlar", "kategoriler", "hizmetler", "uzman_hizmetleri", "uzman_vardiyalari", "uzman_molalari",
                "uzman_izinleri", "randevular", "randevu_hizmetleri", "kampanyalar", "galeri_gorselleri", "bildirim_kuyrugu", "oturumlar"}
    mevcut = {r["table_name"] for r in sorgu("SELECT table_name FROM information_schema.tables WHERE table_schema='public'")}
    kaydet("C01", "Ödev3 §4", "Tasarımdaki 15 tablonun tamamı PostgreSQL'de mevcut", beklenen <= mevcut, sorted(beklenen - mevcut))
    fk = sorgu("SELECT count(*) n FROM information_schema.table_constraints WHERE constraint_type='FOREIGN KEY' AND table_schema='public'")[0]["n"]
    kaydet("C02", "Ödev3 §4.1", "İlişkiler yabancı anahtar kısıtlarıyla korunur", fk >= 18, f"{fk} FK")
    idx = sorgu("SELECT indexdef FROM pg_indexes WHERE indexname='ux_randevu_slot'")
    kaydet("C03", "R-01/NFR-03", "Çifte rezervasyon için kısmi UNIQUE indeks (iptal/gelmedi hariç)",
           bool(idx) and "UNIQUE" in idx[0]["indexdef"] and "IptalEdildi" in idx[0]["indexdef"], idx[0]["indexdef"] if idx else "yok")
    chk = sorgu("SELECT count(*) n FROM information_schema.check_constraints WHERE constraint_schema='public' AND constraint_name NOT LIKE '%not_null'")[0]["n"]
    kaydet("C04", "Ödev3 §4.1", "CHECK kısıtları (durum, saat aralığı, fiyat ≥ 0 …) tanımlı", chk >= 10, f"{chk} CHECK")
    ex_c = sorgu("SELECT count(*) n FROM pg_constraint WHERE contype='x'")[0]["n"]
    bilgi("C05", "Ödev3 §4.1", "Aralık çakışması için exclusion constraint", "FARKLI" if not ex_c else "GEÇTİ",
          "Tasarım 'exclusion constraint VEYA satır/uzman kilitleme' diyor; uygulama advisory kilit + işlem içi kontrol + UNIQUE indeks kullanıyor (kabul edilebilir alternatif)")
    ts = sorgu("SELECT data_type FROM information_schema.columns WHERE table_name='randevular' AND column_name='olusturma_tarihi'")[0]["data_type"]
    bilgi("C06", "Ödev3 §4", "Zaman damgaları UTC saklama yaklaşımı", "FARKLI",
          f"Sütun tipi '{ts}', değerler Europe/Istanbul yerel saatiyle yazılıyor (tasarım UTC'yi 'tercih edilmelidir' diye öneriyor)")
    kv = {r["column_name"] for r in sorgu("SELECT column_name FROM information_schema.columns WHERE table_name='kullanicilar'")}
    eksik_k = [c for c in ("kvkk_onay_tarihi", "kvkk_onay_versiyonu", "ticari_ileti_onayi") if c not in kv]
    bilgi("C07", "KVKK notu §2/§6", "kullanicilar: kvkk_onay_versiyonu ve ticari_ileti_onayi sütunları",
          "KALDI" if eksik_k else "GEÇTİ", f"Eksik sütunlar: {eksik_k} (docs/security/kvkk-uyumluluk-notlari.md bunları zorunlu tutuyor; Ödev 2/3 raporlarında yok)")
    bilgi("C08", "KVKK notu §7", "Denetim kaydı tablosu", "GEÇTİ" if "denetim_kayitlari" in sorgu("SELECT string_agg(table_name,',') t FROM information_schema.tables WHERE table_schema='public'")[0]["t"] else "KALDI",
          "denetim_kayitlari mevcut (kim/ne zaman/hangi kaynak); parola/token yazılmıyor")

    # ===================================================== D. Güvenlik (NFR-02, NFR-10, Ödev3 §7)
    zayif = sorgu("SELECT count(*) n FROM kullanicilar WHERE parola_hash NOT LIKE '$2b$12$%' AND parola_hash NOT LIKE '$2b$1_$%' AND parola_hash NOT LIKE '$argon2id$%'")[0]["n"]
    maliyet = {int(r["parola_hash"].split("$")[2]) for r in sorgu("SELECT parola_hash FROM kullanicilar WHERE parola_hash LIKE '$2%'")}
    kaydet("D01", "NFR-02", "Tüm parolalar bcrypt (cost ≥ 12) ile hashli, düz metin yok", zayif == 0 and min(maliyet) >= 12, f"zayıf={zayif}, cost={maliyet}")
    _, uye_c = uye(app, "Kabul Üyesi", "05550001111")
    kodlar = [(c.get(p).status_code) for c in (anon, uye_c) for p in ("/api/admin/summary", "/api/admin/services", "/api/admin/members", "/api/admin/audit-log")]
    kaydet("D02", "NFR-02", "/api/admin/* kimliksiz 401, üye belirteciyle 403", kodlar[:4] == [401] * 4 and kodlar[4:] == [403] * 4, kodlar)
    kaydet("D03", "FR-16/US-11", "Ön büro hizmet/kampanya/üye analizi yönetemez (403), uzman takvim yönetemez",
           [onburo.get("/api/admin/members").status_code, onburo.post("/api/admin/campaigns", json={}).status_code,
            selin.get("/api/admin/appointments").status_code] == [403, 403, 403], "")
    kaydet("D04", "NFR-10", "Uzman yalnızca kendi takvimini görür (/expert/appointments), tüm takvime erişemez",
           selin.get("/api/expert/appointments").status_code == 200 and selin.get("/api/admin/appointments").status_code == 403, "")
    gun = calisma_gunu(30)
    ra = ayse.post("/api/appointments", json={"serviceIds": [6], "expertId": 1, "date": str(gun), "time": "10:00", "kvkk_onay": True, "note": "Gizli alerji notu"})
    rid = ra.get_json()["randevu"]["randevu_id"]
    kaydet("D05", "NFR-10/TC-04", "Başka üyenin randevusu ve notu 403/404 ile reddedilir (IDOR)",
           uye_c.get(f"/api/appointments/{rid}").status_code in (403, 404) and uye_c.post(f"/api/appointments/{rid}/cancel").status_code in (403, 404)
           and "Gizli alerji" not in uye_c.get("/api/appointments/mine").get_data(as_text=True), "")
    uz_not = selin.get("/api/expert/appointments?from=%s&to=%s" % (gun, gun)).get_data(as_text=True)
    on_not = onburo.get(f"/api/admin/appointments?date={gun}&pageSize=50").get_data(as_text=True)
    kaydet("D06", "NFR-10", "Sağlık notu yalnızca atanmış uzman ve ön büro/yönetici tarafından okunabilir", "Gizli alerji" in uz_not and "Gizli alerji" in on_not, "")
    # 30 dk hareketsizlik (NFR-02): son etkinlik zamanını 31 dk geriye al
    kid2, tok_c = uye(app, "Hareketsiz Üye", "05550002222")
    yaz("UPDATE oturumlar SET son_etkinlik_zamani = son_etkinlik_zamani - INTERVAL '31 minutes' WHERE kullanici_id=?", kid2)
    kaydet("D07", "NFR-02/ADR-3", "30 dakika hareketsiz oturum sunucu tarafında geçersiz olur (401)", tok_c.get("/api/appointments/mine").status_code == 401, "")
    # kaba kuvvet kilidi (hız sınırı açık)
    ayarlar.HIZ_SINIRI_ACIK = True
    c = Ist(app)
    c.c.environ_base["REMOTE_ADDR"] = "10.9.9.9"
    cevap = [c.post("/api/auth/login", json={"kimlik": "elif.demir@ornek.com", "parola": "yanlis"}).status_code for _ in range(7)]
    kaydet("D08", "Ödev3 §7.1", "Ardışık hatalı girişte geçici kilit (429)", 429 in cevap and cevap[0] == 401, cevap)
    ayarlar.HIZ_SINIRI_ACIK = False
    bilgi("D09", "NFR-02/Ödev3 §7.1", "TLS 1.3 (HTTPS) ve Secure/HttpOnly çerez", "DOĞRULANAMADI",
          "Uygulama HTTP sunar; TLS dağıtımda Nginx+Let's Encrypt ile sağlanacak (src/DEPLOY.md). Canlı sunucu olmadan test edilemez. NOVA_DEV=0 iken çerez Secure.")

    # ===================================================== E. İş kuralları — rapor metinleriyle bire bir (US kabul ölçütleri)
    gun2 = calisma_gunu(31)
    r = ayse.post("/api/appointments", json={"serviceIds": [6], "expertId": 1, "date": str(gun2), "time": "11:00", "kvkk_onay": True})
    j = r.get_json()
    kod_ok = __import__("re").fullmatch(r"NB-\d{4}-\d{4}", j["randevu"]["referans_kodu"]) is not None
    kaydet("E01", "FR-12/US-07", "Randevu 201, Onaylandi, referans kodu NB-YYYY-NNNN, onay mesajı",
           r.status_code == 201 and j["randevu"]["durum"] == "Onaylandi" and kod_ok and "Başarıyla Oluşturuldu" in j["mesaj"], j.get("mesaj"))
    r2 = uye_c.post("/api/appointments", json={"serviceIds": [6], "expertId": 1, "date": str(gun2), "time": "11:00", "kvkk_onay": True})
    j2 = r2.get_json()
    kaydet("E02", "US-07/TC-01", "Dolu saate ikinci istek 409 APPOINTMENT_SLOT_UNAVAILABLE ve 'az önce doldu' uyarısı",
           r2.status_code == 409 and j2["error"]["code"] == "APPOINTMENT_SLOT_UNAVAILABLE" and "az önce doldu" in j2["error"]["message"], j2)
    kaydet("E03", "FR-12", "Onay bildirimi kuyruğa eklenir (SMS)", sorgu("SELECT count(*) n FROM bildirim_kuyrugu WHERE randevu_id=?", j["randevu"]["randevu_id"])[0]["n"] >= 1, "")
    # geçmiş / çalışılmayan gün
    pazartesi = zaman.bugun() + timedelta(days=1)
    while pazartesi.isoweekday() != 1:
        pazartesi += timedelta(days=1)
    kaydet("E04", "US-05", "Geçmiş tarih ve uzmanın çalışmadığı gün için saat listesi boş",
           ayse.get(f"/api/availability?serviceIds=6&expertId=1&date={zaman.bugun() - timedelta(days=1)}").get_json()["slotlar"] == []
           and ayse.get(f"/api/availability?serviceIds=6&expertId=1&date={pazartesi}").get_json()["slotlar"] == [], "")
    # 12 saat kuralı mesajı + telefon (FR-14)
    simdi = zaman.simdi()
    ac = baglan()
    yarin_saat = simdi + timedelta(hours=11)
    ac.execute("INSERT INTO randevular (referans_kodu, musteri_id, uzman_id, randevu_tarihi, baslangic_saati, bitis_saati, uygulanan_fiyat, uygulanan_sure_dk) "
               "VALUES ('NB-KBL-0011', 6, 3, ?, ?, ?, 1, 1)",
               (yarin_saat.date().isoformat(), yarin_saat.strftime("%H:%M"), (yarin_saat + timedelta(minutes=30)).strftime("%H:%M")))
    ac.close()
    rid11 = sorgu("SELECT randevu_id FROM randevular WHERE referans_kodu='NB-KBL-0011'")[0]["randevu_id"]
    c11 = giris(app, "ayse.yilmaz@ornek.com")
    rr = c11.post(f"/api/appointments/{rid11}/cancel")
    jj = rr.get_json() or {}
    kaydet("E05", "FR-14/TC-02", "11 saat kala iptal 409 CANCELLATION_WINDOW_CLOSED; mesaj salon telefonunu içerir",
           rr.status_code == 409 and jj["error"]["code"] == "CANCELLATION_WINDOW_CLOSED" and any(ch.isdigit() for ch in jj["error"]["message"]), jj)
    mine = c11.get("/api/appointments/mine?pageSize=100").get_json()
    lst = mine["items"] if isinstance(mine, dict) else mine
    r11 = next(x for x in lst if x["randevu_id"] == rid11)
    kaydet("E06", "FR-14", "12 saatten az kalan randevuda 'degistirilebilir' = false (butonlar pasif)", r11["degistirilebilir"] is False, r11.get("degistirilebilir"))
    # iptal edilen saat yeniden açılır (US-10)
    gun3 = calisma_gunu(32)
    ra3 = ayse.post("/api/appointments", json={"serviceIds": [6], "expertId": 1, "date": str(gun3), "time": "10:00", "kvkk_onay": True})
    id3 = ra3.get_json()["randevu"]["randevu_id"]
    once = "10:00" in [s["saat"] for s in ayse.get(f"/api/availability?serviceIds=6&expertId=1&date={gun3}").get_json()["slotlar"]]
    ayse.post(f"/api/appointments/{id3}/cancel")
    sonra = "10:00" in [s["saat"] for s in ayse.get(f"/api/availability?serviceIds=6&expertId=1&date={gun3}").get_json()["slotlar"]]
    d3 = sorgu("SELECT durum FROM randevular WHERE randevu_id=?", id3)[0]["durum"]
    kaydet("E07", "US-10", "İptalde durum IptalEdildi olur, saat takvimde yeniden açılır, satır silinmez", (not once) and sonra and d3 == "IptalEdildi", (once, sonra, d3))
    # durum makinesi (FR-17, US-11)
    rr = yon.patch(f"/api/admin/appointments/{rid}/status", json={"status": "Islemde"})
    rr2 = yon.patch(f"/api/admin/appointments/{rid}/status", json={"status": "Tamamlandi"})
    rr3 = yon.patch(f"/api/admin/appointments/{rid}/status", json={"status": "IptalEdildi"})
    kaydet("E08", "FR-17/US-11", "Onaylandi→Islemde→Tamamlandi geçer; Tamamlandi→IptalEdildi engellenir",
           (rr.status_code, rr2.status_code) == (200, 200) and rr3.status_code in (409, 422), (rr.status_code, rr2.status_code, rr3.status_code))
    # manuel randevu (FR-18, US-12)
    gun4 = calisma_gunu(33)
    m1 = onburo.post("/api/admin/appointments", json={"ad_soyad": "Telefon Müşterisi", "telefon": "05559998877", "serviceIds": [6], "expertId": 1, "date": str(gun4), "time": "14:00"})
    web = ayse.post("/api/appointments", json={"serviceIds": [6], "expertId": 1, "date": str(gun4), "time": "14:00", "kvkk_onay": True})
    kaydet("E09", "FR-18/R-05", "Manuel randevu oluşur (201) ve aynı saati webden almayı anında engeller (409)",
           m1.status_code == 201 and web.status_code == 409, (m1.status_code, m1.get_json() if m1.status_code != 201 else "", web.status_code))
    # fiyat güncelleme (FR-20, TC-07) ve negatif fiyat (US-12)
    onceki = sorgu("SELECT uygulanan_fiyat f FROM randevular WHERE randevu_id=?", rid)[0]["f"]
    yon.patch("/api/admin/services/6", json={"fiyat": 9999})
    sonraki = sorgu("SELECT uygulanan_fiyat f FROM randevular WHERE randevu_id=?", rid)[0]["f"]
    neg = yon.patch("/api/admin/services/6", json={"fiyat": -5})
    gun5 = calisma_gunu(34)
    yeni = ayse.post("/api/appointments", json={"serviceIds": [6], "expertId": 1, "date": str(gun5), "time": "10:00", "kvkk_onay": True, "price": 1}).get_json()["randevu"]
    kaydet("E10", "FR-20/TC-07", "Fiyat değişimi eski randevuyu etkilemez; yeni randevu yeni fiyatı alır; istemci fiyatı yok sayılır; negatif fiyat reddedilir",
           float(onceki) == float(sonraki) and float(yeni["uygulanan_fiyat"]) == 9999 and neg.status_code in (400, 422), (onceki, sonraki, yeni["uygulanan_fiyat"], neg.status_code))
    # uzman izni → müsaitlik (FR-19, TC-05)
    gun6 = calisma_gunu(35)
    yon.post("/api/admin/experts/3/leaves", json={"baslangic_tarihi": str(gun6), "bitis_tarihi": str(gun6), "aciklama": "Kabul testi izni"})
    kaydet("E11", "FR-19/TC-05", "Uzmana izin girilince o gün web takviminde müsait saat kalmaz",
           ayse.get(f"/api/availability?serviceIds=22&expertId=3&date={gun6}").get_json()["slotlar"] == [], "")
    # analiz (US-15)
    an = yon.get(f"/api/admin/analytics/services?from={zaman.bugun()}&to={zaman.bugun()}").get_json()
    bilgi("E12", "US-15", "Veri olmayan aralıkta analiz yanıtı", "GEÇTİ" if an is not None else "KALDI", str(an)[:120])
    # SMS kesintisi: randevu yine de kaydolur (NFR-05, TC-06)
    os.environ["NOVA_SMS_FAIL"] = "1"
    gun7 = calisma_gunu(36)
    rs = ayse.post("/api/appointments", json={"serviceIds": [6], "expertId": 1, "date": str(gun7), "time": "15:00", "kvkk_onay": True})
    kaydet("E13", "NFR-05/TC-06", "SMS sağlayıcısı kapalıyken randevu yine de 201 ile kaydolur (graceful degradation)", rs.status_code == 201, rs.status_code)
    os.environ.pop("NOVA_SMS_FAIL", None)
    anah = sorgu("SELECT count(*) n FROM denetim_kayitlari WHERE islem IN ('randevu.olustur','randevu.iptal','kullanici.giris','hizmet.guncelle')")[0]["n"]
    kaydet("E14", "Ödev3 §7.3", "Kritik işlemler denetim kaydına yazılır (kim/ne zaman/kaynak)", anah >= 4, f"{anah} kayıt")
    bos_ayrinti = sorgu("SELECT count(*) n FROM denetim_kayitlari WHERE ayrinti ILIKE '%parola%' OR ayrinti ILIKE '%token%' OR ayrinti ILIKE '%alerji%'")[0]["n"]
    kaydet("E15", "Ödev3 §7.3", "Denetim kaydına parola/token/sağlık notu yazılmaz", bos_ayrinti == 0, bos_ayrinti)

    # ===================================================== F. Performans (NFR-01) — PostgreSQL, 50 eşzamanlı kullanıcı
    gun8 = calisma_gunu(37)
    sure = []
    hata = []

    def is_parca():
        c = Ist(app)
        for _ in range(10):
            t = time.perf_counter()
            r = c.get(f"/api/availability?serviceIds=6&expertId=1&date={gun8}")
            sure.append((time.perf_counter() - t) * 1000)
            if r.status_code != 200:
                hata.append(r.status_code)
    ths = [threading.Thread(target=is_parca) for _ in range(50)]
    t0 = time.perf_counter()
    [t.start() for t in ths]
    [t.join() for t in ths]
    toplam = time.perf_counter() - t0
    sure.sort()
    p95 = sure[int(len(sure) * 0.95) - 1]
    kaydet("F01", "NFR-01", f"Müsaitlik API p95 ≤ 400 ms (50 eşzamanlı kullanıcı × 10 istek, {len(sure)} istek)", p95 <= 400 and not hata,
           f"p50={statistics.median(sure):.0f} ms, p95={p95:.0f} ms, maks={sure[-1]:.0f} ms, hata={len(hata)}, süre={toplam:.1f} sn")
    bilgi("F02", "NFR-01/§3.1", "LCP ≤ 2,5 sn (4G), Lighthouse SEO ≥ 90, 10 dk yük testi", "ÖLÇÜLEMEDİ",
          "Tarayıcı/Lighthouse ve k6/JMeter bu ortamda yok; yalnızca arka uç gecikmesi ölçüldü (F01). src/betikler/yuk_testi.py ile canlıda tekrarlanmalı.")

    # ===================================================== G. Yedekleme / geri yükleme (NFR-04)
    pg_bin = r"C:\Program Files\PostgreSQL\14\bin"
    env = {**os.environ, "PATH": pg_bin + os.pathsep + os.environ["PATH"], "PGPASSWORD": ayarlar.PG["password"]}
    dump = os.path.join(_gecici, "kabul.dump")
    if os.path.exists(os.path.join(pg_bin, "pg_dump.exe")):
        t = time.perf_counter()
        p1 = subprocess.run([os.path.join(pg_bin, "pg_dump.exe"), "-h", ayarlar.PG["host"], "-p", str(ayarlar.PG["port"]), "-U", ayarlar.PG["user"], "-Fc", "-f", dump, DB], env=env, capture_output=True, text=True)
        t_yedek = time.perf_counter() - t
        n_once = sorgu("SELECT count(*) n FROM randevular")[0]["n"]
        yaz("DELETE FROM bildirim_kuyrugu")
        yaz("DELETE FROM randevu_hizmetleri")
        yaz("DELETE FROM randevular")
        t = time.perf_counter()
        p2 = subprocess.run([os.path.join(pg_bin, "pg_restore.exe"), "-h", ayarlar.PG["host"], "-p", str(ayarlar.PG["port"]), "-U", ayarlar.PG["user"], "-d", DB, "--clean", "--if-exists", "--no-owner", dump], env=env, capture_output=True, text=True)
        t_geri = time.perf_counter() - t
        n_sonra = sorgu("SELECT count(*) n FROM randevular")[0]["n"]
        kaydet("G01", "NFR-04", "pg_dump yedeği alınır; veri silindikten sonra pg_restore ile aynı kayıt sayısı geri gelir; süre RTO (1 saat) altında",
               p1.returncode == 0 and p2.returncode in (0, 1) and n_once == n_sonra and n_once > 0 and t_geri < 3600,
               f"yedek={t_yedek:.1f} sn, geri yükleme={t_geri:.1f} sn, randevu {n_once}→{n_sonra}, rc=({p1.returncode},{p2.returncode}) {p2.stderr[-150:]}")
    else:
        bilgi("G01", "NFR-04", "Yedekleme / geri yükleme tatbikatı", "ÖLÇÜLEMEDİ", "pg_dump bulunamadı")
    bilgi("G02", "NFR-04", "Günlük OTOMATİK yedek zamanlaması (RPO ≤ 24 sa)", "KISMEN",
          "yedekle.py hazır ve çalışıyor; günlük çalıştıran zamanlanmış görev (cron/Görev Zamanlayıcı) bu depoda tanımlı değil (src/DEPLOY.md elle kurulumu anlatıyor)")

    ozet = {d: sum(1 for s in SONUC if s["durum"] == d) for d in sorted({s["durum"] for s in SONUC})}
    print("\nÖZET:", ozet)
    yol = os.path.join(KOK, "docs", "reports", "kabul-sonuclari.json")
    with open(yol, "w", encoding="utf-8") as f:
        json.dump(SONUC, f, ensure_ascii=False, indent=1)
    print("Sonuçlar:", yol)


if __name__ == "__main__":
    main()
