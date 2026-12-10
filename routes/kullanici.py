"""Kullanıcı yönetimi (yalnızca işletme sahibi): kullanıcıları listeler, personel hesabı açar."""
import re

import psycopg2
from flask import Blueprint, flash, g, redirect, render_template, request, url_for
from werkzeug.security import generate_password_hash

from db import calistir, hata_mesaji, sorgu
from dogrulama import Dogrulayici
from yetki import rol_gerekli

bp = Blueprint("kullanici", __name__, url_prefix="/kullanicilar")


@bp.route("/")
@rol_gerekli("sahip")
def liste():
    kullanicilar = sorgu(
        """
        SELECT k.kullanici_id, k.ad_soyad, k.email, k.rol, k.kayit_tarihi,
               COUNT(s.siparis_id) AS islenen_siparis
          FROM kullanici k
          LEFT JOIN siparis s ON s.isleyen_personel_id = k.kullanici_id
         GROUP BY k.kullanici_id
         ORDER BY CASE k.rol WHEN 'sahip' THEN 1 WHEN 'personel' THEN 2 ELSE 3 END, k.ad_soyad
        """
    )
    return render_template("kullanici/liste.html", kullanicilar=kullanicilar)


@bp.route("/personel-ekle", methods=["GET", "POST"])
@rol_gerekli("sahip")
def personel_ekle():
    if request.method == "POST":
        d = Dogrulayici(request.form)
        ad_soyad = d.metin("ad_soyad", "Ad soyad", en_fazla=100)
        email = (d.metin("email", "E-posta", en_fazla=120) or "").lower()
        sifre = request.form.get("sifre") or ""
        yeni_rol = request.form.get("rol")
        hatalar = d.hatalar
        if email and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            hatalar.append("E-posta adresi geçerli değil.")
        if len(sifre) < 8:
            hatalar.append("Şifre en az 8 karakter olmalı.")
        if yeni_rol not in ("personel", "sahip"):
            hatalar.append("Rol personel veya sahip olmalı.")
        if not hatalar:
            try:
                calistir(
                    "INSERT INTO kullanici (ad_soyad, email, sifre_hash, rol) VALUES (%s, %s, %s, %s)",
                    (ad_soyad, email, generate_password_hash(sifre), yeni_rol),
                )
                flash(f"{ad_soyad} için {yeni_rol} hesabı açıldı.", "basari")
                return redirect(url_for("kullanici.liste"))
            except psycopg2.Error as e:
                hatalar.append(hata_mesaji(e))
        for h in hatalar:
            flash(h, "hata")
        form = {k: v for k, v in request.form.items() if k != "sifre"}
        return render_template("kullanici/form.html", form=form), 400
    return render_template("kullanici/form.html", form={"rol": "personel"})
