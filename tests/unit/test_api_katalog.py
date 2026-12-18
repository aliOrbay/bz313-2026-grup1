
import io
import json

import pytest
from flask import Flask, jsonify

from nova import api_katalog as api
from nova.hatalar import IsKurali


class SahteSonuc:
    """Veritabanı sorgu sonuçlarını taklit eder."""

    def __init__(self, satirlar=None, tek=None):
        self.satirlar = satirlar or []
        self.tek = tek

    def fetchone(self):
        return self.tek

    def fetchall(self):
        return self.satirlar

    def __iter__(self):
        return iter(self.satirlar)


class SahteDB:
    """Sıralı SQL sonuçları döndüren basit veritabanı taklidi."""

    def __init__(self, sonuclar):
        self.sonuclar = list(sonuclar)
        self.sorgular = []

    def execute(self, sql, parametreler=()):
        self.sorgular.append((sql, parametreler))
        if not self.sonuclar:
            raise AssertionError(f"Beklenmeyen SQL sorgusu: {sql}")
        return self.sonuclar.pop(0)


@pytest.fixture
def client(monkeypatch):
    """Gerçek create_app yerine yalnızca katalog blueprint'ini kurar."""
    monkeypatch.setattr(api.guvenlik, "hiz_siniri", lambda *args: False)

    app = Flask(__name__)
    app.register_blueprint(api.bp)

    @app.errorhandler(IsKurali)
    def is_kurali_hatasi(e):
        return jsonify(e.json()), e.kod

    app.config["TESTING"] = True
    return app.test_client()


def db_ayarla(monkeypatch, *sonuclar):
    sahte = SahteDB(sonuclar)
    monkeypatch.setattr(api, "db", lambda: sahte)
    return sahte


def hizmet_satiri(**degisiklikler):
    veri = {
        "hizmet_id": 1,
        "kategori_id": 2,
        "kategori_adi": "Cilt Bakımı",
        "hizmet_adi": "Hydra Facial",
        "aciklama": "Cilt bakımı hizmeti",
        "sure_dk": 60,
        "fiyat": 1500,
        "one_cikan_mi": True,
        "aktif_mi": True,
        "cihaz_bilgisi": None,
        "onerilen_seans": 3,
        "islem_oncesi_sonrasi": None,
    }
    veri.update(degisiklikler)
    return veri


def uzman_satiri(**degisiklikler):
    veri = {
        "uzman_id": 1,
        "ad_soyad": "Selin Kaya",
        "unvan": "Uzman Estetisyen",
        "deneyim_yili": 5,
        "uzmanlik_alanlari": "Cilt bakımı",
        "biyografi": "Uzman biyografisi",
        "sertifikalar": "Sertifika",
        "fotograf_url": "/uploads/selin.jpg",
        "kullanici_id": 10,
    }
    veri.update(degisiklikler)
    return veri


# ---------------------------------------------------------
# slug ve hizmet_json
# ---------------------------------------------------------

@pytest.mark.parametrize(
    ("metin", "beklenen"),
    [
        ("Hydra Facial", "hydra-facial"),
        ("Çığ Özel Şölen Ürünü", "cig-ozel-solen-urunu"),
        ("  Merhaba Dünya!  ", "merhaba-dunya"),
        ("A/B + C", "a-b-c"),
        ("---", ""),
        ("123 ABC", "123-abc"),
    ],
)
def test_slug(metin, beklenen):
    assert api.slug(metin) == beklenen


def test_hizmet_json_slug_ekler():
    sonuc = api.hizmet_json(hizmet_satiri())

    assert sonuc["hizmet_id"] == 1
    assert sonuc["slug"] == "hydra-facial"


# ---------------------------------------------------------
# Sağlık kontrolü
# ---------------------------------------------------------

def test_saglik(client, monkeypatch):
    sahte = db_ayarla(monkeypatch, SahteSonuc(tek=(1,)))
    monkeypatch.setattr(api.zaman, "simdi", lambda: "simdi")
    monkeypatch.setattr(api.zaman, "iso", lambda deger: "2026-12-18T10:00:00")

    yanit = client.get("/api/health")

    assert yanit.status_code == 200
    assert yanit.json["durum"] == "ok"
    assert yanit.json["zaman"] == "2026-12-18T10:00:00"
    assert "SELECT 1" in sahte.sorgular[0][0]


# ---------------------------------------------------------
# Ayarlar
# ---------------------------------------------------------

def test_ayarlar_gelistirme_kapali(client, monkeypatch):
    monkeypatch.setattr(api.ayarlar, "GELISTIRME", False)
    monkeypatch.setattr(
        api.zaman,
        "bugun",
        lambda: __import__("datetime").date(2026, 12, 18),
    )

    yanit = client.get("/api/settings")

    assert yanit.status_code == 200
    assert "salon" in yanit.json
    assert "yasal_uyari" in yanit.json
    assert "bugun" in yanit.json
    assert "demo_hesaplar" not in yanit.json


def test_ayarlar_gelistirme_acik(client, monkeypatch):
    monkeypatch.setattr(api.ayarlar, "GELISTIRME", True)

    yanit = client.get("/api/settings")

    assert yanit.status_code == 200
    assert len(yanit.json["demo_hesaplar"]) == 4
    assert yanit.json["demo_hesaplar"][0]["etiket"] == "Kayıtlı Üye"


# ---------------------------------------------------------
# Kategoriler
# ---------------------------------------------------------

def test_kategoriler(client, monkeypatch):
    satirlar = [
        {"kategori_id": 1, "kategori_adi": "Cilt Bakımı", "kisa_ad": "cilt"},
        {"kategori_id": 2, "kategori_adi": "Lazer", "kisa_ad": "lazer"},
    ]
    db_ayarla(monkeypatch, SahteSonuc(satirlar))

    yanit = client.get("/api/categories")

    assert yanit.status_code == 200
    assert len(yanit.json) == 2
    assert yanit.json[0]["kategori_adi"] == "Cilt Bakımı"


# ---------------------------------------------------------
# Hizmet listesi
# ---------------------------------------------------------

def test_hizmetler_filtre_yok(client, monkeypatch):
    satir = hizmet_satiri()
    db_ayarla(
        monkeypatch,
        SahteSonuc(tek=(1,)),
        SahteSonuc([satir]),
    )

    yanit = client.get("/api/services")

    assert yanit.status_code == 200
    assert yanit.json["total"] == 1
    assert yanit.json["items"][0]["slug"] == "hydra-facial"


def test_hizmetler_kategori_filtresi(client, monkeypatch):
    sahte = db_ayarla(
        monkeypatch,
        SahteSonuc(tek=(0,)),
        SahteSonuc([]),
    )

    yanit = client.get("/api/services?categoryId=5")

    assert yanit.status_code == 200
    assert sahte.sorgular[0][1] == [5]


def test_hizmetler_gecersiz_kategori(client, monkeypatch):
    sahte = db_ayarla(
        monkeypatch,
        SahteSonuc(tek=(0,)),
        SahteSonuc([]),
    )

    yanit = client.get("/api/services?categoryId=abc")

    assert yanit.status_code == 200
    assert sahte.sorgular[0][1] == [0]


def test_hizmetler_one_cikan_filtresi(client, monkeypatch):
    sahte = db_ayarla(
        monkeypatch,
        SahteSonuc(tek=(0,)),
        SahteSonuc([]),
    )

    yanit = client.get("/api/services?featured=1")

    assert yanit.status_code == 200
    assert "one_cikan_mi = TRUE" in sahte.sorgular[0][0]


def test_hizmetler_birden_fazla_filtre(client, monkeypatch):
    sahte = db_ayarla(
        monkeypatch,
        SahteSonuc(tek=(0,)),
        SahteSonuc([]),
    )

    yanit = client.get("/api/services?categoryId=3&featured=1")

    assert yanit.status_code == 200
    assert sahte.sorgular[0][1] == [3]
    assert "one_cikan_mi = TRUE" in sahte.sorgular[0][0]


# ---------------------------------------------------------
# Hizmet detay
# ---------------------------------------------------------

def test_hizmet_detay_bulundu(client, monkeypatch):
    db_ayarla(
        monkeypatch,
        SahteSonuc(tek=hizmet_satiri()),
        SahteSonuc([
            {"soru": "Soru 1", "cevap": "Cevap 1"},
        ]),
    )

    yanit = client.get("/api/services/1")

    assert yanit.status_code == 200
    assert yanit.json["slug"] == "hydra-facial"
    assert len(yanit.json["sss"]) == 1
    assert "yasal_uyari" in yanit.json


def test_hizmet_detay_bulunamadi(client, monkeypatch):
    db_ayarla(monkeypatch, SahteSonuc(tek=None))

    yanit = client.get("/api/services/999")

    assert yanit.status_code == 404
    assert yanit.json["error"]["message"] == "Hizmet bulunamadı."


# ---------------------------------------------------------
# Vardiya özeti
# ---------------------------------------------------------

def test_vardiya_ozeti_bos():
    assert api.vardiya_ozeti([]) == "Çalışma saati tanımlı değil"


def test_vardiya_ozeti_ardisik_gunler():
    satirlar = [
        {"gun": 1, "baslangic_saati": "09:00", "bitis_saati": "17:00"},
        {"gun": 2, "baslangic_saati": "09:00", "bitis_saati": "17:00"},
        {"gun": 3, "baslangic_saati": "09:00", "bitis_saati": "17:00"},
    ]

    assert api.vardiya_ozeti(satirlar) == "Pzt – Çar 09:00 – 17:00"


def test_vardiya_ozeti_ardisik_olmayan_gunler():
    satirlar = [
        {"gun": 1, "baslangic_saati": "09:00", "bitis_saati": "17:00"},
        {"gun": 3, "baslangic_saati": "09:00", "bitis_saati": "17:00"},
    ]

    assert api.vardiya_ozeti(satirlar) == "Pzt, Çar 09:00 – 17:00"


def test_vardiya_ozeti_farkli_saatler():
    satirlar = [
        {"gun": 1, "baslangic_saati": "09:00", "bitis_saati": "17:00"},
        {"gun": 2, "baslangic_saati": "10:00", "bitis_saati": "18:00"},
    ]

    assert api.vardiya_ozeti(satirlar) == "Pzt 09:00–17:00, Sal 10:00–18:00"


def test_vardiya_ozeti_siralama():
    satirlar = [
        {"gun": 3, "baslangic_saati": "09:00", "bitis_saati": "17:00"},
        {"gun": 1, "baslangic_saati": "09:00", "bitis_saati": "17:00"},
    ]

    assert api.vardiya_ozeti(satirlar).startswith("Pzt")


# ---------------------------------------------------------
# Uzman JSON
# ---------------------------------------------------------

def test_uzman_json(client):
    con = SahteDB([
        SahteSonuc([
            {"hizmet_adi": "Hydra Facial"},
            {"hizmet_adi": "Lazer"},
            {"hizmet_adi": "Cilt Bakımı"},
            {"hizmet_adi": "Ek hizmet"},
        ]),
        SahteSonuc([
            {"gun": 1, "baslangic_saati": "09:00", "bitis_saati": "17:00"},
        ]),
    ])

    sonuc = api._uzman_json(con, uzman_satiri())

    assert sonuc["uzman_id"] == 1
    assert sonuc["ad_soyad"] == "Selin Kaya"
    assert len(sonuc["uzmanlik"]) == 3
    assert sonuc["hizmet_sayisi"] == 4
    assert sonuc["vardiya_ozeti"] == "Pzt 09:00 – 17:00"


# ---------------------------------------------------------
# Uzman listesi
# ---------------------------------------------------------

def test_uzmanlar_filtre_yok(client, monkeypatch):
    uzman = uzman_satiri()
    con = SahteDB([
        SahteSonuc([uzman]),
        SahteSonuc([]),
        SahteSonuc([]),
    ])
    monkeypatch.setattr(api, "db", lambda: con)

    yanit = client.get("/api/experts")

    assert yanit.status_code == 200
    assert yanit.json["total"] == 1
    assert yanit.json["items"][0]["ad_soyad"] == "Selin Kaya"


def test_uzmanlar_gecersiz_service_ids(client, monkeypatch):
    con = SahteDB([])
    monkeypatch.setattr(api, "db", lambda: con)

    yanit = client.get("/api/experts?serviceIds=abc")

    assert yanit.status_code == 422
    assert yanit.json["error"]["message"] == (
        "Geçersiz hizmet listesi (serviceIds)."
    )


def test_uzmanlar_service_ids_filtre(client, monkeypatch):
    con = SahteDB([
        SahteSonuc([uzman_satiri()]),
        SahteSonuc([]),
        SahteSonuc([]),
    ])
    monkeypatch.setattr(api, "db", lambda: con)
    monkeypatch.setattr(api, "idler", lambda deger: [1, 2])
    monkeypatch.setattr(api, "uygun_uzmanlar", lambda con, liste: [1])

    yanit = client.get("/api/experts?serviceIds=1,2")

    assert yanit.status_code == 200
    assert yanit.json["total"] == 1


def test_uzmanlar_uygun_uzman_yok(client, monkeypatch):
    con = SahteDB([
        SahteSonuc([uzman_satiri()]),
    ])
    monkeypatch.setattr(api, "db", lambda: con)
    monkeypatch.setattr(api, "idler", lambda deger: [1])
    monkeypatch.setattr(api, "uygun_uzmanlar", lambda con, liste: [])

    yanit = client.get("/api/experts?serviceIds=1")

    assert yanit.status_code == 200
    assert yanit.json["total"] == 0


# ---------------------------------------------------------
# Uzman detay
# ---------------------------------------------------------

def test_uzman_detay_bulundu(client, monkeypatch):
    con = SahteDB([
        SahteSonuc(tek=uzman_satiri()),
        SahteSonuc([]),
        SahteSonuc([]),
    ])
    monkeypatch.setattr(api, "db", lambda: con)

    yanit = client.get("/api/experts/1")

    assert yanit.status_code == 200
    assert yanit.json["ad_soyad"] == "Selin Kaya"


def test_uzman_detay_bulunamadi(client, monkeypatch):
    db_ayarla(monkeypatch, SahteSonuc(tek=None))

    yanit = client.get("/api/experts/999")

    assert yanit.status_code == 404
    assert yanit.json["error"]["message"] == "Uzman bulunamadı."


# ---------------------------------------------------------
# Uzman hizmetleri
# ---------------------------------------------------------

def test_uzman_hizmetleri_bulundu(client, monkeypatch):
    con = SahteDB([
        SahteSonuc(tek=uzman_satiri()),
        SahteSonuc([hizmet_satiri()]),
    ])
    monkeypatch.setattr(api, "db", lambda: con)

    yanit = client.get("/api/experts/1/services")

    assert yanit.status_code == 200
    assert len(yanit.json) == 1
    assert yanit.json[0]["slug"] == "hydra-facial"


def test_uzman_hizmetleri_uzman_yok(client, monkeypatch):
    db_ayarla(monkeypatch, SahteSonuc(tek=None))

    yanit = client.get("/api/experts/999/services")

    assert yanit.status_code == 404


# ---------------------------------------------------------
# Kampanyalar
# ---------------------------------------------------------

def test_kampanyalar(client, monkeypatch):
    monkeypatch.setattr(
        api.zaman,
        "bugun",
        lambda: __import__("datetime").date(2026, 12, 18),
    )
    db_ayarla(
        monkeypatch,
        SahteSonuc([
            {"kampanya_id": 1, "kampanya_adi": "Kış Kampanyası"},
        ]),
    )

    yanit = client.get("/api/campaigns")

    assert yanit.status_code == 200
    assert yanit.json[0]["kampanya_adi"] == "Kış Kampanyası"


# ---------------------------------------------------------
# Galeri
# ---------------------------------------------------------

def test_galeri_filtre_yok(client, monkeypatch):
    db_ayarla(
        monkeypatch,
        SahteSonuc([
            {"gorsel_id": 1, "kategori_id": 2},
        ]),
    )

    yanit = client.get("/api/gallery")

    assert yanit.status_code == 200
    assert len(yanit.json) == 1


def test_galeri_kategori_filtresi(client, monkeypatch):
    sahte = db_ayarla(monkeypatch, SahteSonuc([]))

    yanit = client.get("/api/gallery?categoryId=4")

    assert yanit.status_code == 200
    assert sahte.sorgular[0][1] == [4]


def test_galeri_gecersiz_kategori(client, monkeypatch):
    sahte = db_ayarla(monkeypatch, SahteSonuc([]))

    yanit = client.get("/api/gallery?categoryId=abc")

    assert yanit.status_code == 200
    assert sahte.sorgular[0][1] == [0]


# ---------------------------------------------------------
# Sosyal medya
# ---------------------------------------------------------

def test_sosyal_onbellek_bulundu(client, monkeypatch):
    icerik = json.dumps({
        "puan": 4.8,
        "yorum_sayisi": 25,
        "yorumlar": ["Güzel hizmet"],
    })
    monkeypatch.setattr(
        api,
        "open",
        lambda *args, **kwargs: io.StringIO(icerik),
        raising=False,
    )

    yanit = client.get("/api/social")

    assert yanit.status_code == 200
    assert yanit.json["puan"] == 4.8
    assert yanit.json["yorum_sayisi"] == 25
    assert yanit.json["instagram"] == []


def test_sosyal_dosya_yok(client, monkeypatch):
    def dosya_ac(*args, **kwargs):
        raise OSError("Dosya bulunamadı")

    monkeypatch.setattr(api, "open", dosya_ac, raising=False)

    yanit = client.get("/api/social")

    assert yanit.status_code == 200
    assert yanit.json["puan"] is None
    assert yanit.json["yorum_sayisi"] == 0


def test_sosyal_gecersiz_json(client, monkeypatch):
    monkeypatch.setattr(
        api,
        "open",
        lambda *args, **kwargs: io.StringIO("{gecersiz json"),
        raising=False,
    )

    yanit = client.get("/api/social")

    assert yanit.status_code == 200
    assert yanit.json["yorumlar"] == []


def test_sosyal_sadece_izinli_alanlari_doner(client, monkeypatch):
    icerik = json.dumps({
        "puan": 4.5,
        "gizli_alan": "Bu alan dönmemeli",
    })
    monkeypatch.setattr(
        api,
        "open",
        lambda *args, **kwargs: io.StringIO(icerik),
        raising=False,
    )

    yanit = client.get("/api/social")

    assert yanit.status_code == 200
    assert yanit.json["puan"] == 4.5
    assert "gizli_alan" not in yanit.json


# ---------------------------------------------------------
# İletişim formu
# ---------------------------------------------------------

def test_iletisim_kvkk_onayi_yok(client, monkeypatch):
    yanit = client.post("/api/contact", json={
        "ad_soyad": "Ali Veli",
        "telefon": "05551234567",
        "mesaj": "Merhaba",
        "kvkk_onay": False,
    })

    assert yanit.status_code == 422
    assert "KVKK" in yanit.json["error"]["message"]


def test_iletisim_kvkk_alani_yok(client):
    yanit = client.post("/api/contact", json={
        "ad_soyad": "Ali Veli",
        "telefon": "05551234567",
        "mesaj": "Merhaba",
    })

    assert yanit.status_code == 422


def test_iletisim_gecersiz_ad(client, monkeypatch):
    monkeypatch.setattr(api.guvenlik, "telefon_normalle", lambda tel: "05551234567")

    yanit = client.post("/api/contact", json={
        "ad_soyad": "A",
        "telefon": "05551234567",
        "mesaj": "Merhaba",
        "kvkk_onay": True,
    })

    assert yanit.status_code == 422


def test_iletisim_gecersiz_telefon(client, monkeypatch):
    monkeypatch.setattr(api.guvenlik, "telefon_normalle", lambda tel: None)

    yanit = client.post("/api/contact", json={
        "ad_soyad": "Ali Veli",
        "telefon": "gecersiz",
        "mesaj": "Merhaba",
        "kvkk_onay": True,
    })

    assert yanit.status_code == 422


def test_iletisim_kisa_mesaj(client, monkeypatch):
    monkeypatch.setattr(api.guvenlik, "telefon_normalle", lambda tel: "05551234567")

    yanit = client.post("/api/contact", json={
        "ad_soyad": "Ali Veli",
        "telefon": "05551234567",
        "mesaj": "Hi",
        "kvkk_onay": True,
    })

    assert yanit.status_code == 422


def test_iletisim_basarili(client, monkeypatch):
    monkeypatch.setattr(api.guvenlik, "telefon_normalle", lambda tel: "05551234567")
    monkeypatch.setattr(api.zaman, "simdi", lambda: "simdi")
    monkeypatch.setattr(api.zaman, "iso", lambda deger: "2026-12-18T10:00:00")

    sahte = db_ayarla(monkeypatch, SahteSonuc())

    yanit = client.post("/api/contact", json={
        "ad_soyad": "  Ali Veli  ",
        "telefon": "05551234567",
        "mesaj": "  Merhaba, bilgi almak istiyorum.  ",
        "kvkk_onay": True,
    })

    assert yanit.status_code == 201
    assert yanit.json["mesaj"].startswith("Mesajınız alındı")
    assert len(sahte.sorgular) == 1
    assert sahte.sorgular[0][1][0] == "Ali Veli"
    assert sahte.sorgular[0][1][1] == "05551234567"


def test_iletisim_hiz_siniri(client, monkeypatch):
    monkeypatch.setattr(api.guvenlik, "hiz_siniri", lambda *args: True)

    yanit = client.post("/api/contact", json={
        "ad_soyad": "Ali Veli",
        "telefon": "05551234567",
        "mesaj": "Merhaba",
        "kvkk_onay": True,
    })

    assert yanit.status_code == 429
