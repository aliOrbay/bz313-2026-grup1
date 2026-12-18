from contextlib import nullcontext
from datetime import date, datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest

from nova import ayarlar, randevu_motoru as rm
from nova.hatalar import Bulunamadi, Cakisma, IsKurali, Yasak
from nova.db import IntegrityError

import sqlite3
# --------------------------------------------------
# 1. TARİH VE SAAT KONTROLLERİ
# --------------------------------------------------

def test_tarih_al_gecerli_tarihi_dondurur():
    assert rm.tarih_al("2026-12-20") == date(2026, 12, 20)


@pytest.mark.parametrize("tarih", ["gecersiz", "2026-13-40", None, ""])
def test_tarih_al_gecersiz_tarihte_hata_verir(tarih):
    with pytest.raises(IsKurali):
        rm.tarih_al(tarih)


def test_saat_al_gecerli_saati_dondurur():
    assert rm.saat_al("09:30") == "09:30"


@pytest.mark.parametrize("saat", ["25:00", "09:70", "abc", None, ""])
def test_saat_al_gecersiz_saatte_hata_verir(saat):
    with pytest.raises(IsKurali):
        rm.saat_al(saat)


# --------------------------------------------------
# 2. HİZMET SEÇİMİ
# --------------------------------------------------

def test_hizmetleri_getir_bos_secimde_hata_verir():
    with pytest.raises(IsKurali):
        rm.hizmetleri_getir(MagicMock(), [])


def test_hizmetleri_getir_alti_hizmetten_fazlasini_reddeder():
    with pytest.raises(IsKurali):
        rm.hizmetleri_getir(MagicMock(), [1, 2, 3, 4, 5, 6, 7])


@pytest.mark.parametrize("idler", [["abc"], [None], ["1", "gecersiz"]])
def test_hizmetleri_getir_gecersiz_idleri_reddeder(idler):
    with pytest.raises(IsKurali):
        rm.hizmetleri_getir(MagicMock(), idler)


def test_hizmetleri_getir_tekrarlanan_idleri_birlestirir():
    con = MagicMock()
    con.execute.return_value = [
        {"hizmet_id": 1, "hizmet_adi": "Cilt Bakımı"},
        {"hizmet_id": 2, "hizmet_adi": "Lazer"},
    ]

    sonuc = rm.hizmetleri_getir(con, [1, 1, 2])

    assert len(sonuc) == 2
    assert [h["hizmet_id"] for h in sonuc] == [1, 2]


def test_hizmetleri_getir_bulunamayan_hizmette_hata_verir():
    con = MagicMock()
    con.execute.return_value = [
        {"hizmet_id": 1, "hizmet_adi": "Cilt Bakımı"}
    ]

    with pytest.raises(Bulunamadi):
        rm.hizmetleri_getir(con, [1, 2])


# --------------------------------------------------
# 3. UZMAN VE MÜSAİTLİK HESAPLAMALARI
# --------------------------------------------------

def test_uygun_uzmanlar_secili_uzman_idsi_ile_sorgular():
    con = MagicMock()
    con.execute.return_value = [{"uzman_id": 3}]

    sonuc = rm.uygun_uzmanlar(con, [1, 2], uzman_id=3)

    assert sonuc == [3]
    con.execute.assert_called_once()

    sorgu, parametreler = con.execute.call_args.args
    assert "uzman_hizmetleri" in sorgu
    assert parametreler[-1] == 3


def test_uygun_uzmanlar_birden_fazla_hizmeti_kontrol_eder():
    con = MagicMock()
    con.execute.return_value = [{"uzman_id": 2}, {"uzman_id": 4}]

    sonuc = rm.uygun_uzmanlar(con, [1, 2])

    assert sonuc == [2, 4]
    _, parametreler = con.execute.call_args.args
    assert parametreler == [1, 2, 2]


def test_uzman_baslangiclari_vardiya_yoksa_bos_liste_doner():
    con = MagicMock()
    con.execute.return_value.fetchall.return_value = []

    sonuc = rm._uzman_baslangiclari(
        con,
        uzman_id=1,
        sure=30,
        tarih_d=date(2026, 12, 21),
        simdi=datetime(2026, 12, 18, 10, 0),
    )

    assert sonuc == []


def test_uzman_baslangiclari_gecmis_tarihte_bos_liste_doner():
    con = MagicMock()

    sonuc = rm._uzman_baslangiclari(
        con,
        uzman_id=1,
        sure=30,
        tarih_d=date(2026, 12, 17),
        simdi=datetime(2026, 12, 18, 10, 0),
    )

    assert sonuc == []
    con.execute.assert_not_called()


def test_uzman_baslangiclari_90_gunden_ileri_tarihte_bos_liste_doner():
    con = MagicMock()
    simdi = datetime(2026, 12, 18, 10, 0)

    sonuc = rm._uzman_baslangiclari(
        con,
        uzman_id=1,
        sure=30,
        tarih_d=simdi.date() + timedelta(days=91),
        simdi=simdi,
    )

    assert sonuc == []
    con.execute.assert_not_called()


def test_uzman_baslangiclari_vardiya_saatlerini_hesaplar():
    con = MagicMock()
    con.execute.return_value.fetchall.return_value = [
        {"baslangic_saati": "09:00", "bitis_saati": "11:00"}
    ]

    with patch.object(rm, "_mesgul", return_value=[]):
        sonuc = rm._uzman_baslangiclari(
            con,
            uzman_id=1,
            sure=30,
            tarih_d=date(2026, 12, 21),
            simdi=datetime(2026, 12, 18, 10, 0),
        )

    assert sonuc == [540, 570, 600, 630]


def test_saatleri_hesapla_en_az_yuklu_uzmani_secer():
    tarih_d = date(2026, 12, 21)
    simdi = datetime(2026, 12, 18, 10, 0)

    with patch.object(rm, "_gunluk_yuk", side_effect=[5, 2]):
        with patch.object(
            rm,
            "_uzman_baslangiclari",
            return_value=[600],
        ):
            sonuc = rm._saatleri_hesapla(
                MagicMock(),
                adaylar=[1, 2],
                uzman_secimi=None,
                sure=30,
                tarih_d=tarih_d,
                simdi=simdi,
            )

    assert sonuc == [{"saat": "10:00", "uzman_id": 2}]


def test_saatleri_hesapla_belirli_uzmani_korur():
    with patch.object(rm, "_uzman_baslangiclari", return_value=[600]):
        sonuc = rm._saatleri_hesapla(
            MagicMock(),
            adaylar=[3],
            uzman_secimi=3,
            sure=30,
            tarih_d=date(2026, 12, 21),
            simdi=datetime(2026, 12, 18, 10, 0),
        )

    assert sonuc == [{"saat": "10:00", "uzman_id": 3}]


def test_saatleri_hesapla_saatleri_sirali_doner():
    with patch.object(
        rm,
        "_uzman_baslangiclari",
        side_effect=[[660, 600], [630]],
    ):
        sonuc = rm._saatleri_hesapla(
            MagicMock(),
            adaylar=[1, 2],
            uzman_secimi=1,
            sure=30,
            tarih_d=date(2026, 12, 21),
            simdi=datetime(2026, 12, 18, 10, 0),
        )

    assert [s["saat"] for s in sonuc] == ["10:00", "10:30", "11:00"]


# --------------------------------------------------
# 4. FİYAT VE KAMPANYA HESAPLAMALARI
# --------------------------------------------------

def test_fiyat_hesapla_kampanyasiz_toplami_dondurur():
    hizmetler = [
        {"fiyat": 100.0},
        {"fiyat": 150.0},
    ]

    sonuc = rm._fiyat_hesapla(
        MagicMock(),
        hizmetler,
        kampanya_id=None,
        simdi=datetime(2026, 12, 18, 10, 0),
    )

    assert sonuc == (250.0, None)


def test_fiyat_hesapla_indirim_oranini_uygular():
    con = MagicMock()
    con.execute.return_value.fetchone.return_value = {
        "kampanya_id": 5,
        "indirim_orani": 20,
        "paket_fiyati": None,
    }

    sonuc = rm._fiyat_hesapla(
        con,
        [{"fiyat": 200.0}],
        kampanya_id=5,
        simdi=datetime(2026, 12, 18, 10, 0),
    )

    assert sonuc == (160.0, 5)


def test_fiyat_hesapla_gecersiz_kampanyada_hata_verir():
    con = MagicMock()
    con.execute.return_value.fetchone.return_value = None

    with pytest.raises(IsKurali):
        rm._fiyat_hesapla(
            con,
            [{"fiyat": 200.0}],
            kampanya_id=5,
            simdi=datetime(2026, 12, 18, 10, 0),
        )


def test_fiyat_hesapla_paket_kampanyasini_uygular():
    con = MagicMock()
    con.execute.return_value.fetchone.return_value = {
        "kampanya_id": 5,
        "indirim_orani": None,
        "paket_fiyati": 500.0,
    }

    hizmetler = [
        {
            "fiyat": 700.0,
            "kategori_adi": ayarlar.PAKET_KATEGORISI,
        }
    ]

    sonuc = rm._fiyat_hesapla(
        con,
        hizmetler,
        kampanya_id=5,
        simdi=datetime(2026, 12, 18, 10, 0),
    )

    assert sonuc == (500.0, 5)


def test_fiyat_hesapla_paket_kampanyasinda_kategori_kontrol_eder():
    con = MagicMock()
    con.execute.return_value.fetchone.return_value = {
        "kampanya_id": 5,
        "indirim_orani": None,
        "paket_fiyati": 500.0,
    }

    with pytest.raises(IsKurali):
        rm._fiyat_hesapla(
            con,
            [{"fiyat": 700.0, "kategori_adi": "Cilt Bakımı"}],
            kampanya_id=5,
            simdi=datetime(2026, 12, 18, 10, 0),
        )


# --------------------------------------------------
# 5. REFERANS KODU
# --------------------------------------------------

def test_referans_uret_benzersiz_kod_doner(monkeypatch):
    con = MagicMock()
    con.execute.return_value.fetchone.return_value = None

    monkeypatch.setattr(rm.random, "randint", lambda a, b: 8492)

    sonuc = rm._referans_uret(con, 2026)

    assert sonuc == "NB-2026-8492"


def test_referans_uret_cakisma_olursa_yeniden_dener(monkeypatch):
    con = MagicMock()
    con.execute.return_value.fetchone.side_effect = [
        {"referans_kodu": "NB-2026-1234"},
        None,
    ]

    monkeypatch.setattr(
        rm.random,
        "randint",
        lambda a, b: next([1234, 5678].__iter__()),
    )

    # Rastgele kod üretimini kontrollü olarak iki denemeye ayır.
    kodlar = iter([1234, 5678])
    monkeypatch.setattr(rm.random, "randint", lambda a, b: next(kodlar))

    sonuc = rm._referans_uret(con, 2026)

    assert sonuc == "NB-2026-5678"


def test_referans_uret_50_deneme_sonunda_hata_verir(monkeypatch):
    con = MagicMock()
    con.execute.return_value.fetchone.return_value = {
        "referans_kodu": "mevcut"
    }

    monkeypatch.setattr(rm.random, "randint", lambda a, b: 1234)

    with pytest.raises(IsKurali):
        rm._referans_uret(con, 2026)


# --------------------------------------------------
# 6. RANDEVU SAHİPLİĞİ VE 12 SAAT KURALI
# --------------------------------------------------

def test_kendi_randevusu_bulunamayan_randevuda_hata_verir():
    aktor = {"rol": ayarlar.ROL_UYE, "kullanici_id": 1}

    with patch.object(rm, "randevu_ozeti", return_value=None):
        with pytest.raises(Bulunamadi):
            rm._kendi_randevusu(MagicMock(), 10, aktor)


def test_kendi_randevusu_baska_uye_randevusunu_reddeder():
    aktor = {"rol": ayarlar.ROL_UYE, "kullanici_id": 1}
    randevu = {"musteri_id": 2}

    with patch.object(rm, "randevu_ozeti", return_value=randevu):
        with pytest.raises(Yasak):
            rm._kendi_randevusu(MagicMock(), 10, aktor)


def test_kendi_randevusu_sahibine_izin_verir():
    aktor = {"rol": ayarlar.ROL_UYE, "kullanici_id": 1}
    randevu = {"musteri_id": 1}

    with patch.object(rm, "randevu_ozeti", return_value=randevu):
        sonuc = rm._kendi_randevusu(MagicMock(), 10, aktor)

    assert sonuc == randevu


def test_on_iki_saat_kurali_personel_icin_uygulanmaz():
    aktor = {"rol": ayarlar.ROL_YONETICI}

    rm._on_iki_saat_kurali(
        {},
        aktor,
        datetime(2026, 12, 18, 10, 0),
        "iptal",
    )


def test_on_iki_saat_kurali_12_saatten_uzaksa_izin_verir():
    aktor = {"rol": ayarlar.ROL_UYE}
    simdi = datetime(2026, 12, 18, 10, 0)

    with patch.object(
        rm,
        "baslangic_zamani",
        return_value=simdi + timedelta(hours=13),
    ):
        rm._on_iki_saat_kurali({}, aktor, simdi, "iptal")


def test_on_iki_saat_kurali_12_saatten_azsa_hata_verir():
    aktor = {"rol": ayarlar.ROL_UYE}
    simdi = datetime(2026, 12, 18, 10, 0)

    with patch.object(
        rm,
        "baslangic_zamani",
        return_value=simdi + timedelta(hours=11),
    ):
        with pytest.raises(Cakisma):
            rm._on_iki_saat_kurali({}, aktor, simdi, "iptal")


def test_on_iki_saat_kurali_tam_12_saatte_izin_verir():
    aktor = {"rol": ayarlar.ROL_UYE}
    simdi = datetime(2026, 12, 18, 10, 0)

    with patch.object(
        rm,
        "baslangic_zamani",
        return_value=simdi + timedelta(hours=12),
    ):
        rm._on_iki_saat_kurali({}, aktor, simdi, "iptal")


# --------------------------------------------------
# 7. YÖNETİCİ DURUM GEÇİŞLERİ
# --------------------------------------------------

def test_yonetici_gecisleri_tamamlandi_durumunu_korur():
    assert rm.YONETICI_GECISLERI["Islemde"] == {"Tamamlandi"}


def test_yonetici_gecisleri_iptal_edilmis_randevuya_izin_vermez():
    assert "IptalEdildi" not in rm.YONETICI_GECISLERI


def test_durum_degistir_bulunamayan_randevuda_hata_verir():
    with patch.object(rm, "islem", return_value=nullcontext()):
        with patch.object(rm, "randevu_ozeti", return_value=None):
            with pytest.raises(Bulunamadi):
                rm.durum_degistir(MagicMock(), 10, "Islemde")


def test_durum_degistir_gecersiz_gecisi_reddeder():
    randevu = {"durum": "Tamamlandi"}

    with patch.object(rm, "islem", return_value=nullcontext()):
        with patch.object(rm, "randevu_ozeti", return_value=randevu):
            with pytest.raises(IsKurali):
                rm.durum_degistir(MagicMock(), 10, "IptalEdildi")


def test_durum_degistir_izinli_geciste_guncelleme_yapar():
    con = MagicMock()
    randevu = {"durum": "Onaylandi"}

    with patch.object(rm, "islem", return_value=nullcontext()):
        with patch.object(rm, "randevu_ozeti", side_effect=[randevu, randevu]):
            sonuc = rm.durum_degistir(con, 10, "Islemde")

    assert sonuc == randevu
    con.execute.assert_called_once_with(
        "UPDATE randevular SET durum=? WHERE randevu_id=?",
        ("Islemde", 10),
    )


def test_durum_degistir_gelmedi_icin_20_dakika_bekler():
    randevu = {"durum": "Onaylandi"}
    simdi = datetime(2026, 12, 18, 10, 0)

    with patch.object(rm, "islem", return_value=nullcontext()):
        with patch.object(rm, "randevu_ozeti", return_value=randevu):
            with patch.object(
                rm,
                "baslangic_zamani",
                return_value=simdi + timedelta(minutes=19),
            ):
                with pytest.raises(IsKurali):
                    rm.durum_degistir(
                        MagicMock(),
                        10,
                        "Gelmedi",
                        simdi=simdi,
                    )


def test_durum_degistir_20_dakika_sonra_gelmedi_isaretler():
    con = MagicMock()
    randevu = {"durum": "Onaylandi"}
    simdi = datetime(2026, 12, 18, 10, 0)

    with patch.object(rm, "islem", return_value=nullcontext()):
        with patch.object(rm, "randevu_ozeti", side_effect=[randevu, randevu]):
            with patch.object(
                rm,
                "baslangic_zamani",
                return_value=simdi - timedelta(minutes=20),
            ):
                sonuc = rm.durum_degistir(
                    con,
                    10,
                    "Gelmedi",
                    simdi=simdi,
                )

    assert sonuc == randevu
    con.execute.assert_called_once_with(
        "UPDATE randevular SET durum=? WHERE randevu_id=?",
        ("Gelmedi", 10),
    )

# --------------------------------------------------
# 8. RANDEVU ÖZETİ VE BAŞLANGIÇ ZAMANI
# --------------------------------------------------

def test_randevu_ozeti_bulunan_randevuyu_dict_olarak_dondurur():
    con = MagicMock()
    con.execute.return_value.fetchone.return_value = {
        "randevu_id": 10,
        "durum": "Onaylandi",
        "musteri_id": 1,
    }

    sonuc = rm.randevu_ozeti(con, 10)

    assert sonuc == {
        "randevu_id": 10,
        "durum": "Onaylandi",
        "musteri_id": 1,
    }
    con.execute.assert_called_once()


def test_randevu_ozeti_bulunamayan_randevuda_none_donderur():
    con = MagicMock()
    con.execute.return_value.fetchone.return_value = None

    sonuc = rm.randevu_ozeti(con, 999)

    assert sonuc is None
    con.execute.assert_called_once()


def test_baslangic_zamani_tarih_ve_saati_birlestirir():
    randevu = {
        "randevu_tarihi": "2026-12-21",
        "baslangic_saati": "09:30",
    }

    sonuc = rm.baslangic_zamani(randevu)

    assert sonuc == datetime(2026, 12, 21, 9, 30)


# --------------------------------------------------
# 9. UZMAN MEŞGULİYET KONTROLÜ
# --------------------------------------------------

def test_mesgul_randevu_araliklarini_dondurur():
    con = MagicMock()

    con.execute.side_effect = [
        [
            {"baslangic_saati": "09:00", "bitis_saati": "10:00"},
            {"baslangic_saati": "13:00", "bitis_saati": "14:00"},
        ],
        [],
        MagicMock(fetchone=MagicMock(return_value=None)),
    ]

    sonuc = rm._mesgul(con, 1, "2026-12-21")

    assert sonuc == [
        (540, 600),
        (780, 840),
    ]


def test_mesgul_mola_araliklarini_dondurur():
    con = MagicMock()

    con.execute.side_effect = [
        [],
        [
            {"baslangic_saati": "12:00", "bitis_saati": "13:00"},
        ],
        MagicMock(fetchone=MagicMock(return_value=None)),
    ]

    sonuc = rm._mesgul(con, 1, "2026-12-21")

    assert sonuc == [(720, 780)]


def test_mesgul_izin_gununu_tamamen_dolu_gosterir():
    con = MagicMock()

    con.execute.side_effect = [
        [],
        [],
        MagicMock(fetchone=MagicMock(return_value=(1,))),
    ]

    sonuc = rm._mesgul(con, 1, "2026-12-21")

    assert sonuc == [(0, 1440)]


def test_mesgul_randevu_mola_ve_izni_birlikte_dondurur():
    con = MagicMock()

    con.execute.side_effect = [
        [
            {"baslangic_saati": "09:00", "bitis_saati": "10:00"},
        ],
        [
            {"baslangic_saati": "12:00", "bitis_saati": "13:00"},
        ],
        MagicMock(fetchone=MagicMock(return_value=(1,))),
    ]

    sonuc = rm._mesgul(con, 1, "2026-12-21")

    assert sonuc == [
        (540, 600),
        (720, 780),
        (0, 1440),
    ]

# --------------------------------------------------
# 10. UZMAN GÜNLÜK İŞ YÜKÜ
# --------------------------------------------------

def test_gunluk_yuk_randevu_sayisini_dondurur():
    con = MagicMock()
    con.execute.return_value.fetchone.return_value = (5,)

    sonuc = rm._gunluk_yuk(con, 1, "2026-12-21")

    assert sonuc == 5
    con.execute.assert_called_once()


def test_gunluk_yuk_randevu_yoksa_sifir_dondurur():
    con = MagicMock()
    con.execute.return_value.fetchone.return_value = (0,)

    sonuc = rm._gunluk_yuk(con, 1, "2026-12-21")

    assert sonuc == 0


# ============================================================
# 11. MÜSAİT SAATLER
# ============================================================

def test_musait_saatler_uygun_saatleri_dondurur():
    con = MagicMock()
    hizmet = {
        "hizmet_id": 1,
        "sure_dk": 60,
        "fiyat": 500,
        "kategori_adi": "Bakım",
    }
    tarih_d = date(2026, 12, 21)
    simdi = datetime(2026, 12, 18, 9, 0)
    beklenen = [{"saat": "09:00", "uzman_id": 1}]

    with patch.object(rm, "hizmetleri_getir", return_value=[hizmet]), \
         patch.object(rm, "uygun_uzmanlar", return_value=[1]), \
         patch.object(rm, "_saatleri_hesapla", return_value=beklenen) as hesapla:

        sonuc = rm.musait_saatler(
            con, [1], None, tarih_d, simdi
        )

    assert sonuc == beklenen
    hesapla.assert_called_once_with(
        con, [1], None, 60, tarih_d, simdi, None
    )


def test_musait_saatler_uygun_uzman_yoksa_hata_verir():
    con = MagicMock()
    hizmet = {
        "hizmet_id": 1,
        "sure_dk": 60,
        "fiyat": 500,
        "kategori_adi": "Bakım",
    }

    with patch.object(rm, "hizmetleri_getir", return_value=[hizmet]), \
         patch.object(rm, "uygun_uzmanlar", return_value=[]):

        with pytest.raises(IsKurali):
            rm.musait_saatler(
                con, [1], 5, date(2026, 12, 21),
                datetime(2026, 12, 18, 9, 0)
            )


# ============================================================
# 12. GÜN MÜSAİTLİĞİ
# ============================================================

def test_gun_musaitligi_musait_ve_kapali_gunleri_dondurur():
    con = MagicMock()
    hizmet = {
        "hizmet_id": 1,
        "sure_dk": 60,
        "fiyat": 500,
        "kategori_adi": "Bakım",
    }
    simdi = datetime(2026, 11, 30, 9, 0)

    def baslangic_mock(con, uzman_id, sure, tarih_d, simdi):
        return [540] if tarih_d.day in (2, 4) else []

    with patch.object(rm, "hizmetleri_getir", return_value=[hizmet]), \
         patch.object(rm, "uygun_uzmanlar", return_value=[1]), \
         patch.object(rm, "_uzman_baslangiclari", side_effect=baslangic_mock):

        sonuc = rm.gun_musaitligi(con, [1], None, 2026, 12, simdi)

    assert len(sonuc) == 31
    assert sonuc["2026-12-02"] is True
    assert sonuc["2026-12-04"] is True
    assert sonuc["2026-12-03"] is False
    assert sonuc["2026-12-31"] is False


def test_gun_musaitligi_uygun_uzman_yoksa_tum_gunleri_kapali_gosterir():
    con = MagicMock()
    hizmet = {
        "hizmet_id": 1,
        "sure_dk": 60,
        "fiyat": 500,
        "kategori_adi": "Bakım",
    }

    with patch.object(rm, "hizmetleri_getir", return_value=[hizmet]), \
         patch.object(rm, "uygun_uzmanlar", return_value=[]), \
         patch.object(rm, "_uzman_baslangiclari") as baslangic:

        sonuc = rm.gun_musaitligi(
            con, [1], None, 2026, 12,
            datetime(2026, 11, 30, 9, 0)
        )

    assert len(sonuc) == 31
    assert all(deger is False for deger in sonuc.values())
    baslangic.assert_not_called()


# ============================================================
# 13. ERTELEME SAATLERİ
# ============================================================

def test_erteleme_saatleri_kendi_randevusunu_haric_tutar():
    con = MagicMock()
    aktor = {"rol": "uye", "kullanici_id": 10}
    randevu = {
        "randevu_id": 42,
        "uzman_id": 7,
        "uygulanan_sure_dk": 90,
    }
    tarih_d = date(2026, 12, 21)
    simdi = datetime(2026, 12, 18, 9, 0)
    beklenen = [{"saat": "10:00", "uzman_id": 7}]

    with patch.object(rm, "_kendi_randevusu", return_value=randevu), \
         patch.object(rm, "_saatleri_hesapla", return_value=beklenen) as hesapla:

        sonuc = rm.erteleme_saatleri(
            con, 42, aktor, tarih_d, simdi
        )

    assert sonuc == beklenen
    hesapla.assert_called_once_with(
        con, [7], 7, 90, tarih_d, simdi, haric_id=42
    )


# ============================================================
# 14. ERTELEME GÜNLERİ
# ============================================================

def test_erteleme_gunleri_musait_gunleri_dogru_gosterir():
    con = MagicMock()
    aktor = {"rol": "uye", "kullanici_id": 10}
    randevu = {
        "randevu_id": 42,
        "uzman_id": 7,
        "uygulanan_sure_dk": 90,
    }
    simdi = datetime(2026, 11, 30, 9, 0)

    def baslangic_mock(con, uzman_id, sure, tarih_d, simdi, haric_id):
        return [600] if tarih_d.day in (5, 10) else []

    with patch.object(rm, "_kendi_randevusu", return_value=randevu), \
         patch.object(rm, "_uzman_baslangiclari", side_effect=baslangic_mock):

        sonuc = rm.erteleme_gunleri(
            con, 42, aktor, 2026, 12, simdi
        )

    assert len(sonuc) == 31
    assert sonuc["2026-12-05"] is True
    assert sonuc["2026-12-10"] is True
    assert sonuc["2026-12-06"] is False


def test_erteleme_gunleri_kendi_randevu_id_sini_haric_gonderir():
    con = MagicMock()
    aktor = {"rol": "uye", "kullanici_id": 10}
    randevu = {
        "randevu_id": 42,
        "uzman_id": 7,
        "uygulanan_sure_dk": 90,
    }
    simdi = datetime(2026, 11, 30, 9, 0)

    with patch.object(rm, "_kendi_randevusu", return_value=randevu), \
         patch.object(rm, "_uzman_baslangiclari", return_value=[600]) as baslangic:

        rm.erteleme_gunleri(
            con, 42, aktor, 2026, 12, simdi
        )

    assert baslangic.call_count == 31
    assert baslangic.call_args_list[0].args == (
        con, 7, 90, date(2026, 12, 1), simdi, 42
    )


# ============================================================
# 15. RANDEVU OLUŞTURMA
# ============================================================

def test_randevu_olustur_musait_slot_yoksa_cakisma_verir():
    con = MagicMock()
    hizmet = {
        "hizmet_id": 1,
        "sure_dk": 60,
        "fiyat": 500,
        "kategori_adi": "Bakım",
    }

    with patch.object(rm, "hizmetleri_getir", return_value=[hizmet]), \
         patch.object(rm, "_fiyat_hesapla", return_value=(500, None)), \
         patch.object(rm, "uygun_uzmanlar", return_value=[1]), \
         patch.object(rm, "_saatleri_hesapla", return_value=[]), \
         patch.object(rm, "bildirim"):

        with pytest.raises(Cakisma):
            rm.randevu_olustur(
                con,
                musteri_id=10,
                hizmet_idleri=[1],
                uzman_id=1,
                tarih="2026-12-21",
                saat="09:00",
                simdi=datetime(2026, 12, 18, 9, 0),
            )


def test_randevu_olustur_uzman_uygun_degilse_hata_verir():
    con = MagicMock()
    hizmet = {
        "hizmet_id": 1,
        "sure_dk": 60,
        "fiyat": 500,
        "kategori_adi": "Bakım",
    }

    with patch.object(rm, "hizmetleri_getir", return_value=[hizmet]), \
         patch.object(rm, "_fiyat_hesapla", return_value=(500, None)), \
         patch.object(rm, "uygun_uzmanlar", return_value=[]):

        with pytest.raises(IsKurali):
            rm.randevu_olustur(
                con,
                musteri_id=10,
                hizmet_idleri=[1],
                uzman_id=5,
                tarih="2026-12-21",
                saat="09:00",
                simdi=datetime(2026, 12, 18, 9, 0),
            )


def test_randevu_olustur_notu_temizler_ve_sinirlar():
    con = MagicMock()
    hizmet = {
        "hizmet_id": 1,
        "sure_dk": 60,
        "fiyat": 500,
        "kategori_adi": "Bakım",
    }
    simdi = datetime(2026, 12, 18, 9, 0)

    with patch.object(rm, "hizmetleri_getir", return_value=[hizmet]), \
         patch.object(rm, "_fiyat_hesapla", return_value=(500, None)), \
         patch.object(rm, "uygun_uzmanlar", return_value=[1]), \
         patch.object(
             rm, "_saatleri_hesapla",
             return_value=[{"saat": "09:00", "uzman_id": 1}]
         ), \
         patch.object(rm, "_referans_uret", return_value="NB-2026-1234"), \
         patch.object(rm, "bildirim"), \
         patch.object(rm, "randevu_ozeti", return_value={"randevu_id": 1}):

        rm.randevu_olustur(
            con,
            musteri_id=10,
            hizmet_idleri=[1],
            uzman_id=1,
            tarih="2026-12-21",
            saat="09:00",
            musteri_notu="  Test notu  ",
            simdi=simdi,
        )

    insert_call = next(
        c for c in con.execute.call_args_list
        if "INSERT INTO randevular" in str(c)
    )
    assert insert_call.args[1][9] == "Test notu"


def test_randevu_olustur_integrity_error_cakismaya_donusur():
    con = MagicMock()
    hizmet = {
        "hizmet_id": 1,
        "sure_dk": 60,
        "fiyat": 500,
        "kategori_adi": "Bakım",
    }

    def execute_side_effect(sql, *args, **kwargs):
        if "INSERT INTO randevular" in sql:
            raise sqlite3.IntegrityError("duplicate")

        if "SELECT 1 FROM randevular WHERE referans_kodu" in sql:
            return MagicMock(fetchone=MagicMock(return_value=None))

        return MagicMock(lastrowid=1)

    con.execute.side_effect = execute_side_effect

    with patch.object(rm, "hizmetleri_getir", return_value=[hizmet]), \
         patch.object(rm, "_fiyat_hesapla", return_value=(500, None)), \
         patch.object(rm, "uygun_uzmanlar", return_value=[1]), \
         patch.object(
             rm, "_saatleri_hesapla",
             return_value=[{"saat": "09:00", "uzman_id": 1}]
         ), \
         patch.object(rm, "_referans_uret", return_value="NB-2026-1234"), \
         patch.object(rm, "bildirim"):

        with pytest.raises(Cakisma):
            rm.randevu_olustur(
                con,
                musteri_id=10,
                hizmet_idleri=[1],
                uzman_id=1,
                tarih="2026-12-21",
                saat="09:00",
                simdi=datetime(2026, 12, 18, 9, 0),
            )


# ============================================================
# 16. RANDEVU İPTALİ
# ============================================================

def test_randevu_iptal_basarili_iptal_yapar():
    con = MagicMock()
    aktor = {"rol": "uye", "kullanici_id": 10}
    randevu = {
        "randevu_id": 1,
        "musteri_id": 10,
        "durum": "Onaylandi",
        "randevu_tarihi": "2026-12-21",
        "baslangic_saati": "14:00",
    }

    with patch.object(rm, "_kendi_randevusu", return_value=randevu), \
         patch.object(rm, "bildirim"), \
         patch.object(rm, "randevu_ozeti", return_value={"durum": "IptalEdildi"}):

        sonuc = rm.randevu_iptal(
            con, 1, aktor, datetime(2026, 12, 18, 9, 0)
        )

    assert sonuc["durum"] == "IptalEdildi"
    assert any(
        "IptalEdildi" in str(c) for c in con.execute.call_args_list
    )


def test_randevu_iptal_son_durumdaki_randevuyu_reddeder():
    con = MagicMock()
    aktor = {"rol": "uye", "kullanici_id": 10}
    randevu = {
        "randevu_id": 1,
        "musteri_id": 10,
        "durum": "Tamamlandi",
        "randevu_tarihi": "2026-12-21",
        "baslangic_saati": "14:00",
    }

    with patch.object(rm, "_kendi_randevusu", return_value=randevu):
        with pytest.raises(Cakisma):
            rm.randevu_iptal(
                con, 1, aktor, datetime(2026, 12, 18, 9, 0)
            )


def test_randevu_iptal_on_iki_saat_kuralini_uygular():
    con = MagicMock()
    aktor = {"rol": "uye", "kullanici_id": 10}
    randevu = {
        "randevu_id": 1,
        "musteri_id": 10,
        "durum": "Onaylandi",
        "randevu_tarihi": "2026-12-18",
        "baslangic_saati": "10:00",
    }

    with patch.object(rm, "_kendi_randevusu", return_value=randevu):
        with pytest.raises(Cakisma):
            rm.randevu_iptal(
                con, 1, aktor, datetime(2026, 12, 18, 9, 0)
            )


# ============================================================
# 17. RANDEVU ERTELEME
# ============================================================

def test_randevu_ertele_basarili_erteleme_yapar():
    con = MagicMock()
    aktor = {"rol": "uye", "kullanici_id": 10}
    randevu = {
        "randevu_id": 1,
        "musteri_id": 10,
        "uzman_id": 7,
        "uygulanan_sure_dk": 90,
        "durum": "Onaylandi",
        "randevu_tarihi": "2026-12-25",
        "baslangic_saati": "14:00",
    }

    with patch.object(rm, "_kendi_randevusu", return_value=randevu), \
         patch.object(
             rm, "_saatleri_hesapla",
             return_value=[{"saat": "10:00", "uzman_id": 7}]
         ), \
         patch.object(rm, "bildirim"), \
         patch.object(rm, "randevu_ozeti", return_value={"durum": "Onaylandi"}):

        sonuc = rm.randevu_ertele(
            con, 1, aktor, "2026-12-26", "10:00",
            datetime(2026, 12, 18, 9, 0)
        )

    assert sonuc["durum"] == "Onaylandi"
    assert any(
        "2026-12-26" in str(c) for c in con.execute.call_args_list
    )


def test_randevu_ertele_musait_olmayan_saati_reddeder():
    con = MagicMock()
    aktor = {"rol": "uye", "kullanici_id": 10}
    randevu = {
        "randevu_id": 1,
        "musteri_id": 10,
        "uzman_id": 7,
        "uygulanan_sure_dk": 90,
        "durum": "Onaylandi",
        "randevu_tarihi": "2026-12-25",
        "baslangic_saati": "14:00",
    }

    with patch.object(rm, "_kendi_randevusu", return_value=randevu), \
         patch.object(rm, "_saatleri_hesapla", return_value=[]):

        with pytest.raises(Cakisma):
            rm.randevu_ertele(
                con, 1, aktor, "2026-12-26", "10:00",
                datetime(2026, 12, 18, 9, 0)
            )


def test_randevu_ertele_gecersiz_durumda_reddedilir():
    con = MagicMock()
    aktor = {"rol": "uye", "kullanici_id": 10}
    randevu = {
        "randevu_id": 1,
        "musteri_id": 10,
        "uzman_id": 7,
        "uygulanan_sure_dk": 90,
        "durum": "Tamamlandi",
        "randevu_tarihi": "2026-12-25",
        "baslangic_saati": "14:00",
    }

    with patch.object(rm, "_kendi_randevusu", return_value=randevu):
        with pytest.raises(Cakisma):
            rm.randevu_ertele(
                con, 1, aktor, "2026-12-26", "10:00",
                datetime(2026, 12, 18, 9, 0)
            )
