"""
Kimlik doğrulama ve yetkilendirme yardımcıları (Aşama 4)

- giris_gerekli: giriş yapmamış kullanıcıyı giriş sayfasına yollar.
- rol_gerekli("sahip", "personel"): yalnızca bu rollerin girebileceği sayfalar.
- CSRF koruması: her formda gizli bir token bulunur; POST isteğinde
  oturumdaki token ile karşılaştırılır. Başka bir siteden gönderilen
  sahte form bu token'ı bilemeyeceği için reddedilir.
"""
import hmac
import secrets
from functools import wraps

from flask import abort, flash, g, redirect, request, session, url_for


# ---------------------------------------------------------------------------
# Oturumdaki kullanıcı
# ---------------------------------------------------------------------------
def kullaniciyi_yukle():
    """Her istekten önce çalışır: oturumdaki kullanıcıyı g.kullanici'ya koyar."""
    if "kullanici_id" in session:
        g.kullanici = {
            "id": session["kullanici_id"],
            "ad": session.get("ad_soyad"),
            "rol": session.get("rol"),
        }
    else:
        g.kullanici = None


def oturum_ac(kullanici):
    """Girişte çağrılır. session.clear(): eski oturumdan kalan veri (ör. saldırganın
    önceden yerleştirdiği oturum) taşınmasın diye önce her şey silinir."""
    session.clear()
    session.permanent = True
    session["kullanici_id"] = kullanici["kullanici_id"]
    session["ad_soyad"] = kullanici["ad_soyad"]
    session["rol"] = kullanici["rol"]


def rol(*roller):
    """Şablonlarda ve kodda kısa kontrol: if rol('sahip'): ..."""
    return g.get("kullanici") is not None and g.kullanici["rol"] in roller


# ---------------------------------------------------------------------------
# Dekoratörler
# ---------------------------------------------------------------------------
def giris_gerekli(f):
    @wraps(f)
    def sarmal(*args, **kwargs):
        if g.get("kullanici") is None:
            flash("Bu sayfayı görmek için giriş yapın.", "uyari")
            return redirect(url_for("auth.giris", sonra=request.path))
        return f(*args, **kwargs)
    return sarmal


def rol_gerekli(*roller):
    """Giriş yapmış ama yetkisi olmayan kullanıcıya 403 (Yasak) döner."""
    def dekorator(f):
        @wraps(f)
        @giris_gerekli
        def sarmal(*args, **kwargs):
            if g.kullanici["rol"] not in roller:
                abort(403)
            return f(*args, **kwargs)
        return sarmal
    return dekorator


# ---------------------------------------------------------------------------
# CSRF
# ---------------------------------------------------------------------------
def csrf_token():
    """Şablonda {{ csrf_token() }} ile forma eklenir."""
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_hex(32)
    return session["_csrf"]


def csrf_kontrol():
    """POST / PUT / DELETE isteklerinde token'ı doğrular (API hariç; API JSON kabul eder)."""
    if request.method in ("POST", "PUT", "PATCH", "DELETE") and not request.path.startswith("/api/"):
        gelen = request.form.get("csrf_token", "")
        beklenen = session.get("_csrf", "")
        if not beklenen or not hmac.compare_digest(gelen, beklenen):
            abort(400, description="Form süresi doldu veya geçersiz. Sayfayı yenileyip tekrar deneyin.")


def guvenli_yonlendirme(adres):
    """Girişten sonra ?sonra=... adresine dönülür; yalnızca kendi sitemizdeki
    adreslere izin verilir (başka siteye yönlendirme saldırısını önler)."""
    if adres and adres.startswith("/") and not adres.startswith("//"):
        return adres
    return None
