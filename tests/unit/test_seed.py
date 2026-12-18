
from datetime import date, datetime
from unittest.mock import Mock

import pytest

from nova import seed


def test_gecerli_gun_baslangic_gunu_uygunsa():
    baslangic = date(2026, 12, 21)

    sonuc = seed._gecerli_gun(baslangic, {1, 2, 3, 4, 5}, 1)

    assert sonuc == baslangic


def test_gecerli_gun_ileri_yonde_uygun_gunu_bulur():
    baslangic = date(2026, 12, 20)  # Pazar

    sonuc = seed._gecerli_gun(baslangic, {1, 2, 3, 4, 5}, 1)

    assert sonuc == date(2026, 12, 21)


def test_gecerli_gun_geri_yonde_uygun_gunu_bulur():
    baslangic = date(2026, 12, 20)  # Pazar

    sonuc = seed._gecerli_gun(baslangic, {1, 2, 3, 4, 5}, -1)

    assert sonuc == date(2026, 12, 18)


def test_galeri_svg_uret_dosyalari_olusturur(tmp_path, monkeypatch):
    monkeypatch.setattr(seed.ayarlar, "KOK", str(tmp_path))

    seed.galeri_svg_uret()

    klasor = (
        tmp_path
        / "frontend"
        / "public"
        / "img"
        / "galeri"
    )

    assert klasor.is_dir()

    dosyalar = list(klasor.glob("*.svg"))

    assert len(dosyalar) == len(seed.GALERI) * 2


def test_galeri_svg_uret_svg_icerigini_yazar(tmp_path, monkeypatch):
    monkeypatch.setattr(seed.ayarlar, "KOK", str(tmp_path))

    seed.galeri_svg_uret()

    dosya = (
        tmp_path
        / "frontend"
        / "public"
        / "img"
        / "galeri"
        / "1_once.svg"
    )

    icerik = dosya.read_text(encoding="utf-8")

    assert "<svg" in icerik
    assert "ÖNCESİ" in icerik
    assert "Örnek görsel #1" in icerik


def test_tohum_veritabani_doluysa_islem_yapmaz(monkeypatch):
    con = Mock()
    con.execute.return_value.fetchone.return_value = (1,)

    sema_mock = Mock()
    monkeypatch.setattr(seed, "sema_kur", sema_mock)

    sonuc = seed.tohum(
        con,
        datetime(2026, 12, 18, 10, 0),
    )

    assert sonuc is False
    sema_mock.assert_called_once_with(con)

    sorgular = [
        c.args[0]
        for c in con.execute.call_args_list
    ]

    assert any("COUNT(*)" in sorgu for sorgu in sorgular)
    assert not any("BEGIN" in sorgu for sorgu in sorgular)
