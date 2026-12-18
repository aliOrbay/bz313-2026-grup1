from datetime import date, datetime

import pytest

from nova import zaman


def test_iso():
    sonuc = zaman.iso(datetime(2026, 12, 18, 14, 30, 0))

    assert sonuc == "2026-12-18 14:30:00"


def test_ayristir_iso():
    sonuc = zaman.ayristir_iso("2026-12-18 14:30:00")

    assert sonuc == datetime(2026, 12, 18, 14, 30, 0)


def test_ayristir_iso_gecersiz_tarih():
    with pytest.raises(ValueError):
        zaman.ayristir_iso("gecersiz")


def test_ayristir_tarih():
    sonuc = zaman.ayristir_tarih("2026-12-18")

    assert sonuc == date(2026, 12, 18)


def test_ayristir_tarih_gecersiz():
    with pytest.raises(ValueError):
        zaman.ayristir_tarih("18-12-2026")


def test_ayristir_zaman():
    sonuc = zaman.ayristir_zaman("2026-12-18", "14:30")

    assert sonuc == datetime(2026, 12, 18, 14, 30)


def test_tarih_tr():
    sonuc = zaman.tarih_tr("2026-12-18")

    assert sonuc == "18.12.2026"


def test_dk():
    assert zaman.dk("09:30") == 570
    assert zaman.dk("14:45") == 885


def test_saat_str():
    assert zaman.saat_str(570) == "09:30"
    assert zaman.saat_str(885) == "14:45"
    assert zaman.saat_str(0) == "00:00"


def test_simdi(monkeypatch):
    class SahteDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(
                2026, 12, 18, 14, 30, 45,
                123456,
                tzinfo=tz,
            )

    monkeypatch.setattr(zaman, "datetime", SahteDatetime)

    sonuc = zaman.simdi()

    assert sonuc == datetime(2026, 12, 18, 14, 30, 45)
    assert sonuc.tzinfo is None
    assert sonuc.microsecond == 0


def test_bugun(monkeypatch):
    monkeypatch.setattr(
        zaman,
        "simdi",
        lambda: datetime(2026, 12, 18, 14, 30),
    )

    assert zaman.bugun() == date(2026, 12, 18)
