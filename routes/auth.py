"""Kayıt ol, giriş, çıkış (Aşama 4).
Şifreler düz metin olarak ASLA saklanmaz: werkzeug ile hashlenir (scrypt + rastgele salt)."""
import re

import psycopg2
import psycopg2.extras
from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from db import get_db, hata_mesaji, sorgu
from dogrulama import Dogrulayici
from yetki import guvenli_yonlendirme, oturum_ac

bp = Blueprint("auth", __name__)

EMAIL_DESENI = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
EN_AZ_SIFRE = 8


def _rol_ana_sayfasi(rol):
    return url_for("siparis.liste") if rol == "musteri" else url_for("anasayfa")


@bp.route("/giris", methods=["GET", "POST"])
def giris():
    if g.kullanici:
        return redirect(_rol_ana_sayfasi(g.kullanici["rol"]))
    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        sifre = request.form.get("sifre") or ""
        kullanici = sorgu(
            "SELECT kullanici_id, ad_soyad, sifre_hash, rol FROM kullanici WHERE LOWER(email) = %s",
            (email,), tek=True,
        )
        # Hangi bilginin yanlış olduğu söylenmez (e-posta var mı yok mu belli olmasın)
        if kullanici is None or not check_password_hash(kullanici["sifre_hash"], sifre):
            flash("E-posta veya şifre hatalı.", "hata")
            return render_template("auth/giris.html", email=email), 401
        oturum_ac(kullanici)
        flash(f"Hoş geldiniz, {kullanici['ad_soyad']}.", "basari")
        sonra = guvenli_yonlendirme(request.args.get("sonra"))
        return redirect(sonra or _rol_ana_sayfasi(kullanici["rol"]))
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
            db = get_db()
            try:
                # TRANSACTION: kullanici + musteri satırı birlikte oluşur ya da hiçbiri
                with db.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(
                        """INSERT INTO kullanici (ad_soyad, email, sifre_hash, rol)
                           VALUES (%s, %s, %s, 'musteri')
                           RETURNING kullanici_id, ad_soyad, rol""",
                        (ad_soyad, email, generate_password_hash(sifre)),
                    )
                    yeni = cur.fetchone()
                    cur.execute(
                        "INSERT INTO musteri (musteri_id, telefon, adres, firma_adi) VALUES (%s, %s, %s, %s)",
                        (yeni["kullanici_id"], telefon, adres, firma),
                    )
                db.commit()
                oturum_ac(yeni)
                flash("Hesabınız oluşturuldu. Artık sipariş verebilirsiniz.", "basari")
                return redirect(url_for("siparis.yeni"))
            except psycopg2.Error as e:
                db.rollback()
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
