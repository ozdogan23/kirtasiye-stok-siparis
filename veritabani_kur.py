"""
Veritabanını SQL dosyalarından kurar (yerelde veya yayındaki sunucuda).

Kullanım:
    python veritabani_kur.py            -> tablolar yoksa kurar + örnek veri + index
    python veritabani_kur.py --sifirla  -> yalnızca örnek veriyi baştan yükler

Bağlantı bilgisi .env dosyasından ya da DATABASE_URL ortam değişkeninden okunur.
Render'daki veritabanına kurmak için Render panelindeki "External Database URL"
değerini DATABASE_URL olarak verin (bkz. YAYINA_ALMA.md).
"""
import sys
from pathlib import Path

from sqlalchemy import inspect, text

from app import app
from models import db

KLASOR = Path(__file__).resolve().parent / "veritabani"


def sql_dosyasi_calistir(ad):
    sql = (KLASOR / ad).read_text(encoding="utf-8")
    # Dosya olduğu gibi (birden fazla komut, $$ fonksiyonlar) sürücüye verilir.
    # Parametre verilmediği için SQL içindeki % işaretleri olduğu gibi kalır.
    baglanti = db.engine.raw_connection()
    try:
        with baglanti.cursor() as imlec:
            imlec.execute(sql)
        baglanti.commit()
    finally:
        baglanti.close()
    print(f"  ✓ {ad}")


def main():
    with app.app_context():
        tablolar = inspect(db.engine).get_table_names()
        if "--sifirla" in sys.argv:
            sql_dosyasi_calistir("02_ornek_veri_ve_sifirla.sql")
        elif "urun" in tablolar:
            print("Tablolar zaten var. Örnek veriyi sıfırlamak için: python veritabani_kur.py --sifirla")
            return
        else:
            print("Veritabanı kuruluyor...")
            sql_dosyasi_calistir("01_sema.sql")
            sql_dosyasi_calistir("02_ornek_veri_ve_sifirla.sql")
            sql_dosyasi_calistir("03_indexler.sql")
        with db.engine.connect() as baglanti:
            urun = baglanti.execute(text("SELECT COUNT(*) FROM urun")).scalar()
            kullanici = baglanti.execute(text("SELECT COUNT(*) FROM kullanici")).scalar()
        print(f"Hazır: {urun} ürün, {kullanici} kullanıcı.")


if __name__ == "__main__":
    main()
