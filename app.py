"""
Kırtasiye Stok ve Sipariş Takibi — Flask uygulaması (Aşama 3)

Çalıştırma:  python app.py   ->  http://127.0.0.1:5000
"""
import os

from dotenv import load_dotenv
from flask import Flask, render_template

import db
from db import sorgu
from routes.kategori import bp as kategori_bp
from routes.urun import bp as urun_bp
from routes.tedarikci import bp as tedarikci_bp
from routes.stok import bp as stok_bp
from routes.siparis import bp as siparis_bp
from routes.musteri import bp as musteri_bp
from routes.rapor import bp as rapor_bp

load_dotenv()  # .env dosyasındaki ayarları okur

app = Flask(__name__)
# Bağlantı bilgileri koda yazılmaz, .env dosyasından okunur (şifre GitHub'a gitmez)
app.config["DATABASE_URL"] = os.environ.get("DATABASE_URL")  # yayına alırken kullanılır
app.config["DB"] = {
    "host": os.environ.get("DB_HOST", "localhost"),
    "port": os.environ.get("DB_PORT", "5432"),
    "dbname": os.environ.get("DB_NAME", "kirtasiye"),
    "user": os.environ.get("DB_USER", "postgres"),
    "password": os.environ.get("DB_PASSWORD", ""),
}
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "gelistirme-icin-gecici-anahtar")

# Her istek bitince veritabanı bağlantısını kapat
app.teardown_appcontext(db.close_db)

# Sayfa grupları (Blueprint): her varlığın route'ları kendi dosyasında
for bp in (kategori_bp, urun_bp, tedarikci_bp, stok_bp, siparis_bp, musteri_bp, rapor_bp):
    app.register_blueprint(bp)


# ---------------------------------------------------------------------------
# Jinja2 filtreleri: şablonlarda {{ fiyat|tl }}, {{ tarih|tarih }}
# ---------------------------------------------------------------------------
@app.template_filter("tl")
def tl(deger):
    if deger is None:
        return "-"
    metin = f"{deger:,.2f}"  # 1,234.50
    return metin.replace(",", "X").replace(".", ",").replace("X", ".") + " ₺"


@app.template_filter("tarih")
def tarih(deger, saatli=True):
    if not deger:
        return "-"
    return deger.strftime("%d.%m.%Y %H:%M" if saatli else "%d.%m.%Y")


DURUM_ETIKETLERI = {
    "beklemede": "Beklemede",
    "onaylandi": "Onaylandı",
    "reddedildi": "Reddedildi",
    "iptal": "İptal",
    "teslim_edildi": "Teslim edildi",
}


# Tüm şablonlarda (makrolar dahil) kullanılabilsin diye global olarak eklenir
app.jinja_env.globals["DURUM_ETIKETLERI"] = DURUM_ETIKETLERI


# ---------------------------------------------------------------------------
# Ana sayfa (özet paneli)
# ---------------------------------------------------------------------------
@app.route("/")
def anasayfa():
    ozet = sorgu(
        """
        SELECT (SELECT COUNT(*) FROM urun)                                   AS urun_sayisi,
               (SELECT COUNT(*) FROM urun WHERE stok_miktari < kritik_seviye) AS kritik_sayisi,
               (SELECT COUNT(*) FROM siparis WHERE durum = 'beklemede')       AS bekleyen_sayisi,
               (SELECT COUNT(*) FROM tedarikci WHERE aktif)                   AS tedarikci_sayisi
        """,
        tek=True,
    )
    kritikler = sorgu(
        """
        SELECT u.urun_id, u.ad, u.stok_miktari, u.kritik_seviye, u.birim
          FROM urun u
         WHERE u.stok_miktari < u.kritik_seviye
         ORDER BY u.stok_miktari
        """
    )
    bekleyenler = sorgu(
        """
        SELECT s.siparis_id, k.ad_soyad AS musteri, s.siparis_tarihi,
               SUM(sk.miktar * sk.birim_fiyat) AS toplam
          FROM siparis s
          JOIN kullanici k            ON k.kullanici_id = s.musteri_id
          LEFT JOIN siparis_kalemi sk ON sk.siparis_id = s.siparis_id
         WHERE s.durum = 'beklemede'
         GROUP BY s.siparis_id, k.ad_soyad, s.siparis_tarihi
         ORDER BY s.siparis_tarihi
        """
    )
    return render_template("index.html", ozet=ozet, kritikler=kritikler, bekleyenler=bekleyenler)


# ---------------------------------------------------------------------------
# Hata sayfaları
# ---------------------------------------------------------------------------
@app.errorhandler(404)
def bulunamadi(e):
    return render_template("hata/hata.html", kod=404,
                           mesaj="Aradığınız sayfa ya da kayıt bulunamadı."), 404


@app.errorhandler(500)
def sunucu_hatasi(e):
    return render_template("hata/hata.html", kod=500,
                           mesaj="Beklenmeyen bir hata oluştu. Lütfen tekrar deneyin."), 500


if __name__ == "__main__":
    # debug yalnızca geliştirme ortamında açık olmalı (yayına alırken kapatılır)
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
