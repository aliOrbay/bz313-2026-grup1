
from unittest.mock import Mock

import pytest
from flask import Flask

from nova import create_app
from nova import db as dbmod
from nova import isler, seed
from nova import api_ic


@pytest.fixture
def uygulama(monkeypatch, tmp_path):
    con = Mock()

    monkeypatch.setattr(
        dbmod,
        "baglan",
        Mock(return_value=con),
    )
    monkeypatch.setattr(
        dbmod,
        "kapat",
        lambda hata=None: None,
    )
    monkeypatch.setattr(
        seed,
        "tohum",
        Mock(return_value=True),
    )
    monkeypatch.setattr(isler, "baslat", Mock())

    monkeypatch.setattr(
        "nova.ON_YUZ",
        str(tmp_path / "olmayan-frontend"),
    )

    monkeypatch.setenv("NOVA_ISLER", "0")

    app = create_app()
    app.config["TESTING"] = True

    return app, con


def test_create_app_flask_uygulamasi_olusturur(uygulama):
    app, _ = uygulama

    assert isinstance(app, Flask)


def test_create_app_veritabanini_baslatir(uygulama):
    app, con = uygulama

    dbmod.baglan.assert_called_once()
    seed.tohum.assert_called_once_with(con)
    con.close.assert_called_once()


def test_create_app_worker_devre_disi_ise_baslatmaz(uygulama):
    isler.baslat.assert_not_called()


def test_create_app_worker_etkin_ise_baslatir(monkeypatch, tmp_path):
    con = Mock()

    monkeypatch.setattr(
        dbmod,
        "baglan",
        Mock(return_value=con),
    )
    monkeypatch.setattr(
        dbmod,
        "kapat",
        lambda hata=None: None,
    )
    monkeypatch.setattr(seed, "tohum", Mock())

    baslat_mock = Mock()
    monkeypatch.setattr(isler, "baslat", baslat_mock)

    monkeypatch.setattr(
        "nova.ON_YUZ",
        str(tmp_path / "frontend"),
    )

    monkeypatch.setenv("NOVA_ISLER", "1")

    create_app()

    baslat_mock.assert_called_once()


def test_api_isteklerinde_csrf_basligi_zorunludur(uygulama):
    app, _ = uygulama
    istemci = app.test_client()

    yanit = istemci.post("/api/test")

    assert yanit.status_code == 403


def test_api_isteklerinde_csrf_basligi_ile_istek_ilerler(uygulama):
    app, _ = uygulama
    istemci = app.test_client()

    yanit = istemci.post(
        "/api/test",
        headers={"X-Nova": "1"},
    )

    # CSRF kontrolü geçilir; eşleşen rota POST desteklemediği için 405.
    assert yanit.status_code == 405


def test_guvenlik_basliklari_eklenir(uygulama):
    app, _ = uygulama
    istemci = app.test_client()

    yanit = istemci.get("/robots.txt")

    assert yanit.headers["X-Content-Type-Options"] == "nosniff"
    assert yanit.headers["X-Frame-Options"] == "DENY"
    assert (
        yanit.headers["Referrer-Policy"]
        == "strict-origin-when-cross-origin"
    )
    assert "Content-Security-Policy" in yanit.headers


def test_api_cevaplarinda_cache_kapatilir(uygulama):
    app, _ = uygulama
    istemci = app.test_client()

    yanit = istemci.get("/api/bulunmayan-uc")

    assert yanit.headers["Cache-Control"] == "no-store"


def test_api_bulunamayan_uc_404_dondurur(uygulama):
    app, _ = uygulama
    istemci = app.test_client()

    yanit = istemci.get("/api/bulunmayan-uc")

    assert yanit.status_code == 404


def test_robots_txt_icerigi(uygulama):
    app, _ = uygulama
    istemci = app.test_client()

    yanit = istemci.get("/robots.txt")

    assert yanit.status_code == 200
    assert "Disallow: /api/" in yanit.get_data(as_text=True)


def test_derlenmemis_on_yuz_503_dondurur(uygulama):
    app, _ = uygulama
    istemci = app.test_client()

    yanit = istemci.get("/")

    assert yanit.status_code == 503
    assert "Ön yüz derlenmemiş" in yanit.get_data(as_text=True)


def test_dahili_api_csrf_kontrolunden_muaftir(uygulama, monkeypatch):
    app, _ = uygulama
    istemci = app.test_client()

    monkeypatch.setattr(
        api_ic.ayarlar,
        "ic_is_anahtari",
        lambda: "gizli-anahtar",
    )

    yanit = istemci.post(
        "/api/internal/jobs/reminders/run",
    )

    # CSRF kontrolü yerine dahili uç kimlik kontrolü cevap verir.
    assert yanit.status_code == 401
