"""Kayıt ol, giriş, çıkış.
Şifreler düz metin olarak ASLA saklanmaz: werkzeug ile hashlenir (scrypt + rastgele salt)."""
import re

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError
from werkzeug.security import check_password_hash, generate_password_hash

from dogrulama import Dogrulayici
from hatalar import hata_mesaji
from models import Kullanici, Musteri, db, kaydet
from yetki import (basarili_giris, basarisiz_giris, giris_engelli_mi, giris_gerekli,
                   guvenli_yonlendirme, oturum_ac)

bp = Blueprint("auth", __name__)

EMAIL_DESENI = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
EN_AZ_SIFRE = 8


def _rol_ana_sayfasi(rol):
    return url_for("siparis.liste") if rol == "musteri" else url_for("panel")


def kimlik_dogrula(email, sifre):
    """E-posta ve şifre doğruysa Kullanici nesnesini, değilse None döndürür.
    Web girişi ve API girişi aynı fonksiyonu kullanır."""
    kullanici = db.session.scalar(
        select(Kullanici).where(func.lower(Kullanici.email) == (email or "").strip().lower()))
    if kullanici is None or not check_password_hash(kullanici.sifre_hash, sifre or ""):
        return None
    return kullanici


@bp.route("/giris", methods=["GET", "POST"])
def giris():
    if g.kullanici:
        return redirect(_rol_ana_sayfasi(g.kullanici["rol"]))
    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        bekle = giris_engelli_mi(email)
        if bekle:
            flash(f"Çok fazla hatalı deneme. {bekle} dakika sonra tekrar deneyin.", "hata")
            return render_template("auth/giris.html", email=email), 429
        kullanici = kimlik_dogrula(email, request.form.get("sifre"))
        # Hangi bilginin yanlış olduğu söylenmez (e-posta var mı yok mu belli olmasın)
        if kullanici is None:
            basarisiz_giris(email)
            flash("E-posta veya şifre hatalı.", "hata")
            return render_template("auth/giris.html", email=email), 401
        basarili_giris(email)
        oturum_ac(kullanici)
        flash(f"Hoş geldiniz, {kullanici.ad_soyad}.", "basari")
        sonra = guvenli_yonlendirme(request.args.get("sonra"))
        return redirect(sonra or _rol_ana_sayfasi(kullanici.rol))
    return render_template("auth/giris.html", email="")


@bp.route("/kayit", methods=["GET", "POST"])
def kayit():
    """Yeni MÜŞTERİ hesabı açar. Personel hesaplarını yalnızca işletme sahibi açabilir."""
    if g.kullanici:
        return redirect(_rol_ana_sayfasi(g.kullanici["rol"]))
    if request.method == "POST":
        d = Dogrulayici(request.form)
        ad_soyad = d.metin("ad_soyad", "Ad soyad", en_fazla=100)
        email = (d.metin("email", "E-posta", en_fazla=120) or "").lower()
        telefon = d.metin("telefon", "Telefon", zorunlu=False, en_fazla=20)
        adres = d.metin("adres", "Adres", en_fazla=250)
        firma = d.metin("firma_adi", "Firma adı", zorunlu=False, en_fazla=120)
        sifre = request.form.get("sifre") or ""
        hatalar = d.hatalar
        if email and not EMAIL_DESENI.match(email):
            hatalar.append("E-posta adresi geçerli değil.")
        if len(sifre) < EN_AZ_SIFRE:
            hatalar.append(f"Şifre en az {EN_AZ_SIFRE} karakter olmalı.")
        elif sifre != request.form.get("sifre_tekrar"):
            hatalar.append("Şifreler aynı değil.")

        if not hatalar:
            try:
                # TRANSACTION: kullanici + musteri satırı tek commit'te oluşur ya da hiçbiri
                yeni = Kullanici(ad_soyad=ad_soyad, email=email, rol="musteri",
                                 sifre_hash=generate_password_hash(sifre))
                yeni.musteri = Musteri(telefon=telefon, adres=adres, firma_adi=firma)
                db.session.add(yeni)
                kaydet()
                oturum_ac(yeni)
                flash("Hesabınız oluşturuldu. Artık sipariş verebilirsiniz.", "basari")
                return redirect(url_for("siparis.yeni"))
            except DBAPIError as e:
                hatalar.append(hata_mesaji(e))
        for h in hatalar:
            flash(h, "hata")
        form = {k: v for k, v in request.form.items() if not k.startswith("sifre")}
        return render_template("auth/kayit.html", form=form), 400
    return render_template("auth/kayit.html", form={})


@bp.route("/cikis", methods=["POST"])
def cikis():
    session.clear()
    flash("Çıkış yaptınız.", "basari")
    return redirect(url_for("auth.giris"))


@bp.route("/hesabim/sifre", methods=["GET", "POST"])
@giris_gerekli
def sifre_degistir():
    """Giriş yapmış kullanıcı kendi şifresini değiştirir (önce eski şifresini doğrular)."""
    if request.method == "POST":
        kullanici = db.session.get(Kullanici, g.kullanici["id"])
        yeni = request.form.get("yeni_sifre") or ""
        hatalar = []
        if not check_password_hash(kullanici.sifre_hash, request.form.get("eski_sifre") or ""):
            hatalar.append("Mevcut şifreniz hatalı.")
        if len(yeni) < EN_AZ_SIFRE:
            hatalar.append(f"Yeni şifre en az {EN_AZ_SIFRE} karakter olmalı.")
        elif yeni != request.form.get("yeni_sifre_tekrar"):
            hatalar.append("Yeni şifreler aynı değil.")
        if not hatalar:
            kullanici.sifre_hash = generate_password_hash(yeni)
            kaydet()
            flash("Şifreniz değiştirildi.", "basari")
            return redirect(_rol_ana_sayfasi(kullanici.rol))
        for h in hatalar:
            flash(h, "hata")
        return render_template("auth/sifre.html"), 400
    return render_template("auth/sifre.html")
