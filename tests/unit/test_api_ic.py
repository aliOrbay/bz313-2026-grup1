
from datetime import datetime
from unittest.mock import Mock, call

import pytest
from flask import Flask

from nova import api_ic as api


@pytest.fixture
def istemci():
    app = Flask(__name__)
    app.register_blueprint(api.bp)
    app.config["TESTING"] = True

    return app.test_client()


def test_hatirlatma_calistir_anahtar_tanimli_degil(istemci, monkeypatch):
    monkeypatch.setattr(
        api.ayarlar,
        "ic_is_anahtari",
        lambda: None,
    )

    yanit = istemci.post("/api/internal/jobs/reminders/run")

    assert yanit.status_code == 403


def test_hatirlatma_calistir_kimlik_bilgisi_yok(istemci, monkeypatch):
    monkeypatch.setattr(
        api.ayarlar,
        "ic_is_anahtari",
        lambda: "dogru-gizli-anahtar",
    )

    yanit = istemci.post("/api/internal/jobs/reminders/run")

    assert yanit.status_code == 401


def test_hatirlatma_calistir_yanlis_anahtar(istemci, monkeypatch):
    monkeypatch.setattr(
        api.ayarlar,
        "ic_is_anahtari",
        lambda: "dogru-gizli-anahtar",
    )

    yanit = istemci.post(
        "/api/internal/jobs/reminders/run",
        headers={"X-Internal-Token": "yanlis-anahtar"},
    )

    assert yanit.status_code == 403


def test_hatirlatma_calistir_basarili(istemci, monkeypatch):
    beklenen_anahtar = "dogru-gizli-anahtar"
    simdi = datetime(2026, 12, 18, 10, 0, 0)
    sahte_db = object()

    db_mock = Mock(return_value=sahte_db)
    hatirlatma_mock = Mock()
    bildirim_mock = Mock()

    monkeypatch.setattr(
        api.ayarlar,
        "ic_is_anahtari",
        lambda: beklenen_anahtar,
    )
    monkeypatch.setattr(api, "db", db_mock)
    monkeypatch.setattr(api.zaman, "simdi", lambda: simdi)
    monkeypatch.setattr(
        api.isler,
        "hatirlatmalari_tara",
        hatirlatma_mock,
    )
    monkeypatch.setattr(
        api.bildirim,
        "kuyrugu_isle",
        bildirim_mock,
    )

    yanit = istemci.post(
        "/api/internal/jobs/reminders/run",
        headers={"X-Internal-Token": beklenen_anahtar},
    )

    assert yanit.status_code == 204
    assert yanit.data == b""

    assert db_mock.call_count == 2

    hatirlatma_mock.assert_called_once_with(sahte_db, simdi)
    bildirim_mock.assert_called_once_with(sahte_db, simdi)
