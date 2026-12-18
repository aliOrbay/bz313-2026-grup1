import pytest

from nova.hatalar import (
    IsKurali,
    Cakisma,
    Yasak,
    Bulunamadi,
    Yetkisiz,
    hata_json,
)


def test_is_kurali_varsayilan_degerler():
    hata = IsKurali("Geçersiz işlem")

    assert hata.mesaj == "Geçersiz işlem"
    assert hata.kod == 422
    assert hata.kod_adi == "VALIDATION_ERROR"
    assert hata.ayrinti == []


def test_is_kurali_json_formati():
    hata = IsKurali(
        "Geçersiz tarih",
        ayrinti=["Tarih alanı zorunludur."],
    )

    assert hata.json() == {
        "error": {
            "code": "VALIDATION_ERROR",
            "message": "Geçersiz tarih",
            "details": ["Tarih alanı zorunludur."],
        }
    }


@pytest.mark.parametrize(
    ("sinif", "beklenen_kod"),
    [
        (Cakisma, 409),
        (Yasak, 403),
        (Bulunamadi, 404),
        (Yetkisiz, 401),
    ],
)
def test_hata_alt_siniflari(sinif, beklenen_kod):
    hata = sinif("Test hatası")

    assert hata.kod == beklenen_kod


def test_hata_json_basarili():
    sonuc = hata_json(404, "Kayıt bulunamadı.")

    assert sonuc == {
        "error": {
            "code": "NOT_FOUND",
            "message": "Kayıt bulunamadı.",
            "details": [],
        }
    }


def test_hata_json_bilinmeyen_kod():
    sonuc = hata_json(418, "Bilinmeyen hata")

    assert sonuc["error"]["code"] == "ERROR"


def test_is_kurali_ozel_http_kodu():
    hata = IsKurali("Geçersiz istek", kod=400)

    assert hata.kod == 400
    assert hata.kod_adi == "BAD_REQUEST"
