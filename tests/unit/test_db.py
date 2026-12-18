import importlib
import sqlite3
from unittest.mock import MagicMock, call, patch

import pytest
from flask import Flask, g

from nova import db as veritabani


# --------------------------------------------------
# 1. SQLITE BAĞLANTI TESTLERİ
# --------------------------------------------------

def test_baglan_sqlite_baglantisi_olusturur(tmp_path):
    yol = str(tmp_path / "test.db")

    con = veritabani.baglan(yol)

    try:
        assert con is not None
        assert con.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert con.execute("PRAGMA busy_timeout").fetchone()[0] == 30000
        assert con.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    finally:
        con.close()


def test_baglan_varsayilan_veritabani_yolunu_kullanir(tmp_path):
    yol = str(tmp_path / "varsayilan.db")

    with patch.object(veritabani.ayarlar, "DB_YOLU", yol):
        con = veritabani.baglan()

    try:
        assert con is not None
        assert con.execute("SELECT 1").fetchone()[0] == 1
    finally:
        con.close()


def test_baglan_sqlite_satir_factory_ayarlar(tmp_path):
    con = veritabani.baglan(str(tmp_path / "satir.db"))

    try:
        sonuc = con.execute("SELECT 1 AS sayi").fetchone()
        assert sonuc["sayi"] == 1
    finally:
        con.close()


def test_integrity_error_sqlite_hatasini_kapsar():
    assert sqlite3.IntegrityError in veritabani.IntegrityError


# --------------------------------------------------
# 2. ŞEMA OLUŞTURMA
# --------------------------------------------------

def test_sema_kur_sqlite_semasini_calistirir():
    con = MagicMock()

    with patch(
        "nova.sema.ddl",
        return_value="CREATE TABLE test (id INTEGER);"
    ) as ddl:
        veritabani.sema_kur(con)

    ddl.assert_called_once_with("sqlite")
    con.executescript.assert_called_once_with(
        "CREATE TABLE test (id INTEGER);"
    )


# --------------------------------------------------
# 3. FLASK BAĞLANTI YÖNETİMİ
# --------------------------------------------------

def test_db_ilk_cagrida_baglanti_olusturur():
    uygulama = Flask(__name__)
    con = MagicMock()

    with uygulama.app_context(), \
         patch.object(veritabani, "baglan", return_value=con) as baglan:

        sonuc = veritabani.db()

        assert sonuc is con
        baglan.assert_called_once()


def test_db_ayni_istekte_mevcut_baglantiyi_kullanir():
    uygulama = Flask(__name__)
    con = MagicMock()

    with uygulama.app_context(), \
         patch.object(veritabani, "baglan", return_value=con) as baglan:

        ilk = veritabani.db()
        ikinci = veritabani.db()

        assert ilk is ikinci
        baglan.assert_called_once()


def test_kapat_baglantiyi_kapatir():
    uygulama = Flask(__name__)
    con = MagicMock()

    with uygulama.app_context():
        g.db = con

        veritabani.kapat()

        con.close.assert_called_once()
        assert "db" not in g


def test_kapat_baglanti_yoksa_hata_vermez():
    uygulama = Flask(__name__)

    with uygulama.app_context():
        veritabani.kapat()
        assert "db" not in g


# --------------------------------------------------
# 4. TRANSACTION İŞLEMLERİ
# --------------------------------------------------

def test_islem_basari_durumunda_commit_yapar():
    con = MagicMock()

    with veritabani.islem(con) as sonuc:
        assert sonuc is con

    con.execute.assert_any_call("BEGIN IMMEDIATE")
    con.execute.assert_any_call("COMMIT")

    assert call("ROLLBACK") not in con.execute.call_args_list


def test_islem_hata_durumunda_rollback_yapar():
    con = MagicMock()

    with pytest.raises(ValueError, match="test hatasi"):
        with veritabani.islem(con):
            raise ValueError("test hatasi")

    con.execute.assert_any_call("BEGIN IMMEDIATE")
    con.execute.assert_any_call("ROLLBACK")


def test_islem_base_exception_durumunda_rollback_yapar():
    con = MagicMock()

    class OzelHata(BaseException):
        pass

    with pytest.raises(OzelHata):
        with veritabani.islem(con):
            raise OzelHata()

    con.execute.assert_any_call("ROLLBACK")


# --------------------------------------------------
# 5. POSTGRESQL TEST ORTAMI
# --------------------------------------------------

@pytest.fixture
def pg_db(monkeypatch):
    """db modülünü geçici olarak PostgreSQL modunda yükler."""
    eski_db_tur = veritabani.ayarlar.DB_TUR

    monkeypatch.setattr(veritabani.ayarlar, "DB_TUR", "pgsql")
    importlib.reload(veritabani)

    try:
        yield veritabani
    finally:
        monkeypatch.setattr(veritabani.ayarlar, "DB_TUR", eski_db_tur)
        importlib.reload(veritabani)


# --------------------------------------------------
# 6. POSTGRESQL SQL DÖNÜŞTÜRME TESTLERİ
# --------------------------------------------------

def test_cevir_soru_isaretlerini_postgresql_formatina_cevirir(pg_db):
    sql, pk = pg_db._cevir(
        "SELECT * FROM kullanicilar WHERE id = ?",
        True
    )

    assert sql == "SELECT * FROM kullanicilar WHERE id = %s"
    assert pk is None


def test_cevir_yuzde_isaretlerini_korur(pg_db):
    sql, pk = pg_db._cevir(
        "SELECT * FROM kullanicilar WHERE ad LIKE '%ali%' AND id = ?",
        True
    )

    assert "%%ali%%" in sql
    assert "id = %s" in sql
    assert pk is None


def test_cevir_group_concat_ifadesini_string_agg_yapar(pg_db):
    sql, pk = pg_db._cevir(
        "SELECT GROUP_CONCAT(ad) FROM kullanicilar",
        False
    )

    assert "STRING_AGG(" in sql
    assert pk is None


def test_cevir_boolean_degerlerini_postgresql_formatina_cevirir(pg_db):
    sql, _ = pg_db._cevir(
        "SELECT * FROM kullanicilar WHERE aktif_mi = 1",
        False
    )

    assert "aktif_mi = TRUE" in sql


def test_cevir_boolean_sifiri_false_yapar(pg_db):
    sql, _ = pg_db._cevir(
        "SELECT * FROM kullanicilar WHERE aktif_mi = 0",
        False
    )

    assert "aktif_mi = FALSE" in sql


def test_cevir_insert_sorgusuna_returning_ekler(pg_db):
    sql, pk = pg_db._cevir(
        "INSERT INTO kullanicilar (ad) VALUES (?)",
        True
    )

    assert "RETURNING kullanici_id" in sql
    assert pk == "kullanici_id"


def test_cevir_returning_varsa_tekrar_eklemez(pg_db):
    sql, pk = pg_db._cevir(
        "INSERT INTO kullanicilar (ad) VALUES (?) RETURNING kullanici_id",
        True
    )

    assert sql.count("RETURNING") == 1
    assert pk is None


def test_cevir_bilinmeyen_tabloya_returning_eklemez(pg_db):
    sql, pk = pg_db._cevir(
        "INSERT INTO bilinmeyen_tablo (ad) VALUES (?)",
        True
    )

    assert "RETURNING" not in sql
    assert pk is None


def test_cevir_parametre_yoksa_soru_isaretini_degistirmez(pg_db):
    sql, pk = pg_db._cevir(
        "SELECT * FROM kullanicilar WHERE id = ?",
        False
    )

    assert "?" in sql
    assert pk is None


# --------------------------------------------------
# 7. POSTGRESQL İMLEÇ TESTLERİ
# --------------------------------------------------

def test_imlec_lastrowid_degerini_alir(pg_db):
    imlec = MagicMock()
    imlec.fetchone.return_value = (42,)

    sonuc = pg_db._Imlec(imlec, "kullanici_id")

    assert sonuc.lastrowid == 42
    imlec.fetchone.assert_called_once()


def test_imlec_kayit_yoksa_lastrowid_none_yapar(pg_db):
    imlec = MagicMock()
    imlec.fetchone.return_value = None

    sonuc = pg_db._Imlec(imlec, "kullanici_id")

    assert sonuc.lastrowid is None


def test_imlec_pk_yoksa_fetchone_cagirmaz(pg_db):
    imlec = MagicMock()

    sonuc = pg_db._Imlec(imlec, None)

    assert sonuc.lastrowid is None
    imlec.fetchone.assert_not_called()


def test_imlec_fetchone_kayit_dondurur(pg_db):
    imlec = MagicMock()
    imlec.description = ["id"]
    imlec.fetchone.return_value = (1,)

    sonuc = pg_db._Imlec(imlec, None)

    assert sonuc.fetchone() == (1,)


def test_imlec_description_yoksa_fetchone_none_dondurur(pg_db):
    imlec = MagicMock()
    imlec.description = None

    sonuc = pg_db._Imlec(imlec, None)

    assert sonuc.fetchone() is None
    imlec.fetchone.assert_not_called()


def test_imlec_fetchall_kayitlari_dondurur(pg_db):
    imlec = MagicMock()
    imlec.description = ["id"]
    imlec.fetchall.return_value = [(1,), (2,)]

    sonuc = pg_db._Imlec(imlec, None)

    assert sonuc.fetchall() == [(1,), (2,)]


def test_imlec_description_yoksa_bos_liste_dondurur(pg_db):
    imlec = MagicMock()
    imlec.description = None

    sonuc = pg_db._Imlec(imlec, None)

    assert sonuc.fetchall() == []
    imlec.fetchall.assert_not_called()


def test_imlec_rowcount_degerini_aktarir(pg_db):
    imlec = MagicMock()
    imlec.rowcount = 5

    sonuc = pg_db._Imlec(imlec, None)

    assert sonuc.rowcount == 5


def test_imlec_iterasyon_yapabilir(pg_db):
    imlec = MagicMock()
    imlec.description = ["id"]
    imlec.fetchall.return_value = [(1,), (2,)]

    sonuc = pg_db._Imlec(imlec, None)

    assert list(sonuc) == [(1,), (2,)]


# --------------------------------------------------
# 8. POSTGRESQL BAĞLANTI SINIFI TESTLERİ
# --------------------------------------------------

def test_pg_baglanti_autocommit_aktif_yapar(pg_db):
    con = MagicMock()

    pg_db.PgBaglanti(con)

    assert con.autocommit is True


def test_pg_baglanti_execute_sorguyu_calistirir(pg_db):
    con = MagicMock()
    imlec = MagicMock()
    con.cursor.return_value = imlec

    baglanti = pg_db.PgBaglanti(con)

    sonuc = baglanti.execute(
        "SELECT * FROM kullanicilar WHERE id = ?",
        (1,)
    )

    con.cursor.assert_called_once_with(
        cursor_factory=pg_db._extras.DictCursor
    )
    imlec.execute.assert_called_once_with(
        "SELECT * FROM kullanicilar WHERE id = %s",
        (1,)
    )
    assert isinstance(sonuc, pg_db._Imlec)


def test_pg_baglanti_execute_parametre_yoksa_none_gonderir(pg_db):
    con = MagicMock()
    imlec = MagicMock()
    con.cursor.return_value = imlec

    baglanti = pg_db.PgBaglanti(con)

    baglanti.execute("SELECT 1")

    imlec.execute.assert_called_once_with(
        "SELECT 1",
        None
    )


def test_pg_baglanti_executescript_sorguyu_calistirir(pg_db):
    con = MagicMock()
    imlec = MagicMock()
    con.cursor.return_value = imlec

    baglanti = pg_db.PgBaglanti(con)

    baglanti.executescript("CREATE TABLE test (id INTEGER)")

    imlec.execute.assert_called_once_with(
        "CREATE TABLE test (id INTEGER)"
    )


def test_pg_baglanti_close_baglantiyi_kapatir(pg_db):
    con = MagicMock()

    baglanti = pg_db.PgBaglanti(con)

    with patch.object(pg_db._HAVUZ, "release") as release:
        baglanti.close()

        con.close.assert_called_once()
        release.assert_called_once()


def test_pg_baglanti_close_ikinci_cagrida_tekrar_kapatmaz(pg_db):
    con = MagicMock()

    baglanti = pg_db.PgBaglanti(con)

    with patch.object(pg_db._HAVUZ, "release") as release:
        baglanti.close()
        baglanti.close()

        con.close.assert_called_once()
        release.assert_called_once()


# --------------------------------------------------
# 9. POSTGRESQL BAĞLAN FONKSİYONU TESTLERİ
# --------------------------------------------------


def test_baglan_postgresql_baglantisi_olusturur(pg_db):
    con = MagicMock()

    with patch.object(pg_db._HAVUZ, "acquire", return_value=True), \
         patch.object(pg_db._HAVUZ, "release"), \
         patch.object(pg_db.psycopg2, "connect", return_value=con) as connect:

        sonuc = pg_db.baglan()

        connect.assert_called_once_with(
            connect_timeout=10,
            **pg_db.ayarlar.PG
        )

        con.set_client_encoding.assert_called_once_with("UTF8")
        assert isinstance(sonuc, pg_db.PgBaglanti)
        assert con.autocommit is True

        sonuc.close()


def test_baglan_postgresql_havuz_doluysa_hata_verir(pg_db):
    with patch.object(pg_db._HAVUZ, "acquire", return_value=False):
        with pytest.raises(RuntimeError, match="bağlantı havuzu dolu"):
            pg_db.baglan()


def test_baglan_postgresql_baglanti_hatasinda_havuzu_serbest_birakir(pg_db):
    with patch.object(pg_db._HAVUZ, "acquire", return_value=True), \
         patch.object(
             pg_db._HAVUZ,
             "release"
         ) as release, \
         patch.object(
             pg_db.psycopg2,
             "connect",
             side_effect=OSError("bağlantı hatası")
         ):

        with pytest.raises(OSError, match="bağlantı hatası"):
            pg_db.baglan()

    release.assert_called_once()


def test_baglan_postgresql_encoding_hatasinda_havuzu_serbest_birakir(pg_db):
    con = MagicMock()
    con.set_client_encoding.side_effect = OSError("encoding hatası")

    with patch.object(pg_db._HAVUZ, "acquire", return_value=True), \
         patch.object(
             pg_db._HAVUZ,
             "release"
         ) as release, \
         patch.object(
             pg_db.psycopg2,
             "connect",
             return_value=con
         ):

        with pytest.raises(OSError, match="encoding hatası"):
            pg_db.baglan()

    release.assert_called_once()


# --------------------------------------------------
# 10. POSTGRESQL ŞEMA VE TRANSACTION TESTLERİ
# --------------------------------------------------

def test_sema_kur_postgresql_semasini_calistirir(pg_db):
    con = MagicMock()

    with patch(
        "nova.sema.ddl",
        return_value="CREATE TABLE test (id INTEGER);"
    ) as ddl:
        pg_db.sema_kur(con)

    ddl.assert_called_once_with("pgsql")
    con.executescript.assert_called_once_with(
        "CREATE TABLE test (id INTEGER);"
    )


def test_islem_postgresql_basari_durumunda_commit_yapar(pg_db):
    con = MagicMock()

    with pg_db.islem(con) as sonuc:
        assert sonuc is con

    con.execute.assert_any_call("BEGIN")
    con.execute.assert_any_call(
        "SELECT pg_advisory_xact_lock(%d)" % pg_db._KILIT_ANAHTARI
    )
    con.execute.assert_any_call("COMMIT")

    assert call("ROLLBACK") not in con.execute.call_args_list


def test_islem_postgresql_hata_durumunda_rollback_yapar(pg_db):
    con = MagicMock()

    with pytest.raises(ValueError, match="test hatasi"):
        with pg_db.islem(con):
            raise ValueError("test hatasi")

    con.execute.assert_any_call("BEGIN")
    con.execute.assert_any_call("ROLLBACK")


def test_islem_postgresql_base_exception_durumunda_rollback_yapar(pg_db):
    con = MagicMock()

    class OzelHata(BaseException):
        pass

    with pytest.raises(OzelHata):
        with pg_db.islem(con):
            raise OzelHata()

    con.execute.assert_any_call("ROLLBACK")
