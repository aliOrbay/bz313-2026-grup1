
import importlib
import os

import pytest

import nova.ayarlar as ayarlar


@pytest.fixture
def ayarlar_modulu(monkeypatch):
    """Her testten sonra ayarlar modülünü eski ortamla yeniden yükler."""
    yield ayarlar

    monkeypatch.undo()
    importlib.reload(ayarlar)


# --------------------------------------------------
# 1. SABİTLER VE İŞ KURALLARI
# --------------------------------------------------

def test_randevu_ve_oturum_sabitleri_dogru():
    assert ayarlar.SLOT_DK == 30
    assert ayarlar.IPTAL_ESIGI_SAAT == 12
    assert ayarlar.GELMEDI_BEKLEME_DK == 20
    assert ayarlar.OTURUM_SURESI_DK == 30
    assert ayarlar.ERISIM_OMRU_DK == 15
    assert ayarlar.YENILEME_OMRU_GUN == 7


def test_giris_ve_bildirim_sabitleri_dogru():
    assert ayarlar.GIRIS_DENEME_SINIRI == 5
    assert ayarlar.GIRIS_KILIT_DK == 15
    assert ayarlar.HATIRLATMA_SAAT == 24
    assert ayarlar.BILDIRIM_ARALIK_DK == 5
    assert ayarlar.BILDIRIM_MAKS_DENEME == 3


def test_diger_is_kurali_sabitleri_dogru():
    assert ayarlar.SAKLAMA_AY == 12
    assert ayarlar.MAKS_ILERI_GUN == 90
    assert ayarlar.PAKET_KATEGORISI == "Özel Konsept ve Gelin Paketleri"


def test_kategoriler_alti_elemandan_olusur():
    assert len(ayarlar.KATEGORILER) == 6


def test_kisa_ad_tum_kategorileri_kapsar():
    assert set(ayarlar.KISA_AD.keys()) == set(ayarlar.KATEGORILER)


def test_kisa_ad_degerleri_bos_degil():
    assert all(ayarlar.KISA_AD.values())


def test_personel_rolleri_dogru():
    assert ayarlar.PERSONEL == (
        ayarlar.ROL_ON_BURO,
        ayarlar.ROL_YONETICI,
    )


def test_roller_birbirinden_farklidir():
    roller = [
        ayarlar.ROL_UYE,
        ayarlar.ROL_UZMAN,
        ayarlar.ROL_ON_BURO,
        ayarlar.ROL_YONETICI,
    ]

    assert len(roller) == len(set(roller))


def test_zaman_dilimi_utc_artı_uc():
    assert ayarlar.TZ.utcoffset(None).total_seconds() == 3 * 60 * 60


# --------------------------------------------------
# 2. ORTAM DEĞİŞKENLERİ
# --------------------------------------------------

@pytest.mark.parametrize(
    "deger",
    ["pgsql", "postgres", "postgresql", "PGSQL"],
)
def test_postgresql_degerleri_pg_modunu_acar(
    ayarlar_modulu, monkeypatch, deger
):
    monkeypatch.setenv("DB_CONNECTION", deger)

    importlib.reload(ayarlar)

    assert ayarlar.DB_TUR == "pgsql"


def test_sqlite_varsayilan_veritabani_turudur(
    ayarlar_modulu, monkeypatch
):
    monkeypatch.delenv("DB_CONNECTION", raising=False)

    importlib.reload(ayarlar)

    assert ayarlar.DB_TUR == "sqlite"


def test_bilinmeyen_veritabani_turu_sqlite_olur(
    ayarlar_modulu, monkeypatch
):
    monkeypatch.setenv("DB_CONNECTION", "bilinmeyen")

    importlib.reload(ayarlar)

    assert ayarlar.DB_TUR == "sqlite"


def test_postgresql_baglanti_ayarlari_okunur(
    ayarlar_modulu, monkeypatch
):
    monkeypatch.setenv("DB_CONNECTION", "pgsql")
    monkeypatch.setenv("DB_HOST", "localhost")
    monkeypatch.setenv("DB_PORT", "5433")
    monkeypatch.setenv("DB_DATABASE", "test_db")
    monkeypatch.setenv("DB_USERNAME", "test_user")
    monkeypatch.setenv("DB_PASSWORD", "test_password")

    importlib.reload(ayarlar)

    assert ayarlar.PG["host"] == "localhost"
    assert ayarlar.PG["port"] == 5433
    assert ayarlar.PG["dbname"] == "test_db"
    assert ayarlar.PG["user"] == "test_user"
    assert ayarlar.PG["password"] == "test_password"


def test_gelistirme_modu_ortam_degiskeninden_okunur(
    ayarlar_modulu, monkeypatch
):
    monkeypatch.setenv("NOVA_DEV", "0")

    importlib.reload(ayarlar)

    assert ayarlar.GELISTIRME is False


def test_hiz_siniri_ortam_degiskeninden_okunur(
    ayarlar_modulu, monkeypatch
):
    monkeypatch.setenv("NOVA_HIZ_SINIRI", "0")

    importlib.reload(ayarlar)

    assert ayarlar.HIZ_SINIRI_ACIK is False


def test_veri_dizini_ortam_degiskeninden_okunur(
    ayarlar_modulu, monkeypatch, tmp_path
):
    monkeypatch.setenv("NOVA_VERI_DIR", str(tmp_path))

    importlib.reload(ayarlar)

    assert ayarlar.VERI_DIZINI == str(tmp_path)


def test_veritabani_yolu_ortam_degiskeninden_okunur(
    ayarlar_modulu, monkeypatch, tmp_path
):
    db_yolu = str(tmp_path / "test.db")
    monkeypatch.setenv("NOVA_DB", db_yolu)

    importlib.reload(ayarlar)

    assert ayarlar.DB_YOLU == db_yolu


# --------------------------------------------------
# 3. .ENV DOSYASI
# --------------------------------------------------

def test_env_dosyasi_ortam_degiskenlerini_yukler(
    ayarlar_modulu, monkeypatch, tmp_path
):
    env_dosyasi = tmp_path / ".env"
    env_dosyasi.write_text(
        "TEST_NOVA_DEGER=merhaba\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(ayarlar, "KOK", str(tmp_path))
    monkeypatch.delenv("TEST_NOVA_DEGER", raising=False)

    ayarlar._env_yukle()

    assert os.environ["TEST_NOVA_DEGER"] == "merhaba"


def test_env_dosyasi_mevcut_degeri_ezmez(
    ayarlar_modulu, monkeypatch, tmp_path
):
    env_dosyasi = tmp_path / ".env"
    env_dosyasi.write_text(
        "TEST_NOVA_DEGER=dosyadaki\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(ayarlar, "KOK", str(tmp_path))
    monkeypatch.setenv("TEST_NOVA_DEGER", "ortamdaki")

    ayarlar._env_yukle()

    assert os.environ["TEST_NOVA_DEGER"] == "ortamdaki"


def test_env_dosyasi_yorum_ve_bos_satirlari_atlar(
    ayarlar_modulu, monkeypatch, tmp_path
):
    env_dosyasi = tmp_path / ".env"
    env_dosyasi.write_text(
        "\n# Bu bir yorumdur\nTEST_NOVA_DEGER=aktif\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(ayarlar, "KOK", str(tmp_path))
    monkeypatch.delenv("TEST_NOVA_DEGER", raising=False)

    ayarlar._env_yukle()

    assert os.environ["TEST_NOVA_DEGER"] == "aktif"


@pytest.mark.parametrize(
    "satir, beklenen",
    [
        ('TEST_NOVA_DEGER="merhaba"', "merhaba"),
        ("TEST_NOVA_DEGER='merhaba'", "merhaba"),
        ("TEST_NOVA_DEGER=merhaba", "merhaba"),
    ],
)
def test_env_dosyasi_degerleri_dogru_ayristirir(
    ayarlar_modulu, monkeypatch, tmp_path, satir, beklenen
):
    env_dosyasi = tmp_path / ".env"
    env_dosyasi.write_text(satir, encoding="utf-8")

    monkeypatch.setattr(ayarlar, "KOK", str(tmp_path))
    monkeypatch.delenv("TEST_NOVA_DEGER", raising=False)

    ayarlar._env_yukle()

    assert os.environ["TEST_NOVA_DEGER"] == beklenen


def test_env_dosyasi_yoksa_hata_olusturmaz(
    ayarlar_modulu, monkeypatch, tmp_path
):
    monkeypatch.setattr(ayarlar, "KOK", str(tmp_path))

    ayarlar._env_yukle()


# --------------------------------------------------
# 4. GİZLİ ANAHTAR VE DAHİLİ İŞ ANAHTARI
# --------------------------------------------------

def test_ic_is_anahtari_ortamdan_okunur(
    ayarlar_modulu, monkeypatch
):
    monkeypatch.setenv("INTERNAL_JOB_TOKEN", "test-token")

    assert ayarlar.ic_is_anahtari() == "test-token"


def test_ic_is_anahtari_tanimli_degilse_bos_doner(
    ayarlar_modulu, monkeypatch
):
    monkeypatch.delenv("INTERNAL_JOB_TOKEN", raising=False)

    assert ayarlar.ic_is_anahtari() == ""


@pytest.mark.parametrize("degisken", ["JWT_SECRET", "NOVA_SECRET"])
def test_gizli_anahtar_ortamdan_alinir(
    ayarlar_modulu, monkeypatch, degisken
):
    monkeypatch.setenv(degisken, "test-gizli-anahtar")

    assert ayarlar.gizli_anahtar() == "test-gizli-anahtar"


def test_jwt_secret_nova_secret_uzerinde_onceliklidir(
    ayarlar_modulu, monkeypatch
):
    monkeypatch.setenv("JWT_SECRET", "jwt-anahtari")
    monkeypatch.setenv("NOVA_SECRET", "nova-anahtari")

    assert ayarlar.gizli_anahtar() == "jwt-anahtari"


def test_gizli_anahtar_ilk_cagrida_dosya_olusturur(
    ayarlar_modulu, monkeypatch, tmp_path
):
    monkeypatch.delenv("JWT_SECRET", raising=False)
    monkeypatch.delenv("NOVA_SECRET", raising=False)
    monkeypatch.setattr(ayarlar, "VERI_DIZINI", str(tmp_path))

    anahtar = ayarlar.gizli_anahtar()
    dosya = tmp_path / "gizli_anahtar.txt"

    assert dosya.exists()
    assert len(anahtar) == 64
    assert all(c in "0123456789abcdef" for c in anahtar)


def test_gizli_anahtar_mevcut_dosyadan_okunur(
    ayarlar_modulu, monkeypatch, tmp_path
):
    monkeypatch.delenv("JWT_SECRET", raising=False)
    monkeypatch.delenv("NOVA_SECRET", raising=False)
    monkeypatch.setattr(ayarlar, "VERI_DIZINI", str(tmp_path))

    dosya = tmp_path / "gizli_anahtar.txt"
    dosya.write_text("mevcut-anahtar", encoding="utf-8")

    assert ayarlar.gizli_anahtar() == "mevcut-anahtar"


def test_gizli_anahtar_tekrar_cagrildiginda_degismez(
    ayarlar_modulu, monkeypatch, tmp_path
):
    monkeypatch.delenv("JWT_SECRET", raising=False)
    monkeypatch.delenv("NOVA_SECRET", raising=False)
    monkeypatch.setattr(ayarlar, "VERI_DIZINI", str(tmp_path))

    ilk = ayarlar.gizli_anahtar()
    ikinci = ayarlar.gizli_anahtar()

    assert ilk == ikinci
