"""Kullanıcı yönetimi (yalnızca işletme sahibi): kullanıcıları listeler, personel hesabı açar."""
import re

from flask import Blueprint, flash, g, redirect, render_template, request, url_for
from sqlalchemy import case, func, select
from sqlalchemy.exc import DBAPIError
from werkzeug.security import generate_password_hash

from dogrulama import Dogrulayici
from hatalar import hata_mesaji
from models import Kullanici, Siparis, db, kaydet
from yetki import rol_gerekli

bp = Blueprint("kullanici", __name__, url_prefix="/kullanicilar")


@bp.route("/")
@rol_gerekli("sahip")
def liste():
    rol_sirasi = case({"sahip": 1, "personel": 2}, value=Kullanici.rol, else_=3)
    kullanicilar = db.session.execute(
        select(Kullanici, func.count(Siparis.siparis_id).label("islenen_siparis"))
        .outerjoin(Siparis, Siparis.isleyen_personel_id == Kullanici.kullanici_id)
        .group_by(Kullanici.kullanici_id)
        .order_by(rol_sirasi, Kullanici.ad_soyad)
    ).all()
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
                db.session.add(Kullanici(ad_soyad=ad_soyad, email=email, rol=yeni_rol,
                                         sifre_hash=generate_password_hash(sifre)))
                kaydet()
                flash(f"{ad_soyad} için {yeni_rol} hesabı açıldı.", "basari")
                return redirect(url_for("kullanici.liste"))
            except DBAPIError as e:
                hatalar.append(hata_mesaji(e))
        for h in hatalar:
            flash(h, "hata")
        form = {k: v for k, v in request.form.items() if k != "sifre"}
        return render_template("kullanici/form.html", form=form), 400
    return render_template("kullanici/form.html", form={"rol": "personel"})


@bp.route("/<int:kullanici_id>/duzenle", methods=["GET", "POST"])
@rol_gerekli("sahip")
def duzenle(kullanici_id):
    """Ad, e-posta, rol (yalnızca personel ↔ sahip) ve isteğe bağlı şifre sıfırlama."""
    kullanici = db.get_or_404(Kullanici, kullanici_id)
    kendisi = kullanici.kullanici_id == g.kullanici["id"]
    if request.method == "POST":
        d = Dogrulayici(request.form)
        ad_soyad = d.metin("ad_soyad", "Ad soyad", en_fazla=100)
        email = (d.metin("email", "E-posta", en_fazla=120) or "").lower()
        yeni_rol = request.form.get("rol", kullanici.rol)
        yeni_sifre = request.form.get("yeni_sifre") or ""
        hatalar = d.hatalar
        if email and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            hatalar.append("E-posta adresi geçerli değil.")
        # Müşterinin rolü değiştirilemez (musteri tablosundaki kaydı bozulmasın);
        # sahip kendi rolünü düşüremez (sistem sahipsiz kalmasın)
        if kullanici.rol == "musteri" or kendisi:
            yeni_rol = kullanici.rol
        elif yeni_rol not in ("personel", "sahip"):
            hatalar.append("Rol personel veya sahip olmalı.")
        if yeni_sifre and len(yeni_sifre) < 8:
            hatalar.append("Yeni şifre en az 8 karakter olmalı.")
        if not hatalar:
            try:
                kullanici.ad_soyad, kullanici.email, kullanici.rol = ad_soyad, email, yeni_rol
                if yeni_sifre:
                    kullanici.sifre_hash = generate_password_hash(yeni_sifre)
                kaydet()
                flash(f"{ad_soyad} güncellendi." + (" Şifresi sıfırlandı." if yeni_sifre else ""), "basari")
                return redirect(url_for("kullanici.liste"))
            except DBAPIError as e:
                hatalar.append(hata_mesaji(e))
        for h in hatalar:
            flash(h, "hata")
        return render_template("kullanici/duzenle.html", kullanici=kullanici, kendisi=kendisi,
                               form=request.form), 400
    return render_template("kullanici/duzenle.html", kullanici=kullanici, kendisi=kendisi,
                           form={"ad_soyad": kullanici.ad_soyad, "email": kullanici.email,
                                 "rol": kullanici.rol})


@bp.route("/<int:kullanici_id>/sil", methods=["POST"])
@rol_gerekli("sahip")
def sil(kullanici_id):
    kullanici = db.get_or_404(Kullanici, kullanici_id)
    if kullanici.kullanici_id == g.kullanici["id"]:
        flash("Kendi hesabınızı silemezsiniz.", "hata")
        return redirect(url_for("kullanici.liste"))
    ad = kullanici.ad_soyad
    try:
        # Personel silinince işlediği siparişler ve stok kayıtları kalır (ON DELETE SET NULL).
        # Siparişi olan müşteri silinemez (ON DELETE RESTRICT): geçmiş kayıtlar korunur.
        db.session.delete(kullanici)
        kaydet()
        flash(f"{ad} silindi.", "basari")
    except DBAPIError as e:
        flash(hata_mesaji(e, silme=True) + " (Müşterinin siparişleri var.)", "hata")
    return redirect(url_for("kullanici.liste"))
