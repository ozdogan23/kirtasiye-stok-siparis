"""
Otomatik testlerin ortak hazırlığı (pytest).

Testler GERÇEK veritabanını bozmasın diye ayrı bir "kirtasiye_test" veritabanı kurulur:
  1. Test oturumu başında kirtasiye_test silinip yeniden oluşturulur,
     veritabani/01_sema.sql (tablolar, trigger'lar, fonksiyon) çalıştırılır.
  2. Her testten önce veritabani/02_ornek_veri_ve_sifirla.sql çalıştırılır;
     böylece her test aynı başlangıç verisiyle başlar ve testler birbirini etkilemez.

Çalıştırma:  python -m pytest -v
"""
import os
import sys
from pathlib import Path

import psycopg2
import pytest
from dotenv import load_dotenv

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))
load_dotenv(KOK / ".env")

TEST_DB = os.environ.get("TEST_DB_NAME", "kirtasiye_test")
os.environ.pop("DATABASE_URL", None)
os.environ["DB_NAME"] = TEST_DB  # uygulama import edilmeden ÖNCE test veritabanına yönlendir

BAGLANTI = dict(
    host=os.environ.get("DB_HOST", "localhost"),
    port=os.environ.get("DB_PORT", "5432"),
    user=os.environ.get("DB_USER", "postgres"),
    password=os.environ.get("DB_PASSWORD", ""),
)
SEMA = (KOK / "veritabani" / "01_sema.sql").read_text(encoding="utf-8")
ORNEK_VERI = (KOK / "veritabani" / "02_ornek_veri_ve_sifirla.sql").read_text(encoding="utf-8")
TEST_CSRF = "test-csrf-token"


def _sql_calistir(sql):
    with psycopg2.connect(dbname=TEST_DB, **BAGLANTI) as baglanti, baglanti.cursor() as imlec:
        imlec.execute(sql)
    baglanti.close()


@pytest.fixture(scope="session", autouse=True)
def test_veritabani():
    yonetim = psycopg2.connect(dbname="postgres", **BAGLANTI)
    yonetim.autocommit = True
    with yonetim.cursor() as imlec:
        imlec.execute(f'DROP DATABASE IF EXISTS "{TEST_DB}"')
        imlec.execute(f'CREATE DATABASE "{TEST_DB}" ENCODING \'UTF8\' TEMPLATE template0')
    yonetim.close()
    _sql_calistir(SEMA)
    yield


@pytest.fixture(autouse=True)
def temiz_veri(test_veritabani):
    _sql_calistir(ORNEK_VERI)
    yield


@pytest.fixture(scope="session")
def app():
    from app import app as flask_app
    flask_app.config.update(TESTING=True)
    return flask_app


@pytest.fixture
def client(app):
    return app.test_client()


def _giris(client, email, sifre="Demo1234"):
    yanit = client.post("/api/giris", json={"email": email, "sifre": sifre})
    assert yanit.status_code == 200, yanit.get_json()
    with client.session_transaction() as oturum:
        oturum["_csrf"] = TEST_CSRF  # web formları için bilinen bir CSRF token
    return client


@pytest.fixture
def sahip(app):
    return _giris(app.test_client(), "sahip@kirtasiye.test")


@pytest.fixture
def personel(app):
    return _giris(app.test_client(), "ayse@kirtasiye.test")


@pytest.fixture
def musteri(app):
    """Elif Şahin (kullanici_id 6). Örnek veride 5 numaralı sipariş onun."""
    return _giris(app.test_client(), "elif@ornek.test")


def form_gonder(client, adres, veri=None):
    """CSRF token'ı ekleyerek web formu gönderir ve yönlendirmeyi takip eder."""
    return client.post(adres, data={**(veri or {}), "csrf_token": TEST_CSRF}, follow_redirects=True)


def db_deger(sql, params=()):
    """Test içinde veritabanından tek bir değer okur (uygulamadan bağımsız kontrol)."""
    with psycopg2.connect(dbname=TEST_DB, **BAGLANTI) as baglanti, baglanti.cursor() as imlec:
        imlec.execute(sql, params)
        sonuc = imlec.fetchone()
    baglanti.close()
    return sonuc[0] if sonuc else None
