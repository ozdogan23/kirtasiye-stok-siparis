"""
REST API (Aşama 5) — JSON alır, JSON döndürür.

Kimlik doğrulama: önce POST /api/giris ile giriş yapılır; sunucu oturum çerezini
gönderir, sonraki isteklerde bu çerez kullanılır (Postman bunu otomatik yapar).

HTTP durum kodları:
    200 OK            başarılı okuma / güncelleme
    201 Created       yeni kayıt oluşturuldu (Location başlığında adresi var)
    204 No Content    silindi / çıkış yapıldı (gövde yok)
    400 Bad Request   JSON yok veya bozuk
    401 Unauthorized  giriş yapılmamış / şifre yanlış
    403 Forbidden     giriş yapılmış ama bu rolün yetkisi yok
    404 Not Found     kayıt yok (veya müşteri başkasının siparişini istiyor)
    409 Conflict      kayıt zaten var, bağlı kayıt var, geçersiz durum geçişi
    422 Unprocessable doğrulama hatası (ör. eksi fiyat, boş ad)
"""
from functools import wraps

from flask import Blueprint, g, jsonify, request, session, url_for
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError

from hatalar import hata_mesaji, http_kodu
from models import Kategori, Siparis, Urun, db, kaydet
from routes.auth import kimlik_dogrula
from routes.rapor import aylik_hareketler, kritik_stoklar, yeniden_siparis_onerileri
from routes.siparis import DURUMLAR, siparis_getir, siparis_sorgusu
from routes.urun import urun_formunu_oku, urunleri_filtrele
from servisler import (IsKuraliHatasi, durum_degistir, kalemleri_birlestir, musteri_mi,
                       siparis_kalemlerini_guncelle, siparis_olustur, siparis_onayla)
from yetki import basarili_giris, basarisiz_giris, giris_engelli_mi, oturum_ac, rol

bp = Blueprint("api", __name__, url_prefix="/api")


# ---------------------------------------------------------------------------
# Yardımcılar
# ---------------------------------------------------------------------------
def hata(kod, mesaj, **ek):
    return jsonify({"hata": mesaj, **ek}), kod


def api_yetki(*roller):
    """Giriş yoksa 401, rol uygun değilse 403 (web sayfalarındaki gibi yönlendirme yapılmaz)."""
    def dekorator(f):
        @wraps(f)
        def sarmal(*args, **kwargs):
            if g.get("kullanici") is None:
                return hata(401, "Giriş yapmanız gerekiyor. Önce POST /api/giris")
            if roller and g.kullanici["rol"] not in roller:
                return hata(403, "Bu işlem için yetkiniz yok.")
            return f(*args, **kwargs)
        return sarmal
    return dekorator


def json_govde():
    """İstek gövdesindeki JSON nesnesini döndürür; yoksa None."""
    veri = request.get_json(silent=True)
    return veri if isinstance(veri, dict) else None


def metne_cevir(veri):
    """JSON değerleri (sayı, null) form doğrulayıcısının beklediği metne çevrilir."""
    return {k: ("" if v is None else str(v)) for k, v in veri.items()}


# ---------------------------------------------------------------------------
# Oturum
# ---------------------------------------------------------------------------
@bp.post("/giris")
def giris():
    veri = json_govde()
    if not veri or not veri.get("email") or not veri.get("sifre"):
        return hata(400, "JSON gövdesinde email ve sifre gerekli.")
    bekle = giris_engelli_mi(veri["email"])
    if bekle:
        return hata(429, f"Çok fazla hatalı deneme. {bekle} dakika sonra tekrar deneyin.")
    kullanici = kimlik_dogrula(veri["email"], veri["sifre"])
    if kullanici is None:
        basarisiz_giris(veri["email"])
        return hata(401, "E-posta veya şifre hatalı.")
    basarili_giris(veri["email"])
    oturum_ac(kullanici)
    return jsonify({"kullanici_id": kullanici.kullanici_id, "ad_soyad": kullanici.ad_soyad,
                    "rol": kullanici.rol}), 200


@bp.post("/cikis")
def cikis():
    session.clear()
    return "", 204


@bp.get("/ben")
@api_yetki()
def ben():
    return jsonify(g.kullanici)


# ---------------------------------------------------------------------------
# Kategoriler ve ürünler
# ---------------------------------------------------------------------------
@bp.get("/kategoriler")
@api_yetki()
def kategoriler():
    liste = db.session.scalars(select(Kategori).order_by(Kategori.ad)).all()
    return jsonify([{"kategori_id": k.kategori_id, "ad": k.ad, "aciklama": k.aciklama} for k in liste])


@bp.get("/urunler")
@api_yetki()
def urun_listesi():
    """GET /api/urunler?q=kalem&kategori=2"""
    urunler = urunleri_filtrele(request.args.get("q", "").strip(), request.args.get("kategori", type=int))
    return jsonify([u.sozluk(maliyet_bilgisi=not rol("musteri")) for u in urunler])


@bp.get("/urunler/<int:urun_id>")
@api_yetki()
def urun_detay(urun_id):
    urun = db.get_or_404(Urun, urun_id)
    return jsonify(urun.sozluk(maliyet_bilgisi=not rol("musteri")))


@bp.post("/urunler")
@api_yetki("sahip")
def urun_ekle():
    veri = json_govde()
    if veri is None:
        return hata(400, "Geçerli bir JSON gövdesi gönderin (Content-Type: application/json).")
    alanlar, hatalar = urun_formunu_oku(metne_cevir(veri))
    if hatalar:
        return hata(422, "Doğrulama hatası.", ayrintilar=hatalar)
    try:
        urun = Urun(**alanlar)
        db.session.add(urun)
        kaydet()
    except DBAPIError as e:
        return hata(http_kodu(e), hata_mesaji(e))
    yanit = jsonify(urun.sozluk())
    yanit.headers["Location"] = url_for("api.urun_detay", urun_id=urun.urun_id)
    return yanit, 201


@bp.put("/urunler/<int:urun_id>")
@api_yetki("sahip")
def urun_guncelle(urun_id):
    """PUT: ürünün bütün düzenlenebilir alanları gönderilir (stok hariç)."""
    urun = db.get_or_404(Urun, urun_id)
    veri = json_govde()
    if veri is None:
        return hata(400, "Geçerli bir JSON gövdesi gönderin (Content-Type: application/json).")
    alanlar, hatalar = urun_formunu_oku(metne_cevir(veri))
    if hatalar:
        return hata(422, "Doğrulama hatası.", ayrintilar=hatalar)
    try:
        for alan, deger in alanlar.items():
            setattr(urun, alan, deger)
        kaydet()
    except DBAPIError as e:
        return hata(http_kodu(e), hata_mesaji(e))
    return jsonify(urun.sozluk()), 200


@bp.delete("/urunler/<int:urun_id>")
@api_yetki("sahip")
def urun_sil(urun_id):
    urun = db.get_or_404(Urun, urun_id)
    try:
        db.session.delete(urun)
        kaydet()
    except DBAPIError as e:
        return hata(409, hata_mesaji(e, silme=True))
    return "", 204


# ---------------------------------------------------------------------------
# Siparişler
# ---------------------------------------------------------------------------
@bp.get("/siparisler")
@api_yetki()
def siparis_listesi():
    """GET /api/siparisler?durum=beklemede  (müşteri yalnız kendi siparişlerini görür)"""
    durum = request.args.get("durum")
    if durum and durum not in DURUMLAR:
        return hata(422, f"durum şunlardan biri olmalı: {', '.join(DURUMLAR)}")
    siparisler = db.session.scalars(siparis_sorgusu(durum).order_by(Siparis.siparis_id.desc())).all()
    return jsonify([s.sozluk(kalemlerle=False) for s in siparisler])


@bp.get("/siparisler/<int:siparis_id>")
@api_yetki()
def siparis_detay(siparis_id):
    return jsonify(siparis_getir(siparis_id).sozluk())


@bp.post("/siparisler")
@api_yetki()
def siparis_ekle():
    """{"kalemler": [{"urun_id": 3, "miktar": 10}], "musteri_id": 5}
    musteri_id yalnızca personel/sahip için gerekir; müşteri her zaman kendi adına sipariş verir."""
    veri = json_govde()
    if veri is None or not isinstance(veri.get("kalemler"), list):
        return hata(400, "JSON gövdesinde 'kalemler' listesi gerekli.")
    if rol("musteri"):
        musteri_id = g.kullanici["id"]
    else:
        musteri_id = veri.get("musteri_id")
        if not isinstance(musteri_id, int) or not musteri_mi(musteri_id):
            return hata(422, "Geçerli bir musteri_id gerekli.")
    satirlar = [(k.get("urun_id"), k.get("miktar")) if isinstance(k, dict) else (None, None)
                for k in veri["kalemler"]]
    kalemler, hatalar = kalemleri_birlestir(satirlar)
    if hatalar:
        return hata(422, "Doğrulama hatası.", ayrintilar=hatalar)
    try:
        siparis = siparis_olustur(musteri_id, kalemler)
    except IsKuraliHatasi as e:
        return hata(422, str(e))
    except DBAPIError as e:
        return hata(http_kodu(e), hata_mesaji(e))
    yanit = jsonify(siparis.sozluk())
    yanit.headers["Location"] = url_for("api.siparis_detay", siparis_id=siparis.siparis_id)
    return yanit, 201


@bp.put("/siparisler/<int:siparis_id>")
@api_yetki()
def siparis_guncelle(siparis_id):
    """Bekleyen siparişin kalemlerini değiştirir: {"kalemler": [{"urun_id": 3, "miktar": 5}]}"""
    siparis_getir(siparis_id)  # müşteri başkasının siparişine erişemez (404)
    veri = json_govde()
    if veri is None or not isinstance(veri.get("kalemler"), list):
        return hata(400, "JSON gövdesinde 'kalemler' listesi gerekli.")
    satirlar = [(k.get("urun_id"), k.get("miktar")) if isinstance(k, dict) else (None, None)
                for k in veri["kalemler"]]
    kalemler, hatalar = kalemleri_birlestir(satirlar)
    if hatalar:
        return hata(422, "Doğrulama hatası.", ayrintilar=hatalar)
    try:
        siparis = siparis_kalemlerini_guncelle(siparis_id, kalemler)
    except IsKuraliHatasi as e:
        kod = 409 if "beklemedeki" in str(e) else 422
        return hata(kod, str(e))
    except DBAPIError as e:
        return hata(http_kodu(e), hata_mesaji(e))
    return jsonify(siparis.sozluk()), 200


@bp.post("/siparisler/<int:siparis_id>/onayla")
@api_yetki("sahip", "personel")
def siparis_onay(siparis_id):
    """Stok yeterliyse onaylar, değilse reddeder. İkisi de geçerli bir sonuç olduğu için 200 döner."""
    siparis_getir(siparis_id)
    try:
        siparis_onayla(siparis_id, g.kullanici["id"])
    except DBAPIError as e:
        return hata(http_kodu(e), hata_mesaji(e))  # ör. zaten işlenmiş -> 409
    return jsonify(db.session.get(Siparis, siparis_id).sozluk()), 200


@bp.patch("/siparisler/<int:siparis_id>")
@api_yetki()
def siparis_durum(siparis_id):
    """{"durum": "iptal"} veya {"durum": "teslim_edildi"}"""
    siparis = siparis_getir(siparis_id)
    veri = json_govde()
    yeni = veri.get("durum") if veri else None
    if yeni not in ("iptal", "teslim_edildi"):
        return hata(422, "durum 'iptal' veya 'teslim_edildi' olmalı. Onay için POST .../onayla kullanın.")
    if rol("musteri") and yeni != "iptal":
        return hata(403, "Müşteri yalnızca siparişini iptal edebilir.")
    try:
        durum_degistir(siparis, yeni, None if rol("musteri") else g.kullanici["id"])
    except DBAPIError as e:
        return hata(http_kodu(e), hata_mesaji(e))  # geçersiz geçiş -> 409
    return jsonify(siparis.sozluk()), 200


# ---------------------------------------------------------------------------
# Raporlar (işletme sahibi)
# ---------------------------------------------------------------------------
@bp.get("/raporlar/kritik-stok")
@api_yetki("sahip")
def rapor_kritik():
    return jsonify([u.sozluk() for u in kritik_stoklar()])


@bp.get("/raporlar/aylik-stok")
@api_yetki("sahip")
def rapor_aylik():
    return jsonify([{"ay": s.ay, "giris": int(s.giris), "cikis": int(s.cikis)} for s in aylik_hareketler()])


@bp.get("/raporlar/yeniden-siparis")
@api_yetki("sahip")
def rapor_yeniden_siparis():
    return jsonify(yeniden_siparis_onerileri())
