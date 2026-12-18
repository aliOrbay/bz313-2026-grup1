
import sqlite3

import pytest
from flask import Flask, jsonify, g

from nova import api_auth as api
from nova.hatalar import IsKurali


# =========================================================
# Sahte veritabanı yardımcıları
# =========================================================

class SahteSonuc:
    def __init__(self, satirlar=None, tek=None, lastrowid=1):
        self.satirlar = satirlar or []
        self.tek = tek
        self.lastrowid = lastrowid

    def fetchone(self):
        return self.tek

    def fetchall(self):
        return self.satirlar

    def __iter__(self):
        return iter(self.satirlar)


class SahteDB:
    def __init__(self, sonuclar=None):
        self.sonuclar = list(sonuclar or [])
        self.sorgular = []

    def execute(self, sql, parametreler=()):
        self.sorgular.append((sql, parametreler))

        if not self.sonuclar:
            return SahteSonuc()

        sonuc = self.sonuclar.pop(0)

        if isinstance(sonuc, Exception):
            raise sonuc

        return sonuc


# =========================================================
# Test verileri
# =========================================================

def kullanici_satiri(**degisiklikler):
    veri = {
        "kullanici_id": 1,
        "ad_soyad": "Emre Yılmaz",
        "eposta": "emre@example.com",
        "telefon": "05324102211",
        "aktif_mi": True,
        "rol": "uye",
        "parola_hash": "sahte_hash",
        "oturum_id": 10,
    }
    veri.update(degisiklikler)
    return veri


def oturum_satiri(**degisiklikler):
    veri = {
        "oturum_id": 10,
        "kullanici_id": 1,
        "iptal_tarihi": None,
        "sona_erme_zamani": "2027-12-31 23:59:59",
        "son_etkinlik_zamani": "2026-12-18 09:00:00",
    }
    veri.update(degisiklikler)
    return veri


def kayit_verisi(**degisiklikler):
    veri = {
        "ad_soyad": "Emre Yılmaz",
        "eposta": "EMRE@example.com",
        "telefon": "0532 410 22 11",
        "parola": "GucluParola123",
        "kvkk_onay": True,
    }
    veri.update(degisiklikler)
    return veri


# =========================================================
# Flask test istemcisi
# =========================================================

@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(
        api.guvenlik,
        "hiz_siniri",
        lambda *args: False,
    )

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


def kullaniciyi_ayarla(monkeypatch, kullanici=None):
    kul = kullanici or kullanici_satiri()

    def sahte_mevcut_kullanici():
        g.kullanici = kul
        return kul

    monkeypatch.setattr(
        api.guvenlik,
        "mevcut_kullanici",
        sahte_mevcut_kullanici,
    )
    monkeypatch.setattr(
        api,
        "mevcut_kullanici",
        sahte_mevcut_kullanici,
    )

    return kul


def ortak_zaman_ayarla(monkeypatch):
    monkeypatch.setattr(
        api.zaman,
        "simdi",
        lambda: "2026-12-18 10:00:00",
    )
    monkeypatch.setattr(
        api.zaman,
        "iso",
        lambda deger: "2026-12-18 10:00:00",
    )


# =========================================================
# Kullanıcı JSON ve çerez yardımcıları
# =========================================================

def test_kullanici_json():
    kul = kullanici_satiri()

    sonuc = api.kullanici_json(kul)

    assert sonuc == {
        "kullanici_id": 1,
        "ad_soyad": "Emre Yılmaz",
        "eposta": "emre@example.com",
        "telefon": "05324102211",
        "rol": "uye",
    }

    assert "parola_hash" not in sonuc
    assert "aktif_mi" not in sonuc


def test_cerez_koy_gelistirme(client, monkeypatch):
    monkeypatch.setattr(api.ayarlar, "GELISTIRME", True)

    yanit = client.get("/")
    yanit = api._cerez_koy(yanit, "refresh-token")

    cerez = yanit.headers["Set-Cookie"]

    assert "nb_refresh=refresh-token" in cerez
    assert "HttpOnly" in cerez
    assert "SameSite=Strict" in cerez
    assert "Path=/api/auth" in cerez
    assert "Secure" not in cerez


def test_cerez_koy_canli_ortam(client, monkeypatch):
    monkeypatch.setattr(api.ayarlar, "GELISTIRME", False)

    yanit = client.get("/")
    yanit = api._cerez_koy(yanit, "refresh-token")

    assert "Secure" in yanit.headers["Set-Cookie"]


def test_oturum_cevabi(client, monkeypatch):
    monkeypatch.setattr(api, "jwt_uret", lambda *args: "test-jwt")
    monkeypatch.setattr(api.ayarlar, "ERISIM_OMRU_DK", 15)
    monkeypatch.setattr(api.ayarlar, "YENILEME_OMRU_GUN", 30)

    kul = kullanici_satiri()

    with client.application.app_context():
        yanit = api._oturum_cevabi(
            kul,
            10,
            "refresh-token",
            201,
        )

    assert yanit.status_code == 201
    assert yanit.json["accessToken"] == "test-jwt"
    assert yanit.json["expiresIn"] == 900
    assert yanit.json["kullanici"]["kullanici_id"] == kul["kullanici_id"]

    cerez = yanit.headers.get("Set-Cookie")
    assert "nb_refresh=refresh-token" in cerez
    assert "HttpOnly" in cerez
    assert "SameSite=Strict" in cerez


# =========================================================
# Kayıt
# =========================================================

def test_register_basarili(client, monkeypatch):
    ortak_zaman_ayarla(monkeypatch)

    sahte = db_ayarla(
        monkeypatch,
        SahteSonuc(lastrowid=25),
    )

    monkeypatch.setattr(
        api,
        "parola_hashle",
        lambda parola: "hashlenmis_parola",
    )
    monkeypatch.setattr(api, "denetim", lambda *args, **kwargs: None)

    yanit = client.post(
        "/api/auth/register",
        json=kayit_verisi(),
    )

    assert yanit.status_code == 201
    assert "başarıyla oluşturuldu" in yanit.json["mesaj"]

    sql, parametreler = sahte.sorgular[0]

    assert "INSERT INTO kullanicilar" in sql
    assert parametreler[0] == "Emre Yılmaz"
    assert parametreler[1] == "emre@example.com"
    assert parametreler[2] == "05324102211"
    assert parametreler[3] == "hashlenmis_parola"


@pytest.mark.parametrize(
    "veri",
    [
        {"kvkk_onay": False},
        {"kvkk_onay": None},
        {"kvkk_onay": 1},
    ],
)
def test_register_kvkk_onayi_yok(client, veri):
    yanit = client.post(
        "/api/auth/register",
        json=kayit_verisi(**veri),
    )

    assert yanit.status_code == 422
    assert "KVKK" in yanit.json["error"]["message"]


@pytest.mark.parametrize(
    ("alan", "deger"),
    [
        ("ad_soyad", "A"),
        ("ad_soyad", "A" * 81),
        ("eposta", "gecersiz"),
        ("telefon", "123"),
        ("parola", "1234567"),
        ("parola", "A" * 129),
    ],
)
def test_register_gecersiz_alanlar(client, alan, deger):
    yanit = client.post(
        "/api/auth/register",
        json=kayit_verisi(**{alan: deger}),
    )

    assert yanit.status_code == 422


def test_register_bos_veri(client):
    yanit = client.post(
        "/api/auth/register",
        json={},
    )

    assert yanit.status_code == 422


def test_register_veritabani_cakismasi(client, monkeypatch):
    db_ayarla(
        monkeypatch,
        sqlite3.IntegrityError("duplicate"),
    )

    yanit = client.post(
        "/api/auth/register",
        json=kayit_verisi(),
    )

    assert yanit.status_code == 409


# =========================================================
# Giriş
# =========================================================

def test_login_basarili(client, monkeypatch):
    kul = kullanici_satiri()

    sahte = db_ayarla(
        monkeypatch,
        SahteSonuc(tek=kul),
    )

    monkeypatch.setattr(
        api.guvenlik,
        "giris_kilitli_mi",
        lambda kimlik: False,
    )
    monkeypatch.setattr(
        api.guvenlik,
        "giris_hatalarini_sil",
        lambda kimlik: None,
    )
    monkeypatch.setattr(
        api.guvenlik,
        "giris_hatasi_kaydet",
        lambda kimlik: None,
    )
    monkeypatch.setattr(
        api,
        "parola_dogrula",
        lambda parola, hash_: True,
    )
    monkeypatch.setattr(
        api,
        "oturum_olustur",
        lambda con, kid: (10, "refresh-token"),
    )
    monkeypatch.setattr(
        api.guvenlik,
        "_kullanici_satiri",
        lambda con, kid: kul,
    )
    monkeypatch.setattr(
        api,
        "jwt_uret",
        lambda *args: "test-jwt",
    )
    monkeypatch.setattr(api, "denetim", lambda *args, **kwargs: None)

    yanit = client.post(
        "/api/auth/login",
        json={
            "kimlik": "EMRE@example.com",
            "parola": "GucluParola123",
        },
    )

    assert yanit.status_code == 200
    assert yanit.json["accessToken"] == "test-jwt"
    assert yanit.json["kullanici"]["eposta"] == "emre@example.com"
    assert "nb_refresh=refresh-token" in yanit.headers["Set-Cookie"]

    assert sahte.sorgular[0][1][0] == "emre@example.com"


def test_login_kilitli_hesap(client, monkeypatch):
    monkeypatch.setattr(
        api.guvenlik,
        "giris_kilitli_mi",
        lambda kimlik: True,
    )

    yanit = client.post(
        "/api/auth/login",
        json={
            "kimlik": "emre@example.com",
            "parola": "yanlis",
        },
    )

    assert yanit.status_code == 429


@pytest.mark.parametrize(
    "kullanici",
    [
        None,
        kullanici_satiri(aktif_mi=False),
    ],
)
def test_login_kullanici_bulunamadi_veya_pasif(
    client,
    monkeypatch,
    kullanici,
):
    db_ayarla(
        monkeypatch,
        SahteSonuc(tek=kullanici),
    )

    hatalar = []

    monkeypatch.setattr(
        api.guvenlik,
        "giris_kilitli_mi",
        lambda kimlik: False,
    )
    monkeypatch.setattr(
        api.guvenlik,
        "giris_hatasi_kaydet",
        lambda kimlik: hatalar.append(kimlik),
    )
    monkeypatch.setattr(
        api,
        "parola_dogrula",
        lambda parola, hash_: True,
    )

    yanit = client.post(
        "/api/auth/login",
        json={
            "kimlik": "EMRE@example.com",
            "parola": "yanlis",
        },
    )

    assert yanit.status_code == 401
    assert hatalar == ["emre@example.com"]


def test_login_parola_hatasi(client, monkeypatch):
    db_ayarla(
        monkeypatch,
        SahteSonuc(tek=kullanici_satiri()),
    )

    hatalar = []

    monkeypatch.setattr(
        api.guvenlik,
        "giris_kilitli_mi",
        lambda kimlik: False,
    )
    monkeypatch.setattr(
        api.guvenlik,
        "giris_hatasi_kaydet",
        lambda kimlik: hatalar.append(kimlik),
    )
    monkeypatch.setattr(
        api,
        "parola_dogrula",
        lambda parola, hash_: False,
    )

    yanit = client.post(
        "/api/auth/login",
        json={
            "kimlik": "emre@example.com",
            "parola": "yanlis",
        },
    )

    assert yanit.status_code == 401
    assert len(hatalar) == 1


# =========================================================
# Refresh
# =========================================================

def test_refresh_cerez_yok(client):
    yanit = client.post("/api/auth/refresh")

    assert yanit.status_code == 401


def test_refresh_gecersiz_oturum(client, monkeypatch):
    db_ayarla(
        monkeypatch,
        SahteSonuc(tek=oturum_satiri()),
    )

    ortak_zaman_ayarla(monkeypatch)

    monkeypatch.setattr(
        api,
        "oturum_gecerli_mi",
        lambda o, simdi: False,
    )

    client.set_cookie("nb_refresh", "eski-token")

    yanit = client.post("/api/auth/refresh")

    assert yanit.status_code == 401


def test_refresh_kullanici_bulunamadi(client, monkeypatch):
    db_ayarla(
        monkeypatch,
        SahteSonuc(tek=oturum_satiri()),
    )

    ortak_zaman_ayarla(monkeypatch)

    monkeypatch.setattr(
        api,
        "oturum_gecerli_mi",
        lambda o, simdi: True,
    )
    monkeypatch.setattr(
        api.guvenlik,
        "_kullanici_satiri",
        lambda con, kid: None,
    )

    client.set_cookie("nb_refresh", "eski-token")

    yanit = client.post("/api/auth/refresh")

    assert yanit.status_code == 401


def test_refresh_pasif_kullanici(client, monkeypatch):
    db_ayarla(
        monkeypatch,
        SahteSonuc(tek=oturum_satiri()),
    )

    ortak_zaman_ayarla(monkeypatch)

    monkeypatch.setattr(
        api,
        "oturum_gecerli_mi",
        lambda o, simdi: True,
    )
    monkeypatch.setattr(
        api.guvenlik,
        "_kullanici_satiri",
        lambda con, kid: kullanici_satiri(aktif_mi=False),
    )

    client.set_cookie("nb_refresh", "eski-token")

    yanit = client.post("/api/auth/refresh")

    assert yanit.status_code == 401


def test_refresh_basarili(client, monkeypatch):
    sahte = db_ayarla(
        monkeypatch,
        SahteSonuc(tek=oturum_satiri()),
    )

    ortak_zaman_ayarla(monkeypatch)

    kul = kullanici_satiri()

    monkeypatch.setattr(
        api,
        "oturum_gecerli_mi",
        lambda o, simdi: True,
    )
    monkeypatch.setattr(
        api.guvenlik,
        "_kullanici_satiri",
        lambda con, kid: kul,
    )
    monkeypatch.setattr(
        api,
        "jwt_uret",
        lambda *args: "yeni-jwt",
    )

    client.set_cookie("nb_refresh", "eski-token")

    yanit = client.post("/api/auth/refresh")

    assert yanit.status_code == 200
    assert yanit.json["accessToken"] == "yeni-jwt"
    assert len(sahte.sorgular) == 2
    assert "UPDATE oturumlar" in sahte.sorgular[1][0]


# =========================================================
# Çıkış
# =========================================================

def test_logout_giris_yapilmamis(client, monkeypatch):
    monkeypatch.setattr(
        api.guvenlik,
        "mevcut_kullanici",
        lambda: None,
    )

    yanit = client.post("/api/auth/logout")

    assert yanit.status_code == 401


def test_logout_basarili(client, monkeypatch):
    kul = kullanici_satiri()
    kullaniciyi_ayarla(monkeypatch, kul)

    ortak_zaman_ayarla(monkeypatch)

    sahte = db_ayarla(monkeypatch)

    monkeypatch.setattr(api, "denetim", lambda *args, **kwargs: None)

    yanit = client.post(
        "/api/auth/logout",
        headers={"Authorization": "Bearer test"},
    )

    assert yanit.status_code == 204
    assert "UPDATE oturumlar" in sahte.sorgular[0][0]
    assert "nb_refresh" in yanit.headers.get("Set-Cookie", "")


# =========================================================
# Profil
# =========================================================

def test_profil_getir_giris_yapilmamis(client, monkeypatch):
    monkeypatch.setattr(
        api.guvenlik,
        "mevcut_kullanici",
        lambda: None,
    )

    yanit = client.get("/api/users/me")

    assert yanit.status_code == 401


def test_profil_getir_basarili(client, monkeypatch):
    kul = kullanici_satiri()
    kullaniciyi_ayarla(monkeypatch, kul)

    yanit = client.get(
        "/api/users/me",
        headers={"Authorization": "Bearer test"},
    )

    assert yanit.status_code == 200
    assert yanit.json["kullanici"]["kullanici_id"] == 1
    assert yanit.json["kullanici"]["rol"] == "uye"


@pytest.mark.parametrize(
    ("alan", "deger"),
    [
        ("ad_soyad", "A"),
        ("ad_soyad", "A" * 81),
        ("eposta", "gecersiz"),
        ("telefon", "123"),
    ],
)
def test_profil_guncelle_gecersiz_alan(
    client,
    monkeypatch,
    alan,
    deger,
):
    kullaniciyi_ayarla(monkeypatch)

    yanit = client.patch(
        "/api/users/me",
        json={alan: deger},
        headers={"Authorization": "Bearer test"},
    )

    assert yanit.status_code == 422


def test_profil_guncelle_basarili(client, monkeypatch):
    kul = kullanici_satiri()
    kullaniciyi_ayarla(monkeypatch, kul)

    sahte = db_ayarla(monkeypatch)

    monkeypatch.setattr(api, "denetim", lambda *args, **kwargs: None)

    yanit = client.patch(
        "/api/users/me",
        json={"ad_soyad": "Yeni İsim"},
        headers={"Authorization": "Bearer test"},
    )

    assert yanit.status_code == 200
    assert yanit.json["mesaj"] == "Profiliniz güncellendi."

    assert len(sahte.sorgular) >= 1
    assert "UPDATE kullanicilar" in sahte.sorgular[0][0]


def test_profil_guncelle_parola_kisa(client, monkeypatch):
    kullaniciyi_ayarla(monkeypatch)

    yanit = client.patch(
        "/api/users/me",
        json={"yeni_parola": "123"},
        headers={"Authorization": "Bearer test"},
    )

    assert yanit.status_code == 422


def test_profil_guncelle_mevcut_parola_hatasi(client, monkeypatch):
    kullaniciyi_ayarla(monkeypatch)

    db_ayarla(
        monkeypatch,
        SahteSonuc(tek={"parola_hash": "eski-hash"}),
    )

    monkeypatch.setattr(
        api,
        "parola_dogrula",
        lambda parola, hash_: False,
    )

    yanit = client.patch(
        "/api/users/me",
        json={
            "yeni_parola": "YeniParola123",
            "mevcut_parola": "yanlis",
        },
        headers={"Authorization": "Bearer test"},
    )

    assert yanit.status_code == 403


def test_profil_guncelle_parola_basarili(client, monkeypatch):
    kul = kullanici_satiri()
    kullaniciyi_ayarla(monkeypatch, kul)

    ortak_zaman_ayarla(monkeypatch)

    sahte = db_ayarla(
        monkeypatch,
        SahteSonuc(tek={"parola_hash": "eski-hash"}),
    )

    monkeypatch.setattr(
        api,
        "parola_dogrula",
        lambda parola, hash_: True,
    )
    monkeypatch.setattr(
        api,
        "parola_hashle",
        lambda parola: "yeni-hash",
    )
    monkeypatch.setattr(api, "denetim", lambda *args, **kwargs: None)

    yanit = client.patch(
        "/api/users/me",
        json={
            "yeni_parola": "YeniParola123",
            "mevcut_parola": "EskiParola123",
        },
        headers={"Authorization": "Bearer test"},
    )

    assert yanit.status_code == 200
    assert len(sahte.sorgular) == 4
    assert "parola_hash" in sahte.sorgular[2][0]
    assert "UPDATE oturumlar" in sahte.sorgular[3][0]


def test_profil_guncelle_cakisma(client, monkeypatch):
    kullaniciyi_ayarla(monkeypatch)

    db_ayarla(
        monkeypatch,
        sqlite3.IntegrityError("duplicate"),
    )

    yanit = client.patch(
        "/api/users/me",
        json={"ad_soyad": "Yeni İsim"},
        headers={"Authorization": "Bearer test"},
    )

    assert yanit.status_code == 409


# =========================================================
# Parola sıfırlama isteği
# =========================================================

def test_password_reset_gecersiz_eposta(client):
    yanit = client.post(
        "/api/auth/password-reset",
        json={"eposta": "gecersiz"},
    )

    assert yanit.status_code == 400


def test_password_reset_hesap_yok(client, monkeypatch):
    db_ayarla(
        monkeypatch,
        SahteSonuc(tek=None),
    )

    yanit = client.post(
        "/api/auth/password-reset",
        json={"eposta": "olmayan@example.com"},
    )

    assert yanit.status_code == 202
    assert "hesap varsa" in yanit.json["mesaj"]


def test_password_reset_hesap_var(client, monkeypatch, tmp_path):
    monkeypatch.setattr(
        api.ayarlar,
        "VERI_DIZINI",
        str(tmp_path),
    )

    monkeypatch.setattr(
        api.zaman,
        "simdi",
        lambda: "2026-12-18 10:00:00",
    )
    monkeypatch.setattr(
        api.zaman,
        "iso",
        lambda deger: "2026-12-18 10:00:00",
    )

    db_ayarla(
        monkeypatch,
        SahteSonuc(
            tek={
                "kullanici_id": 1,
                "parola_hash": "abcdefgh123456789012",
            }
        ),
    )

    yanit = client.post(
        "/api/auth/password-reset",
        json={"eposta": "EMRE@example.com"},
    )

    assert yanit.status_code == 202

    posta = tmp_path / "giden_postalar.log"

    assert posta.exists()
    assert "emre@example.com" in posta.read_text(encoding="utf-8")
    assert "Nova Beauty parola sıfırlama" in posta.read_text(encoding="utf-8")


# =========================================================
# Parola sıfırlama onayı
# =========================================================

def test_password_reset_confirm_parola_kisa(client):
    yanit = client.post(
        "/api/auth/password-reset/confirm",
        json={"yeni_parola": "123"},
    )

    assert yanit.status_code == 422


def test_password_reset_confirm_gecersiz_token(client):
    yanit = client.post(
        "/api/auth/password-reset/confirm",
        json={
            "yeni_parola": "YeniParola123",
            "token": "gecersiz-token",
        },
    )

    assert yanit.status_code == 400


def test_password_reset_confirm_kullanici_yok(client, monkeypatch):
    token = api._serializer().dumps(
        {"k": 1, "h": "123456789012"}
    )

    db_ayarla(
        monkeypatch,
        SahteSonuc(tek=None),
    )

    yanit = client.post(
        "/api/auth/password-reset/confirm",
        json={
            "yeni_parola": "YeniParola123",
            "token": token,
        },
    )

    assert yanit.status_code == 400


def test_password_reset_confirm_eski_parola_hashi(client, monkeypatch):
    token = api._serializer().dumps(
        {"k": 1, "h": "yanlis-hash12"}
    )

    db_ayarla(
        monkeypatch,
        SahteSonuc(
            tek={"parola_hash": "abcdefgh123456789012"}
        ),
    )

    yanit = client.post(
        "/api/auth/password-reset/confirm",
        json={
            "yeni_parola": "YeniParola123",
            "token": token,
        },
    )

    assert yanit.status_code == 400


def test_password_reset_confirm_basarili(client, monkeypatch):
    token = api._serializer().dumps(
        {"k": 1, "h": "123456789012"}
    )

    ortak_zaman_ayarla(monkeypatch)

    sahte = db_ayarla(
        monkeypatch,
        SahteSonuc(
            tek={"parola_hash": "abcdefgh123456789012"}
        ),
    )

    monkeypatch.setattr(
        api,
        "parola_hashle",
        lambda parola: "yeni-hash",
    )
    monkeypatch.setattr(api, "denetim", lambda *args, **kwargs: None)

    yanit = client.post(
        "/api/auth/password-reset/confirm",
        json={
            "yeni_parola": "YeniParola123",
            "token": token,
        },
    )

    assert yanit.status_code == 200
    assert "Parolanız güncellendi" in yanit.json["mesaj"]
    assert len(sahte.sorgular) == 3
    assert "UPDATE kullanicilar" in sahte.sorgular[1][0]
    assert "UPDATE oturumlar" in sahte.sorgular[2][0]
