
from datetime import date, datetime
from unittest.mock import MagicMock, patch

import pytest
from flask import Flask, g, jsonify

from nova import api_randevu as api
from nova import ayarlar, guvenlik
from nova import db as dbmod
from nova.hatalar import Bulunamadi, IsKurali, Yasak


# =========================================================
# TEST YARDIMCILARI
# =========================================================

class SahteSonuc:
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
    monkeypatch.setattr(
        guvenlik,
        "hiz_siniri",
        lambda *args, **kwargs: False,
    )

    app = Flask(__name__)
    app.config["TESTING"] = True
    app.register_blueprint(api.bp)
    app.teardown_appcontext(dbmod.kapat)

    @app.errorhandler(IsKurali)
    def hata_yakala(e):
        return jsonify(e.json()), e.kod

    return app.test_client()


def db_ayarla(monkeypatch, *sonuclar):
    sahte = SahteDB(sonuclar)
    monkeypatch.setattr(api, "db", lambda: sahte)
    return sahte


def kullaniciyi_ayarla(
    monkeypatch,
    rol=ayarlar.ROL_UYE,
    **ekstra,
):
    kullanici = {
        "kullanici_id": 10,
        "rol": rol,
        "ad_soyad": "Ali Veli",
    }
    kullanici.update(ekstra)

    def mevcut_kullanici(*args, **kwargs):
        g.kullanici = kullanici
        return kullanici

    monkeypatch.setattr(
        guvenlik,
        "mevcut_kullanici",
        mevcut_kullanici,
    )

    return kullanici


def randevu_satiri(**degisiklikler):
    veri = {
        "randevu_id": 1,
        "referans_kodu": "NB-2026-1234",
        "randevu_tarihi": "2026-12-25",
        "baslangic_saati": "14:00",
        "bitis_saati": "15:00",
        "uygulanan_fiyat": 1500,
        "uygulanan_sure_dk": 60,
        "durum": "Onaylandi",
        "hizmet_adlari": "Hydra Facial",
        "uzman_ad": "Selin Kaya",
        "uzman_unvan": "Uzman Estetisyen",
        "musteri_ad": "Ali Veli",
        "musteri_telefon": "05551234567",
        "musteri_notu": "Test notu",
        "kaynak": "web",
        "kampanya_id": None,
        "uzman_id": 7,
        "musteri_id": 10,
    }
    veri.update(degisiklikler)
    return veri


@pytest.fixture
def cikti_zamani(monkeypatch):
    monkeypatch.setattr(
        api.rm,
        "baslangic_zamani",
        lambda r: datetime(2026, 12, 25, 14, 0),
    )
    monkeypatch.setattr(
        api.zaman,
        "simdi",
        lambda: datetime(2026, 12, 18, 10, 0),
    )


# =========================================================
# 1. YARDIMCI FONKSİYONLAR
# =========================================================

def test_uzman_param_yoksa_none(client):
    with client.application.test_request_context("/"):
        assert api._uzman_param() is None


def test_uzman_param_sifirsa_none(client):
    with client.application.test_request_context("/?expertId=0"):
        assert api._uzman_param() is None


def test_uzman_param_gecerli_deger(client):
    with client.application.test_request_context("/?expertId=5"):
        assert api._uzman_param() == 5


def test_uzman_param_gecersiz_deger(client):
    with client.application.test_request_context("/?expertId=abc"):
        with pytest.raises(IsKurali) as hata:
            api._uzman_param()

    assert hata.value.kod == 400


def test_gerekli_parametre_bulundu(client):
    with client.application.test_request_context("/?date=2026-12-21"):
        assert api._gerekli("date") == "2026-12-21"


def test_gerekli_parametre_yok(client):
    with client.application.test_request_context("/"):
        with pytest.raises(IsKurali) as hata:
            api._gerekli("date")

    assert hata.value.kod == 400


@pytest.mark.parametrize(
    ("ay", "beklenen"),
    [
        ("2026-12", (2026, 12)),
        ("2027-01", (2027, 1)),
        ("2026-02", (2026, 2)),
    ],
)
def test_ay_gecerli_deger(client, ay, beklenen):
    with client.application.test_request_context(f"/?month={ay}"):
        assert api._ay() == beklenen


@pytest.mark.parametrize(
    "ay",
    [
        "2026-13",
        "2026-00",
        "2026",
        "abc",
        "2026-xx",
    ],
)
def test_ay_gecersiz_deger(client, ay):
    with client.application.test_request_context(f"/?month={ay}"):
        with pytest.raises(IsKurali) as hata:
            api._ay()

    assert hata.value.kod == 400


def test_ay_parametresi_yok(client):
    with client.application.test_request_context("/"):
        with pytest.raises(IsKurali):
            api._ay()


def test_cikti_musteri_notunu_gosterir(cikti_zamani):
    sonuc = api._cikti(randevu_satiri())

    assert sonuc["randevu_id"] == 1
    assert sonuc["musteri_notu"] == "Test notu"
    assert sonuc["salon_telefonu"] == ayarlar.SALON["telefon"]


def test_cikti_gizle_not_true_ise_notu_gostermez(cikti_zamani):
    sonuc = api._cikti(randevu_satiri(), gizle_not=True)

    assert "musteri_notu" not in sonuc


def test_cikti_aktif_randevuyu_degistirilebilir_yapar(cikti_zamani):
    sonuc = api._cikti(randevu_satiri(durum="Onaylandi"))

    assert sonuc["degistirilebilir"] is True
    assert sonuc["gecmis_mi"] is False


def test_cikti_son_durumdaki_randevuyu_gecmis_gosterir(cikti_zamani):
    sonuc = api._cikti(randevu_satiri(durum="Tamamlandi"))

    assert sonuc["gecmis_mi"] is True
    assert sonuc["degistirilebilir"] is False


# =========================================================
# 2. MÜSAİTLİK UÇLARI
# =========================================================

def test_musaitlik_basarili(client, monkeypatch):
    db_ayarla(monkeypatch)

    monkeypatch.setattr(api, "idler", lambda deger: [1, 2])
    monkeypatch.setattr(
        api.rm,
        "tarih_al",
        lambda deger: date(2026, 12, 21),
    )
    monkeypatch.setattr(
        api.rm,
        "hizmetleri_getir",
        lambda con, liste: [
            {"sure_dk": 60, "fiyat": 100},
            {"sure_dk": 30, "fiyat": 200},
        ],
    )
    monkeypatch.setattr(
        api.rm,
        "musait_saatler",
        lambda *args: [{"saat": "09:00", "uzman_id": 1}],
    )

    yanit = client.get(
        "/api/availability?serviceIds=1,2&date=2026-12-21"
    )

    assert yanit.status_code == 200
    assert yanit.json["toplam_sure_dk"] == 90
    assert yanit.json["toplam_fiyat"] == 300
    assert len(yanit.json["slotlar"]) == 1


def test_musaitlik_service_ids_yok(client):
    yanit = client.get("/api/availability?date=2026-12-21")

    assert yanit.status_code == 400


def test_musaitlik_date_yok(client):
    yanit = client.get("/api/availability?serviceIds=1")

    assert yanit.status_code == 400


def test_musaitlik_gecersiz_expert_id(client):
    yanit = client.get(
        "/api/availability?serviceIds=1&date=2026-12-21&expertId=abc"
    )

    assert yanit.status_code == 400


def test_musaitlik_gunler_basarili(client, monkeypatch):
    db_ayarla(monkeypatch)

    monkeypatch.setattr(api, "idler", lambda deger: [1, 2])
    monkeypatch.setattr(api.zaman, "simdi", lambda: "simdi")
    monkeypatch.setattr(
        api.rm,
        "gun_musaitligi",
        lambda *args: {"2026-12-21": True},
    )

    yanit = client.get(
        "/api/availability/days?month=2026-12&serviceIds=1,2"
    )

    assert yanit.status_code == 200
    assert yanit.json["gunler"]["2026-12-21"] is True


def test_musaitlik_gunler_month_yok(client):
    yanit = client.get("/api/availability/days?serviceIds=1")

    assert yanit.status_code == 400


def test_musaitlik_gunler_service_ids_yok(client):
    yanit = client.get("/api/availability/days?month=2026-12")

    assert yanit.status_code == 400


# =========================================================
# 3. RANDEVU OLUŞTURMA
# =========================================================

def test_randevu_olustur_kvkk_onayi_yok(client, monkeypatch):
    kullaniciyi_ayarla(monkeypatch)
    monkeypatch.setattr(api, "govde", lambda: {"kvkk_onay": False})

    yanit = client.post("/api/appointments")

    assert yanit.status_code == 422
    assert "KVKK" in yanit.json["error"]["message"]


def test_randevu_olustur_kvkk_alani_yok(client, monkeypatch):
    kullaniciyi_ayarla(monkeypatch)
    monkeypatch.setattr(api, "govde", lambda: {})

    yanit = client.post("/api/appointments")

    assert yanit.status_code == 422


def test_randevu_olustur_basarili(client, monkeypatch, cikti_zamani):
    kullanici = kullaniciyi_ayarla(monkeypatch)

    monkeypatch.setattr(
        api,
        "govde",
        lambda: {
            "kvkk_onay": True,
            "serviceIds": [1, 2],
            "expertId": 7,
            "date": "2026-12-25",
            "time": "14:00",
            "note": "Test notu",
            "campaignId": 5,
        },
    )

    olusan = randevu_satiri()
    olustur = MagicMock(return_value=olusan)

    monkeypatch.setattr(api.rm, "randevu_olustur", olustur)
    monkeypatch.setattr(api, "_cikti", lambda r: r)

    denetim = MagicMock()
    monkeypatch.setattr(api, "denetim", denetim)

    yanit = client.post("/api/appointments")

    assert yanit.status_code == 201
    assert yanit.json["randevu"]["randevu_id"] == 1
    assert "Başarıyla Oluşturuldu" in yanit.json["mesaj"]

    argumanlar = olustur.call_args.kwargs

    assert argumanlar["musteri_id"] == kullanici["kullanici_id"]
    assert argumanlar["hizmet_idleri"] == [1, 2]
    assert argumanlar["uzman_id"] == 7
    assert argumanlar["kaynak"] == "web"

    denetim.assert_called_once_with(
        "randevu.olustur",
        "randevu",
        1,
    )


def test_randevu_olustur_istemciden_gelen_musteri_id_kullanmaz(
    client,
    monkeypatch,
):
    kullanici = kullaniciyi_ayarla(monkeypatch)

    monkeypatch.setattr(
        api,
        "govde",
        lambda: {
            "kvkk_onay": True,
            "musteri_id": 999,
            "serviceIds": [1],
        },
    )

    olustur = MagicMock(return_value=randevu_satiri())

    monkeypatch.setattr(api.rm, "randevu_olustur", olustur)
    monkeypatch.setattr(api, "_cikti", lambda r: r)
    monkeypatch.setattr(api, "denetim", lambda *args: None)

    yanit = client.post("/api/appointments")

    assert yanit.status_code == 201
    assert (
        olustur.call_args.kwargs["musteri_id"]
        == kullanici["kullanici_id"]
    )


def test_randevu_olustur_uzman_rolune_izin_vermez(client, monkeypatch):
    kullaniciyi_ayarla(monkeypatch, rol=ayarlar.ROL_UZMAN)

    yanit = client.post("/api/appointments")

    assert yanit.status_code == 403


def test_randevu_olustur_oturum_yoksa_401(client, monkeypatch):
    monkeypatch.setattr(
        guvenlik,
        "mevcut_kullanici",
        lambda *args, **kwargs: None,
    )

    yanit = client.post("/api/appointments")

    assert yanit.status_code == 401


# =========================================================
# 4. ÜYENİN RANDEVULARI
# =========================================================

def test_randevularim_basarili(client, monkeypatch):
    kullaniciyi_ayarla(monkeypatch)

    sahte = db_ayarla(
        monkeypatch,
        SahteSonuc(tek=(2,)),
        SahteSonuc([
            randevu_satiri(),
            randevu_satiri(randevu_id=2),
        ]),
    )

    monkeypatch.setattr(
        api,
        "sayfalama",
        lambda **kwargs: (1, 100, 0),
    )
    monkeypatch.setattr(api, "_cikti", lambda r: r)
    monkeypatch.setattr(
        api,
        "sayfa_cevabi",
        lambda items, sayfa, boyut, toplam: {
            "items": items,
            "page": sayfa,
            "pageSize": boyut,
            "total": toplam,
        },
    )

    yanit = client.get("/api/appointments/mine")

    assert yanit.status_code == 200
    assert yanit.json["total"] == 2
    assert len(yanit.json["items"]) == 2
    assert sahte.sorgular[0][1] == (10,)


def test_randevularim_baska_rol_icin_403(client, monkeypatch):
    kullaniciyi_ayarla(monkeypatch, rol=ayarlar.ROL_UZMAN)

    yanit = client.get("/api/appointments/mine")

    assert yanit.status_code == 403


def test_randevularim_oturum_yoksa_401(client, monkeypatch):
    monkeypatch.setattr(
        guvenlik,
        "mevcut_kullanici",
        lambda *args, **kwargs: None,
    )

    yanit = client.get("/api/appointments/mine")

    assert yanit.status_code == 401


# =========================================================
# 5. RANDEVU SAHİPLİĞİ VE DETAY
# =========================================================

def test_erisilebilir_randevu_bulunamadi():
    with patch.object(api.rm, "randevu_ozeti", return_value=None):
        with patch.object(api, "db", return_value=MagicMock()):
            with Flask(__name__).test_request_context("/"):
                g.kullanici = {
                    "rol": ayarlar.ROL_UYE,
                    "kullanici_id": 10,
                }

                with pytest.raises(Bulunamadi):
                    api._erisilebilir_randevu(999)


def test_erisilebilir_randevu_baska_uyeye_izin_vermez():
    randevu = randevu_satiri(musteri_id=20)

    with patch.object(api.rm, "randevu_ozeti", return_value=randevu):
        with patch.object(api, "db", return_value=MagicMock()):
            with Flask(__name__).test_request_context("/"):
                g.kullanici = {
                    "rol": ayarlar.ROL_UYE,
                    "kullanici_id": 10,
                }

                with pytest.raises(Yasak):
                    api._erisilebilir_randevu(1)

def test_erisilebilir_randevu_sahibine_izin_verir():
    randevu = randevu_satiri(musteri_id=10)
    sahte = SahteDB([])

    with patch.object(api.rm, "randevu_ozeti", return_value=randevu):
        with patch.object(api, "db", return_value=sahte):
            with Flask(__name__).test_request_context("/"):
                g.kullanici = {
                    "rol": ayarlar.ROL_UYE,
                    "kullanici_id": 10,
                }

                sonuc = api._erisilebilir_randevu(1)

    assert sonuc == randevu

def test_erisilebilir_randevu_uzman_kendi_randevusuna_erisebilir():
    randevu = randevu_satiri(uzman_id=7)

    sahte = SahteDB([
        SahteSonuc(tek={"uzman_id": 7}),
    ])

    with patch.object(api.rm, "randevu_ozeti", return_value=randevu):
        with patch.object(api, "db", return_value=sahte):
            with Flask(__name__).test_request_context("/"):
                g.kullanici = {
                    "rol": ayarlar.ROL_UZMAN,
                    "kullanici_id": 50,
                }

                sonuc = api._erisilebilir_randevu(1)

    assert sonuc == randevu


def test_erisilebilir_randevu_uzman_baska_randevuya_erismez():
    randevu = randevu_satiri(uzman_id=8)

    sahte = SahteDB([
        SahteSonuc(tek={"uzman_id": 7}),
    ])

    with patch.object(api.rm, "randevu_ozeti", return_value=randevu):
        with patch.object(api, "db", return_value=sahte):
            with Flask(__name__).test_request_context("/"):
                g.kullanici = {
                    "rol": ayarlar.ROL_UZMAN,
                    "kullanici_id": 50,
                }

                with pytest.raises(Yasak):
                    api._erisilebilir_randevu(1)


def test_erisilebilir_randevu_profili_olmayan_uzman():
    randevu = randevu_satiri(uzman_id=7)

    sahte = SahteDB([
        SahteSonuc(tek=None),
    ])

    with patch.object(api.rm, "randevu_ozeti", return_value=randevu):
        with patch.object(api, "db", return_value=sahte):
            with Flask(__name__).test_request_context("/"):
                g.kullanici = {
                    "rol": ayarlar.ROL_UZMAN,
                    "kullanici_id": 50,
                }

                with pytest.raises(Yasak):
                    api._erisilebilir_randevu(1)


def test_randevu_detay_uye_basarili(client, monkeypatch):
    kullaniciyi_ayarla(monkeypatch)

    monkeypatch.setattr(
        api.rm,
        "randevu_ozeti",
        lambda con, rid: randevu_satiri(),
    )
    monkeypatch.setattr(api, "_cikti", lambda r: r)

    yanit = client.get("/api/appointments/1")

    assert yanit.status_code == 200
    assert yanit.json["randevu_id"] == 1
    assert "musteri_telefon" in yanit.json


def test_randevu_detay_uzman_musteri_telefonunu_goremez(
    client,
    monkeypatch,
):
    kullaniciyi_ayarla(monkeypatch, rol=ayarlar.ROL_UZMAN)

    sahte = SahteDB([
        SahteSonuc(tek={"uzman_id": 7}),
    ])

    monkeypatch.setattr(api, "db", lambda: sahte)
    monkeypatch.setattr(
        api.rm,
        "randevu_ozeti",
        lambda con, rid: randevu_satiri(uzman_id=7),
    )
    monkeypatch.setattr(api, "_cikti", lambda r: dict(r))

    yanit = client.get("/api/appointments/1")

    assert yanit.status_code == 200
    assert "musteri_telefon" not in yanit.json


def test_randevu_detay_oturum_yoksa_401(client, monkeypatch):
    monkeypatch.setattr(
        guvenlik,
        "mevcut_kullanici",
        lambda *args, **kwargs: None,
    )

    yanit = client.get("/api/appointments/1")

    assert yanit.status_code == 401


# =========================================================
# 6. RANDEVU İPTALİ
# =========================================================

def test_randevu_iptal_basarili(client, monkeypatch):
    kullaniciyi_ayarla(monkeypatch)

    iptal = MagicMock()
    denetim = MagicMock()

    monkeypatch.setattr(api.rm, "randevu_iptal", iptal)
    monkeypatch.setattr(api, "denetim", denetim)
    monkeypatch.setattr(api, "db", lambda: "sahte_db")

    yanit = client.post("/api/appointments/1/cancel")

    assert yanit.status_code == 204
    iptal.assert_called_once()

    denetim.assert_called_once_with(
        "randevu.iptal",
        "randevu",
        1,
    )


def test_randevu_iptal_uzman_rolune_izin_vermez(client, monkeypatch):
    kullaniciyi_ayarla(monkeypatch, rol=ayarlar.ROL_UZMAN)

    yanit = client.post("/api/appointments/1/cancel")

    assert yanit.status_code == 403


def test_randevu_iptal_oturum_yoksa_401(client, monkeypatch):
    monkeypatch.setattr(
        guvenlik,
        "mevcut_kullanici",
        lambda *args, **kwargs: None,
    )

    yanit = client.post("/api/appointments/1/cancel")

    assert yanit.status_code == 401


# =========================================================
# 7. RANDEVU ERTELEME
# =========================================================

def test_randevu_ertele_basarili(client, monkeypatch, cikti_zamani):
    kullaniciyi_ayarla(monkeypatch)

    monkeypatch.setattr(
        api,
        "govde",
        lambda: {
            "date": "2026-12-26",
            "time": "10:00",
        },
    )

    sonuc = randevu_satiri(
        randevu_tarihi="2026-12-26",
        baslangic_saati="10:00",
    )

    ertele = MagicMock(return_value=sonuc)

    monkeypatch.setattr(api.rm, "randevu_ertele", ertele)
    monkeypatch.setattr(api, "_cikti", lambda r: r)
    monkeypatch.setattr(api, "denetim", lambda *args: None)
    monkeypatch.setattr(api, "db", lambda: "sahte_db")

    yanit = client.patch("/api/appointments/1/reschedule")

    assert yanit.status_code == 200
    assert yanit.json["randevu"]["randevu_tarihi"] == "2026-12-26"
    assert yanit.json["mesaj"] == "Randevunuz ertelendi."

    assert ertele.call_args.args[1] == 1
    assert ertele.call_args.args[3:] == (
        "2026-12-26",
        "10:00",
    )


def test_randevu_ertele_uzman_rolune_izin_vermez(client, monkeypatch):
    kullaniciyi_ayarla(monkeypatch, rol=ayarlar.ROL_UZMAN)

    yanit = client.patch(
        "/api/appointments/1/reschedule",
        json={
            "date": "2026-12-26",
            "time": "10:00",
        },
    )

    assert yanit.status_code == 403


# =========================================================
# 8. ERTELEME MÜSAİTLİĞİ
# =========================================================

def test_erteleme_musaitlik_basarili(client, monkeypatch):
    kullaniciyi_ayarla(monkeypatch)

    monkeypatch.setattr(
        api.rm,
        "tarih_al",
        lambda deger: date(2026, 12, 26),
    )
    monkeypatch.setattr(
        api.rm,
        "erteleme_saatleri",
        lambda *args: [{"saat": "10:00", "uzman_id": 7}],
    )

    yanit = client.get(
        "/api/appointments/1/availability?date=2026-12-26"
    )

    assert yanit.status_code == 200
    assert yanit.json["slotlar"][0]["saat"] == "10:00"


def test_erteleme_musaitlik_date_yok(client, monkeypatch):
    kullaniciyi_ayarla(monkeypatch)

    yanit = client.get("/api/appointments/1/availability")

    assert yanit.status_code == 400


def test_erteleme_gunleri_basarili(client, monkeypatch):
    kullaniciyi_ayarla(monkeypatch)

    monkeypatch.setattr(
        api.rm,
        "erteleme_gunleri",
        lambda *args: {"2026-12-26": True},
    )

    yanit = client.get(
        "/api/appointments/1/availability/days?month=2026-12"
    )

    assert yanit.status_code == 200
    assert yanit.json["gunler"]["2026-12-26"] is True


def test_erteleme_gunleri_month_yok(client, monkeypatch):
    kullaniciyi_ayarla(monkeypatch)

    yanit = client.get(
        "/api/appointments/1/availability/days"
    )

    assert yanit.status_code == 400


def test_erteleme_musaitlik_personel_icin_acik(client, monkeypatch):
    personel_rolu = ayarlar.PERSONEL[0]

    kullaniciyi_ayarla(monkeypatch, rol=personel_rolu)

    monkeypatch.setattr(
        api.rm,
        "tarih_al",
        lambda deger: date(2026, 12, 26),
    )
    monkeypatch.setattr(
        api.rm,
        "erteleme_saatleri",
        lambda *args: [],
    )

    yanit = client.get(
        "/api/appointments/1/availability?date=2026-12-26"
    )

    assert yanit.status_code == 200


# =========================================================
# 9. UZMAN TAKVİMİ
# =========================================================

def test_uzman_takvim_basarili(client, monkeypatch):
    kullaniciyi_ayarla(
        monkeypatch,
        rol=ayarlar.ROL_UZMAN,
        ad_soyad="Selin Kaya",
    )

    sahte = SahteDB([
        SahteSonuc(tek={"uzman_id": 7}),
        SahteSonuc([
            randevu_satiri(uzman_id=7),
        ]),
    ])

    monkeypatch.setattr(api, "db", lambda: sahte)
    monkeypatch.setattr(
        api.zaman,
        "bugun",
        lambda: date(2026, 12, 18),
    )
    monkeypatch.setattr(
        api.rm,
        "tarih_al",
        lambda deger: date.fromisoformat(deger),
    )
    monkeypatch.setattr(api, "_cikti", lambda r: dict(r))

    yanit = client.get("/api/expert/appointments")

    assert yanit.status_code == 200
    assert yanit.json["uzman"] == "Selin Kaya"
    assert len(yanit.json["randevular"]) == 1
    assert "musteri_telefon" not in yanit.json["randevular"][0]


def test_uzman_takvim_tarih_araligini_kullanir(client, monkeypatch):
    kullaniciyi_ayarla(
        monkeypatch,
        rol=ayarlar.ROL_UZMAN,
    )

    sahte = SahteDB([
        SahteSonuc(tek={"uzman_id": 7}),
        SahteSonuc([]),
    ])

    monkeypatch.setattr(api, "db", lambda: sahte)
    monkeypatch.setattr(
        api.rm,
        "tarih_al",
        lambda deger: date.fromisoformat(deger),
    )
    monkeypatch.setattr(api, "_cikti", lambda r: r)

    yanit = client.get(
        "/api/expert/appointments"
        "?from=2026-12-20&to=2026-12-30"
    )

    assert yanit.status_code == 200

    assert sahte.sorgular[1][1] == (
        7,
        "2026-12-20",
        "2026-12-30",
    )


def test_uzman_takvim_uzman_profili_yok(client, monkeypatch):
    kullaniciyi_ayarla(
        monkeypatch,
        rol=ayarlar.ROL_UZMAN,
    )

    db_ayarla(
        monkeypatch,
        SahteSonuc(tek=None),
    )

    yanit = client.get("/api/expert/appointments")

    assert yanit.status_code == 404
    assert yanit.json["error"]["message"] == (
        "Uzman profiliniz bulunamadı."
    )


def test_uzman_takvim_uye_icin_403(client, monkeypatch):
    kullaniciyi_ayarla(
        monkeypatch,
        rol=ayarlar.ROL_UYE,
    )

    yanit = client.get("/api/expert/appointments")

    assert yanit.status_code == 403


def test_uzman_takvim_gecersiz_tarih(client, monkeypatch):
    kullaniciyi_ayarla(
        monkeypatch,
        rol=ayarlar.ROL_UZMAN,
    )

    db_ayarla(
        monkeypatch,
        SahteSonuc(tek={"uzman_id": 7}),
    )

    def tarih_kontrol(deger):
        if deger == "gecersiz":
            raise IsKurali("Geçersiz tarih.", 400)

        return date.fromisoformat(deger)

    monkeypatch.setattr(api.rm, "tarih_al", tarih_kontrol)

    yanit = client.get(
        "/api/expert/appointments?from=gecersiz"
    )

    assert yanit.status_code == 400
