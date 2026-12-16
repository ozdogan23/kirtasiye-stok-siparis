"""
Kırtasiye Stok ve Sipariş Takibi — Flask uygulaması

Çalıştırma:  python app.py   ->  http://127.0.0.1:5000
"""
import os
from datetime import timedelta

from dotenv import load_dotenv
from flask import Flask, g, jsonify, redirect, render_template, request, url_for
from sqlalchemy import URL, func, select
from sqlalchemy.orm import joinedload
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from models import Kategori, Siparis, Tedarikci, Urun, db
from routes.api import bp as api_bp
from routes.auth import bp as auth_bp
from routes.kategori import bp as kategori_bp
from routes.kullanici import bp as kullanici_bp
from routes.musteri import bp as musteri_bp
from routes.rapor import bp as rapor_bp
from routes.siparis import bp as siparis_bp
from routes.stok import bp as stok_bp
from routes.tedarikci import bp as tedarikci_bp
from routes.urun import bp as urun_bp
from yetki import csrf_kontrol, csrf_token, giris_gerekli, kullaniciyi_yukle, rol

load_dotenv()  # .env dosyasındaki ayarları okur

app = Flask(__name__)


def veritabani_adresi():
    """Bağlantı bilgileri koda yazılmaz, ortam değişkenlerinden (.env) okunur.
    Yayındaki sunucu tek bir DATABASE_URL verir; yerelde DB_HOST, DB_NAME... kullanılır."""
    url = os.environ.get("DATABASE_URL")
    if url:
        # Render "postgres://..." veya "postgresql://..." verir; sürücüyü (psycopg2) açıkça belirtiyoruz
        for onek in ("postgres://", "postgresql://"):
            if url.startswith(onek):
                return "postgresql+psycopg2://" + url[len(onek):]
        return url
    return URL.create(
        "postgresql+psycopg2",
        username=os.environ.get("DB_USER", "postgres"),
        password=os.environ.get("DB_PASSWORD", ""),
        host=os.environ.get("DB_HOST", "localhost"),
        port=int(os.environ.get("DB_PORT", "5432")),
        database=os.environ.get("DB_NAME", "kirtasiye"),
    )


app.config["SQLALCHEMY_DATABASE_URI"] = veritabani_adresi()
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"pool_pre_ping": True,
                                           "connect_args": {"client_encoding": "utf8"}}

# Yayın ortamı mı? (Render'da HTTPS_ZORUNLU=1 tanımlıdır; yerelde tanımlı değildir)
YAYIN = os.environ.get("HTTPS_ZORUNLU") == "1"

app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY") or "gelistirme-icin-gecici-anahtar"
if YAYIN and app.config["SECRET_KEY"] == "gelistirme-icin-gecici-anahtar":
    raise RuntimeError("Yayın ortamında SECRET_KEY ortam değişkeni tanımlanmalı.")

# Oturum çerezi güvenliği
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,      # JavaScript çerezi okuyamaz (XSS ile çalınamaz)
    SESSION_COOKIE_SAMESITE="Lax",     # başka sitelerden gelen POST'larda çerez gönderilmez
    SESSION_COOKIE_SECURE=YAYIN,       # yayında çerez yalnızca HTTPS üzerinden gönderilir
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
)

if YAYIN:
    # Render gibi servislerde istek önce bir proxy'ye (HTTPS'i çözen sunucu) gelir.
    # ProxyFix, Flask'ın isteğin aslında HTTPS ile geldiğini anlamasını sağlar.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

# SQLAlchemy'yi uygulamaya bağla (her istek sonunda oturum otomatik kapanır)
db.init_app(app)

# Sayfa grupları (Blueprint): her varlığın route'ları kendi dosyasında
for bp in (api_bp, auth_bp, kategori_bp, urun_bp, tedarikci_bp, stok_bp, siparis_bp, musteri_bp,
           rapor_bp, kullanici_bp):
    app.register_blueprint(bp)

# Her istekten önce: oturumdaki kullanıcıyı yükle, POST ise CSRF token'ını kontrol et
app.before_request(kullaniciyi_yukle)
app.before_request(csrf_kontrol)

# Şablonlarda kullanılacak fonksiyonlar: {{ csrf_token() }}, {% if rol('sahip') %}
app.jinja_env.globals.update(csrf_token=csrf_token, rol=rol)


@app.after_request
def guvenlik_basliklari(yanit):
    # Content-Security-Policy: sayfada yalnızca kendi sitemizin script/stil dosyaları çalışır.
    # Biri sayfaya <script> sokmayı başarsa bile tarayıcı onu çalıştırmaz (XSS'e ikinci kalkan).
    yanit.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
        "frame-ancestors 'none'; form-action 'self'"
    )
    yanit.headers["X-Content-Type-Options"] = "nosniff"
    yanit.headers["X-Frame-Options"] = "DENY"
    yanit.headers["Referrer-Policy"] = "same-origin"
    if YAYIN:
        # HSTS: tarayıcı bu siteye bundan sonra yalnızca HTTPS ile bağlanır
        yanit.headers["Strict-Transport-Security"] = "max-age=31536000"
    return yanit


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
ROL_ETIKETLERI = {"sahip": "İşletme sahibi", "personel": "Personel", "musteri": "Müşteri"}

# Tüm şablonlarda (makrolar dahil) kullanılabilsin diye global olarak eklenir
app.jinja_env.globals.update(DURUM_ETIKETLERI=DURUM_ETIKETLERI, ROL_ETIKETLERI=ROL_ETIKETLERI)


# ---------------------------------------------------------------------------
# Ana sayfa (herkese açık) ve özet paneli (personel / sahip)
# ---------------------------------------------------------------------------
@app.route("/")
def anasayfa():
    """Herkese açık karşılama sayfası: dükkânı tanıtır, birkaç ürünü vitrinde gösterir.
    Giriş yapmış kullanıcı buradan kendi paneline geçer."""
    vitrin = db.session.scalars(
        select(Urun).options(joinedload(Urun.kategori)).order_by(Urun.kategori_id, Urun.ad).limit(6)).all()
    sayilar = {
        "urun": db.session.scalar(select(func.count()).select_from(Urun)),
        "kategori": db.session.scalar(select(func.count()).select_from(Kategori)),
    }
    return render_template("karsilama.html", vitrin=vitrin, sayilar=sayilar)


@app.route("/panel")
@giris_gerekli
def panel():
    """Personel ve işletme sahibinin özet paneli."""
    if g.kullanici["rol"] == "musteri":
        return redirect(url_for("siparis.liste"))
    ozet = {
        "urun_sayisi": db.session.scalar(select(func.count()).select_from(Urun)),
        "kritik_sayisi": db.session.scalar(
            select(func.count()).select_from(Urun).where(Urun.stok_miktari < Urun.kritik_seviye)),
        "bekleyen_sayisi": db.session.scalar(
            select(func.count()).select_from(Siparis).where(Siparis.durum == "beklemede")),
        "tedarikci_sayisi": db.session.scalar(
            select(func.count()).select_from(Tedarikci).where(Tedarikci.aktif)),
    }
    kritikler = db.session.scalars(
        select(Urun).where(Urun.stok_miktari < Urun.kritik_seviye).order_by(Urun.stok_miktari)).all()
    bekleyenler = db.session.scalars(
        select(Siparis).where(Siparis.durum == "beklemede").order_by(Siparis.siparis_tarihi)
        .options(joinedload(Siparis.musteri))).all()
    return render_template("index.html", ozet=ozet, kritikler=kritikler, bekleyenler=bekleyenler)


# ---------------------------------------------------------------------------
# Hata sayfaları: web için HTML sayfası, /api/ adresleri için JSON
# ---------------------------------------------------------------------------
HATA_MESAJLARI = {
    400: "Geçersiz istek.",
    403: "Bu sayfayı görmeye yetkiniz yok.",
    404: "Aradığınız sayfa ya da kayıt bulunamadı.",
    405: "Bu adres bu HTTP metodunu desteklemiyor.",
    500: "Beklenmeyen bir hata oluştu. Lütfen tekrar deneyin.",
}


@app.errorhandler(HTTPException)
def http_hatasi(e):
    mesaj = HATA_MESAJLARI.get(e.code, e.description)
    if e.code == 400 and e.description and "Form" in e.description:
        mesaj = e.description  # CSRF açıklaması
    if request.path.startswith("/api/"):
        return jsonify({"hata": "Kayıt bulunamadı." if e.code == 404 else mesaj}), e.code
    return render_template("hata/hata.html", kod=e.code, mesaj=mesaj), e.code


@app.errorhandler(500)
def sunucu_hatasi(e):
    db.session.rollback()
    if request.path.startswith("/api/"):
        return jsonify({"hata": HATA_MESAJLARI[500]}), 500
    return render_template("hata/hata.html", kod=500, mesaj=HATA_MESAJLARI[500]), 500


if __name__ == "__main__":
    # debug yalnızca geliştirme ortamında açık olmalı (yayına alırken kapatılır)
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
