from datetime import datetime, timedelta
from unittest.mock import MagicMock, call, patch

import pytest

from nova import isler


# --------------------------------------------------
# 1. HATIRLATMA TARAMASI
# --------------------------------------------------

def test_hatirlatmalari_tara_hatirlatma_gonderir():
    simdi = datetime(2026, 12, 18, 10, 0)

    con = MagicMock()

    aday = {"randevu_id": 1}

    randevu = {
        "randevu_id": 1,
        "durum": "Onaylandi",
        "randevu_tarihi": "2026-12-19",
        "baslangic_saati": "10:00",
        "olusturma_tarihi": "2026-12-17 10:00",
    }

    con.execute.return_value.fetchall.return_value = [aday]
    con.execute.return_value.fetchone.return_value = randevu

    with patch.object(isler, "islem"), \
         patch.object(isler.bildirim, "ekle") as bildirim_ekle, \
         patch.object(isler.zaman, "ayristir_zaman", side_effect=[
             datetime(2026, 12, 19, 10, 0),
             datetime(2026, 12, 17, 10, 0),
         ]):

        sonuc = isler.hatirlatmalari_tara(con, simdi)

    assert sonuc == 1

    bildirim_ekle.assert_called_once_with(
        con, 1, "Hatirlatma_24sa"
    )

    con.execute.assert_any_call(
        "UPDATE randevular SET durum='HatirlatmaGonderildi' WHERE randevu_id=?",
        (1,)
    )


def test_hatirlatmalari_tara_aday_yoksa_sifir_dondurur():
    con = MagicMock()
    con.execute.return_value.fetchall.return_value = []

    sonuc = isler.hatirlatmalari_tara(
        con, datetime(2026, 12, 18, 10, 0)
    )

    assert sonuc == 0


def test_hatirlatmalari_tara_durumu_degisen_randevuyu_atlar():
    con = MagicMock()

    con.execute.return_value.fetchall.return_value = [
        {"randevu_id": 1}
    ]

    con.execute.return_value.fetchone.return_value = {
        "randevu_id": 1,
        "durum": "Iptal",
    }

    with patch.object(isler, "islem"), \
         patch.object(isler.bildirim, "ekle") as bildirim_ekle:

        sonuc = isler.hatirlatmalari_tara(
            con, datetime(2026, 12, 18, 10, 0)
        )

    assert sonuc == 0
    bildirim_ekle.assert_not_called()


def test_hatirlatmalari_tara_zaman_araliginda_olmayan_randevuyu_atlar():
    simdi = datetime(2026, 12, 18, 10, 0)

    con = MagicMock()
    con.execute.return_value.fetchall.return_value = [
        {"randevu_id": 1}
    ]

    con.execute.return_value.fetchone.return_value = {
        "randevu_id": 1,
        "durum": "Onaylandi",
        "randevu_tarihi": "2026-12-18",
        "baslangic_saati": "09:00",
        "olusturma_tarihi": "2026-12-17 10:00",
    }

    with patch.object(isler, "islem"), \
         patch.object(isler.bildirim, "ekle") as bildirim_ekle, \
         patch.object(isler.zaman, "ayristir_zaman", return_value=datetime(2026, 12, 18, 9, 0)):

        sonuc = isler.hatirlatmalari_tara(con, simdi)

    assert sonuc == 0
    bildirim_ekle.assert_not_called()


def test_hatirlatmalari_tara_yakin_zamanda_olusturulan_randevuyu_atlar():
    simdi = datetime(2026, 12, 18, 10, 0)

    con = MagicMock()
    con.execute.return_value.fetchall.return_value = [
        {"randevu_id": 1}
    ]

    con.execute.return_value.fetchone.return_value = {
        "randevu_id": 1,
        "durum": "Onaylandi",
        "randevu_tarihi": "2026-12-19",
        "baslangic_saati": "10:00",
        "olusturma_tarihi": "2026-12-18 20:00",
    }

    with patch.object(isler, "islem"), \
         patch.object(isler.bildirim, "ekle") as bildirim_ekle, \
         patch.object(isler.zaman, "ayristir_zaman", side_effect=[
             datetime(2026, 12, 19, 10, 0),
             datetime(2026, 12, 18, 20, 0),
         ]):

        sonuc = isler.hatirlatmalari_tara(con, simdi)

    assert sonuc == 0
    bildirim_ekle.assert_not_called()


# --------------------------------------------------
# 2. KAMPANYALARI PASİFE ALMA
# --------------------------------------------------

def test_kampanyalari_pasife_al_guncellenen_satir_sayisini_dondurur():
    con = MagicMock()
    con.execute.return_value.rowcount = 3

    sonuc = isler.kampanyalari_pasife_al(
        con, datetime(2026, 12, 18, 10, 0)
    )

    assert sonuc == 3


def test_kampanyalari_pasife_al_guncellenecek_kampanya_yoksa_sifir_dondurur():
    con = MagicMock()
    con.execute.return_value.rowcount = 0

    sonuc = isler.kampanyalari_pasife_al(
        con, datetime(2026, 12, 18, 10, 0)
    )

    assert sonuc == 0


# --------------------------------------------------
# 3. ESKİ HESAPLARI ANONİMLEŞTİRME
# --------------------------------------------------

def test_eski_hesaplari_anonimlestir_adaylari_anonimlestirir():
    con = MagicMock()

    con.execute.return_value.fetchall.return_value = [
        {"kullanici_id": 10},
        {"kullanici_id": 20},
    ]

    with patch.object(isler, "islem"):
        sonuc = isler.eski_hesaplari_anonimlestir(
            con, datetime(2026, 12, 18, 10, 0)
        )

    assert sonuc == 2

    con.execute.assert_any_call(
        "UPDATE randevular SET musteri_notu=NULL WHERE musteri_id=?",
        (10,)
    )

    con.execute.assert_any_call(
        "UPDATE randevular SET musteri_notu=NULL WHERE musteri_id=?",
        (20,)
    )


def test_eski_hesaplari_anonimlestir_aday_yoksa_sifir_dondurur():
    con = MagicMock()
    con.execute.return_value.fetchall.return_value = []

    sonuc = isler.eski_hesaplari_anonimlestir(
        con, datetime(2026, 12, 18, 10, 0)
    )

    assert sonuc == 0


# --------------------------------------------------
# 4. GÜNLÜK İŞLER
# --------------------------------------------------

def test_gunluk_isler_iki_islemi_de_cagirir():
    con = MagicMock()
    simdi = datetime(2026, 12, 18, 10, 0)

    with patch.object(
        isler, "kampanyalari_pasife_al", return_value=3
    ) as kampanya, patch.object(
        isler, "eski_hesaplari_anonimlestir", return_value=2
    ) as anonimlestirme:

        sonuc = isler.gunluk_isler(con, simdi)

    assert sonuc == {
        "pasife_alinan_kampanya": 3,
        "anonimlestirilen_hesap": 2,
    }

    kampanya.assert_called_once_with(con, simdi)
    anonimlestirme.assert_called_once_with(con, simdi)


# --------------------------------------------------
# 5. DÖNGÜ ADIMI
# --------------------------------------------------

def test_dongu_adimi_gun_degisince_gunluk_isleri_cagirir():
    con = MagicMock()
    simdi = datetime(2026, 12, 18, 10, 0)
    son_gun = datetime(2026, 12, 17).date()

    with patch.object(isler, "hatirlatmalari_tara") as hatirlatma, \
         patch.object(isler.bildirim, "kuyrugu_isle") as kuyruk, \
         patch.object(isler, "gunluk_isler") as gunluk:

        sonuc = isler.dongu_adimi(con, simdi, son_gun)

    assert sonuc == simdi.date()

    hatirlatma.assert_called_once_with(con, simdi)
    kuyruk.assert_called_once_with(con, simdi)
    gunluk.assert_called_once_with(con, simdi)


def test_dongu_adimi_ayni_gunde_gunluk_isleri_cagirmaz():
    con = MagicMock()
    simdi = datetime(2026, 12, 18, 10, 0)
    son_gun = simdi.date()

    with patch.object(isler, "hatirlatmalari_tara") as hatirlatma, \
         patch.object(isler.bildirim, "kuyrugu_isle") as kuyruk, \
         patch.object(isler, "gunluk_isler") as gunluk:

        sonuc = isler.dongu_adimi(con, simdi, son_gun)

    assert sonuc == simdi.date()

    hatirlatma.assert_called_once_with(con, simdi)
    kuyruk.assert_called_once_with(con, simdi)
    gunluk.assert_not_called()


# --------------------------------------------------
# 6. ARKA PLAN İŞ PARÇACIĞI
# --------------------------------------------------

def test_baslat_is_parcacigi_baslatir():
    eski_durum = isler._basladi
    isler._basladi = False

    try:
        with patch.object(isler.threading, "Thread") as thread:
            isler.baslat(aralik_sn=10)

        thread.assert_called_once()

        args, kwargs = thread.call_args

        assert kwargs["name"] == "nova-isler"
        assert kwargs["daemon"] is True

        thread.return_value.start.assert_called_once()

        assert isler._basladi is True

    finally:
        isler._basladi = eski_durum


def test_baslat_ikinci_kez_cagirildiginda_yeni_thread_olusturmaz():
    eski_durum = isler._basladi
    isler._basladi = True

    try:
        with patch.object(isler.threading, "Thread") as thread:
            isler.baslat()

        thread.assert_not_called()

    finally:
        isler._basladi = eski_durum


# --------------------------------------------------
# 7. ARKA PLAN DÖNGÜSÜNÜN İÇERİĞİ
# --------------------------------------------------

def test_baslat_dongu_basarili_calismada_baglantiyi_kapatir():
    class DonguDurdur(Exception):
        pass

    eski_durum = isler._basladi
    isler._basladi = False

    con = MagicMock()

    try:
        with patch.object(isler.threading, "Thread") as thread, \
             patch.object(isler, "baglan", return_value=con), \
             patch.object(isler.zaman, "simdi", return_value=datetime(2026, 12, 18, 10, 0)), \
             patch.object(isler, "dongu_adimi", return_value=datetime(2026, 12, 18).date()) as adim, \
             patch.object(isler.time, "sleep", side_effect=DonguDurdur):

            isler.baslat(aralik_sn=10)

            dongu = thread.call_args.kwargs["target"]

            with pytest.raises(DonguDurdur):
                dongu()

        adim.assert_called_once()
        con.close.assert_called_once()

    finally:
        isler._basladi = eski_durum


def test_baslat_dongu_hatada_log_yazar_ve_devam_eder():
    class DonguDurdur(Exception):
        pass

    eski_durum = isler._basladi
    isler._basladi = False

    con = MagicMock()

    try:
        with patch.object(isler.threading, "Thread") as thread, \
             patch.object(isler, "baglan", return_value=con), \
             patch.object(isler.zaman, "simdi", return_value=datetime(2026, 12, 18, 10, 0)), \
             patch.object(isler, "dongu_adimi", side_effect=RuntimeError("test hatasi")), \
             patch.object(isler.log, "exception") as log_exception, \
             patch.object(isler.time, "sleep", side_effect=DonguDurdur):

            isler.baslat(aralik_sn=10)

            dongu = thread.call_args.kwargs["target"]

            with pytest.raises(DonguDurdur):
                dongu()

        con.close.assert_called_once()
        log_exception.assert_called_once_with("arka plan işi hatası")

    finally:
        isler._basladi = eski_durum
