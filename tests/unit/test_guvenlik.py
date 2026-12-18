from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

from flask import Flask, jsonify, g
import pytest

from nova import guvenlik
from nova.guvenlik import (
    parola_hashle,
    parola_dogrula,
    hash_algoritmasi,
    eposta_gecerli,
    telefon_normalle,
)


# --------------------------------------------------
# Parola testleri

def test_parola_hashle():
    parola = "GucluParola123!"

    hash_ = parola_hashle(parola)

    assert hash_ != parola
    assert isinstance(hash_, str)
    assert hash_


def test_parola_hashle_her_seferinde_farkli_hash_uretir():
    parola = "GucluParola123!"

    hash_1 = parola_hashle(parola)
    hash_2 = parola_hashle(parola)

    assert hash_1 != hash_2


def test_parola_dogrula_dogru_parola():
    parola = "GucluParola123!"
    hash_ = parola_hashle(parola)

    assert parola_dogrula(parola, hash_) is True


def test_parola_dogrula_yanlis_parola():
    hash_ = parola_hashle("GucluParola123!")

    assert parola_dogrula("YanlisParola123!", hash_) is False


@pytest.mark.parametrize(
    "hash_",
    ["", "gecersiz-hash", "$2bozuk-hash", "$argon2bozuk-hash"],
)
def test_parola_dogrula_gecersiz_hash(hash_):
    assert parola_dogrula("Test123!", hash_) is False


def test_hash_algoritmasi():
    sonuc = hash_algoritmasi()

    assert sonuc in ("bcrypt", "argon2id", "scrypt")


# --------------------------------------------------
# E-posta testleri

@pytest.mark.parametrize(
    "eposta",
    [
        "test@example.com",
        "kullanici@nova.com",
        "info@novabeauty.com",
    ],
)
def test_eposta_gecerli(eposta):
    assert eposta_gecerli(eposta) is True


@pytest.mark.parametrize(
    "eposta",
    [
        "",
        None,
        "gecersiz",
        "test@",
        "@example.com",
        "test example@example.com",
        "test@example",
    ],
)
def test_eposta_gecersiz(eposta):
    assert eposta_gecerli(eposta) is False


def test_eposta_120_karakter_siniri():
    eposta = "a" * 109 + "@test.com"

    assert len(eposta) == 118
    assert eposta_gecerli(eposta) is True


def test_eposta_120_karakterden_uzun():
    eposta = "a" * 112 + "@test.com"

    assert len(eposta) == 121
    assert eposta_gecerli(eposta) is False


# --------------------------------------------------
# Telefon testleri

@pytest.mark.parametrize(
    ("telefon", "beklenen"),
    [
        ("0532 410 22 11", "05324102211"),
        ("+90 532 410 22 11", "05324102211"),
        ("5324102211", "05324102211"),
        ("05324102211", "05324102211"),
    ],
)
def test_telefon_normalle(telefon, beklenen):
    assert telefon_normalle(telefon) == beklenen


@pytest.mark.parametrize(
    "telefon",
    [
        None,
        "",
        "123456",
        "0532410221",
        "06324102211",
        "abcdefghijk",
    ],
)
def test_telefon_normalle_gecersiz(telefon):
    assert telefon_normalle(telefon) is None

# --------------------------------------------------
# Hız sınırı testleri

def test_hiz_siniri_limit_asildiginda_true():
    anahtar = "test-ip:login"

    with patch.object(guvenlik.ayarlar, "HIZ_SINIRI_ACIK", True):
        with patch.object(guvenlik.time, "time", return_value=1000):
            assert guvenlik.hiz_siniri(anahtar, 2) is False
            assert guvenlik.hiz_siniri(anahtar, 2) is False
            assert guvenlik.hiz_siniri(anahtar, 2) is True

    guvenlik._istekler.pop(anahtar, None)


def test_hiz_siniri_pencere_sonunda_eski_istekleri_temizler():
    anahtar = "test-ip:window"

    with patch.object(guvenlik.ayarlar, "HIZ_SINIRI_ACIK", True):
        with patch.object(guvenlik.time, "time", side_effect=[1000, 1001, 1062]):
            assert guvenlik.hiz_siniri(anahtar, 1, 60) is False
            assert guvenlik.hiz_siniri(anahtar, 1, 60) is True
            assert guvenlik.hiz_siniri(anahtar, 1, 60) is False

    guvenlik._istekler.pop(anahtar, None)


def test_hiz_siniri_devre_disi():
    with patch.object(guvenlik.ayarlar, "HIZ_SINIRI_ACIK", False):
        assert guvenlik.hiz_siniri("test-ip:disabled", 1) is False


# --------------------------------------------------
# Başarısız giriş kilidi testleri

def test_giris_hatasi_kaydet():
    kimlik = "test@example.com"

    with patch.object(guvenlik.time, "time", return_value=1000):
        guvenlik.giris_hatasi_kaydet(kimlik)

    assert 1000 in guvenlik._basarisiz[kimlik]

    guvenlik._basarisiz.pop(kimlik, None)


def test_giris_kilitli_mi_limit_asildiginda():
    kimlik = "test-lock@example.com"

    with patch.object(guvenlik.ayarlar, "HIZ_SINIRI_ACIK", True):
        with patch.object(guvenlik.ayarlar, "GIRIS_KILIT_DK", 15):
            with patch.object(guvenlik.ayarlar, "GIRIS_DENEME_SINIRI", 3):
                with patch.object(guvenlik.time, "time", return_value=1000):
                    for _ in range(3):
                        guvenlik.giris_hatasi_kaydet(kimlik)

                    assert guvenlik.giris_kilitli_mi(kimlik) is True

    guvenlik._basarisiz.pop(kimlik, None)


def test_giris_kilitli_mi_sure_dolunca_kilit_acilir():
    kimlik = "test-expired@example.com"

    guvenlik._basarisiz[kimlik] = [1000]

    with patch.object(guvenlik.ayarlar, "HIZ_SINIRI_ACIK", True):
        with patch.object(guvenlik.ayarlar, "GIRIS_KILIT_DK", 1):
            with patch.object(guvenlik.ayarlar, "GIRIS_DENEME_SINIRI", 1):
                with patch.object(guvenlik.time, "time", return_value=1061):
                    assert guvenlik.giris_kilitli_mi(kimlik) is False

    guvenlik._basarisiz.pop(kimlik, None)


def test_giris_kilitli_mi_devre_disi():
    kimlik = "test-disabled@example.com"

    with patch.object(guvenlik.ayarlar, "HIZ_SINIRI_ACIK", False):
        assert guvenlik.giris_kilitli_mi(kimlik) is False


def test_giris_hatalarini_sil():
    kimlik = "test-clear@example.com"
    guvenlik._basarisiz[kimlik] = [1000, 1001]

    guvenlik.giris_hatalarini_sil(kimlik)

    assert kimlik not in guvenlik._basarisiz


# --------------------------------------------------
# JWT testleri

def test_jwt_uret_ve_coz():
    with patch.object(guvenlik.ayarlar, "gizli_anahtar", return_value="test-gizli-anahtar"):
        token = guvenlik.jwt_uret(1, "admin", 10)
        sonuc = guvenlik.jwt_coz(token)

    assert sonuc is not None
    assert sonuc["sub"] == 1
    assert sonuc["rol"] == "admin"
    assert sonuc["sid"] == 10
    assert "exp" in sonuc


def test_jwt_coz_gecersiz_token():
    with patch.object(guvenlik.ayarlar, "gizli_anahtar", return_value="test-gizli-anahtar"):
        assert guvenlik.jwt_coz("gecersiz-token") is None


def test_jwt_coz_imzasi_degistirilmis_token():
    with patch.object(guvenlik.ayarlar, "gizli_anahtar", return_value="test-gizli-anahtar"):
        token = guvenlik.jwt_uret(1, "admin", 10)

        parcalar = token.split(".")
        parcalar[2] = "bozuk-imza"

        assert guvenlik.jwt_coz(".".join(parcalar)) is None


def test_jwt_coz_suresi_dolmus_token():
    with patch.object(guvenlik.ayarlar, "gizli_anahtar", return_value="test-gizli-anahtar"):
        with patch.object(guvenlik.time, "time", return_value=1000):
            token = guvenlik.jwt_uret(1, "admin", 10, omur_dk=1)

        with patch.object(guvenlik.time, "time", return_value=1061):
            assert guvenlik.jwt_coz(token) is None


def test_token_ozeti():
    token = "test-token"

    ozet = guvenlik.token_ozeti(token)

    assert isinstance(ozet, str)
    assert len(ozet) == 64
    assert ozet == guvenlik.token_ozeti(token)


def test_token_ozeti_farkli_tokenlar():
    assert guvenlik.token_ozeti("token-1") != guvenlik.token_ozeti("token-2")

# --------------------------------------------------
# Oturum geçerliliği testleri

def test_oturum_gecerli_mi_aktif_oturum():
    simdi = datetime(2026, 12, 18, 12, 0, 0)

    oturum = {
        "iptal_tarihi": None,
        "sona_erme_zamani": "2026-12-19 12:00:00",
        "son_etkinlik_zamani": "2026-12-18 11:45:00",
    }

    assert guvenlik.oturum_gecerli_mi(oturum, simdi) is True


def test_oturum_gecerli_mi_iptal_edilmis_oturum():
    simdi = datetime(2026, 12, 18, 12, 0, 0)

    oturum = {
        "iptal_tarihi": "2026-12-18 11:00:00",
        "sona_erme_zamani": "2026-12-19 12:00:00",
        "son_etkinlik_zamani": "2026-12-18 11:45:00",
    }

    assert guvenlik.oturum_gecerli_mi(oturum, simdi) is False


def test_oturum_gecerli_mi_suresi_dolmus_oturum():
    simdi = datetime(2026, 12, 18, 12, 0, 0)

    oturum = {
        "iptal_tarihi": None,
        "sona_erme_zamani": "2026-12-18 11:00:00",
        "son_etkinlik_zamani": "2026-12-18 11:45:00",
    }

    assert guvenlik.oturum_gecerli_mi(oturum, simdi) is False


def test_oturum_gecerli_mi_hareketsizlik_suresi_asildi():
    simdi = datetime(2026, 12, 18, 12, 0, 0)

    oturum = {
        "iptal_tarihi": None,
        "sona_erme_zamani": "2026-12-19 12:00:00",
        "son_etkinlik_zamani": "2026-12-18 11:20:00",
    }

    assert guvenlik.oturum_gecerli_mi(oturum, simdi) is False


def test_oturum_gecerli_mi_oturum_bulunamadi():
    simdi = datetime(2026, 12, 18, 12, 0, 0)

    assert guvenlik.oturum_gecerli_mi(None, simdi) is False


def test_oturum_gecerli_mi_30_dakika_sinirinda():
    simdi = datetime(2026, 12, 18, 12, 0, 0)

    oturum = {
        "iptal_tarihi": None,
        "sona_erme_zamani": "2026-12-19 12:00:00",
        "son_etkinlik_zamani": "2026-12-18 11:30:00",
    }

    assert guvenlik.oturum_gecerli_mi(oturum, simdi) is True


def test_sinirli_limit_asildiginda_429_dondurur():
    app = Flask(__name__)

    @app.get("/test-korumali")
    @guvenlik.sinirli(limit=1, pencere_sn=60)
    def korumali():
        return jsonify({"basarili": True})

    anahtar = "127.0.0.1:korumali"

    try:
        with patch.object(guvenlik.ayarlar, "HIZ_SINIRI_ACIK", True):
            istemci = app.test_client()

            ilk_yanit = istemci.get("/test-korumali")
            ikinci_yanit = istemci.get("/test-korumali")

        assert ilk_yanit.status_code == 200
        assert ikinci_yanit.status_code == 429
    finally:
        guvenlik._istekler.pop(anahtar, None)


def test_giris_gerekli_oturum_yoksa_401_dondurur():
    app = Flask(__name__)

    @app.get("/test-giris")
    @guvenlik.giris_gerekli
    def korumali():
        return jsonify({"basarili": True})

    with app.test_client() as istemci:
        with patch.object(guvenlik, "mevcut_kullanici", return_value=None):
            yanit = istemci.get("/test-giris")

    assert yanit.status_code == 401
    assert yanit.json is not None


def test_giris_gerekli_oturum_varsa_istege_izin_verir():
    app = Flask(__name__)

    @app.get("/test-giris")
    @guvenlik.giris_gerekli
    def korumali():
        return jsonify({"basarili": True})

    kullanici = {
        "kullanici_id": 1,
        "ad_soyad": "Test Kullanıcısı",
        "rol": "musteri",
    }

    with app.test_client() as istemci:
        with patch.object(guvenlik, "mevcut_kullanici", return_value=kullanici):
            yanit = istemci.get("/test-giris")

    assert yanit.status_code == 200
    assert yanit.json["basarili"] is True


def test_rol_gerekli_oturum_yoksa_401_dondurur():
    app = Flask(__name__)

    @app.get("/test-admin")
    @guvenlik.rol_gerekli("admin")
    def admin_paneli():
        return jsonify({"basarili": True})

    with app.test_client() as istemci:
        with patch.object(guvenlik, "mevcut_kullanici", return_value=None):
            yanit = istemci.get("/test-admin")

    assert yanit.status_code == 401



def test_rol_gerekli_yetkisiz_rol_403_dondurur():
    app = Flask(__name__)

    @app.get("/test-admin")
    @guvenlik.rol_gerekli("admin")
    def admin_paneli():
        return jsonify({"basarili": True})

    kullanici = {
        "kullanici_id": 2,
        "rol": "musteri",
    }

    with app.test_client() as istemci:
        with patch.object(
            guvenlik,
            "mevcut_kullanici",
            side_effect=lambda: setattr(
                g, "kullanici", kullanici
            ) or kullanici
        ):
            yanit = istemci.get("/test-admin")

    assert yanit.status_code == 403

def test_rol_gerekli_yetkili_rol_200_dondurur():
    app = Flask(__name__)

    @app.get("/test-admin")
    @guvenlik.rol_gerekli("admin")
    def admin_paneli():
        return jsonify({"basarili": True})

    kullanici = {
        "kullanici_id": 1,
        "rol": "admin",
    }

    with app.test_client() as istemci:
        with patch.object(
            guvenlik,
            "mevcut_kullanici",
            side_effect=lambda: setattr(
                g, "kullanici", kullanici
            ) or kullanici
        ):
            yanit = istemci.get("/test-admin")

    assert yanit.status_code == 200
    assert yanit.json["basarili"] is True

# --------------------------------------------------
# Mevcut kullanıcı test yardımcıları

def _istek_baglamini_olustur(authorization=None):
    app = Flask(__name__)

    headers = {}
    if authorization is not None:
        headers["Authorization"] = authorization

    return app.test_request_context("/", headers=headers)


def _sahte_oturum():
    return {
        "oturum_id": 10,
        "kullanici_id": 1,
        "iptal_tarihi": None,
        "sona_erme_zamani": "2026-12-19 12:00:00",
        "son_etkinlik_zamani": "2026-12-18 11:59:00",
    }


# --------------------------------------------------
# Mevcut kullanıcı testleri

def test_mevcut_kullanici_authorization_basligi_yoksa_none_dondurur():
    with _istek_baglamini_olustur():
        assert guvenlik.mevcut_kullanici() is None


def test_mevcut_kullanici_bearer_basligi_yoksa_none_dondurur():
    with _istek_baglamini_olustur("Basic test-token"):
        assert guvenlik.mevcut_kullanici() is None


def test_mevcut_kullanici_gecersiz_jwt_ise_none_dondurur():
    with _istek_baglamini_olustur("Bearer gecersiz-token"):
        with patch.object(guvenlik, "jwt_coz", return_value=None):
            assert guvenlik.mevcut_kullanici() is None


def test_mevcut_kullanici_oturum_bulunamazsa_none_dondurur():
    con = MagicMock()
    con.execute.return_value.fetchone.return_value = None

    with _istek_baglamini_olustur("Bearer test-token"):
        with patch.object(
            guvenlik, "jwt_coz",
            return_value={"sub": 1, "sid": 10}
        ):
            with patch.object(guvenlik, "db", return_value=con):
                with patch.object(
                    guvenlik.zaman,
                    "simdi",
                    return_value=datetime(2026, 12, 18, 12, 0)
                ):
                    assert guvenlik.mevcut_kullanici() is None


def test_mevcut_kullanici_gecersiz_oturumda_none_dondurur():
    con = MagicMock()
    con.execute.return_value.fetchone.return_value = _sahte_oturum()

    with _istek_baglamini_olustur("Bearer test-token"):
        with patch.object(
            guvenlik, "jwt_coz",
            return_value={"sub": 1, "sid": 10}
        ):
            with patch.object(guvenlik, "db", return_value=con):
                with patch.object(
                    guvenlik.zaman,
                    "simdi",
                    return_value=datetime(2026, 12, 18, 12, 0)
                ):
                    with patch.object(
                        guvenlik,
                        "oturum_gecerli_mi",
                        return_value=False
                    ):
                        assert guvenlik.mevcut_kullanici() is None


def test_mevcut_kullanici_kullanici_id_eslesmezse_none_dondurur():
    con = MagicMock()
    con.execute.return_value.fetchone.return_value = _sahte_oturum()

    with _istek_baglamini_olustur("Bearer test-token"):
        with patch.object(
            guvenlik, "jwt_coz",
            return_value={"sub": 99, "sid": 10}
        ):
            with patch.object(guvenlik, "db", return_value=con):
                with patch.object(
                    guvenlik.zaman,
                    "simdi",
                    return_value=datetime(2026, 12, 18, 12, 0)
                ):
                    with patch.object(
                        guvenlik,
                        "oturum_gecerli_mi",
                        return_value=True
                    ):
                        assert guvenlik.mevcut_kullanici() is None


def test_mevcut_kullanici_veritabaninda_yoksa_none_dondurur():
    con = MagicMock()
    con.execute.return_value.fetchone.return_value = _sahte_oturum()

    with _istek_baglamini_olustur("Bearer test-token"):
        with patch.object(
            guvenlik, "jwt_coz",
            return_value={"sub": 1, "sid": 10}
        ):
            with patch.object(guvenlik, "db", return_value=con):
                with patch.object(
                    guvenlik.zaman,
                    "simdi",
                    return_value=datetime(2026, 12, 18, 12, 0)
                ):
                    with patch.object(
                        guvenlik,
                        "oturum_gecerli_mi",
                        return_value=True
                    ):
                        with patch.object(
                            guvenlik,
                            "_kullanici_satiri",
                            return_value=None
                        ):
                            assert guvenlik.mevcut_kullanici() is None


def test_mevcut_kullanici_pasif_kullanicida_none_dondurur():
    con = MagicMock()
    con.execute.return_value.fetchone.return_value = _sahte_oturum()

    kullanici = {
        "kullanici_id": 1,
        "ad_soyad": "Test Kullanıcısı",
        "aktif_mi": 0,
        "rol": "musteri",
    }

    with _istek_baglamini_olustur("Bearer test-token"):
        with patch.object(
            guvenlik, "jwt_coz",
            return_value={"sub": 1, "sid": 10}
        ):
            with patch.object(guvenlik, "db", return_value=con):
                with patch.object(
                    guvenlik.zaman,
                    "simdi",
                    return_value=datetime(2026, 12, 18, 12, 0)
                ):
                    with patch.object(
                        guvenlik,
                        "oturum_gecerli_mi",
                        return_value=True
                    ):
                        with patch.object(
                            guvenlik,
                            "_kullanici_satiri",
                            return_value=kullanici
                        ):
                            assert guvenlik.mevcut_kullanici() is None


def test_mevcut_kullanici_gecerli_oturumda_kullaniciyi_dondurur():
    con = MagicMock()
    con.execute.return_value.fetchone.return_value = _sahte_oturum()

    kullanici = {
        "kullanici_id": 1,
        "ad_soyad": "Test Kullanıcısı",
        "aktif_mi": 1,
        "rol": "musteri",
    }

    simdi = datetime(2026, 12, 18, 12, 0)

    with _istek_baglamini_olustur("Bearer test-token"):
        with patch.object(
            guvenlik, "jwt_coz",
            return_value={"sub": 1, "sid": 10}
        ):
            with patch.object(guvenlik, "db", return_value=con):
                with patch.object(
                    guvenlik.zaman, "simdi", return_value=simdi
                ):
                    with patch.object(
                        guvenlik,
                        "oturum_gecerli_mi",
                        return_value=True
                    ):
                        with patch.object(
                            guvenlik,
                            "_kullanici_satiri",
                            return_value=kullanici
                        ):
                            with patch.object(
                                guvenlik.zaman,
                                "ayristir_iso",
                                return_value=simdi - timedelta(seconds=10)
                            ):
                                sonuc = guvenlik.mevcut_kullanici()

        assert sonuc["kullanici_id"] == 1
        assert sonuc["rol"] == "musteri"
        assert sonuc["oturum_id"] == 10
        assert g.kullanici == sonuc

def test_mevcut_kullanici_30_saniye_gecince_etkinlik_zamanini_gunceller():
    con = MagicMock()
    con.execute.return_value.fetchone.return_value = _sahte_oturum()

    kullanici = {
        "kullanici_id": 1,
        "aktif_mi": 1,
        "rol": "musteri",
    }

    simdi = datetime(2026, 12, 18, 12, 0)

    with _istek_baglamini_olustur("Bearer test-token"):
        with patch.object(
            guvenlik, "jwt_coz",
            return_value={"sub": 1, "sid": 10}
        ):
            with patch.object(guvenlik, "db", return_value=con):
                with patch.object(
                    guvenlik.zaman, "simdi", return_value=simdi
                ):
                    with patch.object(
                        guvenlik,
                        "oturum_gecerli_mi",
                        return_value=True
                    ):
                        with patch.object(
                            guvenlik,
                            "_kullanici_satiri",
                            return_value=kullanici
                        ):
                            with patch.object(
                                guvenlik.zaman,
                                "ayristir_iso",
                                return_value=simdi - timedelta(seconds=60)
                            ):
                                guvenlik.mevcut_kullanici()

    assert con.execute.call_count == 2

    guncelleme = con.execute.call_args_list[1]
    assert "UPDATE oturumlar" in guncelleme.args[0]