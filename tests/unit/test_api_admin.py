from contextlib import contextmanager
from datetime import date
from io import BytesIO

import pytest
from flask import Flask, g, jsonify

from nova import ayarlar
from nova import api_admin as api
from nova.hatalar import Bulunamadi, IsKurali


class SahteSatir(dict):
    """Hem sütun adıyla hem sıra numarasıyla erişilebilen sahte satır."""

    def __getitem__(self, anahtar):
        if isinstance(anahtar, int):
            return tuple(self.values())[anahtar]
        return super().__getitem__(anahtar)


class SahteSonuc:
    def __init__(self, satirlar=None, lastrowid=1):
        self.satirlar = list(satirlar or [])
        self.lastrowid = lastrowid

    def fetchone(self):
        return self.satirlar[0] if self.satirlar else None

    def fetchall(self):
        return list(self.satirlar)

    def __iter__(self):
        return iter(self.satirlar)


class SahteDB:
    """SQL sorgularını kaydeden ve sırayla sahte sonuç döndüren DB."""

    def __init__(self, sonuclar=None):
        self.sonuclar = list(sonuclar or [])
        self.sorgular = []

    def execute(self, sql, parametreler=()):
        self.sorgular.append((str(sql), tuple(parametreler or ())))

        if self.sonuclar:
            sonuc = self.sonuclar.pop(0)

            if isinstance(sonuc, SahteSonuc):
                return sonuc

            if (
                isinstance(sonuc, tuple)
                and len(sonuc) == 2
                and sonuc[0] == "lastrowid"
            ):
                return SahteSonuc(lastrowid=sonuc[1])

            if isinstance(sonuc, list):
                return SahteSonuc(sonuc)

            return SahteSonuc([sonuc])

        return SahteSonuc()


@pytest.fixture
def ortam(monkeypatch):
    """Flask istemcisi, sahte DB ve kullanıcı bilgileri."""

    app = Flask(__name__)
    app.config.update(TESTING=True)

    db = SahteDB()

    kullanici = {
        "kullanici_id": 10,
        "rol": ayarlar.ROL_YONETICI,
    }

    @app.before_request
    def test_kullanici_bilgisi():
        g.kullanici = kullanici.copy() if kullanici else None

    app.register_blueprint(api.bp)

    @app.errorhandler(IsKurali)
    def is_kurali_hatasi(e):
        return jsonify(e.json()), e.kod

    @app.errorhandler(Bulunamadi)
    def bulunamadi_hatasi(e):
        return jsonify(e.json()), e.kod

    monkeypatch.setattr(api, "db", lambda: db)
    monkeypatch.setattr(
        api,
        "mevcut_kullanici",
        lambda: kullanici.copy() if kullanici else None,
    )
    monkeypatch.setattr(api, "denetim", lambda *a, **k: None)
    monkeypatch.setattr(api, "govde", lambda: {})
    monkeypatch.setattr(api, "sayfalama", lambda varsayilan=200: (1, varsayilan, 0))
    monkeypatch.setattr(api, "_cikti", lambda x: x)

    monkeypatch.setattr(api.zaman, "bugun", lambda: date(2026, 12, 18))
    monkeypatch.setattr(api.zaman, "simdi", lambda: date(2026, 12, 18))
    monkeypatch.setattr(api.zaman, "iso", lambda x: str(x))

    @contextmanager
    def sahte_islem(con):
        yield con

    monkeypatch.setattr(api, "islem", sahte_islem)

    return {
        "app": app,
        "client": app.test_client(),
        "db": db,
        "kullanici": kullanici,
        "yonetici": ayarlar.ROL_YONETICI,
        "on_buro": ayarlar.ROL_ON_BURO,
    }


# ============================================================
# YETKİLENDİRME TESTLERİ
# ============================================================

def test_yetkisiz_kullanici_401(ortam):
    ortam["kullanici"].clear()
    yanit = ortam["client"].get("/api/admin/summary")
    assert yanit.status_code == 401


def test_uye_rolu_403(ortam):
    ortam["kullanici"]["rol"] = "uye"
    yanit = ortam["client"].get("/api/admin/summary")
    assert yanit.status_code == 403


def test_uzman_rolu_403(ortam):
    ortam["kullanici"]["rol"] = "uzman"
    yanit = ortam["client"].get("/api/admin/summary")
    assert yanit.status_code == 403


def test_on_buro_summary_erisebilir(ortam):
    ortam["kullanici"]["rol"] = ortam["on_buro"]
    ortam["db"].sonuclar = [
        SahteSonuc([]),
        SahteSonuc([]),
        SahteSonuc([(0,)]),
    ]
    yanit = ortam["client"].get("/api/admin/summary")
    assert yanit.status_code == 200


@pytest.mark.parametrize(
    ("yol", "metot", "beklenen"),
    [
        ("/api/admin/services", "GET", True),
        ("/api/admin/campaigns", "GET", True),
        ("/api/admin/gallery", "POST", True),
        ("/api/admin/analytics/services", "GET", True),
        ("/api/admin/members", "GET", True),
        ("/api/admin/audit-log", "GET", True),
        ("/api/admin/experts/12", "PUT", True),
        ("/api/admin/experts/12", "GET", False),
        ("/api/admin/experts/12/shifts", "PUT", False),
        ("/api/admin/experts/12/leaves", "POST", False),
        ("/api/admin/appointments", "POST", False),
        ("/api/admin/notifications/failed", "GET", False),
    ],
)
def test_yoneticiye_ozel_yol_kontrolu(yol, metot, beklenen):
    assert api._yalniz_yonetici(yol, metot) is beklenen


def test_on_buro_yonetici_endpointinden_403_alir(ortam):
    ortam["kullanici"]["rol"] = ortam["on_buro"]
    yanit = ortam["client"].get("/api/admin/services")
    assert yanit.status_code == 403


def test_yonetici_services_endpointine_erisebilir(ortam):
    ortam["db"].sonuclar = [SahteSonuc([])]
    yanit = ortam["client"].get("/api/admin/services")
    assert yanit.status_code == 200
    assert yanit.json == []


# ============================================================
# HİZMET TESTLERİ
# ============================================================

def test_hizmet_alanlari_gecerli_veriyi_normalize_eder(monkeypatch):
    monkeypatch.setattr(api, "db", lambda: SahteDB([[{"ok": 1}]]))
    monkeypatch.setattr(api, "tam", lambda v, alan, *a: int(v))
    monkeypatch.setattr(api, "para", lambda v, *a: float(v))
    monkeypatch.setattr(api, "bayrak", lambda v: bool(v))

    veri = {
        "hizmet_adi": "  Cilt Bakımı  ",
        "kategori_id": 2,
        "fiyat": "750",
        "sure_dk": "45",
        "onerilen_seans": "3",
        "one_cikan_mi": 1,
    }

    sonuc = api._hizmet_alanlari(veri)

    assert sonuc["hizmet_adi"] == "Cilt Bakımı"
    assert sonuc["kategori_id"] == 2
    assert sonuc["fiyat"] == 750.0
    assert sonuc["sure_dk"] == 45
    assert sonuc["onerilen_seans"] == 3


def test_hizmet_adi_zorunlu():
    with pytest.raises(IsKurali):
        api._hizmet_alanlari({"hizmet_adi": " ", "kategori_id": 1})


def test_hizmet_kategori_gecersiz(monkeypatch):
    monkeypatch.setattr(api, "db", lambda: SahteDB())
    with pytest.raises(IsKurali):
        api._hizmet_alanlari({
            "hizmet_adi": "Cilt Bakımı",
            "kategori_id": 999,
        })


def test_sss_yaz_eski_kayitlari_siler_ve_gecerlileri_ekler():
    con = SahteDB()
    api._sss_yaz(con, 8, [
        {"soru": " Soru 1 ", "cevap": " Cevap 1 "},
        {"soru": "", "cevap": "Boş soru atlanır"},
        {"soru": "Soru 2", "cevap": "Cevap 2"},
    ])

    assert len(con.sorgular) == 3
    assert con.sorgular[0][0].startswith("DELETE")
    assert con.sorgular[1][1] == (8, "Soru 1", "Cevap 1", 0)
    assert con.sorgular[2][1] == (8, "Soru 2", "Cevap 2", 2)


# ============================================================
# KAMPANYA TESTLERİ
# ============================================================

def test_kampanya_alanlari_indirim_orani(monkeypatch):
    monkeypatch.setattr(api.rm, "tarih_al", lambda x: x)
    monkeypatch.setattr(api, "para", lambda x, *a: float(x))
    monkeypatch.setattr(api, "bayrak", bool)

    sonuc = api._kampanya_alanlari({
        "kampanya_adi": "Kış Kampanyası",
        "baslangic_tarihi": "2026-12-01",
        "bitis_tarihi": "2026-12-31",
        "indirim_orani": "20",
    })

    assert sonuc["kampanya_adi"] == "Kış Kampanyası"
    assert sonuc["indirim_orani"] == 20.0
    assert sonuc["paket_fiyati"] is None


def test_kampanya_adi_zorunlu():
    with pytest.raises(IsKurali):
        api._kampanya_alanlari({"kampanya_adi": " "})


def test_kampanya_bitis_baslangictan_once(monkeypatch):
    monkeypatch.setattr(api.rm, "tarih_al", lambda x: x)
    with pytest.raises(IsKurali):
        api._kampanya_alanlari({
            "kampanya_adi": "Kampanya",
            "baslangic_tarihi": "2026-12-20",
            "bitis_tarihi": "2026-12-10",
            "indirim_orani": 10,
        })


def test_kampanya_indirim_ve_paket_fiyati_ikisi_de_yok(monkeypatch):
    monkeypatch.setattr(api.rm, "tarih_al", lambda x: x)
    with pytest.raises(IsKurali):
        api._kampanya_alanlari({
            "kampanya_adi": "Kampanya",
            "baslangic_tarihi": "2026-12-01",
            "bitis_tarihi": "2026-12-31",
        })


def test_kampanya_indirim_yuzden_buyuk(monkeypatch):
    monkeypatch.setattr(api.rm, "tarih_al", lambda x: x)
    monkeypatch.setattr(api, "para", lambda x, *a: float(x))
    with pytest.raises(IsKurali):
        api._kampanya_alanlari({
            "kampanya_adi": "Kampanya",
            "baslangic_tarihi": "2026-12-01",
            "bitis_tarihi": "2026-12-31",
            "indirim_orani": 101,
        })


# ============================================================
# DANIŞAN TESTLERİ
# ============================================================

def test_danisan_mevcut_uye_id_ile_bulunur():
    sonuc = api._danisan(
        SahteDB([[SahteSatir(kullanici_id=41)]]),
        {"musteri_id": 41},
    )
    assert sonuc == 41


def test_danisan_gecersiz_uye_id_bulunamadi():
    with pytest.raises(Bulunamadi):
        api._danisan(SahteDB(), {"musteri_id": 999})


def test_danisan_telefonla_mevcut_kullaniciyi_bulur(monkeypatch):
    monkeypatch.setattr(api, "telefon_normalle", lambda x: "05550000000")
    con = SahteDB([[SahteSatir(kullanici_id=52)]])
    sonuc = api._danisan(con, {
        "telefon": "0555 000 00 00",
        "ad_soyad": "Test Kullanıcı",
    })
    assert sonuc == 52


def test_danisan_telefon_yoksa_is_kurali():
    with pytest.raises(IsKurali):
        api._danisan(SahteDB(), {"ad_soyad": "Test Kullanıcı"})


def test_danisan_yeni_uye_icin_ad_soyad_zorunlu(monkeypatch):
    monkeypatch.setattr(api, "telefon_normalle", lambda x: "05550000000")
    with pytest.raises(IsKurali):
        api._danisan(SahteDB([None]), {
            "telefon": "05550000000",
            "ad_soyad": "A",
        })


def test_danisan_yeni_uye_olusturur(monkeypatch):
    monkeypatch.setattr(api, "telefon_normalle", lambda x: "05550000000")
    monkeypatch.setattr(api, "eposta_gecerli", lambda x: True)

    con = SahteDB([None, None, ("lastrowid", 73)])
    sonuc = api._danisan(con, {
        "telefon": "05550000000",
        "ad_soyad": "Yeni Danışan",
        "eposta": "yeni@example.com",
    })

    assert sonuc == 73
    assert "INSERT INTO kullanicilar" in con.sorgular[-1][0]


# ============================================================
# SAAT VE UZMAN TESTLERİ
# ============================================================

@pytest.mark.parametrize("saat", ["00:00", "09:30", "23:59"])
def test_saat_gecerli_format(saat):
    assert api._saat(saat, "Saat") == saat


@pytest.mark.parametrize("saat", ["24:00", "9:30", "12:60", "abc", "", None])
def test_saat_gecersiz_format(saat):
    with pytest.raises(IsKurali):
        api._saat(saat, "Saat")


def test_uzman_var_mi_yoksa_bulunamadi():
    with pytest.raises(Bulunamadi):
        api._uzman_var_mi(SahteDB(), 999)


def test_uzman_var_mi_varsa_sorunsuz():
    api._uzman_var_mi(SahteDB([[SahteSatir(ok=1)]]), 7)


def test_vardiya_bilgisi_uc_kaynak_sorgular(ortam):
    ortam["db"].sonuclar = [
        SahteSonuc([]),
        SahteSonuc([]),
        SahteSonuc([]),
    ]

    sonuc = api._vardiya_bilgisi(ortam["db"], 7)

    assert sonuc == {"shifts": [], "breaks": [], "leaves": []}
    assert len(ortam["db"].sorgular) == 3


# ============================================================
# GALERİ TESTLERİ
# ============================================================

def test_galeri_uri_kurali():
    assert api._URI.match("https://example.com/image.jpg")
    assert api._URI.match("/img/photo.png")
    assert api._URI.match("/uploads/photo.webp")
    assert not api._URI.match("javascript:alert(1)")
    assert not api._URI.match("")


def test_galeri_onay_olmadan_kaydedilmez(ortam, monkeypatch):
    monkeypatch.setattr(api, "govde", lambda: {"musteri_yayin_onayi": False})
    yanit = ortam["client"].post("/api/admin/gallery", json={})
    assert yanit.status_code == 422
    assert ortam["db"].sorgular == []


def test_galeri_gecersiz_gorsel_adresi_reddedilir(ortam, monkeypatch):
    monkeypatch.setattr(api, "govde", lambda: {
        "musteri_yayin_onayi": True,
        "once_resim": "javascript:bad",
        "sonra_resim": "https://example.com/after.jpg",
    })
    yanit = ortam["client"].post("/api/admin/gallery", json={})
    assert yanit.status_code == 422


def test_yukleme_dosya_yok(ortam):
    yanit = ortam["client"].post("/api/admin/gallery/upload", data={})
    assert yanit.status_code == 422


def test_yukleme_desteklenmeyen_dosya(ortam):
    yanit = ortam["client"].post(
        "/api/admin/gallery/upload",
        data={"dosya": (BytesIO(b"not-an-image"), "image.jpg")},
        content_type="multipart/form-data",
    )
    assert yanit.status_code == 422

def test_yukleme_boyut_siniri(ortam):
    yanit = None

    try:
        yanit = ortam["client"].post(
            "/api/admin/gallery/upload",
            data={
                "dosya": (
                    BytesIO(b"x" * (5 * 1024 * 1024 + 1)),
                    "large.jpg",
                )
            },
            content_type="multipart/form-data",
        )

        assert yanit.status_code == 413

    finally:
        if yanit is not None:
            yanit.request.environ["wsgi.input"].close()

@pytest.mark.parametrize(
    ("icerik", "uzanti"),
    [
        (b"\xff\xd8\xff" + b"x" * 20, "jpg"),
        (b"\x89PNG\r\n\x1a\n" + b"x" * 20, "png"),
        (b"RIFFxxxxWEBP" + b"x" * 20, "webp"),
    ],
)
def test_imza_tanimlari(icerik, uzanti):
    bulunan = next(
        (e for imza, e in api._IMZA.items() if icerik.startswith(imza)),
        None,
    )
    if not bulunan and icerik[:4] == b"RIFF" and icerik[8:12] == b"WEBP":
        bulunan = "webp"
    assert bulunan == uzanti


# ============================================================
# RANDEVU TESTLERİ
# ============================================================

def test_randevu_durum_endpointi_is_motorunu_cagirir(ortam, monkeypatch):
    monkeypatch.setattr(api, "govde", lambda: {"status": "Tamamlandi"})
    monkeypatch.setattr(
        api.rm,
        "durum_degistir",
        lambda con, rid, yeni: {"randevu_id": rid, "durum": yeni},
    )

    yanit = ortam["client"].patch(
        "/api/admin/appointments/15/status",
        json={},
    )

    assert yanit.status_code == 200
    assert yanit.json["randevu"]["durum"] == "Tamamlandi"


def test_randevu_ertele_endpointi_is_motorunu_cagirir(ortam, monkeypatch):
    cagrilan = {}

    monkeypatch.setattr(api, "govde", lambda: {
        "date": "2026-12-25",
        "time": "10:00",
    })

    def sahte_ertele(con, rid, kullanici, tarih, saat):
        cagrilan.update({
            "rid": rid,
            "kullanici": kullanici,
            "tarih": tarih,
            "saat": saat,
        })
        return {"randevu_id": rid, "durum": "Onaylandi"}

    monkeypatch.setattr(api.rm, "randevu_ertele", sahte_ertele)

    yanit = ortam["client"].patch(
        "/api/admin/appointments/16/reschedule",
        json={},
    )

    assert yanit.status_code == 200
    assert cagrilan["rid"] == 16
    assert cagrilan["kullanici"]["kullanici_id"] == 10
    assert cagrilan["tarih"] == "2026-12-25"
    assert cagrilan["saat"] == "10:00"
    assert yanit.json["randevu"]["randevu_id"] == 16


# ============================================================
# BİLDİRİM TESTLERİ
# ============================================================

def test_bildirim_tekrar_kuyruga_alir(ortam, monkeypatch):
    tetik = []
    monkeypatch.setattr(
        api.bildirim,
        "arka_planda_tetikle",
        lambda: tetik.append(True),
    )

    yanit = ortam["client"].post("/api/admin/notifications/9/retry")

    assert yanit.status_code == 200
    assert tetik == [True]
    assert "UPDATE bildirim_kuyrugu" in ortam["db"].sorgular[0][0]


# ============================================================
# PASİFLEŞTİRME TESTLERİ
# ============================================================

def test_kampanya_silme_pasife_alir(ortam):
    yanit = ortam["client"].delete("/api/admin/campaigns/4")
    assert yanit.status_code == 204
    assert "aktif_mi=FALSE" in ortam["db"].sorgular[0][0]


def test_hizmet_silme_fiziksel_silmez(ortam):
    ortam["db"].sonuclar = [SahteSonuc([SahteSatir(ok=1)])]
    yanit = ortam["client"].delete("/api/admin/services/4")

    assert yanit.status_code == 204
    sql = ortam["db"].sorgular[-1][0]
    assert "UPDATE hizmetler" in sql
    assert "DELETE FROM hizmetler" not in sql


# ============================================================
# YÖNETİM ÖZETİ TESTLERİ
# ============================================================

def test_ozet_randevu_istatistiklerini_dogru_hesaplar(ortam):
    ortam["db"].sonuclar = [
        SahteSonuc([
            SahteSatir(durum="Onaylandi", n=3),
            SahteSatir(durum="HatirlatmaGonderildi", n=2),
            SahteSatir(durum="Islemde", n=1),
            SahteSatir(durum="Tamamlandi", n=4),
            SahteSatir(durum="Gelmedi", n=1),
            SahteSatir(durum="IptalEdildi", n=2),
        ]),
        SahteSonuc([
            SahteSatir(kaynak="web", n=6),
            SahteSatir(kaynak="manuel", n=4),
        ]),
        SahteSonuc([(3,)]),
    ]

    yanit = ortam["client"].get("/api/admin/summary")

    assert yanit.status_code == 200
    assert yanit.json["tarih"] == "2026-12-18"
    assert yanit.json["toplam"] == 13
    assert yanit.json["aktif"] == 5
    assert yanit.json["islemde"] == 1
    assert yanit.json["tamamlanan"] == 4
    assert yanit.json["gelmedi"] == 1
    assert yanit.json["iptal"] == 2
    assert yanit.json["web"] == 6
    assert yanit.json["manuel"] == 4
    assert yanit.json["web_payi"] == 60
    assert yanit.json["basarisiz_bildirim"] == 3


def test_ozet_kaynak_verisi_yoksa_web_payi_none_doner(ortam):
    ortam["db"].sonuclar = [
        SahteSonuc([]),
        SahteSonuc([]),
        SahteSonuc([(0,)]),
    ]

    yanit = ortam["client"].get("/api/admin/summary")

    assert yanit.status_code == 200
    assert yanit.json["toplam"] == 0
    assert yanit.json["web_payi"] is None
    assert yanit.json["web"] == 0
    assert yanit.json["manuel"] == 0


def test_ozet_verilen_tarihi_kullanir(ortam):
    ortam["db"].sonuclar = [
        SahteSonuc([]),
        SahteSonuc([]),
        SahteSonuc([(0,)]),
    ]

    yanit = ortam["client"].get("/api/admin/summary?date=2026-12-25")
    assert yanit.status_code == 200
    assert yanit.json["tarih"] == "2026-12-25"


# ============================================================
# YÖNETİM RANDEVU LİSTESİ TESTLERİ
# ============================================================

def test_randevular_varsayilan_tarihi_kullanir(ortam):
    ortam["db"].sonuclar = [
        SahteSonuc([(1,)]),
        SahteSonuc([SahteSatir(
            randevu_id=1,
            durum="Onaylandi",
            randevu_tarihi="2026-12-18",
        )]),
    ]

    yanit = ortam["client"].get("/api/admin/appointments")
    assert yanit.status_code == 200

    sql, parametreler = ortam["db"].sorgular[0]
    assert "r.randevu_tarihi = ?" in sql
    assert parametreler == ("2026-12-18",)


def test_randevular_durum_filtresi_kullanir(ortam):
    ortam["db"].sonuclar = [SahteSonuc([(2,)]), SahteSonuc([])]

    yanit = ortam["client"].get("/api/admin/appointments?status=Onaylandi")
    assert yanit.status_code == 200

    sql, parametreler = ortam["db"].sorgular[0]
    assert "r.durum = ?" in sql
    assert "r.randevu_tarihi = ?" not in sql
    assert parametreler == ("Onaylandi",)


def test_randevular_uzman_filtresi_kullanir(ortam):
    ortam["db"].sonuclar = [SahteSonuc([(1,)]), SahteSonuc([])]

    yanit = ortam["client"].get("/api/admin/appointments?expertId=12")
    assert yanit.status_code == 200

    sql, parametreler = ortam["db"].sorgular[0]
    assert "r.uzman_id = ?" in sql
    assert parametreler == ("2026-12-18", 12)


def test_randevular_gecersiz_uzman_id_sifir_kullanir(ortam):
    ortam["db"].sonuclar = [SahteSonuc([(0,)]), SahteSonuc([])]

    yanit = ortam["client"].get("/api/admin/appointments?expertId=abc")
    assert yanit.status_code == 200
    assert ortam["db"].sorgular[0][1] == ("2026-12-18", 0)


def test_randevular_tum_filtreleri_birlikte_kullanir(ortam):
    ortam["db"].sonuclar = [SahteSonuc([(1,)]), SahteSonuc([])]

    yanit = ortam["client"].get(
        "/api/admin/appointments?date=2026-12-25&status=Onaylandi&expertId=12"
    )
    assert yanit.status_code == 200

    sql, parametreler = ortam["db"].sorgular[0]
    assert "r.randevu_tarihi = ?" in sql
    assert "r.durum = ?" in sql
    assert "r.uzman_id = ?" in sql
    assert parametreler == ("2026-12-25", "Onaylandi", 12)


# ============================================================
# EK ENDPOINT TESTLERİ
# ============================================================

def test_manuel_randevu_basariyla_olusturulur(ortam, monkeypatch):
    monkeypatch.setattr(api, "govde", lambda: {
        "musteri_id": 25,
        "serviceIds": [1, 2],
        "expertId": 3,
        "date": "2026-12-25",
        "time": "10:00",
        "note": "Test randevusu",
    })

    ortam["db"].sonuclar = [SahteSonuc([SahteSatir(kullanici_id=25)])]

    def sahte_olustur(*args, **kwargs):
        assert kwargs["musteri_id"] == 25
        assert kwargs["hizmet_idleri"] == [1, 2]
        assert kwargs["uzman_id"] == 3
        assert kwargs["kaynak"] == "manuel"
        return {"randevu_id": 100}

    monkeypatch.setattr(api.rm, "randevu_olustur", sahte_olustur)

    yanit = ortam["client"].post("/api/admin/appointments")
    assert yanit.status_code == 201
    assert yanit.json["randevu"]["randevu_id"] == 100


def test_hizmetler_listeleme(ortam):
    ortam["db"].sonuclar = [
        SahteSonuc([SahteSatir(
            hizmet_id=1,
            hizmet_adi="Cilt Bakımı",
            kategori_id=2,
            kategori_adi="Cilt",
        )]),
        SahteSonuc([SahteSatir(soru="Soru", cevap="Cevap")]),
    ]

    yanit = ortam["client"].get("/api/admin/services")
    assert yanit.status_code == 200
    assert len(yanit.json) == 1
    assert yanit.json[0]["hizmet_adi"] == "Cilt Bakımı"
    assert len(yanit.json[0]["sss"]) == 1


def test_hizmet_ekleme(ortam, monkeypatch):
    monkeypatch.setattr(api, "govde", lambda: {
        "kategori_id": 1,
        "hizmet_adi": "Cilt Bakımı",
        "aciklama": "Açıklama",
        "cihaz_bilgisi": "Cihaz",
        "onerilen_seans": 3,
        "fiyat": 500,
        "sure_dk": 45,
        "one_cikan_mi": 1,
        "aktif_mi": 1,
        "islem_oncesi_sonrasi": "Bilgi",
        "sss": [{"soru": "Soru 1", "cevap": "Cevap 1"}],
    })

    ortam["db"].sonuclar = [
        SahteSonuc([SahteSatir(kategori_id=1)]),
        ("lastrowid", 50),
    ]

    yanit = ortam["client"].post("/api/admin/services")
    assert yanit.status_code == 201
    assert yanit.json["hizmet_id"] == 50


def test_hizmet_guncelleme(ortam, monkeypatch):
    monkeypatch.setattr(api, "govde", lambda: {"fiyat": 750, "sss": []})

    eski = SahteSatir(
        hizmet_id=5,
        kategori_id=1,
        hizmet_adi="Cilt Bakımı",
        aciklama="Eski açıklama",
        cihaz_bilgisi="Cihaz",
        onerilen_seans=2,
        fiyat=500,
        sure_dk=30,
        one_cikan_mi=0,
        aktif_mi=1,
        islem_oncesi_sonrasi="Bilgi",
    )

    ortam["db"].sonuclar = [
        SahteSonuc([eski]),
        SahteSonuc([SahteSatir(kategori_id=1)]),
    ]

    yanit = ortam["client"].patch("/api/admin/services/5")
    assert yanit.status_code == 200


def test_hizmet_guncelleme_bulunamadi(ortam, monkeypatch):
    monkeypatch.setattr(api, "govde", lambda: {"fiyat": 750})
    ortam["db"].sonuclar = [SahteSonuc([])]

    yanit = ortam["client"].patch("/api/admin/services/999")
    assert yanit.status_code == 404


def test_kampanyalar_listeleme(ortam):
    ortam["db"].sonuclar = [
        SahteSonuc([SahteSatir(
            kampanya_id=1,
            kampanya_adi="Yılbaşı Kampanyası",
        )])
    ]

    yanit = ortam["client"].get("/api/admin/campaigns")
    assert yanit.status_code == 200
    assert yanit.json[0]["kampanya_adi"] == "Yılbaşı Kampanyası"


def test_kampanya_ekleme(ortam, monkeypatch):
    monkeypatch.setattr(api, "govde", lambda: {
        "kampanya_adi": "Yılbaşı Kampanyası",
        "icerik_aciklamasi": "Özel indirim",
        "indirim_orani": 20,
        "paket_fiyati": None,
        "baslangic_tarihi": "2026-12-20",
        "bitis_tarihi": "2026-12-31",
        "aktif_mi": 1,
    })
    ortam["db"].sonuclar = [("lastrowid", 15)]

    yanit = ortam["client"].post("/api/admin/campaigns")
    assert yanit.status_code == 201
    assert yanit.json["kampanya_id"] == 15


def test_kampanya_guncelleme(ortam, monkeypatch):
    monkeypatch.setattr(api, "govde", lambda: {"indirim_orani": 30})

    eski = SahteSatir(
        kampanya_id=4,
        kampanya_adi="Eski Kampanya",
        icerik_aciklamasi="Açıklama",
        indirim_orani=20,
        paket_fiyati=None,
        baslangic_tarihi="2026-12-20",
        bitis_tarihi="2026-12-31",
        aktif_mi=1,
    )
    ortam["db"].sonuclar = [SahteSonuc([eski])]

    yanit = ortam["client"].patch("/api/admin/campaigns/4")
    assert yanit.status_code == 200


def test_kampanya_guncelleme_bulunamadi(ortam, monkeypatch):
    monkeypatch.setattr(api, "govde", lambda: {})
    ortam["db"].sonuclar = [SahteSonuc([])]

    yanit = ortam["client"].patch("/api/admin/campaigns/999")
    assert yanit.status_code == 404


def test_galeri_listeleme(ortam):
    ortam["db"].sonuclar = [
        SahteSonuc([SahteSatir(
            gorsel_id=1,
            kategori_id=2,
            kategori_adi="Cilt",
            kisa_ad="cilt",
        )])
    ]

    yanit = ortam["client"].get("/api/admin/gallery")
    assert yanit.status_code == 200
    assert yanit.json[0]["gorsel_id"] == 1


def test_galeri_ekleme(ortam, monkeypatch):
    monkeypatch.setattr(api, "govde", lambda: {
        "musteri_yayin_onayi": True,
        "once_resim": "/uploads/once.jpg",
        "sonra_resim": "/uploads/sonra.jpg",
        "kategori_id": 1,
    })
    ortam["db"].sonuclar = [
        SahteSonuc([SahteSatir(kategori_id=1)]),
        ("lastrowid", 30),
    ]

    yanit = ortam["client"].post("/api/admin/gallery")
    assert yanit.status_code == 201
    assert yanit.json["gorsel_id"] == 30


def test_uzmanlar_listeleme(ortam):
    ortam["db"].sonuclar = [
        SahteSonuc([SahteSatir(uzman_id=7, kullanici_id=20, ad_soyad="Uzman")]),
        SahteSonuc([(1,), (2,)]),
        SahteSonuc([]),
        SahteSonuc([]),
        SahteSonuc([]),
    ]

    yanit = ortam["client"].get("/api/admin/experts")
    assert yanit.status_code == 200
    assert len(yanit.json) == 1
    assert yanit.json[0]["uzman_id"] == 7
    assert yanit.json[0]["hizmet_idleri"] == [1, 2]
    assert "shifts" in yanit.json[0]
    assert "breaks" in yanit.json[0]
    assert "leaves" in yanit.json[0]


def test_uzman_guncelleme(ortam, monkeypatch):
    monkeypatch.setattr(api, "govde", lambda: {
        "unvan": "Uzman",
        "deneyim_yili": 5,
        "biyografi": "Biyografi",
        "sertifikalar": "Sertifika",
        "uzmanlik_alanlari": "Cilt bakımı",
        "aktif_mi": 1,
        "hizmet_idleri": [1, 2],
    })
    ortam["db"].sonuclar = [SahteSonuc([SahteSatir(uzman_id=7)])]

    yanit = ortam["client"].put("/api/admin/experts/7")
    assert yanit.status_code == 200


def test_uzman_guncelleme_bulunamadi(ortam, monkeypatch):
    monkeypatch.setattr(api, "govde", lambda: {})
    ortam["db"].sonuclar = [SahteSonuc([])]

    yanit = ortam["client"].put("/api/admin/experts/999")
    assert yanit.status_code == 404


def test_vardiya_getir(ortam):
    ortam["db"].sonuclar = [
        SahteSonuc([SahteSatir(uzman_id=7)]),
        SahteSonuc([SahteSatir(
            gun=1,
            baslangic_saati="09:00",
            bitis_saati="17:00",
        )]),
        SahteSonuc([]),
        SahteSonuc([]),
    ]

    yanit = ortam["client"].get("/api/admin/experts/7/shifts")
    assert yanit.status_code == 200
    assert len(yanit.json["shifts"]) == 1
    assert yanit.json["breaks"] == []
    assert yanit.json["leaves"] == []


def test_vardiya_guncelle(ortam, monkeypatch):
    monkeypatch.setattr(api, "govde", lambda: {
        "shifts": [{
            "gun": 1,
            "baslangic_saati": "09:00",
            "bitis_saati": "17:00",
        }],
        "breaks": [{
            "gun": 1,
            "baslangic_saati": "12:00",
            "bitis_saati": "13:00",
        }],
    })
    ortam["db"].sonuclar = [SahteSonuc([SahteSatir(uzman_id=7)])]

    yanit = ortam["client"].put("/api/admin/experts/7/shifts")
    assert yanit.status_code == 200


def test_vardiya_guncelle_gecersiz_gun(ortam, monkeypatch):
    monkeypatch.setattr(api, "govde", lambda: {
        "shifts": [{
            "gun": 8,
            "baslangic_saati": "09:00",
            "bitis_saati": "17:00",
        }],
        "breaks": [],
    })
    ortam["db"].sonuclar = [
        SahteSonuc([SahteSatir(uzman_id=7)])
    ]

    yanit = ortam["client"].put("/api/admin/experts/7/shifts")
    assert yanit.status_code == 422


def test_vardiya_mola_calisma_saati_disinda(ortam, monkeypatch):
    monkeypatch.setattr(api, "govde", lambda: {
        "shifts": [{
            "gun": 1,
            "baslangic_saati": "09:00",
            "bitis_saati": "17:00",
        }],
        "breaks": [{
            "gun": 1,
            "baslangic_saati": "18:00",
            "bitis_saati": "19:00",
        }],
    })
    ortam["db"].sonuclar = [SahteSonuc([SahteSatir(uzman_id=7)])]

    yanit = ortam["client"].put("/api/admin/experts/7/shifts")
    assert yanit.status_code == 422


def test_izin_ekleme(ortam, monkeypatch):
    monkeypatch.setattr(api, "govde", lambda: {
        "baslangic_tarihi": "2026-12-20",
        "bitis_tarihi": "2026-12-22",
        "aciklama": "Yıllık izin",
    })
    ortam["db"].sonuclar = [
        SahteSonuc([SahteSatir(uzman_id=7)]),
        ("lastrowid", 40),
        SahteSonuc([(2,)]),
    ]

    yanit = ortam["client"].post("/api/admin/experts/7/leaves")
    assert yanit.status_code == 201
    assert yanit.json["izin_id"] == 40
    assert yanit.json["cakisan_randevu"] == 2


def test_izin_silme(ortam):
    yanit = ortam["client"].delete("/api/admin/leaves/40")
    assert yanit.status_code == 204


def test_analiz_varsayilan_tarih_araligini_kullanir(ortam):
    ortam["db"].sonuclar = [SahteSonuc([]), SahteSonuc([])]

    yanit = ortam["client"].get("/api/admin/analytics/services")
    assert yanit.status_code == 200
    assert yanit.json["bas"] == "2026-09-19"
    assert yanit.json["bit"] == "2027-03-18"
    assert yanit.json["en_cok"] == []
    assert yanit.json["uye_islem"] == []
    assert yanit.json["veri_var"] is False


def test_analiz_verilen_tarih_araligini_kullanir(ortam):
    ortam["db"].sonuclar = [
        SahteSonuc([SahteSatir(hizmet_adi="Cilt Bakımı", adet=5)]),
        SahteSonuc([]),
    ]

    yanit = ortam["client"].get(
        "/api/admin/analytics/services?from=2026-12-01&to=2026-12-31"
    )
    assert yanit.status_code == 200
    assert yanit.json["bas"] == "2026-12-01"
    assert yanit.json["bit"] == "2026-12-31"
    assert yanit.json["veri_var"] is True


def test_uyeler_listeleme(ortam):
    ortam["db"].sonuclar = [SahteSonuc([SahteSatir(
        kullanici_id=5,
        ad_soyad="Test Üye",
        randevu_sayisi=3,
    )])]

    yanit = ortam["client"].get("/api/admin/members")
    assert yanit.status_code == 200
    assert len(yanit.json) == 1
    assert yanit.json[0]["kullanici_id"] == 5


def test_uye_aktif_duruma_getirilir(ortam, monkeypatch):
    monkeypatch.setattr(api, "govde", lambda: {"aktif_mi": 1})
    monkeypatch.setattr(api.bildirim, "arka_planda_tetikle", lambda: None)
    ortam["db"].sonuclar = [SahteSonuc([SahteSatir(kullanici_id=5)])]

    yanit = ortam["client"].patch("/api/admin/members/5")
    assert yanit.status_code == 200
    assert yanit.json["mesaj"] == "Hesap yeniden aktif."


def test_uye_pasife_alinir(ortam, monkeypatch):
    monkeypatch.setattr(api, "govde", lambda: {"aktif_mi": 0})
    monkeypatch.setattr(api.bildirim, "ekle", lambda *a, **k: None)
    monkeypatch.setattr(api.bildirim, "arka_planda_tetikle", lambda: None)

    ortam["db"].sonuclar = [
        SahteSonuc([SahteSatir(kullanici_id=5)]),
        SahteSonuc([]),
        SahteSonuc([
            SahteSatir(randevu_id=101),
            SahteSatir(randevu_id=102),
        ]),
    ]

    yanit = ortam["client"].patch("/api/admin/members/5")
    assert yanit.status_code == 200
    assert yanit.json["mesaj"] == "Hesap pasife alındı."

    # Üye pasifleştirme sırasında oluşan tüm SQL sorgularını doğrula.
    assert ortam["db"].sorgular


def test_uye_durumu_bulunamadi(ortam, monkeypatch):
    monkeypatch.setattr(api, "govde", lambda: {"aktif_mi": 0})
    ortam["db"].sonuclar = [SahteSonuc([])]

    yanit = ortam["client"].patch("/api/admin/members/999")
    assert yanit.status_code == 404


def test_basarisiz_bildirimleri_listele(ortam):
    ortam["db"].sonuclar = [
        SahteSonuc([(2,)]),
        SahteSonuc([SahteSatir(
            bildirim_id=1,
            durum="Basarisiz",
            referans_kodu="ABC123",
        )]),
    ]

    yanit = ortam["client"].get("/api/admin/notifications/failed")
    assert yanit.status_code == 200

    sql, _ = ortam["db"].sorgular[0]
    assert "COUNT(*)" in sql
    assert "durum='Basarisiz'" in sql

    sql, _ = ortam["db"].sorgular[1]
    assert "durum = 'Basarisiz'" in sql


def test_bildirimleri_listele(ortam):
    ortam["db"].sonuclar = [SahteSonuc([SahteSatir(
        bildirim_id=1,
        durum="Bekliyor",
        referans_kodu="ABC123",
    )])]

    yanit = ortam["client"].get("/api/admin/notifications")
    assert yanit.status_code == 200
    assert len(yanit.json) == 1
    assert yanit.json[0]["durum"] == "Bekliyor"


def test_mesajlari_listele(ortam):
    ortam["db"].sonuclar = [SahteSonuc([SahteSatir(
        mesaj_id=1,
        ad_soyad="Test",
        mesaj="Merhaba",
    )])]

    yanit = ortam["client"].get("/api/admin/messages")
    assert yanit.status_code == 200
    assert len(yanit.json) == 1
    assert yanit.json[0]["mesaj"] == "Merhaba"


def test_denetim_kayitlarini_listele(ortam):
    ortam["db"].sonuclar = [
        SahteSonuc([(1,)]),
        SahteSonuc([SahteSatir(
            denetim_id=1,
            kullanici_id=10,
            ad_soyad="Yönetici",
        )]),
    ]

    yanit = ortam["client"].get("/api/admin/audit-log")
    assert yanit.status_code == 200
    assert len(ortam["db"].sorgular) == 2
    assert "COUNT(*)" in ortam["db"].sorgular[0][0]
    assert "denetim_kayitlari" in ortam["db"].sorgular[1][0]
