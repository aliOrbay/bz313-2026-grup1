
import pytest
from flask import Flask

from nova import api_ortak
from nova.hatalar import IsKurali


# --------------------------------------------------
# govde()
# --------------------------------------------------

def test_govde_json_verisini_dondurur():
    app = Flask(__name__)

    with app.test_request_context(
        json={"ad": "Emre", "yas": 20}
    ):
        assert api_ortak.govde() == {
            "ad": "Emre",
            "yas": 20
        }


def test_govde_json_yoksa_bos_sozluk_dondurur():
    app = Flask(__name__)

    with app.test_request_context():
        assert api_ortak.govde() == {}


def test_govde_gecersiz_jsonda_bos_sozluk_dondurur():
    app = Flask(__name__)

    with app.test_request_context(
        data="gecersiz json",
        content_type="application/json"
    ):
        assert api_ortak.govde() == {}


def test_govde_json_null_ise_bos_sozluk_dondurur():
    app = Flask(__name__)

    with app.test_request_context(json=None):
        assert api_ortak.govde() == {}


# --------------------------------------------------
# sayfalama()
# --------------------------------------------------

def test_sayfalama_varsayilan_degerleri_kullanir():
    app = Flask(__name__)

    with app.test_request_context("/?"):
        assert api_ortak.sayfalama() == (1, 50, 0)


def test_sayfalama_belirtilen_degerleri_kullanir():
    app = Flask(__name__)

    with app.test_request_context("/?page=3&pageSize=20"):
        assert api_ortak.sayfalama() == (3, 20, 40)


def test_sayfalama_boyut_azami_degeri_asamaz():
    app = Flask(__name__)

    with app.test_request_context("/?page=2&pageSize=500"):
        assert api_ortak.sayfalama() == (2, 200, 200)


def test_sayfalama_ozel_varsayilan_degerleri_kullanir():
    app = Flask(__name__)

    with app.test_request_context("/?"):
        assert api_ortak.sayfalama(
            varsayilan=25,
            azami=100
        ) == (1, 25, 0)


@pytest.mark.parametrize(
    "url",
    [
        "/?page=abc",
        "/?pageSize=abc",
        "/?page=abc&pageSize=20",
        "/?page=2&pageSize=abc",
    ]
)
def test_sayfalama_sayisal_olmayan_degerleri_reddeder(url):
    app = Flask(__name__)

    with app.test_request_context(url):
        with pytest.raises(IsKurali):
            api_ortak.sayfalama()


@pytest.mark.parametrize(
    "url",
    [
        "/?page=0",
        "/?page=-1",
        "/?pageSize=0",
        "/?pageSize=-5",
    ]
)
def test_sayfalama_sifir_ve_negatif_degerleri_reddeder(url):
    app = Flask(__name__)

    with app.test_request_context(url):
        with pytest.raises(IsKurali):
            api_ortak.sayfalama()


# --------------------------------------------------
# sayfa_cevabi()
# --------------------------------------------------

def test_sayfa_cevabi_dogru_yapiyi_olusturur():
    items = [
        {"id": 1, "ad": "Hizmet 1"},
        {"id": 2, "ad": "Hizmet 2"},
    ]

    sonuc = api_ortak.sayfa_cevabi(
        items,
        sayfa=2,
        boyut=10,
        toplam=25
    )

    assert sonuc == {
        "items": items,
        "page": 2,
        "pageSize": 10,
        "total": 25
    }


def test_sayfa_cevabi_bos_listeyi_kabul_eder():
    sonuc = api_ortak.sayfa_cevabi(
        [],
        sayfa=1,
        boyut=50,
        toplam=0
    )

    assert sonuc["items"] == []
    assert sonuc["total"] == 0


# --------------------------------------------------
# bayrak()
# --------------------------------------------------

@pytest.mark.parametrize(
    "deger",
    [True, 1, "1", "true"]
)
def test_bayrak_dogru_degerleri_true_yapar(deger):
    assert api_ortak.bayrak(deger) is True


@pytest.mark.parametrize(
    "deger",
    [False, 0, "0", "false", None, "", "True", "yes"]
)
def test_bayrak_diger_degerleri_false_yapar(deger):
    assert api_ortak.bayrak(deger) is False


# --------------------------------------------------
# para()
# --------------------------------------------------

def test_para_tamsayi_degerini_dondurur():
    assert api_ortak.para(100) == 100.0


def test_para_ondalik_degerini_dondurur():
    assert api_ortak.para(125.50) == 125.50


def test_para_sayisal_string_degerini_kabul_eder():
    assert api_ortak.para("250.75") == 250.75


def test_para_degeri_iki_basamaga_yuvarlar():
    assert api_ortak.para(125.456) == 125.46


def test_para_sifir_degerini_kabul_eder():
    assert api_ortak.para(0) == 0.0


def test_para_negatif_degeri_reddeder():
    with pytest.raises(IsKurali):
        api_ortak.para(-10)


@pytest.mark.parametrize(
    "deger",
    [None, "abc", "on", object()]
)
def test_para_sayisal_olmayan_degerleri_reddeder(deger):
    with pytest.raises(IsKurali):
        api_ortak.para(deger)


def test_para_ozel_alan_adi_kullanir():
    with pytest.raises(IsKurali, match="Hizmet ücreti"):
        api_ortak.para(-10, alan="Hizmet ücreti")


# --------------------------------------------------
# tam()
# --------------------------------------------------

def test_tam_tamsayi_degerini_dondurur():
    assert api_ortak.tam(10, "ID") == 10


def test_tam_string_tamsayi_kabul_eder():
    assert api_ortak.tam("25", "ID") == 25


def test_tam_ozel_minimum_degeri_kullanir():
    assert api_ortak.tam(5, "ID", min_=5) == 5


def test_tam_minimum_degerden_kucuk_degeri_reddeder():
    with pytest.raises(IsKurali):
        api_ortak.tam(4, "ID", min_=5)


def test_tam_sifir_degerini_varsayilan_minimumda_reddeder():
    with pytest.raises(IsKurali):
        api_ortak.tam(0, "ID")


def test_tam_negatif_degeri_reddeder():
    with pytest.raises(IsKurali):
        api_ortak.tam(-1, "ID")


@pytest.mark.parametrize(
    "deger",
    [None, "abc", "2.5", object()]
)
def test_tam_tam_sayi_olmayan_degerleri_reddeder(deger):
    with pytest.raises(IsKurali):
        api_ortak.tam(deger, "ID")


# --------------------------------------------------
# idler()
# --------------------------------------------------

def test_idler_virgulle_ayrilmis_degerleri_donusturur():
    assert api_ortak.idler("1,2,3") == [1, 2, 3]


def test_idler_bos_string_icin_bos_liste_dondurur():
    assert api_ortak.idler("") == []


def test_idler_none_icin_bos_liste_dondurur():
    assert api_ortak.idler(None) == []


def test_idler_bos_elemanlari_atlar():
    assert api_ortak.idler("1,,2,") == [1, 2]


def test_idler_bosluklu_sayilari_donusturur():
    assert api_ortak.idler("1, 2, 3") == [1, 2, 3]


def test_idler_gecersiz_degeri_reddeder():
    with pytest.raises(IsKurali):
        api_ortak.idler("1,abc,3")


def test_idler_negatif_idleri_donusturur():
    assert api_ortak.idler("-1,2") == [-1, 2]
