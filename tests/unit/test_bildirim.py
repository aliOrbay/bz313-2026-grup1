
import pytest
from unittest.mock import patch

from nova import bildirim
from datetime import datetime
from unittest.mock import MagicMock, patch

# --------------------------------------------------
# 1. SMS GÖNDERİMİ
# --------------------------------------------------

def test_sms_gonder_servis_hatasi_yukseltir():
    with patch.dict("os.environ", {"NOVA_SMS_FAIL": "1"}):
        with pytest.raises(bildirim.SaglayiciHatasi):
            bildirim.sms_gonder("05551234567", "Test mesajı")


def test_sms_gonder_mesaji_dosyaya_yazar(tmp_path):
    with patch.dict("os.environ", {}, clear=True), \
         patch.object(bildirim.ayarlar, "VERI_DIZINI", str(tmp_path)), \
         patch.object(bildirim.zaman, "simdi"), \
         patch.object(bildirim.zaman, "iso", return_value="2026-12-18 10:00:00"):

        bildirim.sms_gonder("05551234567", "Test mesajı")

    dosya = tmp_path / "sms_gonderilenler.log"

    assert dosya.exists()
    assert "05551234567" in dosya.read_text(encoding="utf-8")
    assert "Test mesajı" in dosya.read_text(encoding="utf-8")


# --------------------------------------------------
# 2. HARİTA BAĞLANTISI
# --------------------------------------------------

def test_harita_baglantisi_dogru_url_dondurur():
    with patch.object(
        bildirim.ayarlar,
        "SALON",
        {"enlem": 39.9255, "boylam": 32.8663}
    ):
        sonuc = bildirim.harita_baglantisi()

    assert sonuc == (
        "https://www.google.com/maps/search/?api=1&query=39.9255,32.8663"
    )


# --------------------------------------------------
# 3. MESAJ OLUŞTURMA
# --------------------------------------------------

@pytest.fixture
def ornek_randevu():
    return {
        "hizmet_adlari": "Cilt Bakımı",
        "randevu_tarihi": "2026-12-21",
        "baslangic_saati": "09:00",
        "uzman_ad": "Ayşe Yılmaz",
        "referans_kodu": "NB-2026-1234",
        "musteri_telefon": "05551234567",
    }


def test_mesaj_olustur_onay_mesaji(ornek_randevu):
    with patch.object(bildirim, "harita_baglantisi", return_value="HARITA_URL"):
        sonuc = bildirim.mesaj_olustur("Onay", ornek_randevu)

    assert "Randevunuz onaylandı" in sonuc
    assert "Cilt Bakımı" in sonuc
    assert "Ayşe Yılmaz" in sonuc
    assert "NB-2026-1234" in sonuc
    assert "HARITA_URL" in sonuc


def test_mesaj_olustur_hatirlatma_mesaji(ornek_randevu):
    with patch.object(bildirim, "harita_baglantisi", return_value="HARITA_URL"):
        sonuc = bildirim.mesaj_olustur("Hatirlatma_24sa", ornek_randevu)

    assert "24 saat kaldı" in sonuc
    assert bildirim.ayarlar.SALON["telefon"] in sonuc
    assert "HARITA_URL" in sonuc


def test_mesaj_olustur_iptal_mesaji(ornek_randevu):
    sonuc = bildirim.mesaj_olustur("Iptal", ornek_randevu)

    assert "Randevunuz iptal edildi" in sonuc
    assert "NB-2026-1234" in sonuc


def test_mesaj_olustur_bilinmeyen_turde_hata_verir(ornek_randevu):
    with pytest.raises(ValueError):
        bildirim.mesaj_olustur("Bilinmeyen", ornek_randevu)


# --------------------------------------------------
# 4. BİLDİRİM KUYRUĞUNA EKLEME
# --------------------------------------------------

def test_ekle_bildirimi_veritabanina_kaydeder(ornek_randevu):
    from nova import randevu_motoru

    con = MagicMock()

    with patch.object(
        randevu_motoru,
        "randevu_ozeti",
        return_value=ornek_randevu
    ), patch.object(
        bildirim,
        "mesaj_olustur",
        return_value="Test bildirimi"
    ), patch.object(
        bildirim.zaman,
        "simdi",
        return_value=datetime(2026, 12, 18, 10, 0)
    ), patch.object(
        bildirim.zaman,
        "iso",
        return_value="2026-12-18 10:00:00"
    ):
        bildirim.ekle(con, 15, "Onay")

    con.execute.assert_called_once()

    sql, parametreler = con.execute.call_args.args

    assert "INSERT INTO bildirim_kuyrugu" in sql
    assert parametreler == (
        15,
        "Onay",
        "05551234567",
        "Test bildirimi",
        "2026-12-18 10:00:00",
    )


# --------------------------------------------------
# 5. BİLDİRİM KUYRUĞUNU İŞLEME
# --------------------------------------------------

def test_kuyrugu_isle_bos_kuyrukta_sifir_dondurur():
    con = MagicMock()
    con.execute.return_value.fetchall.return_value = []

    sonuc = bildirim.kuyrugu_isle(
        con,
        simdi=datetime(2026, 12, 18, 10, 0)
    )

    assert sonuc == 0
    con.execute.assert_called_once()


def test_kuyrugu_isle_basarili_gonderimi_gunceller():
    con = MagicMock()
    con.execute.return_value.fetchall.return_value = [
        {
            "bildirim_id": 1,
            "alici_telefon": "05551234567",
            "mesaj": "Test mesajı",
            "deneme_sayisi": 0,
        }
    ]

    simdi = datetime(2026, 12, 18, 10, 0)

    with patch.object(bildirim, "sms_gonder") as sms:
        sonuc = bildirim.kuyrugu_isle(con, simdi=simdi)

    assert sonuc == 1
    sms.assert_called_once_with("05551234567", "Test mesajı")

    guncelleme = con.execute.call_args_list[1]
    sql, parametreler = guncelleme.args

    assert "durum='Gonderildi'" in sql
    assert parametreler == (
        1,
        "2026-12-18 10:00:00",
        1,
    )


def test_kuyrugu_isle_gonderim_hatasinda_yeniden_dener():
    con = MagicMock()
    con.execute.return_value.fetchall.return_value = [
        {
            "bildirim_id": 2,
            "alici_telefon": "05551234567",
            "mesaj": "Test mesajı",
            "deneme_sayisi": 0,
        }
    ]

    simdi = datetime(2026, 12, 18, 10, 0)

    with patch.object(
        bildirim,
        "sms_gonder",
        side_effect=bildirim.SaglayiciHatasi("Servis hatası")
    ), patch.object(
        bildirim.ayarlar,
        "BILDIRIM_MAKS_DENEME",
        3
    ), patch.object(
        bildirim.ayarlar,
        "BILDIRIM_ARALIK_DK",
        5
    ):
        sonuc = bildirim.kuyrugu_isle(con, simdi=simdi)

    assert sonuc == 0

    sql, parametreler = con.execute.call_args.args

    assert "durum=?" in sql
    assert parametreler == (
        "Bekliyor",
        1,
        "2026-12-18 10:05:00",
        "Servis hatası",
        2,
    )


def test_kuyrugu_isle_ucuncu_basarisizlikta_basarisiz_yapar():
    con = MagicMock()
    con.execute.return_value.fetchall.return_value = [
        {
            "bildirim_id": 3,
            "alici_telefon": "05551234567",
            "mesaj": "Test mesajı",
            "deneme_sayisi": 2,
        }
    ]

    with patch.object(
        bildirim,
        "sms_gonder",
        side_effect=bildirim.SaglayiciHatasi("Servis kapalı")
    ), patch.object(
        bildirim.ayarlar,
        "BILDIRIM_MAKS_DENEME",
        3
    ):
        sonuc = bildirim.kuyrugu_isle(
            con,
            simdi=datetime(2026, 12, 18, 10, 0)
        )

    assert sonuc == 0

    sql, parametreler = con.execute.call_args.args

    assert "durum=?" in sql
    assert parametreler == (
        "Basarisiz",
        3,
        None,
        "Servis kapalı",
        3,
    )


def test_kuyrugu_isle_limit_parametresini_sorguya_gonderir():
    con = MagicMock()
    con.execute.return_value.fetchall.return_value = []

    bildirim.kuyrugu_isle(
        con,
        simdi=datetime(2026, 12, 18, 10, 0),
        limit=10
    )

    sql, parametreler = con.execute.call_args.args

    assert "LIMIT ?" in sql
    assert parametreler[1] == 10


# --------------------------------------------------
# 6. ARKA PLANDA BİLDİRİM İŞLEME
# --------------------------------------------------

def test_arka_planda_tetikle_senkron_modda_kuyrugu_isler():
    con = MagicMock()

    with patch.dict("os.environ", {"NOVA_SENKRON": "1"}), \
         patch.object(bildirim, "baglan", return_value=con) as baglan, \
         patch.object(bildirim, "kuyrugu_isle") as kuyruk:

        bildirim.arka_planda_tetikle()

    baglan.assert_called_once()
    kuyruk.assert_called_once_with(con)
    con.close.assert_called_once()


def test_arka_planda_tetikle_senkron_hatada_baglantiyi_kapatir():
    con = MagicMock()

    with patch.dict("os.environ", {"NOVA_SENKRON": "1"}), \
         patch.object(bildirim, "baglan", return_value=con), \
         patch.object(
             bildirim,
             "kuyrugu_isle",
             side_effect=RuntimeError("Test hatası")
         ):

        bildirim.arka_planda_tetikle()

    con.close.assert_called_once()


def test_arka_planda_tetikle_asenkron_is_parcacigi_baslatir():
    with patch.dict("os.environ", {}, clear=True), \
         patch.object(bildirim.threading, "Thread") as thread:

        bildirim.arka_planda_tetikle()

    thread.assert_called_once()

    kwargs = thread.call_args.kwargs

    assert kwargs["daemon"] is True
    thread.return_value.start.assert_called_once()
